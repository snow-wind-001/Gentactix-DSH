"""Check delayed real import outcomes for the same archive in an isolated library."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.private_export_volume import PrivateExportVolume


def launch(api):
    return submit(api, '/api/sessions/fixed-launch', {
        'launch_id':uuid4().hex, 'battle':BATTLE, 'source_version':VERSION,
    })['session_id']


def verify(out, frontend, cache, engines, baseline, frozen, legacy_backend):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    if legacy_backend and not frozen:
        raise ValueError('Supply a trusted older frozen backend for this compatibility check')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    backup = out/'backup.json'
    with archive_api(out/'source','initial',frozen=frozen) as (api,_):
        sid = launch(api)
        submit(api,f'/api/sessions/{sid}/next',{'expected_turn':0})
        with urlopen(api+f'/api/sessions/{sid}/export?compact=true',timeout=15) as response:
            wire = response.read()
        backup.write_bytes(wire)
        original = out/'source'/'session_dir'/(sid+'.json')
        original_bytes = original.read_bytes()

    def run_case(engine, case, folder, api, companion, extra):
        scope = dict(engine=engine, case=case, front=f'http://127.0.0.1:{web.server_port}', api=api,
                     baseline=baseline, sid=sid, backup=str(backup), target=str(folder/'session_dir'/(sid+'.json')),
                     companion=companion, **extra)
        result = subprocess.run(['node',str(Path(__file__).with_suffix('.mjs')),str(module),json.dumps(scope)],
                                env=env, capture_output=True, text=True, timeout=75)
        (folder/'browser.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        if result.returncode:
            raise RuntimeError(f'{engine} {case} failed, see {folder/"browser.log"}')
        return json.loads(result.stdout)

    rows=[]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker=Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                for case in (('legacy',) if legacy_backend else ('rejected','success')):
                    folder=out/engine/case
                    storage=folder/'session_dir'
                    storage.mkdir(parents=True)
                    volume=PrivateExportVolume(storage,limit_mib=8) if case=='rejected' else None
                    try:
                        with archive_api(folder,'warm',frozen=frozen) as (api,pid):
                            companion=launch(api)
                            companion_file=storage/(companion+'.json')
                            protected=companion_file.read_bytes()
                            if volume:
                                filler = storage/'qa-filler'
                                size = os.statvfs(storage)
                                with filler.open('xb') as stream:
                                    os.posix_fallocate(stream.fileno(),0,size.f_bavail*size.f_frsize)
                                assert os.statvfs(storage).f_bavail == 0
                                extra=dict(filler=str(filler))
                            elif case=='success':
                                token=uuid4().hex
                                old=submit(api,'/api/sessions/import',{'document_json':wire.decode(), 'import_request_id':token})
                                target=api+f'/api/sessions/{sid}'
                                with urlopen(Request(target,method='DELETE'),timeout=10) as removed:
                                    assert json.load(removed)['ok']
                                assert not (storage/(sid+'.json')).exists()
                                extra=dict(old=old, oldId=token)
                            else:
                                extra={}
                            result=run_case(engine,case,folder,api,companion,extra)
                            imported=read(api,f'/api/sessions/{sid}')
                            assert imported['turn_count']==1 and companion_file.read_bytes()==protected
                            checkpoint=(storage/(sid+'.json')).read_bytes()
                        with archive_api(folder,'cold',frozen=frozen) as (api,new_pid):
                            cold=read(api,f'/api/sessions/{sid}')
                            assert new_pid!=pid and cold['turn_count']==1 and cold['archive_identity']==imported['archive_identity']
                            assert (storage/(sid+'.json')).read_bytes()==checkpoint and companion_file.read_bytes()==protected
                        rows.append(dict(engine=engine,case=case,frozen=bool(frozen),coldEntry=2,
                                         checkpointUnchanged=True,independentArchiveUnchanged=True,**result))
                        print(engine,case,'same-record import reply checked',flush=True)
                    finally:
                        if volume:
                            volume.close()
        finally:
            web.shutdown()
            worker.join(timeout=3)
    assert original.read_bytes()==original_bytes
    (out/'result.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,default=ROOT/'frontend'/'dist')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--baseline',action='store_true')
    modes.add_argument('--legacy-backend',action='store_true')
    parser.add_argument('--frozen',type=Path)
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.browser_cache,args.engines,args.baseline,
           args.frozen.resolve() if args.frozen else None,args.legacy_backend)
