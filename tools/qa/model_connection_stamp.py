"""Verify that a connection result is retired if another process changes settings."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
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
from tools.qa.fixed_reader_process_lifecycle import wait_for
from tools.qa.model_config_peer import CONFIG, TEST, request, save


@contextmanager
def pair(directory):
    shared = directory / 'shared'
    with archive_api(directory/'testing', 'isolated', config_directory=shared,
                     asgi_app='tools.qa.model_connection_stamp_fixture:app') as (first, pid):
        code, initial = save(first, read(first, CONFIG), model='fixture-before', api_key='local-fixture-placeholder')
        assert code == 200 and initial['api_key_configured']
        with archive_api(directory/'writing', 'isolated', config_directory=shared) as (second, writer_pid):
            assert writer_pid != pid
            yield first, second, shared/'llm_config'


def start_held(first, pool, outcome):
    assert request(first, '/__qa/model-test-hold', 'POST', {'outcome':outcome})[0] == 200
    snapshot = read(first, CONFIG)
    pending = pool.submit(request, first, TEST, 'POST',
                          {'expected_configuration_revision':snapshot['configuration_revision']})
    wait_for(lambda: read(first, '/__qa/model-test-state')['waiting'], seconds=5)
    return pending


def verify_api(directory, baseline):
    with pair(directory) as (first, second, vault), ThreadPoolExecutor(max_workers=1) as pool:
        pending = start_held(first, pool, 'success')
        try:
            assert save(first, read(first, CONFIG), model='must-not-replace-active-probe')[0] == 409
            code, published = save(second, read(second, CONFIG), model='fixture-after')
            assert code == 200 and published['model'] == 'fixture-after'
            written = vault.read_bytes()
        finally:
            assert request(first, '/__qa/model-test-release', 'POST', {})[0] == 200
        success_status, reply = pending.result()
        assert vault.read_bytes() == written
        if baseline:
            assert success_status == 200 and reply['model'] == 'fixture-before'
            assert read(second, CONFIG)['model'] == 'fixture-after'
            return dict(oldModelReportedSuccess=True, activeModelChanged=True, successStatus=success_status)
        assert success_status == 409 and reply['detail']['code'] == 'llm_config_revision_changed'
        active = read(first, CONFIG)
        assert active['model'] == published['model']
        status, passed = request(first, TEST, 'POST', {'expected_configuration_revision':active['configuration_revision']})
        assert status == 200 and passed['model'] == 'fixture-after'

        pending = start_held(first, pool, 'failure')
        try:
            code, latest = save(second, read(second, CONFIG), timeout_seconds=71)
            assert code == 200 and latest['model'] == 'fixture-after' and latest['timeout_seconds'] == 71
            written = vault.read_bytes()
        finally:
            assert request(first, '/__qa/model-test-release', 'POST', {})[0] == 200
        failure_status, reply = pending.result()
        assert failure_status == 409 and reply['detail']['code'] == 'llm_config_revision_changed'
        assert vault.read_bytes() == written

        pending = start_held(first, pool, 'failure')
        assert request(first, '/__qa/model-test-release', 'POST', {})[0] == 200
        unchanged_status, _ = pending.result()
        assert unchanged_status == 502 and vault.read_bytes() == written
        assert read(first, '/__qa/model-test-state')['calls'] == [
            'fixture-before', 'fixture-after', 'fixture-after', 'fixture-after',
        ]
        assert not read(first, '/api/sessions')['sessions']
        return dict(staleSuccessStatus=success_status, staleFailureStatus=failure_status,
                    normalFailureStatus=unchanged_status, peerSaveWhileWaiting=True,
                    sameBackendSaveBlocked=True, testedNewModel=True, vaultUnchangedByTests=True)


def verify(out, frontend, engines, cache, baseline):
    out.mkdir(parents=True, exist_ok=False)
    api_evidence = verify_api(out/'api', baseline)
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    playwright = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    browsers = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as web:
        worker = Thread(target=web.serve_forever, daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/engine
                with pair(folder) as (first, second, vault):
                    scope = dict(front=f'http://127.0.0.1:{web.server_port}', first=first, second=second,
                                 engine=engine, out=str(folder), vault=str(vault), baseline=baseline)
                    command = ['node', str(Path(__file__).with_suffix('.mjs')), str(playwright), json.dumps(scope)]
                    run = subprocess.run(command, env=env, capture_output=True, text=True, timeout=65)
                    (folder/'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} connection check failed, see {folder / "browser.log"}')
                    browsers.append(json.loads(run.stdout))
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline, api=api_evidence, runs=browsers),
                                            ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.engines,
           args.browser_cache.resolve() if args.browser_cache else None, args.baseline)
