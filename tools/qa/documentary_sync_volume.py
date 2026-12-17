"""Exercise real ENOSPC on an isolated bounded tmpfs, not the host disk."""

import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, submit
from tools.qa.documentary_backup_transfer import archive_api, read
from tools.qa.private_export_volume import PrivateExportVolume


def verify(out):
    out.mkdir(parents=True,exist_ok=False)
    folder = out/'documentary-sync-volume'
    directory = folder/'session_dir'
    directory.mkdir(parents=True)
    volume = PrivateExportVolume(directory,limit_mib=8)
    try:
        with archive_api(folder,'warm',asgi_app='tools.qa.documentary_sync_fixture:app') as (api,first):
            opened = submit(api,'/api/sessions/documentary-launch',dict(launch_id=uuid4().hex,battle=BATTLE,
                scenario='隔离满盘公开文书课堂取证',historical_source_version=VERSION,product_mode='analysis',simulation_mode='replay'))
            sid = opened['session_id']
            path = directory/(sid+'.json')
            original = path.read_bytes()
            filler = directory/'qa-capacity-filler'
            block = os.statvfs(directory)
            with filler.open('xb') as handle:
                os.posix_fallocate(handle.fileno(),0,block.f_bavail*block.f_frsize)
            assert os.statvfs(directory).f_bavail==0
            url = '/api/sessions/'+sid
            try:
                submit(api,url+'/next',{'expected_turn':0})
                raise AssertionError('An exhausted TMPFS unexpectedly committed the new document')
            except HTTPError as error:
                with error:
                    assert error.code==507
                    detail = json.load(error)['detail']
                assert detail['code']=='archive_storage_full' and str(directory) not in detail['message']
            assert path.read_bytes()==original and not list(directory.glob('*.documentary.tmp'))
            pending = read(api,url)
            assert pending['turn_count']==0 and pending['history_commentary']==opened['history_commentary']
            filler.unlink()
            assert os.statvfs(directory).f_bavail>0
            assert path.read_bytes()==original and read(api,url)['turn_count']==0
            result = submit(api,url+'/next',{'expected_turn':0})
            assert result['turn_count']==1 and not result['archive_progress'].get('directory_sync_unconfirmed')
            final = path.read_bytes()
            assert final!=original
        with archive_api(folder,'cold') as (api,second):
            assert first!=second
            reopened = read(api,url)
            assert reopened['turn_count']==1 and reopened['history_commentary']==result['history_commentary']
            assert path.read_bytes()==final
    finally:
        volume.close()
    receipt = dict(privateTmpfsMiB=8,fileSystemFreeBlocks=0,fullWriteStatus=507,originalBytesPreserved=True,
                   noCandidateLeft=True,unchangedOnFreeingSpace=True,explicitRetryEntry=2,coldEntry=2,
                   bytesUnchangedOnReopen=True,nativeModelStarted=False)
    (out/'result.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    verify(parser.parse_args().out.resolve())
