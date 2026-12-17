"""Kill only a disposable Chromium browser, then reopen its fixed archive."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from tools.qa.desktop_exit_lifecycle import READER, ROOT
from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for


def local_ports(count):
    listeners = [socket.socket() for _ in range(count)]
    try:
        for listener in listeners:
            listener.bind(('127.0.0.1', 0))
        return [listener.getsockname()[1] for listener in listeners]
    finally:
        for listener in listeners:
            listener.close()


def run(out, chrome):
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix='gtx-browser-life-')).resolve()
    (scratch / 'home').mkdir()
    backend_port, ui_port, cdp_port = local_ports(3)
    backend = f'http://127.0.0.1:{backend_port}'
    ui = f'http://127.0.0.1:{ui_port}/?backend={backend}'
    cdp = f'http://127.0.0.1:{cdp_port}'
    node = Path(shutil.which('node')).parent
    env = {
        'PATH': str(node) + os.pathsep + os.defpath, 'HOME': str(scratch / 'home'), 'LANG': 'C.UTF-8',
        'GENTACTIX_SESSION_DIR': str(scratch / 'sessions'), 'GENTACTIX_NATIVE_RUNTIME': '0',
        'GENTACTIX_TRACE_DIR': str(scratch / 'traces'), 'GENTACTIX_DSH_HOME': str(scratch / 'dsh-home'),
        'GENTACTIX_DSH_WORKSPACE': str(scratch / 'dsh-workspace'), 'GENTACTIX_ROLE_INDEX': str(scratch / 'roles.json'),
        'GENTACTIX_PROJECT_ROOT': str(scratch / 'project'),
        'GENTACTIX_LLM_CONFIG': str(scratch / 'model.enc'), 'GENTACTIX_VAULT_KEY_FILE': str(scratch / 'vault.key'),
        'GENTACTIX_LLM_BASE_URL': 'http://127.0.0.1:18998/v1', 'GENTACTIX_LLM_MODEL': 'offline-qa',
    }
    session = f'gtx-browser-exit-{os.getpid()}'
    children = []

    def start(label, arguments, cwd=ROOT):
        with (out / (label + '.log')).open('wb') as log:
            process = subprocess.Popen(arguments, cwd=cwd, env=env, stdout=log, stderr=log, start_new_session=True)
        children.append(process)
        return process

    def cli(*args, check=True):
        result = subprocess.run(['playwright-cli', '--raw', '-s=' + session, *args],
                                capture_output=True, text=True, timeout=45)
        with (out / 'playwright.log').open('a') as log:
            print(result.stdout, result.stderr, file=log)
        if check and (result.returncode or '### Error' in result.stdout):
            raise AssertionError('Browser lifecycle check failed, see playwright.log')
        return result.stdout.strip()

    def ready(process, url, predicate=lambda _: True):
        if process.poll() is not None:
            raise AssertionError(f'Isolated process exited before readiness: {process.returncode}')
        try:
            with urlopen(url, timeout=0.7) as reply:
                return predicate(reply)
        except OSError:
            return False

    def begin_browser(label):
        process = start(label, [chrome, '--headless', '--no-first-run', '--no-default-browser-check',
                                '--window-size=1440,900',
                                '--proxy-server=http://127.0.0.1:9', f'--remote-debugging-port={cdp_port}',
                                f'--user-data-dir={scratch / "browser"}', ui])
        wait_for(lambda: ready(process, cdp + '/json/list', lambda reply:
                 any(page['url'].startswith(ui) for page in json.load(reply))), seconds=15)
        cli('attach', '--cdp', cdp)
        return process

    def page(action):
        # A browser can restore the prior tab as well as open the URL passed
        # on its command line. Playwright may select that background tab.
        return json.loads(cli('run-code', f'async page => {{ await page.bringToFront(); '
                             f'return await ({READER})(page, {json.dumps(action)}); }}'))

    def backend_json(path):
        with urlopen(backend + path, timeout=3) as reply:
            return json.load(reply)

    try:
        api = start('api', [sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1',
                            '--port', str(backend_port)])
        frontend = ROOT / 'frontend'
        worker = start('frontend', [str(frontend / 'node_modules/.bin/vite'), 'preview', '--host', '127.0.0.1',
                                    '--port', str(ui_port), '--strictPort'], cwd=frontend)
        wait_for(lambda: ready(api, backend + '/api/health'))
        wait_for(lambda: ready(worker, ui))
        assert backend_json('/api/health')['build']['pid'] == api.pid
        first = begin_browser('browser-before-crash')
        prepared = page('prepare')
        sid = prepared['id']
        snapshot = scratch / 'sessions' / (sid + '.json')
        archived = fingerprint(snapshot)
        os.killpg(first.pid, signal.SIGKILL)
        assert first.wait(timeout=10) == -signal.SIGKILL
        cli('detach', check=False)
        alive = backend_json('/api/health')['build']['pid']
        assert alive == api.pid and backend_json('/api/sessions/' + sid)['turn_count'] == 1
        assert fingerprint(snapshot) == archived
        (out / 'after-crash.json').write_text(json.dumps(
            {'browserExitCode': first.returncode, 'backendPidStillUp': alive, 'committedEntry': 2, 'id': sid}))
        before_restore = (out / 'api.log').stat().st_size

        second = begin_browser('browser-after-crash')
        restored = page('restore')
        assert second.pid != first.pid and restored['id'] == sid and restored['digest'] == prepared['digest']
        with (out / 'api.log').open('rb') as log:
            log.seek(before_restore)
            assert b'POST /api/sessions' not in log.read()
        assert fingerprint(snapshot) == archived
        advanced = page('advance')
        assert advanced['id'] == sid and advanced['digest'] == prepared['digest']
        return {'browserExitCode': first.returncode, 'sameBackendPid': alive, 'archiveUnchangedOnRecovery': True,
                'prepared': prepared, 'restored': restored, 'advanced': advanced}
    finally:
        for process in reversed(children):
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
        cli('detach', check=False)
        shutil.rmtree(scratch)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--chrome', default=shutil.which('google-chrome') or shutil.which('chromium'))
    args = parser.parse_args()
    if not args.chrome:
        parser.error('Specify the installed Chromium binary with --chrome')
    print(json.dumps(run(args.evidence, args.chrome), indent=2, ensure_ascii=False))
