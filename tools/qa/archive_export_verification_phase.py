"""Distinguish an idle transfer from slow local verification of a real archive."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from uuid import uuid4

from tools.qa.document_commentary_receipt import StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.reader_load_smoke import _SHORT


def verify(out, frontend, source, engines, cache, baseline, wall_clock, frozen):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    original = source.read_bytes()
    if len(source.stem) != 12:
        raise ValueError('Choose a private completed checkpoint, not a downloaded export')
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out / engine
                seed = folder/'session_dir'/source.name
                seed.parent.mkdir(parents=True)
                seed.write_bytes(original)
                app = 'backend.main:app' if frozen else 'tools.qa.archive_export_fault_fixture:app'
                with archive_api(folder,'warm',asgi_app=app,frozen=frozen) as (api,pid):
                    before = read(api,'/api/sessions/'+source.stem)
                    assert before['turn_count'] == 66 and before['settings']['history_source_only'] is True
                    other, other_file, other_bytes = None, None, None
                    if not baseline:
                        battle,version = _SHORT
                        other = submit(api,'/api/sessions/fixed-launch',{
                            'launch_id':uuid4().hex, 'battle':battle, 'source_version':version,
                        })['session_id']
                        other_file = seed.parent / (other+'.json')
                        other_bytes = other_file.read_bytes()
                    scope = dict(front=f'http://127.0.0.1:{web.server_port}',api=api,engine=engine,out=str(folder),
                                 baseline=baseline, wallClock=wall_clock, sid=source.stem, other=other,
                                 checkIdleBody=not frozen)
                    run = subprocess.run(['node',str(Path(__file__).with_suffix('.mjs')),str(module),json.dumps(scope)],
                                         timeout=125 if wall_clock else 55,capture_output=True,text=True,env=env)
                    (folder/'browser.log').write_text(run.stdout+run.stderr,encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} failed, see {folder/"browser.log"}')
                    result = json.loads(run.stdout)
                    assert seed.read_bytes() == original
                with archive_api(folder,'cold',frozen=frozen) as (api,restarted):
                    after = read(api,'/api/sessions/'+source.stem)
                    assert pid != restarted and after['archive_identity'] == before['archive_identity']
                    assert after['turn_count'] == 66 and seed.read_bytes() == original
                    if other_file is not None:
                        assert other_file.read_bytes() == other_bytes
                        assert read(api,'/api/sessions/'+other)['turn_count'] == 0
                rows.append(dict(engine=engine, frozen=bool(frozen), coldEntry=67, checkpointUnchanged=True, **result))
                print(engine, 'download and local verification phases checked', flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    assert source.read_bytes() == original
    (out/'result.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,default=ROOT/'frontend'/'dist')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--wall-clock',action='store_true',help='Wait for the actual 60 second interval during verification')
    parser.add_argument('--frozen',type=Path,help='Use a trusted frozen backend without the held-body fixture')
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.checkpoint.resolve(),args.engines,args.browser_cache,
           args.baseline,args.wall_clock,args.frozen.resolve() if args.frozen else None)
