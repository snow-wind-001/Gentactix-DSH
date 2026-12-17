"""Check blank-looking public-document results and explicit recovery in browsers."""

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


def verify(out, frontend, engines, cache):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/('documentary-hidden-body-'+engine)
                with archive_api(folder, 'warm', asgi_app='tools.qa.documentary_body_fixture:app') as (api, pid):
                    scope = dict(engine=engine, front=f'http://127.0.0.1:{web.server_port}', api=api, out=str(folder))
                    command = ['node', str(ROOT/'tools/qa/documentary_body_output.mjs'), str(module), json.dumps(scope)]
                    probe = subprocess.run(command, env=env, capture_output=True, text=True, timeout=65)
                    (folder/'browser.log').write_text(probe.stdout+probe.stderr, encoding='utf-8')
                    if probe.returncode:
                        raise RuntimeError(f'{engine} output check did not complete, see {folder / "browser.log"}')
                    row = json.loads(probe.stdout)
                    sid = row['sid']
                    saved = folder/'session_dir'/(sid+'.json')
                    original = saved.read_bytes()
                    warm = read(api, '/api/sessions/'+sid)
                    assert list(saved.parent.glob('*.json')) == [saved]
                calls = (folder/'fixture-calls.log').read_text(encoding='utf-8')
                assert calls.splitlines() == ['史料事件重现']*2 + ['璇玑问答']*2 + ['战略复盘']*2 + ['史料事件重现']*2
                with archive_api(folder, 'cold', asgi_app='tools.qa.documentary_body_fixture:app') as (api, cold_pid):
                    restored = read(api, '/api/sessions/'+sid)
                    assert cold_pid != pid and restored['turn_count'] == 1
                    assert all(restored[key] == warm[key] for key in ('history_commentary', 'chat_messages', 'review', 'history'))
                    assert saved.read_bytes() == original
                assert (folder/'fixture-calls.log').read_text(encoding='utf-8') == calls
                rows.append({**row, 'coldRecoveryUnchanged':True, 'fixtureCalls':len(calls.splitlines())})
                print(engine+' checked blank output and cold recovery', flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engines', choices=ENGINES, nargs='+', default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines,
           args.browser_cache.resolve() if args.browser_cache else None)
