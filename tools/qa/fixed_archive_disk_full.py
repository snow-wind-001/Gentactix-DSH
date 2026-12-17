"""Verify fixed-reader save and retry against a bounded Linux tmpfs."""
import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from threading import Thread
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, ROOT, VERSION
from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for
from tools.qa.private_export_volume import PrivateExportVolume


class StaticPreview(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def verify(out, frontend, browser_cache, baseline, engine='chromium'):
    if not (frontend / 'index.html').is_file():
        raise ValueError('Build the frontend before running this test')
    cli = shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('The browser regression requires playwright-cli')
    out.mkdir(parents=True)
    private = out / 'private-volume'
    private.mkdir()
    sessions = private / 'sessions'
    browser_module = Path(cli).resolve().parent / 'node_modules/playwright-core'
    fs_env = {'PATH': os.defpath, 'HOME': str(out), 'LANG': 'C.UTF-8',
              'GENTACTIX_SESSION_DIR': str(sessions), 'GENTACTIX_TRACE_DIR': str(out / 'traces'),
              'GENTACTIX_NATIVE_RUNTIME': '0', 'GENTACTIX_LLM_BASE_URL': 'http://127.0.0.1:9/v1',
              'GENTACTIX_LLM_API_KEY': '', 'GENTACTIX_LLM_CONFIG': str(out / 'model.enc'),
              'GENTACTIX_VAULT_KEY_FILE': str(out / 'vault.key'), 'GENTACTIX_ROLE_INDEX': str(out / 'roles.json'),
              'GENTACTIX_DSH_HOME': str(out / 'dsh-home'), 'GENTACTIX_DSH_WORKSPACE': str(out / 'dsh-workspace')}

    with (socket.socket() as listener, ThreadingHTTPServer(
            ('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview):
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        api = f'http://127.0.0.1:{listener.getsockname()[1]}'
        front = f'http://127.0.0.1:{preview.server_port}'
        Thread(target=preview.serve_forever, daemon=True).start()
        volume = PrivateExportVolume(private, limit_mib=8)

        def request(path, body=None):
            payload = json.dumps(body).encode() if body is not None else None
            req = Request(api + path, data=payload, headers={'Content-Type': 'application/json'})
            with urlopen(req, timeout=12 if payload else 1) as response:
                return json.load(response)

        @contextmanager
        def backend(phase):
            launch = uuid4().hex
            fd = listener.fileno()
            with (out / (phase+'-backend.log')).open('w', encoding='utf-8') as log:
                proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app', '--fd', str(fd)],
                                        pass_fds=(fd,), cwd=ROOT, env={**fs_env, 'GENTACTIX_BACKEND_LAUNCH_ID': launch},
                                        stdout=log, stderr=log)
                try:
                    def ready():
                        if proc.poll() is not None:
                            raise RuntimeError(f'{phase} backend exited early')
                        try:
                            health = request('/api/health')
                        except OSError:
                            return None
                        assert health['build']['pid'] == proc.pid and health['build']['launch_id'] == launch
                        assert not health['harness_started'] and not health['runtime']['enabled']
                        return True

                    wait_for(ready, seconds=16)
                    yield proc.pid
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)

        try:
            with backend('initial') as original_pid:
                opened = request('/api/sessions/fixed-launch', {'launch_id': uuid4().hex, 'battle': BATTLE,
                                                                 'source_version': VERSION})
                sid = opened['session_id']
                path = sessions / (sid + '.json')
                filler = private / 'qa-capacity-filler'
                block = os.statvfs(private)
                with filler.open('xb') as handle:
                    os.posix_fallocate(handle.fileno(), 0, block.f_bavail * block.f_frsize)
                assert os.statvfs(private).f_bavail == 0, 'The private volume did not fill'
                env = os.environ.copy()
                if browser_cache:
                    env['PLAYWRIGHT_BROWSERS_PATH'] = str(browser_cache)
                checked = subprocess.run(['node', str(Path(__file__).with_name('fixed_archive_disk_full.mjs')),
                                          str(browser_module), json.dumps(dict(front=front, api=api, sid=sid,
                                          path=str(path), filler=str(filler), baseline=baseline, engine=engine))], cwd=ROOT,
                                         env=env, capture_output=True, text=True, timeout=55)
                (out / 'browser.log').write_text(checked.stdout + checked.stderr, encoding='utf-8')
                if checked.returncode:
                    raise RuntimeError(f'{engine} save or recovery regression failed. See {out / "browser.log"}')
                result = json.loads(checked.stdout)
                assert request('/api/sessions/'+sid)['turn_count'] == 1
                after_retry = fingerprint(path)
            with backend('cold') as restarted_pid:
                assert original_pid != restarted_pid and request('/api/sessions/'+sid)['turn_count'] == 1
                assert after_retry == fingerprint(path)
            result.update(privateTmpfsMiB=8, coldEntry=2, unchangedAcrossRestart=True)
            (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(json.dumps(result, ensure_ascii=False))
        finally:
            preview.shutdown()
            volume.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, default=ROOT / 'frontend' / 'dist')
    parser.add_argument('--browser-cache', type=Path)
    parser.add_argument('--engine', choices=('chromium', 'firefox', 'webkit'), default='chromium')
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(), args.frontend.resolve(), args.browser_cache, args.baseline, args.engine)
