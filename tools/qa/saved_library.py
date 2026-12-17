"""Exercise the saved-library search and backup on a mixed, cold archive directory."""

import argparse
from functools import partial
from hashlib import sha256
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
import time
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api
from tools.qa.fixed_reader_library_cold import seed


def verify(out, frontend, source, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend / 'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    playwright = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    backend = out / 'backend'
    directory = backend / 'session_dir'
    with archive_api(backend, 'seed') as (api, _):
        short = [submit(api, '/api/sessions/fixed-launch', {
            'launch_id': uuid4().hex, 'battle': BATTLE, 'source_version': VERSION,
        })['session_id'] for _ in range(36)]
    long = seed(source, directory, 8)
    ids = [*short, *(item['id'] for item in long)]

    def checkpoints():
        return {item.stem: sha256(item.read_bytes()).hexdigest() for item in directory.glob('*.json')}

    before = checkpoints()
    assert len(set(ids)) == 44 and set(before) == set(ids)
    results = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview:
        worker = Thread(target=preview.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out / engine
                folder.mkdir()
                started = time.perf_counter()
                with archive_api(backend, engine) as (api, pid):
                    ready_ms = round((time.perf_counter() - started) * 1000)
                    scope = dict(front=f'http://127.0.0.1:{preview.server_port}', api=api, engine=engine,
                                 out=str(folder), ids=ids, long=long[-1]['id'], short=short[-1], baseline=baseline)
                    command = ['node', str(ROOT / 'tools/qa/saved_library.mjs'), str(playwright), json.dumps(scope)]
                    run = subprocess.run(command, env=env, capture_output=True, text=True, timeout=100)
                    (folder / 'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} library check failed, see {folder / "browser.log"}')
                    result = json.loads(run.stdout)
                    rss = next(line.split()[1] for line in Path(f'/proc/{pid}/status').read_text().splitlines()
                               if line.startswith('VmRSS:')) if Path(f'/proc/{pid}/status').is_file() else None
                results.append(dict(result, healthReadyMs=ready_ms, backendRssKiB=int(rss) if rss else None))
                print(engine, '44-archive cold library checked', flush=True)
        finally:
            preview.shutdown()
            worker.join(timeout=3)
    assert checkpoints() == before
    (out / 'result.json').write_text(json.dumps(dict(runs=results, checkpointUnchanged=True), ensure_ascii=False, indent=2)
                                     + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True, help='Private completed 67-entry reader from the current full QA run')
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--baseline', action='store_true', help='Record the absence of saved-library search on the old build')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.source.resolve(), args.engines,
           args.browser_cache.resolve() if args.browser_cache else None, args.baseline)
