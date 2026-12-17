"""Run a public-document reading from first entry to cold reopen, without a model."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread
import time
from urllib.request import urlopen

from gentactix import history_replay
from tools.qa.document_commentary_receipt import BATTLE, VERSION

ROOT = Path(__file__).resolve().parents[2]
ENTRY_COUNT = len(history_replay.pin(BATTLE, version=VERSION)['pack']['events'])


def serve(fd, out, cold):
    if os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
        raise RuntimeError('Run the reading fixture without a live model')
    import uvicorn
    from backend import harness_engine, main

    def commentary(_history, world, _messages, _question, *, observer=None, **_kwargs):
        frame = world['history_replay']
        if cold or frame['battle'] != BATTLE or not 0 <= frame['cursor'] < ENTRY_COUNT:
            raise AssertionError('Only the open public document may use the fixture')
        with (out / 'fixture-cursors.log').open('a', encoding='utf-8') as log:
            log.write(str(frame['cursor']) + '\n')
        if observer:
            observer.last_finish = 'completed'
        return '', f'夹具只读文书释义第 {frame["cursor"] + 1} 条。'

    harness_engine.ask_xuanji = commentary
    uvicorn.run(main.app, fd=fd)


@contextmanager
def backend(out, phase, listener):
    config = {**os.environ, 'GENTACTIX_NATIVE_RUNTIME': '0',
              'GENTACTIX_LLM_BASE_URL': 'http://127.0.0.1:9/v1',
              'GENTACTIX_LLM_API_KEY': 'terminal-fixture-no-network'}
    for key in ('SESSION_DIR', 'TRACE_DIR', 'ROLE_INDEX', 'LLM_CONFIG', 'VAULT_KEY_FILE', 'DSH_HOME', 'DSH_WORKSPACE'):
        config['GENTACTIX_' + key] = str(out / key.lower())
    origin = f'http://127.0.0.1:{listener.getsockname()[1]}'
    fd = listener.fileno()
    command = [sys.executable, '-m', 'tools.qa.documentary_terminal', '--out', str(out), '--fixture-fd', str(fd)]
    if phase == 'cold':
        command.append('--cold')
    with (out / (phase + '-api.log')).open('w') as log:
        proc = subprocess.Popen(command, cwd=ROOT, env=config, pass_fds=(fd,), stdout=log, stderr=log)
        try:
            for _ in range(140):
                if proc.poll() is not None:
                    raise RuntimeError(f'{phase} backend exited. See {log.name}')
                try:
                    with urlopen(origin + '/api/health', timeout=.4):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise TimeoutError(f'{phase} backend did not start')
            yield origin
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise


class Preview(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def verify(out, frontend):
    if not (frontend / 'index.html').is_file():
        raise FileNotFoundError('Build the frontend before running the terminal archive check')
    out.mkdir(parents=True, exist_ok=False)
    code = Path(__file__).with_name('documentary_terminal_browser.js').read_text(encoding='utf-8')
    runner = ['playwright-cli', '-s=documentary-terminal-' + str(os.getpid()), '--raw']
    result = {}
    with (socket.socket() as listener,
          ThreadingHTTPServer(('127.0.0.1', 0), partial(Preview, directory=frontend)) as server):
        listener.bind(('127.0.0.1', 0))
        ui = f'http://127.0.0.1:{server.server_port}'
        Thread(target=server.serve_forever, daemon=True).start()
        original = None
        try:
            subprocess.run([*runner, 'open', ui], cwd=ROOT, check=True, timeout=20, capture_output=True)
            for phase in ('walk', 'cold'):
                with backend(out, phase, listener) as api:
                    args = json.dumps(dict(ui=ui, api=api, phase=phase, total=ENTRY_COUNT,
                                           sid=result.get('walk', {}).get('sid')))
                    check = subprocess.run([*runner, 'run-code', f'async page => ({code})(page,{args})'],
                                           cwd=ROOT, capture_output=True, text=True, timeout=120)
                    (out / (phase + '-browser.log')).write_text(check.stdout + check.stderr, encoding='utf-8')
                    if check.returncode:
                        raise RuntimeError(f'{phase} browser verification exited with {check.returncode}. See {out}')
                    try:
                        result[phase] = json.loads(check.stdout)
                    except ValueError as exc:
                        raise RuntimeError(f'{phase} browser verification failed. See {out}') from exc
                checkpoint = (out / 'session_dir' / (result['walk']['sid'] + '.json')).read_bytes()
                if phase == 'walk':
                    original = checkpoint
                else:
                    assert checkpoint == original, 'Cold reopening modified the completed record'
            cursors = list(map(int, (out / 'fixture-cursors.log').read_text(encoding='utf-8').splitlines()))
            assert cursors == list(range(ENTRY_COUNT)), 'Duplicate or out-of-range fixture call'
            result.update(noDuplicateOrOutOfRangeModelCalls=True, sameCheckpointAfterColdRestart=True)
            (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
            print(json.dumps(result, indent=2))
        finally:
            subprocess.run([*runner, 'close'], cwd=ROOT, capture_output=True, timeout=15)
            server.shutdown()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, default=ROOT / 'frontend' / 'dist')
    parser.add_argument('--fixture-fd', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--cold', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.fixture_fd is None:
        verify(args.out.resolve(), args.frontend.resolve())
    else:
        serve(args.fixture_fd, args.out.resolve(), args.cold)
