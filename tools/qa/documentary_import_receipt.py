"""Exercise public-document import receipts across a same-tab reload."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread

from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api
from tools.qa.document_commentary_receipt import StaticPreview


def verify(out,frontend,archive,engines,cache,baseline):
    out.mkdir(parents=True,exist_ok=False)
    cli=shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('Make playwright-cli available before running this test')
    playwright=Path(cli).resolve().parent/'node_modules/playwright-core'
    env={**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    rows=[]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker=Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder=out/engine
                with archive_api(folder,'backend') as (api,_):
                    scope=dict(engine=engine,front=f'http://127.0.0.1:{web.server_port}',api=api,
                               folder=str(folder),archive=str(archive),baseline=baseline)
                    result=subprocess.run(['node',str(ROOT/'tools/qa/documentary_import_receipt.mjs'),str(playwright),
                                           json.dumps(scope)],env=env,capture_output=True,text=True,timeout=75)
                    (folder/'browser.log').write_text(result.stdout+result.stderr,encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} browser did not complete, see browser.log')
                    rows.append(json.loads(result.stdout))
                    print(engine+' documentary import receipt checked',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.archive.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None,args.baseline)
