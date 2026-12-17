"""Check the keyboard continuation after explicitly opening fixed-source archives."""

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


def verify(out, frontend, engines, widths, cache, baseline):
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
            for engine in engines:
                for width in widths:
                    where = out/f'{engine}-{width}'
                    with archive_api(where, 'initial') as (api, _):
                        scope = dict(front=f'http://127.0.0.1:{preview.server_port}', api=api, engine=engine,
                                     width=width, out=str(where), baseline=baseline)
                        run = subprocess.run(['node', str(ROOT/'tools/qa/archive_open_focus.mjs'),
                                              str(playwright), json.dumps(scope)], env=env, capture_output=True,
                                             text=True, timeout=85)
                        (where/'browser.log').write_text(run.stdout+run.stderr, encoding='utf-8')
                        if run.returncode:
                            raise RuntimeError(f'{engine} at {width}px failed, see {where / "browser.log"}')
                        rows.append(json.loads(run.stdout))
                        print(engine, width, 'archive opening keyboard check completed', flush=True)
        finally:
            preview.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--widths', nargs='+', type=int, choices=(390,1440), default=(390,1440))
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--baseline', action='store_true', help='Record focus after explicit opens without requiring the fix')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines, args.widths, args.browser_cache, args.baseline)
