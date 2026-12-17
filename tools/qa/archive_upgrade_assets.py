"""Keep a loaded public archive usable when the old optional assets disappear."""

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

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read


def verify(out, frontend, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    result = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker = Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/engine
                with archive_api(folder,'reader') as (api,_):
                    archive = submit(api,'/api/sessions/fixed-launch',dict(launch_id=uuid4().hex,battle=BATTLE,
                                                                            source_version=VERSION))
                    sid = archive['session_id']
                    archived = submit(api,f'/api/sessions/{sid}/next',dict(expected_turn=0))
                    assert archived['settings']['history_source_only'] and archived['turn_count']==1
                    checkpoint = folder/'session_dir'/(sid+'.json')
                    before = checkpoint.read_bytes()
                    scope = dict(front=f'http://127.0.0.1:{web.server_port}',api=api, engine=engine,
                                 sid=sid,edition=VERSION,output=str(folder),baseline=baseline)
                    browser = subprocess.run(['node',str(ROOT/'tools/qa/archive_upgrade_assets.mjs'),str(module),
                                              json.dumps(scope)],env=env,capture_output=True,text=True,timeout=120)
                    log = folder/'browser.log'
                    log.write_text(browser.stdout+browser.stderr,encoding='utf-8')
                    if browser.returncode:
                        raise RuntimeError(f'{engine} upgrade asset check failed, see {log}')
                    assert checkpoint.read_bytes()==before and read(api,f'/api/sessions/{sid}')['turn_count']==1
                    result.append(dict(json.loads(browser.stdout),checkpointUnchanged=True))
                    print(engine,'archive shell during asset replacement verified',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline,runs=result),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,args.browser_cache,args.baseline)
