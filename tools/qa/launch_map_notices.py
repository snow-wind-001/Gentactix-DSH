"""Check the home map legend, offline action, and recovery in isolated browsers."""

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
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api


WIDTHS = (390, 1024, 1440)


def verify(out, frontend, engines, widths, cache):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    playwright = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview:
        thread = Thread(target=preview.serve_forever, daemon=True)
        thread.start()
        try:
            with archive_api(out/'backend', 'isolated') as (api, _):
                for engine in engines:
                    folder = out/engine
                    folder.mkdir()
                    scope = dict(front=f'http://127.0.0.1:{preview.server_port}', api=api,
                                 engine=engine, widths=widths, out=str(folder))
                    run = subprocess.run(['node', str(ROOT/'tools/qa/launch_map_notices.mjs'),
                                          str(playwright), json.dumps(scope)], env=env, capture_output=True,
                                         text=True, timeout=110)
                    (folder/'browser.log').write_text(run.stdout+run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} home map check failed, see {folder / "browser.log"}')
                    rows.extend(json.loads(run.stdout))
                    print(engine, 'home map notices checked', flush=True)
        finally:
            preview.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--widths', nargs='+', type=int, choices=WIDTHS, default=WIDTHS)
    parser.add_argument('--browser-cache', type=Path)
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines, args.widths,
           args.browser_cache.resolve() if args.browser_cache else None)
