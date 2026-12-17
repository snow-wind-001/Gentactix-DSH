"""Verify that refreshing the saved library reconciles startup warnings."""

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

INVALID = {'adf000000bad.json': b'{"broken":', 'old-backup.json': b'{"wrong-filename":'}


def verify(out, frontend, engines, cache):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend / 'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available first')
    module = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        server = Thread(target=web.serve_forever, daemon=True)
        server.start()
        try:
            for engine in engines:
                folder = out / engine
                with archive_api(folder, 'seed') as (api, _):
                    sid = submit(api, '/api/sessions/fixed-launch', {
                        'launch_id': uuid4().hex, 'battle': BATTLE, 'source_version': VERSION,
                    })['session_id']
                    assert submit(api, f'/api/sessions/{sid}/next', {'expected_turn': 0})['turn_count'] == 1
                store = folder / 'session_dir'
                checkpoint = store / f'{sid}.json'
                before = checkpoint.read_bytes()
                (folder / 'quarantine').mkdir()
                for filename, content in INVALID.items():
                    (store / filename).write_bytes(content)
                with archive_api(folder, 'cold') as (api, pid):
                    scope = dict(front=f'http://127.0.0.1:{web.server_port}', api=api, folder=str(folder),
                                 sid=sid, pid=pid, engine=engine, files=list(INVALID))
                    result = subprocess.run(['node', str(ROOT / 'tools/qa/archive_startup_warnings.mjs'),
                                             str(module), json.dumps(scope)], env=env, capture_output=True,
                                            text=True, timeout=55)
                    (folder / 'browser.log').write_text(result.stdout + result.stderr, encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} saved-library check failed, see {folder / "browser.log"}')
                assert checkpoint.read_bytes() == before
                assert all((folder / 'quarantine' / filename).read_bytes() == data for filename, data in INVALID.items())
                rows.append({**json.loads(result.stdout), 'checkpointsUnchanged': True})
                print(engine, 'saved-library startup warnings checked', flush=True)
        finally:
            web.shutdown()
            server.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines, args.browser_cache)
