"""Verify archive import against a private, exhausted Linux tmpfs."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from urllib.request import urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.private_export_volume import PrivateExportVolume


def fixed(api):
    return submit(api, '/api/sessions/fixed-launch', {
        'launch_id': uuid4().hex, 'battle': BATTLE, 'source_version': VERSION,
    })


def verify(out, frontend, cache, engines, baseline, reader, crossed_receipt):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    pw = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True)
    backup = out/'archive.json'
    documentary = reader == 'dsh'
    source_root = out/('documentary-sync-import-source' if documentary else 'source')
    source_app = 'tools.qa.documentary_sync_fixture:app' if documentary else 'backend.main:app'
    with archive_api(source_root,'source',asgi_app=source_app) as (source,_):
        if documentary:
            opened = submit(source,'/api/sessions/documentary-launch',{
                'launch_id':uuid4().hex,'battle':BATTLE,'historical_source_version':VERSION,
                'scenario':'公开文书备份复验','product_mode':'analysis','simulation_mode':'replay',
            })
        else:
            opened = fixed(source)
        sid = opened['session_id']
        address = '/api/sessions/'+sid
        advanced = submit(source, address+'/next', {'expected_turn': 0})
        source_checkpoint = source_root/'session_dir'/(sid+'.json')
        source_bytes = source_checkpoint.read_bytes()
        with urlopen(source+address+'/export?compact=true', timeout=12) as response:
            wire = response.read()
            assert hashlib.sha256(wire).hexdigest() == response.headers['X-GenTactix-Archive-Sha256']
            backup.write_bytes(wire)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker = Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/engine
                root = folder/'session_dir'
                root.mkdir(parents=True)
                volume = PrivateExportVolume(root,limit_mib=8)
                try:
                    with archive_api(folder,'initial') as (api,original):
                        other_id = fixed(api)['session_id']
                        assert other_id != sid
                        other = root/(other_id+'.json')
                        unchanged = other.read_bytes()
                        filler = root/'qa-filler'
                        space = os.statvfs(root)
                        if not crossed_receipt:
                            with filler.open('xb') as handle:
                                os.posix_fallocate(handle.fileno(),0,space.f_bavail*space.f_frsize)
                            assert os.statvfs(root).f_bavail == 0
                        scope = dict(front=f'http://127.0.0.1:{web.server_port}', api=api, sid=sid,
                                     file=str(backup), root=str(root), filler=str(filler), engine=engine,
                                     other=other_id, baseline=baseline, version=VERSION, reader=reader,
                                     crossedReceipt=crossed_receipt)
                        proc = subprocess.run(['node',str(ROOT/'tools/qa/archive_import_disk_full.mjs'),
                                               str(pw),json.dumps(scope)],env=env,capture_output=True,
                                              text=True,timeout=85)
                        (folder/'browser.log').write_text(proc.stdout+proc.stderr,encoding='utf-8')
                        if proc.returncode:
                            raise AssertionError(f'{engine} import test failed, see {folder/"browser.log"}')
                        result = json.loads(proc.stdout)
                        imported = read(api,address)
                        assert imported['turn_count'] == advanced['turn_count'] == 1
                        assert imported['war_state']['history_replay'] == advanced['war_state']['history_replay']
                        if documentary:
                            assert imported['history_commentary'] == advanced['history_commentary']
                        assert other.read_bytes() == unchanged
                        published = root/(sid+'.json')
                        saved = published.read_bytes()
                    with archive_api(folder,'restart') as (api,restarted):
                        assert restarted != original
                        cold = read(api,address)
                        assert cold['archive_identity'] == imported['archive_identity'] and cold['turn_count'] == 1
                        if documentary:
                            assert cold['history_commentary'] == imported['history_commentary']
                        assert published.read_bytes() == saved and other.read_bytes() == unchanged
                    result.update(coldEntry=2,coldBytesUnchanged=True,existingArchiveUnchanged=True)
                    rows.append(result)
                    print(engine,'verified mismatched import reply and restart' if crossed_receipt
                          else 'verified full-disk import and restart',flush=True)
                finally:
                    volume.close()
        finally:
            web.shutdown()
            worker.join(timeout=3)
    assert source_checkpoint.read_bytes() == source_bytes
    (out/'result.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,default=ROOT/'frontend'/'dist')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--reader',choices=('source_only','dsh'),default='source_only')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--baseline',action='store_true')
    modes.add_argument('--crossed-receipt',action='store_true',
                       help='Replace a successful write response with another archive’s storage error')
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.browser_cache,args.engines,args.baseline,
           args.reader,args.crossed_receipt)
