"""Test endpoint edits with an isolated configuration vault and no provider calls."""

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
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read


def verify(out, frontend, engines, cache, baseline, layout=False):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend / 'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available first')
    module = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out / engine
                with archive_api(folder, 'configured') as (api, pid):
                    scope = dict(front=f'http://127.0.0.1:{web.server_port}', api=api, engine=engine, baseline=baseline,
                                 screenshot=str(folder / 'new-address-cleared-draft.png'), folder=str(folder))
                    probe = 'model_settings_layout.mjs' if layout else 'model_key_draft.mjs'
                    run = subprocess.run(['node', str(ROOT / 'tools/qa' / probe), str(module),
                                          json.dumps(scope)], env=env, capture_output=True, text=True, timeout=65)
                    (folder / 'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} model settings check failed, see {folder / "browser.log"}')
                    row = json.loads(run.stdout)
                    original = read(api, '/api/llm/config')
                    assert 'api_key' not in original
                vault = folder / 'llm_config'
                saved = vault.read_bytes()
                with archive_api(folder, 'cold') as (api, cold_pid):
                    restored = read(api, '/api/llm/config')
                    assert cold_pid != pid and 'api_key' not in restored
                    assert all(restored[key] == original[key] for key in ('base_url', 'model', 'api_key_configured', 'timeout_seconds'))
                assert vault.read_bytes() == saved
                rows.append({**row, 'coldConfigUnchanged': True})
                print(engine, 'model endpoint draft checked', flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Check the model settings form against a private, provider-free configuration vault.')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--layout', action='store_true', help='Verify labelled controls and keyboard save at narrow and wide widths')
    options = parser.parse_args()
    verify(options.out.resolve(), options.frontend.resolve(), options.engines, options.browser_cache, options.baseline, options.layout)
