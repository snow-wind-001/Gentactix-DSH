"""Exercise number search with real unreadable files in an isolated archive library."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api


def verify(out, frontend, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    reports = []
    a, b = 'cafe12ab0001', 'cafe12ab0002'
    with ThreadingHTTPServer(('127.0.0.1',0), partial(StaticPreview,directory=frontend)) as web:
        worker=Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder=out/engine
                with archive_api(folder,'seed') as (api,_):
                    for sid in (a,b):
                        created=submit(api,'/api/sessions/fixed-launch',
                                       {'launch_id':sid+'1'*20,'battle':BATTLE,'source_version':VERSION})
                        assert created['session_id']==sid
                    assert submit(api,'/api/sessions/'+a+'/next',{'expected_turn':0})['turn_count']==1
                original=folder/'session_dir'/(a+'.json')
                saved=folder/'clean-first-checkpoint.json'
                saved.write_bytes(original.read_bytes())
                original.write_bytes(b'{"incomplete":')
                with archive_api(folder,'cold') as (api,_):
                    scope=dict(engine=engine,front=f'http://127.0.0.1:{web.server_port}',api=api,
                               out=str(folder),a=a,b=b,baseline=baseline)
                    command=['node',str(ROOT/'tools/qa/saved_archive_search_status.mjs'),str(module),json.dumps(scope)]
                    result=subprocess.run(command,env=env,text=True,capture_output=True,timeout=65)
                    (folder/'browser.log').write_text(result.stdout+result.stderr,encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} saved search failed, see {folder / "browser.log"}')
                    reports.append(json.loads(result.stdout))
                print(engine+' checked archive search with damaged files',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--engines',choices=ENGINES,nargs='+',default=ENGINES)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--baseline',action='store_true')
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None,args.baseline)
