"""Local JSON byte limits. No model or application tools."""
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from backend import runtime_bridge as bridge


def padded(size):
    payload = {'session_id': 'gentactix-资料', 'note': ''}
    room = size - len(json.dumps(payload, ensure_ascii=False).encode())
    payload['note'] = '文' * (room // 3) + 'x' * (room % 3)
    return payload


class BridgePayloadTests(unittest.TestCase):
    def test_real_loopback_both_directions(self):
        with TemporaryDirectory() as folder:
            ready = Path(folder)/'ready.json'
            env = bridge.launch_env(ready)
            self.addCleanup(bridge.close)
            bridge.bind('gentactix-资料', {})

            def receive(context, payload):
                self.assertEqual(context, {})
                self.assertEqual(payload['session_id'], 'gentactix-资料')
                data = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
                self.assertEqual(len(data), 2_000_000)
                self.assertNotIn('�', payload['note'])
                bridge.connect(ready)
                return bridge.control('/session-state', padded(4_000_000))

            with patch.object(bridge, '_dispatcher', side_effect=receive) as callback:
                subprocess.run(['node', str(Path(__file__).with_name('bridge_payloads.mjs')), '--paired'],
                               env={'PATH': os.environ['PATH'], **env}, timeout=15, check=True)
                callback.assert_called_once()

    def test_control_sender_measures_wire_bytes(self):
        with patch.object(bridge, '_control_url', 'http://127.0.0.1:1'), \
                patch.object(bridge.urllib.request, 'build_opener') as factory:
            send = factory.return_value.open
            send.return_value = BytesIO(b'{}')
            self.assertEqual(bridge.control('/health', padded(4_000_000)), {})
            body = send.call_args.args[0].data
            self.assertEqual(len(body), 4_000_000)
            self.assertEqual(json.loads(body), padded(4_000_000))
            with self.assertRaisesRegex(RuntimeError, '4000000'):
                bridge.control('/health', padded(4_000_001))
            send.assert_called_once()

    def test_callback_receiver_at_limit_and_one_over(self):
        for size, expected in [(2_000_000, 200), (2_000_001, 400)]:
            with self.subTest(size=size):
                handler = object.__new__(bridge._Handler)
                handler.headers = {'Authorization': 'Bearer ' + bridge._token, 'Content-Length': str(size)}
                handler.rfile = BytesIO(json.dumps(padded(size), ensure_ascii=False).encode())
                handler.wfile = BytesIO()
                handler.send_header = lambda *_: None
                handler.end_headers = lambda: None
                with patch.object(handler, 'send_response') as respond, \
                        patch.object(bridge, '_contexts', {'gentactix-资料': {}}), \
                        patch.object(bridge, '_dispatcher', return_value={}) as dispatch:
                    handler.do_POST()
                    respond.assert_called_once_with(expected)
                    self.assertEqual(dispatch.call_count, int(expected == 200))
                    self.assertEqual(handler.rfile.tell(), size if expected == 200 else 0)


if __name__ == '__main__':
    unittest.main()
