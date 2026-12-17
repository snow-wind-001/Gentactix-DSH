"""Isolated local backends sharing only an encrypted model configuration."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Barrier, Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.documentary_backup_transfer import archive_api, read


CONFIG = '/api/llm/config'
TEST = '/api/llm/test'
ENDPOINT = 'http://127.0.0.1:9/v1'


def request(api, path, method, value):
    call = Request(api + path, json.dumps(value).encode(), {'Content-Type': 'application/json'}, method=method)
    try:
        response = urlopen(call, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def save(api, current, **updates):
    value = {key: current[key] for key in ('base_url', 'model', 'timeout_seconds', 'max_tokens', 'context_window',
                                           'role_policies', 'max_steps', 'max_tool_calls')}
    value.update(api_key=None, expected_configuration_revision=current['configuration_revision'])
    return request(api, CONFIG, 'PUT', {**value, **updates})


def verify_concurrent_save(first, second, vault):
    import fcntl

    before = vault.read_bytes()
    starting = read(first, CONFIG), read(second, CONFIG)
    lock_path = vault.with_name(vault.name + '.lock')
    with lock_path.open('rb') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        status, reply = save(second, starting[1], timeout_seconds=87)
        assert status == 409 and '正在保存模型配置' in reply['detail']
        assert vault.read_bytes() == before
    start = Barrier(2, timeout=6)

    def submit(api, known, timeout):
        start.wait()
        status, reply = save(api, known, timeout_seconds=timeout)
        return status, reply, timeout

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(submit, first, starting[0], 83)
        b = pool.submit(submit, second, starting[1], 85)
        attempts = (a.result(), b.result())
    assert sorted(status for status, _, _ in attempts) == [200, 409]
    winner = next(timeout for status, _, timeout in attempts if status == 200)
    for api in (first, second):
        snapshot = read(api, CONFIG)
        assert snapshot['model'] == 'fixture-new' and snapshot['timeout_seconds'] == winner
    return winner


def verify_browser(out, frontend, cache, first, second):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    pw = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            scope = {'front': f'http://127.0.0.1:{server.server_port}', 'first': first, 'second': second}
            run = subprocess.run(['node', str(Path(__file__).with_name('model_config_peer_browser.mjs')),
                                  str(pw), json.dumps(scope)], env=env, capture_output=True, text=True, timeout=90)
            (out/'browser.log').write_text(run.stdout + run.stderr, encoding='utf-8')
            if run.returncode:
                raise RuntimeError('Browser verification failed, see browser.log')
            return json.loads(run.stdout)
        finally:
            server.shutdown()
            thread.join(timeout=3)


def verify(out, frontend=None, cache=None, frozen=None):
    out.mkdir(parents=True, exist_ok=False)
    shared = out / 'shared'
    vault = shared / 'llm_config'
    result = {}
    try:
        with archive_api(out/'a', 'initial', config_directory=shared, frozen=frozen) as (first, first_pid):
            status, original = save(first, read(first, CONFIG), model='fixture-first', api_key='placeholder-one')
            assert status == 200 and original['api_key_configured'] and original['base_url'] == ENDPOINT
            with archive_api(out/'b', 'initial', config_directory=shared, frozen=frozen) as (second, second_pid):
                assert first_pid != second_pid
                cached = read(second, CONFIG)
                assert cached['model'] == original['model']
                status, latest = save(first, original, model='fixture-new', api_key='placeholder-two')
                assert status == 200 and latest['model'] == 'fixture-new'
                published = vault.read_bytes()
                status, reply = save(second, cached, timeout_seconds=73)
                result.update(staleSaveStatus=status, cipherUnchangedOnConflict=vault.read_bytes() == published)
                assert status == 409 and reply['detail']['code'] == 'llm_config_revision_changed'
                assert result['cipherUnchangedOnConflict']
                status, reply = request(second, TEST, 'POST', {'expected_configuration_revision': cached['configuration_revision']})
                assert status == 409 and reply['detail']['code'] == 'llm_config_revision_changed'
                refreshed = read(second, CONFIG)
                assert refreshed['model'] == latest['model'] and refreshed['api_key_configured'] and 'api_key' not in refreshed
                assert refreshed['configuration_revision'] != cached['configuration_revision']
                status, reconciled = save(second, refreshed, timeout_seconds=73)
                assert status == 200 and reconciled['model'] == 'fixture-new' and reconciled['timeout_seconds'] == 73
                assert read(first, CONFIG)['timeout_seconds'] == 73
                winner = verify_concurrent_save(first, second, vault)
                result.update(staleTestStatus=409, refreshedPeer=True, savedAfterRebase=True, bothBackendsAgree=True,
                              concurrentSaveStatuses=[200, 409], heldWriterLockProtected=True, retainedTimeout=winner)
                model, timeout = 'fixture-new', winner
                if frontend is not None:
                    result['browser'] = verify_browser(out, frontend, cache, first, second)
                    model, timeout = 'fixture-browser-model', 97
                    for api in (first, second):
                        latest = read(api, CONFIG)
                        assert latest['model'] == model and latest['timeout_seconds'] == timeout
        from cryptography.fernet import Fernet
        from backend.llm_settings import HEADER

        cipher = Fernet((shared/'vault_key_file').read_bytes())
        plaintext = json.loads(cipher.decrypt(vault.read_bytes()[len(HEADER):]))
        assert plaintext['api_key'] == 'placeholder-two'
        with archive_api(out/'cold', 'restart', config_directory=shared, frozen=frozen) as (restarted, new_pid):
            cold = read(restarted, CONFIG)
            assert new_pid not in (first_pid, second_pid)
            assert cold['model'] == model and cold['timeout_seconds'] == timeout and cold['api_key_configured']
        result.update(coldReopened=True, latestPlaceholderRetained=True, bothBackendsFrozen=frozen is not None)
    finally:
        (out/'result.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--frontend', type=lambda path: Path(path).resolve())
    parser.add_argument('--browser-cache', type=lambda path: Path(path).resolve())
    parser.add_argument('--frozen', type=lambda path: Path(path).resolve(), help='Use a trusted, locally built backend')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend, args.browser_cache, args.frozen)
