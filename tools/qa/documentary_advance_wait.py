"""Recover a lost documentary advance reply while the original write is active."""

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
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api


def verify(out, frontend, engines, cache, baseline, disconnected_baseline=False, cancel_mode=None, cancel_receipt=None):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    reports = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/('documentary-advance-wait-'+engine)
                with archive_api(folder, 'reading', asgi_app='tools.qa.documentary_advance_wait_fixture:app') as (api, _):
                    a = submit(api, '/api/sessions/documentary-launch', {
                        'launch_id':uuid4().hex, 'battle':BATTLE, 'scenario':'公开文书课堂档案',
                        'historical_source_version':VERSION, 'product_mode':'analysis', 'simulation_mode':'replay',
                    })['session_id']
                    b = (submit(api, '/api/sessions/documentary-launch', {
                        'launch_id':uuid4().hex, 'battle':BATTLE, 'scenario':'公开文书课堂档案第二份',
                        'historical_source_version':VERSION, 'product_mode':'analysis', 'simulation_mode':'replay',
                    }) if cancel_mode or cancel_receipt else submit(api, '/api/sessions/fixed-launch', {
                        'launch_id':uuid4().hex, 'battle':BATTLE, 'source_version':VERSION,
                    }))['session_id']
                    scope = dict(engine=engine, front=f'http://127.0.0.1:{web.server_port}', api=api,
                                 out=str(folder), a=a, b=b, baseline=baseline,
                                 disconnectedBaseline=disconnected_baseline, cancelMode=cancel_mode,
                                 cancelReceipt=cancel_receipt)
                    script = ('documentary_cancel_receipt.mjs' if cancel_receipt else
                              'documentary_advance_cancel.mjs' if cancel_mode else 'documentary_advance_wait.mjs')
                    command = ['node',str(ROOT/'tools/qa'/script),str(module),json.dumps(scope)]
                    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=65)
                    (folder/'browser.log').write_text(result.stdout+result.stderr, encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} wait check did not complete, see {folder / "browser.log"}')
                    reports.append(json.loads(result.stdout))
                print(engine+' checked pending documentary advance',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--engines',choices=ENGINES,nargs='+',default=ENGINES)
    parser.add_argument('--browser-cache',type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--baseline',action='store_true')
    modes.add_argument('--disconnected-baseline',action='store_true')
    modes.add_argument('--cancel-mode',choices=('baseline','verify'),help='Compare window ownership and cancellation during status loss')
    modes.add_argument('--cancel-receipt',choices=('baseline','verify'),help='Lose the cancel response before or after delivery')
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None,args.baseline,args.disconnected_baseline,args.cancel_mode,
           args.cancel_receipt)
