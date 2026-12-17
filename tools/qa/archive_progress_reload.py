"""Verify reloading a workbench with an actual in-flight progress read."""

import argparse
from functools import partial
import hashlib
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread

from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read


def verify(out, frontend, cache, engines, baseline, peer_first):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    pw = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as preview:
        worker = Thread(target=preview.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/('progress-reload-'+engine)
                with archive_api(folder,'initial',asgi_app='tools.qa.archive_progress_reload_fixture:app') as (api, pid):
                    scope = dict(api=api,front=f'http://127.0.0.1:{preview.server_port}',
                                 engine=engine,out=str(folder),baseline=baseline,peerFirst=peer_first)
                    proc = subprocess.run(['node',str(ROOT/'tools/qa/archive_progress_reload.mjs'),
                                           str(pw),json.dumps(scope)],env=env,capture_output=True,text=True,timeout=75)
                    (folder/'browser.log').write_text(proc.stdout+proc.stderr,encoding='utf-8')
                    if proc.returncode:
                        raise RuntimeError(f'{engine} reload QA failed, see {folder/"browser.log"}')
                    result = json.loads(proc.stdout)
                    sid = result.pop('sid')
                    state = folder/'session_dir'/(sid+'.json')
                    original = state.read_bytes()
                    assert hashlib.sha256(original).hexdigest() == result.pop('initialDigest')
                    address = '/api/sessions/'+sid
                    identity = read(api,address)['archive_identity']
                with archive_api(folder,'cold') as (api, cold_pid):
                    restored = read(api,address)
                    assert pid != cold_pid and restored['turn_count']==result['entry']-1
                    assert restored['archive_identity']==identity
                    assert state.read_bytes()==original
                rows.append(dict(result,coldCheckpointUnchanged=True))
                print(engine,'checked stale click before the first status response' if peer_first else
                      'checked cancelled poll and genuine 503 separately',flush=True)
        finally:
            preview.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,default=ROOT/'frontend'/'dist')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--baseline',action='store_true',help='Measure a known pre-handoff build')
    modes.add_argument('--peer-first',action='store_true',help='Advance the archive from an isolated peer before status arrives')
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.browser_cache,args.engines,args.baseline,args.peer_first)
