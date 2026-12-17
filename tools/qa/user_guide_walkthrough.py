"""Follow the Chinese user guide on a real isolated fixed-reader backend."""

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
    if not cli or not (frontend / 'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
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

                def browser(phase, **scope):
                    params = dict(front=f'http://127.0.0.1:{web.server_port}', engine=engine,
                                  out=str(folder), phase=phase, **scope)
                    command = ['node', str(ROOT / 'tools/qa/user_guide_walkthrough.mjs'), str(module), json.dumps(params)]
                    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=100)
                    (folder / f'{phase}-browser.log').write_text(result.stdout + result.stderr, encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} {phase} failed, see {folder / (phase + "-browser.log")}')
                    return json.loads(result.stdout)

                with (archive_api(folder / 'source', 'initial') as (source, pid),
                      archive_api(folder / 'target', 'initial') as (target, target_pid)):
                    path = folder / 'source' / 'session_dir'
                    warm = browser('manual', source=source, target=target)
                    item = path / f'{warm["sid"]}.json'
                    initial = item.read_bytes()
                    assert read(source, f'/api/sessions/{warm["sid"]}')['turn_count'] == 1
                    copies = list((folder / 'target' / 'session_dir').glob('*.json'))
                    assert len(copies) == 1 and copies[0].name == item.name
                    copy_before = copies[0].read_bytes()
                    assert read(target, f'/api/sessions/{warm["sid"]}')['turn_count'] == 1
                encrypted = folder / 'target' / 'llm_config'
                config_before = encrypted.read_bytes()
                with (archive_api(folder / 'source', 'restart') as (source, restarted),
                      archive_api(folder / 'target', 'restart') as (target, target_restarted)):
                    cold = browser('cold', source=source, sid=warm['sid'])
                    cold_target = browser('target-cold', source=target, sid=warm['sid'])
                    assert pid != restarted and target_pid != target_restarted
                    assert item.read_bytes() == initial and copies[0].read_bytes() == copy_before
                    restored = read(target, '/api/llm/config')
                    assert restored['base_url'] == 'http://127.0.0.1:9/v1' and restored['timeout_seconds'] == 70
                    assert not restored['storage']['error'] and 'api_key' not in restored
                    cleanup = browser('target-cleanup', source=source, target=target, sid=warm['sid'])
                    assert item.read_bytes() == initial and not copies[0].exists()
                assert encrypted.read_bytes() == config_before
                rows.append(dict(engine=engine, manual=warm, cold=cold, coldTarget=cold_target,
                                 cleanup=cleanup, sameCheckpointAfterRestart=True,
                                 bothCheckpointsUnchangedOnColdRead=True, sourceUnchangedAfterTargetDelete=True,
                                 correctedModelConfigAfterRestart=True))
                print(engine, 'documented buttons and archive round trip checked', flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out / 'result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines, args.browser_cache)
