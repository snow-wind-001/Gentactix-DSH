"""Check model-setting save acknowledgement loss without contacting a provider."""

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
from tools.qa.documentary_backup_transfer import ENGINES, archive_api, read


def verify(out, frontend, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend / 'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    pw = Path(cli).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    evidence = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        thread = Thread(target=web.serve_forever, daemon=True)
        thread.start()
        try:
            for engine in engines:
                folder = out / engine
                with archive_api(folder, 'warm') as (api, pid):
                    scope = dict(engine=engine, api=api, front=f'http://127.0.0.1:{web.server_port}',
                                 baseline=baseline, out=str(folder))
                    run = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs')), str(pw), json.dumps(scope)],
                                         env=env, capture_output=True, text=True, timeout=90)
                    (folder / 'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} failed, see {folder / "browser.log"}')
                    result = json.loads(run.stdout)
                    warm = read(api, '/api/llm/config')
                    checkpoint = (folder / 'llm_config').read_bytes()
                    assert read(api, '/api/health')['session_count'] == 0
                with archive_api(folder, 'cold') as (api, restarted):
                    cold = read(api, '/api/llm/config')
                    assert restarted != pid and cold['timeout_seconds'] == warm['timeout_seconds']
                    assert cold['api_key_configured'] == warm['api_key_configured'] and 'api_key' not in cold
                    assert (folder / 'llm_config').read_bytes() == checkpoint
                assert result['timeout'] == cold['timeout_seconds'] == (71 if baseline else 74)
                evidence.append(dict(engine=engine, coldTimeout=cold['timeout_seconds'], checkpointUnchanged=True, **result))
                print(engine, 'configuration readback and cold restore verified', flush=True)
        finally:
            web.shutdown()
            thread.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--baseline', action='store_true', help='Record the pre-fix recovery gap')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines, args.browser_cache, args.baseline)
