"""Check whether the settings UI distinguishes delivered receipts from stale or ambiguous ones."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread

from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, read
from tools.qa.model_connection_stamp import pair


def verify(out, frontend, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as preview:
        thread = Thread(target=preview.serve_forever,daemon=True)
        thread.start()
        try:
            for engine in engines:
                work = out/engine
                with pair(work) as (api,peer,vault):
                    scope = dict(front=f'http://127.0.0.1:{preview.server_port}',api=api,peer=peer,
                                 engine=engine,baseline=baseline,vault=str(vault))
                    log = work/'browser.log'
                    try:
                        run = subprocess.run(['node',str(ROOT/'tools/qa/model_receipt_binding.mjs'),str(module),
                                              json.dumps(scope)],env=env,capture_output=True,text=True,timeout=85)
                    except subprocess.TimeoutExpired as err:
                        log.write_bytes((err.stdout or b'')+(err.stderr or b''))
                        raise RuntimeError(f'{engine} result binding timed out, see {log}') from err
                    log.write_text(run.stdout+run.stderr,encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} receipt binding check failed, see {log}')
                    row = json.loads(run.stdout)
                    current = read(peer,'/api/llm/config')
                    assert current['model']=='fixture-after' and current['timeout_seconds']==67
                    assert current['api_key_configured'] and 'api_key' not in current
                    assert all(not read(address,'/api/sessions')['sessions'] for address in (api,peer))
                    rows.append(dict(row,activeModel=current['model'],savedTimeout=67,noArchivesWritten=True))
                    print(engine,'model-config receipts checked',flush=True)
        finally:
            preview.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline,runs=rows),indent=2,ensure_ascii=False)+'\n',
                                   encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--baseline',action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,args.browser_cache,args.baseline)
