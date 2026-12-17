"""Local commentary checkpoints, no live provider or simulation."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from verify_documentary_concurrency import backend, read, seeded_session, submit, fcntl, BATTLE, VERSION


def edit(data, label):
    return {**{k: data[k] for k in ('turn', 'world_version', 'revision')}, 'unit_symbols': {},
            'items': [{'id': 'a' * 32, 'team': 'neutral', 'status': 'assumed',
                       'source': '演示', 'label': label, 'symbol_id': 'hq',
                       'points': [{'lat': 0, 'lng': 0}]}]}


def put(origin, path, body):
    req = Request(origin + path, data=json.dumps(body).encode(), method='PUT',
                  headers={'Content-Type':'application/json'})
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as exc:
        return exc.status, json.load(exc)['detail']


@unittest.skipIf(fcntl is None, 'Requires POSIX archive locks')
class DocumentaryNotesTests(unittest.TestCase):
    def test_fixed_reader_remains_read_only(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with backend(root, 'reader') as origin:
                launch = submit(origin, '/api/sessions/fixed-launch', {
                    'launch_id': 'd' * 32, 'battle': BATTLE, 'source_version': VERSION,
                })
                sid = launch['session_id']
                path = '/api/sessions/' + sid + '/plotting'
                data = read(origin, path)
                checkpoint = root / 'session_dir' / (sid + '.json')
                before = checkpoint.read_bytes()
                status, detail = put(origin, path, edit(data, '不可写入'))
                self.assertEqual(status, 409, detail)
                self.assertIn('纯史料', detail)
                self.assertEqual(before, checkpoint.read_bytes())

    def test_failed_publication_has_no_second_write_or_memory_change(self):
        from backend import main, session_store
        from fastapi.testclient import TestClient
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with backend(root, 'seed') as origin:
                sid = seeded_session(origin)
            path = '/api/sessions/' + sid + '/plotting'
            checkpoint = root / 'session_dir' / (sid + '.json')
            with patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': str(root / 'session_dir'),
                                         'GENTACTIX_TRACE_DIR': str(root / 'trace_dir')}), \
                    patch.object(main, '_SESSIONS', {sid: None}):
                main._SESSIONS[sid] = session_store.load_checkpoint(sid)
                client = TestClient(main.app)
                original = client.get(path).json()
                before = checkpoint.read_bytes()
                body = edit(original, '测试写入')
                with patch.object(session_store.os, 'replace', side_effect=OSError('storage unavailable')):
                    self.assertEqual(client.put(path, json=body).status_code, 503)
                self.assertEqual(before, checkpoint.read_bytes())
                self.assertEqual(client.get(path).json(), original)
                with patch.object(session_store, 'save', wraps=session_store.save) as write:
                    self.assertEqual(client.put(path, json=body).status_code, 200)
                    write.assert_called_once()
                self.assertEqual(session_store.load_checkpoint(sid)['plotting_state']['revision'], 1)

    def test_shared_notes_refresh_and_restart(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with backend(root, 'first') as first, backend(root, 'second') as second:
                sid = seeded_session(first)
                base = '/api/sessions/' + sid
                path = base + '/plotting'
                original = read(second, base)
                data = read(second, path)
                status, committed = put(first, path, edit(data, '公开笔记'))
                self.assertEqual(status, 200, committed)
                self.assertEqual(committed['revision'], 1)
                checkpoint = root / 'session_dir' / (sid + '.json')
                before = checkpoint.read_bytes()
                with self.subTest('read newest revision'):
                    self.assertEqual(read(second, path)['revision'], 1)
                with self.subTest('stale edit'):
                    status, detail = put(second, path, edit(data, '过期笔记'))
                    self.assertEqual(status, 409, detail)
                self.assertEqual(before, checkpoint.read_bytes())
                self.assertEqual(read(second, base)['archive_identity'], original['archive_identity'])
                fresh = read(second, path)
                self.assertEqual(fresh['items'][0]['label'], '公开笔记')
                status, replacement = put(second, path, edit(fresh, '第二次修订'))
                self.assertEqual(status, 200, replacement)
            with backend(root, 'cold') as cold:
                restored = read(cold, base)
                self.assertEqual(restored['plotting']['revision'], 2)
                self.assertEqual(restored['plotting']['items'][0]['label'], '第二次修订')
                for key in ('archive_identity','history_commentary','turn_count','war_state'):
                    self.assertEqual(restored[key], original[key])

    def test_busy_does_not_change_memory_or_disk(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with backend(root, 'writer') as origin:
                sid = seeded_session(origin)
                path = '/api/sessions/' + sid + '/plotting'
                data = read(origin, path)
                checkpoint = root / 'session_dir' / (sid + '.json')
                before = checkpoint.read_bytes()
                with (root / 'session_dir' / '.archive-locks' / (sid + '.lock')).open('a+b') as stream:
                    fcntl.flock(stream, fcntl.LOCK_EX)
                    status, detail = put(origin, path, edit(data, '被阻止的笔记'))
                self.assertEqual(before, checkpoint.read_bytes())
                self.assertEqual(read(origin, path), data)
                self.assertEqual(status, 409, detail)
                self.assertEqual(detail['code'], 'archive_writer_busy')
                self.assertEqual(put(origin, path, edit(data, '重试成功'))[0], 200)

    def test_old_editor_cannot_write_to_same_id_after_replacement(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with backend(root, 'local') as origin:
                sid = seeded_session(origin)
                base = '/api/sessions/' + sid
                path = base + '/plotting'
                before = read(origin, base)
                data = read(origin, path)
                backup = read(origin, base + '/export?compact=true')
                self.assertTrue(read(origin, base, method='DELETE')['ok'])
                restored = submit(origin, '/api/sessions/import', {'document_json': json.dumps(backup)})
                self.assertEqual(sid, restored['session_id'])
                self.assertNotEqual(before['archive_identity'], restored['archive_identity'])
                checkpoint = root / 'session_dir' / (sid + '.json')
                original = checkpoint.read_bytes()
                status, _ = put(origin, path, edit(data, '旧窗口'))
                self.assertEqual(status, 409)
                self.assertEqual(checkpoint.read_bytes(), original)
                fresh = read(origin, path)
                self.assertNotEqual(fresh['world_version'], data['world_version'])
                self.assertEqual(put(origin, path, edit(fresh, '新窗口'))[0], 200)
