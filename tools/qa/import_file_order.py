"""Exercise local file selection and cancellation on a private fixed-history backup."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api


def verify(out, frontend, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend / 'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    playwright = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    evidence = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview:
        worker = Thread(target=preview.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out / engine
                with archive_api(folder, 'isolated') as (api, _):
                    scope = dict(front=f'http://127.0.0.1:{preview.server_port}', api=api, engine=engine,
                                 out=str(folder), battle=BATTLE, version=VERSION, baseline=baseline)
                    command = ['node', str(ROOT / 'tools/qa/import_file_order.mjs'), str(playwright), json.dumps(scope)]
                    run = subprocess.run(command, env=env, capture_output=True, text=True, timeout=100)
                    (folder / 'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} file selection check failed, see {folder / "browser.log"}')
                    evidence.append(json.loads(run.stdout))
                print(engine, 'backup file selection checked', flush=True)
        finally:
            preview.shutdown()
            worker.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(dict(runs=evidence, baseline=baseline), ensure_ascii=False, indent=2)
                                    + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines,
           args.browser_cache.resolve() if args.browser_cache else None, args.baseline)
