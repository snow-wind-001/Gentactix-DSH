"""Verify the guide's recovery button against two isolated local backends."""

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


def verify(out, frontend, engines, cache, frozen=None):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        thread = Thread(target=web.serve_forever, daemon=True)
        thread.start()
        try:
            for engine in engines:
                work = out/engine
                shared = work/'shared'
                shared.mkdir(parents=True)
                (shared/'llm_config').write_bytes(b'unreadable launch-readiness fixture')
                with (archive_api(work/'reader', 'initial', config_directory=shared, frozen=frozen) as (reader, initial_pid),
                      archive_api(work/'writer', 'initial', config_directory=shared, frozen=frozen) as (writer, writer_pid)):
                    assert initial_pid != writer_pid
                    scope = dict(engine=engine, front=f'http://127.0.0.1:{web.server_port}', reader=reader,
                                 writer=writer, shared=str(shared), pid=initial_pid)
                    command = ['node', str(ROOT/'tools/qa/documentary_launch_readiness.mjs'), str(module), json.dumps(scope)]
                    run = subprocess.run(command, capture_output=True, text=True, timeout=95, env=env)
                    (work/'browser.log').write_text(run.stdout+run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} did not complete the readiness check, see {work / "browser.log"}')
                    result = json.loads(run.stdout)
                    registered = read(reader, '/api/sessions')['sessions']
                    assert len(registered) == 1 and result['pid'] == initial_pid
                    archive = read(reader, '/api/sessions/'+result['archiveId'])
                    assert archive['turn_count'] == 0 and archive['settings']['history_source_only'] is True
                    assert not read(writer, '/api/sessions')['sessions']
                rows.append({'engine':engine, **result, 'bothBackendsFrozen':frozen is not None})
                print(engine, 'checked live readiness and fixed-source fallback', flush=True)
        finally:
            web.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engines', choices=ENGINES, nargs='+', default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--frozen', type=Path, help='Use an executable from a trusted, locally built package')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines,
           args.browser_cache.resolve() if args.browser_cache else None,
           args.frozen.resolve() if args.frozen else None)
