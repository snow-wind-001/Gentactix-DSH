"""Replay receipt loss in Chromium using a real archive API and fixture commentary."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Event, Thread
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
MODULE = 'tools.qa.document_commentary_receipt'
BATTLE = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
VERSION = '1.4.0'


def fixture_api(fd):
    if os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
        raise RuntimeError('The commentary fixture uses no model provider')
    import uvicorn
    from backend import harness_engine, main

    question_released = Event()
    if os.environ.get('GENTACTIX_QA_RELEASE_DOCUMENTARY_QUESTION') == '1':
        @main.app.post('/fixture/release-documentary-question')
        def release_question():
            question_released.set()
            return {'ok':True}

    def commentary(_history, world, _messages, _question, *, observer=None, **_kwargs):
        frame = world['history_replay']
        if frame['battle'] != BATTLE or frame['cursor'] not in (0, 1, 2):
            raise AssertionError('Only the expected public archive entries are used')
        if frame['cursor'] == 0 and os.environ.get('GENTACTIX_QA_HOLD_DOCUMENTARY_LAUNCH') == '1':
            deadline = time.monotonic() + 20
            while not observer.cancel_requested and time.monotonic() < deadline:
                time.sleep(.02)
            if not observer.cancel_requested:
                raise RuntimeError('Isolated documentary cancel fixture ran out of time')
        if (_question == '请核对文书日期，取消测试。'
                and os.environ.get('GENTACTIX_QA_HOLD_DOCUMENTARY_QUESTION') == '1'):
            deadline = time.monotonic() + 20
            while not observer.cancel_requested and not question_released.is_set() and time.monotonic() < deadline:
                time.sleep(.02)
            if observer.cancel_requested:
                raise RuntimeError('harness finish_reason=aborted，请检查模型配置')
            if not question_released.is_set():
                raise RuntimeError('Isolated question cancellation fixture ran out of time')
        if observer:
            observer.last_finish = 'completed'
        return '', f'测试讲解第 {frame["cursor"]+1} 条，原文和模型说明分列。'

    harness_engine.ask_xuanji = commentary
    if os.environ.get('GENTACTIX_QA_REVIEW_RECEIPT') == '1':
        review_count = 0

        def public_review(_history, world, *, observer=None, **_kwargs):
            nonlocal review_count
            frame = world['history_replay']
            if frame['battle'] != BATTLE or frame['cursor'] != 1:
                raise AssertionError('The review receipt fixture only reads its public document')
            review_count += 1
            if observer:
                observer.last_finish = 'completed'
            return '', f'文书出处复核第 {review_count} 次。'

        harness_engine.get_strategic_review = public_review
    uvicorn.run(main.app, fd=fd)


def submit(origin, path, body):
    request = Request(origin + path, data=json.dumps(body).encode(), method='POST',
                      headers={'Content-Type': 'application/json'})
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def seeded_session(origin):
    payload = {'scenario': '公开史料文书阅读', 'battle': BATTLE, 'product_mode': 'analysis',
               'simulation_mode': 'replay', 'execution_backend': 'narrative',
               'historical_source_version': VERSION, 'history_source_only': False}
    sid = submit(origin, '/api/sessions', payload)['session_id']
    path = '/api/sessions/' + sid
    submit(origin, path + '/init', {})
    if submit(origin, path + '/next', {'expected_turn': 0})['turn_count'] != 1:
        raise RuntimeError('Expected the saved frame before the pinned public document')
    return sid


class StaticPreview(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def verify(out, frontend, baseline=False):
    if not (frontend / 'index.html').is_file():
        raise FileNotFoundError('Build the frontend before starting this browser check')
    out.mkdir(parents=True, exist_ok=False)
    config = {**os.environ, 'GENTACTIX_NATIVE_RUNTIME': '0'}
    for name in ('SESSION_DIR', 'TRACE_DIR', 'ROLE_INDEX', 'LLM_CONFIG', 'VAULT_KEY_FILE',
                 'DSH_HOME', 'DSH_WORKSPACE'):
        config['GENTACTIX_' + name] = str(out / name.lower())
    runner = ['playwright-cli', '-s=documentary-receipt-' + str(os.getpid()), '--raw']
    browser_open = False
    with (socket.socket() as listener, (out / 'api.log').open('w') as api_log,
          ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview, directory=frontend)) as preview):
        listener.bind(('127.0.0.1', 0))
        origin = f'http://127.0.0.1:{listener.getsockname()[1]}'
        web = f'http://127.0.0.1:{preview.server_port}'
        fd = listener.fileno()
        backend = subprocess.Popen([sys.executable, '-m', MODULE, '--fixture-fd', str(fd)],
                                   cwd=ROOT, env=config, pass_fds=(fd,), stdout=api_log, stderr=api_log)
        thread = Thread(target=preview.serve_forever, daemon=True)
        thread.start()
        try:
            for _ in range(120):
                if backend.poll() is not None:
                    raise RuntimeError('The fixture API exited. See api.log')
                try:
                    with urlopen(origin + '/api/health', timeout=0.4):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError('The fixture API did not start')
            args = {key: seeded_session(origin) for key in ('lostSid', 'undeliveredSid', 'staleSid')}
            args.update(front=web, api=origin, baseline=baseline)
            browser_open = True
            subprocess.run([*runner, 'open', web], cwd=ROOT, check=True, timeout=20, capture_output=True)
            test = Path(__file__).with_name('document_commentary_receipt_browser.js').read_text(encoding='utf-8')
            check = subprocess.run([*runner, 'run-code', f'async page => ({test})(page,{json.dumps(args)})'],
                                   cwd=ROOT, capture_output=True, text=True, timeout=80)
            (out / 'browser.log').write_text(check.stdout + check.stderr, encoding='utf-8')
            try:
                verdict = json.loads(check.stdout)
            except ValueError as exc:
                raise RuntimeError('Browser check did not finish. See browser.log') from exc
            if baseline:
                assert verdict['committedOnServer'] and verdict['stuckAtOldEntry'] and verdict['secondClick'] == 409
            else:
                assert verdict['committedRecoveredWithoutReload'] and verdict['explicitRetrySucceeded']
                assert verdict['staleReaderReconciled'] and verdict['commitPosts'] == 1 and not verdict['pageErrors']
            (out / 'result.json').write_text(json.dumps(verdict, indent=2) + '\n', encoding='utf-8')
            print(json.dumps(verdict, indent=2))
        finally:
            if backend.poll() is None:
                backend.terminate()
                try:
                    backend.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    backend.kill()
                    backend.wait(timeout=5)
            preview.shutdown()
            if browser_open:
                subprocess.run([*runner, 'close'], cwd=ROOT, capture_output=True, timeout=10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--frontend', type=Path, help='Built frontend directory, defaults to frontend/dist')
    parser.add_argument('--baseline', action='store_true', help='Use with --frontend pointing to a pre-fix build')
    parser.add_argument('--fixture-fd', type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.fixture_fd is not None:
        fixture_api(args.fixture_fd)
    elif args.out is not None:
        if args.baseline and args.frontend is None:
            parser.error('--baseline requires the pre-fix --frontend directory')
        verify(args.out.resolve(), (args.frontend or ROOT / 'frontend' / 'dist').resolve(), args.baseline)
    else:
        parser.error('--out is required')
