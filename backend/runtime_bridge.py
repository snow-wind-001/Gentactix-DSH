"""Local native-plugin bridge. Each tool reads an immutable operation snapshot.

The control channel never acquires the model lock, so cancellation can interrupt
an in-flight SDK run. Tokens stay in process environment, outside public traces.
"""
from __future__ import annotations

import copy
import json
import secrets
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_contexts = {}
_lock = threading.Lock()
_lifecycle = threading.Lock()
_server = None
_server_thread = None
_token = secrets.token_urlsafe(32)
_control_url = None
_dispatcher = None
# UTF-8 request limits, paired with plugins/dsh-gentactix/bridge-json.mjs.
CONTROL_BYTES = 4_000_000
CALLBACK_BYTES = 2_000_000


def register_dispatcher(dispatcher):
    global _dispatcher
    _dispatcher = dispatcher


def bind(session_id, context):
    with _lock:
        _contexts[session_id] = copy.deepcopy(context)


def unbind(session_id):
    with _lock:
        _contexts.pop(session_id, None)


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        if self.headers.get('Authorization') != 'Bearer ' + _token:
            self.send_error(401)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= CALLBACK_BYTES:
                raise ValueError('invalid payload length')
            payload = json.loads(self.rfile.read(length).decode('utf-8'))
            with _lock:
                context = copy.deepcopy(_contexts.get(payload.get('session_id')))
            if context is None or _dispatcher is None:
                raise ValueError('No active read-only operation for this runtime session')
            value = _dispatcher(context, payload)
            body = json.dumps(value, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception as exc:
            # HTTP reason phrases are latin-1; Chinese domain validation must
            # travel in a UTF-8 body rather than closing the tool connection.
            body=json.dumps({'error':str(exc)[:200]},ensure_ascii=False).encode('utf-8')
            self.send_response(400)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)


def launch_env(ready_file):
    global _server, _server_thread
    with _lifecycle:
        if _server is None:
            server = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
            try:
                thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .05},
                                          name='gentactix-bridge', daemon=True)
                thread.start()
            except Exception:
                server.server_close()
                raise
            _server, _server_thread = server, thread
        return {'GENTACTIX_CONTROL_TOKEN': _token,
                'GENTACTIX_TOOL_BRIDGE': f'http://127.0.0.1:{_server.server_port}',
                'GENTACTIX_CONTROL_FILE': str(ready_file)}


def connect(ready_file):
    global _control_url
    data = json.loads(Path(ready_file).read_text())
    _control_url = f'http://127.0.0.1:{int(data["port"])}'
    return control('/health')


def control(path, payload=None, timeout=5):
    if not _control_url:
        raise RuntimeError('Native DSH plugin is not connected')
    body = json.dumps(payload or {}, ensure_ascii=False).encode('utf-8')
    if len(body) > CONTROL_BYTES:
        raise RuntimeError(f'control request exceeds {CONTROL_BYTES} bytes')
    request = urllib.request.Request(_control_url + path,
        data=body,
        headers={'Authorization': 'Bearer ' + _token, 'Content-Type': 'application/json'})
    # Loopback traffic must not use corporate/desktop proxy environment.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get('error', str(exc))
        except Exception:
            detail = str(exc)
        raise RuntimeError(detail) from exc


def close():
    global _control_url, _server, _server_thread
    with _lifecycle:
        _control_url = None
        with _lock:
            _contexts.clear()
        server, thread = _server, _server_thread
        _server = _server_thread = None
        if server is not None:
            try:
                server.shutdown()
            finally:
                server.server_close()
                thread.join()
