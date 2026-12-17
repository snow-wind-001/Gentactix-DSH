"""A temporarily unavailable checkpoint directory is not an empty store."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import copy
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import checkpoint_codec, main, session_store


class ArchiveStorageReconnectTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.path = self.root / 'sessions'
        self.saved_dir = self.root / 'disconnected'
        self.stack.enter_context(patch.dict(os.environ, {
            'GENTACTIX_SESSION_DIR': str(self.path),
            'GENTACTIX_TRACE_DIR': str(self.root / 'trace'),
        }))
        for attr, value in (
            ('_SESSIONS', {}), ('_STARTUP_STORAGE_PENDING', False),
            ('_STARTUP_RESTORE_ERRORS', []), ('_STARTUP_RESTORE_REASONS', {}),
            ('_FIXED_DISCOVERY_SKIPS', {}),
            ('_OBSERVED_SESSION_DIRECTORY', None),
            ('_DEFERRED_FIXED_IDS', set()), ('_DEFERRED_FIXED_ROWS', {}),
        ):
            self.stack.enter_context(patch.object(main, attr, value))
        self.stack.enter_context(patch.object(main, 'watch_desktop_lifetime'))
        self.stack.enter_context(patch.object(main.harness_engine, 'close_harness'))
        self.stack.enter_context(patch.object(main.harness_engine, 'ENGINE_NOTICES', []))

    def seed(self, suffix='a'):
        with TestClient(main.app) as client:
            result = client.post('/api/sessions/fixed-launch', json={
                'launch_id': 'adf0120000' + suffix * 22,
                'battle':'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
                'source_version':'1.2.4',
            })
            self.assertEqual(result.status_code, 200, result.text)
            sid = result.json()['session_id']
            self.assertEqual(client.post('/api/sessions/' + sid + '/next', json={'expected_turn':0}).status_code, 200)
            return sid

    def disconnect(self):
        self.path.rename(self.saved_dir)
        self.path.write_text('test fixture: storage temporarily disconnected')
        main._SESSIONS.clear()

    def assert_unavailable(self, response):
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json()['detail']['code'], 'saved_session_storage_unavailable')

    def test_fixed_archive_analysis_write_stays_read_only(self):
        sid = self.seed()
        checkpoint = self.path / (sid + '.json')
        before = checkpoint.read_bytes()
        with TestClient(main.app) as client, \
                patch.object(main.harness_engine, '_run_brain', side_effect=AssertionError('Fixed archive called a model')) as model:
            read = client.get('/api/sessions/' + sid)
            self.assertEqual(read.status_code, 200)
            for explain in (False, True):
                with self.subTest(explain=explain):
                    result = client.post('/api/sessions/' + sid + '/analysis', json={'explain': explain})
                    self.assertEqual(result.status_code, 409, result.text)
                    self.assertIn('纯史料浏览', result.json()['detail'])
            model.assert_not_called()
            after = client.get('/api/sessions/' + sid)
            self.assertEqual(after.json()['archive_identity'], read.json()['archive_identity'])
            self.assertEqual(after.json()['turn_count'], read.json()['turn_count'])
        self.assertEqual(checkpoint.read_bytes(), before)

    def test_shared_restore_preserves_canonical_digest_and_idle_checkpoint(self):
        sid = self.seed('f')
        path = self.path / (sid + '.json')
        saved_bytes = path.read_bytes()
        original = session_store.load_checkpoint(sid)
        self.assertIsNot(original['source_replay_snapshot']['pack'],
                         original['war_state']['history_replay']['source_snapshot'])
        canonical = checkpoint_codec._wire(session_store.serializable(original))
        with patch.object(session_store, '_signature', side_effect=AssertionError('Repeat full JSON encode')):
            restored = session_store.load_checkpoint(sid, reader_only=True, share_fixed_sources=True)
        self.assertIs(restored['source_replay_snapshot']['pack'],
                      restored['war_state']['history_replay']['source_snapshot'])
        self.assertIsNot(restored['war_state'], restored['trajectory'][-1]['after'])
        self.assertEqual(checkpoint_codec._wire(session_store.serializable(restored)), canonical)
        self.assertEqual(session_store._WRITTEN[str(path.resolve())][1], checkpoint_codec._sha(canonical))
        with patch.object(session_store.os, 'replace', side_effect=AssertionError('Passive save must not publish')):
            session_store.save(restored)
        self.assertEqual(path.read_bytes(), saved_bytes)

    def test_fresh_directory_can_be_absent_but_scan_failure_is_not_empty(self):
        self.assertEqual(session_store.load_all(), ({}, []))
        self.assertIsNone(session_store.list_checkpoint_ids())
        self.path.mkdir()
        with patch.object(session_store.os, 'scandir', side_effect=PermissionError('test directory permissions')):
            with self.assertRaises(session_store.SessionDirectoryUnavailable):
                session_store.load_all()
        self.path.rmdir()
        self.path.symlink_to(self.saved_dir, target_is_directory=True)
        with self.assertRaises(session_store.SessionDirectoryUnavailable):
            session_store.load_all()
        with self.assertRaises(session_store.SessionDirectoryUnavailable):
            session_store.list_checkpoint_ids()

    def test_empty_store_becomes_unavailable_if_previously_observed_directory_is_lost(self):
        with TestClient(main.app) as client:
            self.assertEqual(client.get('/api/sessions').json()['sessions'], [])
            self.assertFalse(self.path.exists())
            self.path.mkdir()
            self.assertEqual(client.get('/api/sessions').json()['sessions'], [])
            self.path.rename(self.saved_dir)
            self.assert_unavailable(client.get('/api/sessions'))
            self.saved_dir.rename(self.path)
            self.assertEqual(client.get('/api/sessions').json()['sessions'], [])

    def test_list_reconnects_after_storage_recovers_without_restart_or_write(self):
        sid = self.seed()
        filename = sid + '.json'
        expected = (self.path / filename).read_bytes()
        (self.path / 'adf000000bad.json').write_text('test invalid individual checkpoint')
        self.disconnect()
        with TestClient(main.app) as client:
            self.assertEqual(client.get('/api/health').status_code, 200)
            self.assertEqual(client.get('/api/battles').status_code, 200)
            self.assert_unavailable(client.get('/api/sessions'))
            self.assert_unavailable(client.get('/api/sessions/' + sid))
            self.path.unlink()
            self.assert_unavailable(client.get('/api/sessions'))
            self.saved_dir.rename(self.path)
            with patch.object(session_store, 'save', side_effect=AssertionError('a retry must not write a checkpoint')):
                listing = client.get('/api/sessions')
                self.assertEqual(listing.status_code, 200, listing.text)
                self.assertEqual([row['session_id'] for row in listing.json()['sessions']], [sid])
                self.assertEqual(listing.json()['startup_restore_errors'], ['adf000000bad.json'])
                self.assertEqual(client.get('/api/sessions/' + sid).json()['turn_count'], 1)
            self.assertEqual((self.path / filename).read_bytes(), expected)
            self.assertFalse(main._STARTUP_STORAGE_PENDING)

    def test_warm_outage_cannot_confirm_cached_reader_or_launch_receipt(self):
        sid = self.seed('f')
        receipt = '/api/sessions/fixed-launch/' + 'adf0120000' + 'f' * 22
        archive = '/api/sessions/' + sid
        checkpoint = self.path / (sid + '.json')
        contents = checkpoint.read_bytes()
        with TestClient(main.app) as client:
            self.assertEqual(client.get('/api/sessions').status_code, 200)
            self.assertEqual(client.get(receipt).json()['state'], 'ready')
            self.path.rename(self.saved_dir)
            try:
                for blocked in (False, True):
                    if blocked:
                        self.path.write_text('isolated unreadable storage fixture')
                    self.assert_unavailable(client.get('/api/sessions'))
                    self.assert_unavailable(client.get(archive))
                    self.assert_unavailable(client.get(receipt))
                    self.assertEqual(client.get('/api/health').status_code, 200)
                    self.assertIn(sid, main._SESSIONS)
            finally:
                self.path.unlink(missing_ok=True)
                self.saved_dir.rename(self.path)
            with patch.object(session_store, 'save', side_effect=AssertionError('recovery must not write')):
                self.assertEqual(client.get('/api/sessions').json()['sessions'][0]['turn_count'], 1)
                self.assertEqual(client.get(archive).json()['turn_count'], 1)
                self.assertEqual(client.get(receipt).json()['snapshot']['turn_count'], 1)
            self.assertEqual(checkpoint.read_bytes(), contents)

    def test_warm_outage_does_not_confirm_or_replay_a_cached_import_receipt(self):
        sid = self.seed('f')
        archive = '/api/sessions/' + sid
        token = '12' * 16
        receipt = '/api/sessions/import/receipts/' + sid + '/' + token
        with TestClient(main.app) as client:
            payload = {'document_json':client.get(archive + '/export').text, 'import_request_id':token}
            self.assertEqual(client.delete(archive).status_code, 200)
            imported = client.post('/api/sessions/import', json=payload)
            self.assertEqual(imported.status_code, 200, imported.text)
            contents = (self.path / (sid + '.json')).read_bytes()
            self.path.rename(self.saved_dir)
            self.assert_unavailable(client.get(receipt))
            self.assert_unavailable(client.post('/api/sessions/import', json=payload))
            self.saved_dir.rename(self.path)
            self.assertEqual(client.get(receipt).json()['receipt'], imported.json())
            self.assertEqual((self.path / (sid + '.json')).read_bytes(), contents)

    def test_directory_detached_while_building_list_cannot_return_cached_rows(self):
        sid = self.seed('f')
        original = main._refresh_fixed_archive
        with TestClient(main.app) as client:
            def detach_after_resolving_row(*args, **kwargs):
                row = original(*args, **kwargs)
                self.path.rename(self.saved_dir)
                return row

            with patch.object(main, '_refresh_fixed_archive', side_effect=detach_after_resolving_row):
                self.assert_unavailable(client.get('/api/sessions'))
            self.assertIn(sid, main._SESSIONS)
            self.saved_dir.rename(self.path)
            self.assertEqual(client.get('/api/sessions').json()['sessions'][0]['turn_count'], 1)

    def test_failed_checkpoint_isolated_and_recovered_while_server_runs(self):
        broken = self.seed('a')
        healthy = self.seed('b')
        filename = broken + '.json'
        path = self.path / filename
        added = self.path / 'adf0000000cc.json'
        original = path.read_bytes()
        invalid = b'{"broken":'
        receipt = '/api/sessions/fixed-launch/' + 'adf0120000' + 'a' * 22
        with TestClient(main.app) as client:
            self.assertEqual(len(client.get('/api/sessions').json()['sessions']), 2)
            path.write_bytes(invalid)
            added.write_bytes(invalid)
            listing = client.get('/api/sessions')
            self.assertEqual(listing.status_code, 200, listing.text)
            self.assertEqual([row['session_id'] for row in listing.json()['sessions']], [healthy])
            self.assertEqual(set(listing.json()['checkpoint_issues']), {filename, added.name})
            for url in ('/api/sessions/' + broken, '/api/sessions/' + added.stem, receipt):
                response = client.get(url)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.json()['detail']['code'], 'saved_session_checkpoint_unreadable')
            self.assertEqual(client.get('/api/sessions/' + healthy).json()['turn_count'], 1)
            self.assertEqual(path.read_bytes(), invalid)
            self.assertEqual(added.read_bytes(), invalid)
            path.write_bytes(original)
            added.unlink()
            restored = client.get('/api/sessions').json()
            self.assertEqual({row['session_id'] for row in restored['sessions']}, {broken, healthy})
            self.assertEqual(restored['checkpoint_issues'], {})
            self.assertEqual(client.get(receipt).json()['snapshot']['turn_count'], 1)
            self.assertEqual(path.read_bytes(), original)

    def test_repaired_fixed_checkpoint_clears_its_cold_start_warning(self):
        sid = self.seed('c')
        filename = sid + '.json'
        path = self.path / filename
        original = path.read_bytes()
        main._SESSIONS.clear()
        path.write_text('isolated unreadable archive')
        with TestClient(main.app) as client:
            failed = client.get('/api/sessions').json()
            self.assertIn(filename, failed['startup_restore_errors'])
            self.assertIn(filename, failed['checkpoint_issues'])
            self.assertEqual(failed['sessions'], [])
            path.write_bytes(original)
            recovered = client.get('/api/sessions').json()
            self.assertEqual(recovered['startup_restore_errors'], [])
            self.assertEqual(recovered['checkpoint_issues'], {})
            self.assertEqual(recovered['sessions'][0]['session_id'], sid)
            self.assertEqual(recovered['sessions'][0]['turn_count'], 1)

    def test_refresh_drops_startup_warnings_for_files_moved_out_of_store(self):
        self.path.mkdir()
        bad_id = self.path / 'adf000000bad.json'
        other_json = self.path / 'old-backup.json'
        bad_id.write_bytes(b'{"broken":')
        other_json.write_bytes(b'{"wrong-filename":')
        with TestClient(main.app) as client:
            failed = client.get('/api/sessions').json()
            self.assertEqual(set(failed['startup_restore_errors']), {bad_id.name, other_json.name})

            self.path.rename(self.saved_dir)
            self.assert_unavailable(client.get('/api/sessions'))
            self.saved_dir.rename(self.path)
            self.assertEqual(client.get('/api/sessions').json()['startup_restore_errors'], failed['startup_restore_errors'])

            quarantine = self.root / 'quarantine'
            quarantine.mkdir()
            bad_id.rename(quarantine / bad_id.name)
            refreshed = client.get('/api/sessions').json()
            self.assertEqual(refreshed['startup_restore_errors'], [other_json.name])
            self.assertNotIn(bad_id.name, refreshed['startup_restore_reasons'])

            other_json.rename(quarantine / other_json.name)
            refreshed = client.get('/api/sessions').json()
            self.assertEqual(refreshed['sessions'], [])
            self.assertEqual(refreshed['startup_restore_errors'], [])
            self.assertEqual(refreshed['startup_restore_reasons'], {})
            self.assertEqual(refreshed['checkpoint_issues'], {})
            self.assertEqual((quarantine / bad_id.name).read_bytes(), b'{"broken":')

    def test_parallel_archive_reads_keep_callback_and_map_notices_with_their_request(self):
        from types import SimpleNamespace

        first, second = self.seed('a'), self.seed('b')
        waiting, release = threading.Event(), threading.Event()
        original = main._current_history_commentary
        observers = []

        def read_with_notices(session):
            if session['id'] == first:
                observer = main.harness_engine.RunObserver('第一窗口')
                observers.append(observer)
                event = SimpleNamespace(method='session.event',
                                        payload={'sessionId':'reader', 'event':{'type':'turn/start'}})
                with ThreadPoolExecutor(max_workers=1) as callbacks:
                    callbacks.submit(observer.on_notification, event).result(timeout=5)
                main.geo._notify('warning', '第一窗口地图提示')
                waiting.set()
                self.assertTrue(release.wait(10))
            return original(session)

        with TestClient(main.app) as client, patch.object(main.geo, 'st', None), \
                patch.object(main.geo, 'GEO_NOTICES', []), ThreadPoolExecutor(max_workers=1) as pool:
            with patch.object(main, '_current_history_commentary', side_effect=read_with_notices):
                owner = pool.submit(client.get, '/api/sessions/' + first)
                try:
                    self.assertTrue(waiting.wait(5))
                    peer = client.get('/api/sessions/' + second)
                finally:
                    release.set()
                result = owner.result(timeout=10)
            self.assertEqual(peer.json()['notices'], [])
            messages = [row['message'] for row in result.json()['notices']]
            self.assertEqual(sum('第一窗口' in value for value in messages), 2)
            self.assertIn('第一窗口地图提示', messages)
            observers[0].on_notification(SimpleNamespace(method='session.event',
                payload={'sessionId':'reader', 'event':{'type':'step/start'}}))
            for sid in (first, second):
                self.assertEqual(client.get('/api/sessions/' + sid).json()['notices'], [])

    def test_failed_read_does_not_send_a_warning_to_another_archive(self):
        first, second = self.seed('a'), self.seed('b')

        def fail_read(session):
            main.geo._notify('warning', '未成功打开的档案')
            raise main._storage_unavailable()

        with TestClient(main.app) as client, patch.object(main.geo, 'st', None), patch.object(main.geo, 'GEO_NOTICES', []):
            with patch.object(main, '_current_history_commentary', side_effect=fail_read):
                self.assert_unavailable(client.get('/api/sessions/' + first))
            self.assertEqual(client.get('/api/sessions/' + second).json()['notices'], [])

    def test_checkpoint_lock_warning_is_attached_to_the_write_response(self):
        sid = 'adef01122110'
        main._SESSIONS[sid] = {'id': sid}

        @main._serialized
        def write():
            return {'session_id':main._get(sid)['id'], 'notices':main.harness_engine.drain_notices()}

        with patch.object(session_store, 'save', side_effect=session_store.ArchiveWriterBusy()):
            response = write()
        self.assertTrue(any('检查点写入失败' in row['message'] for row in response['notices']))
        self.assertEqual(main.harness_engine.drain_notices(), [])

    def test_opening_healthy_archive_does_not_consume_library_startup_warnings(self):
        sid = self.seed()
        bad = self.path / 'adf000000bad.json'
        bad.write_bytes(b'{"broken":')
        main._SESSIONS.clear()
        with self.assertLogs(main.__name__, level='WARNING') as log, TestClient(main.app) as client:
            listing = client.get('/api/sessions').json()
            self.assertEqual(listing['startup_restore_errors'], [bad.name])
            original_notice = {'level': 'warning', 'message': '当前工作台的独立警告'}
            other_notice = {'level': 'warning', 'message': '非当前请求的独立警告'}
            main.harness_engine.ENGINE_NOTICES.append(other_notice)
            original = main._current_history_commentary

            def with_warning(session):
                main.harness_engine.notice_sink().append(original_notice)
                return original(session)

            with patch.object(main, '_current_history_commentary', side_effect=with_warning):
                health_archive = client.get('/api/sessions/' + sid).json()
            self.assertEqual(health_archive['turn_count'], 1)
            self.assertIn(original_notice, health_archive['notices'])
            self.assertNotIn(other_notice, health_archive['notices'])
            self.assertEqual(main.harness_engine.ENGINE_NOTICES, [other_notice])
            self.assertFalse(any(bad.name in notice.get('message', '') for notice in health_archive['notices']))
            self.assertEqual(client.get('/api/sessions').json()['startup_restore_errors'], [bad.name])
        self.assertTrue(any(bad.name in line for line in log.output))

    def test_large_checkpoint_listing_validates_incrementally_without_loading_other_readers(self):
        with patch.object(checkpoint_codec, 'ARCHIVE_COMPRESSION_MIN_BYTES', 1):
            first, second, third = (self.seed(suffix) for suffix in ('a', 'b', 'c'))
        original = {sid:(self.path / (sid + '.json')).read_bytes() for sid in (first,second,third)}
        self.assertTrue(all(blob.startswith(session_store._LARGE_FIXED_PREFIX) for blob in original.values()))
        main._SESSIONS.clear()
        headers = {'X-GenTactix-Session-List':'incremental'}
        with patch.object(session_store, '_LARGE_FIXED_MIN_BYTES', 1), TestClient(main.app) as client:
            self.assertEqual(main._SESSIONS, {})
            self.assertEqual(main._DEFERRED_FIXED_IDS, set(original))
            self.assertEqual(client.get('/api/sessions/' + third).json()['turn_count'],1)
            self.assertEqual(set(main._SESSIONS), {third})
            response = client.get('/api/sessions', headers=headers).json()
            self.assertEqual(response['remaining_restore_count'],1)
            self.assertEqual({row['session_id'] for row in response['sessions']},{first,third})
            # The unopted response remains a full listing, even while a
            # current frontend may have only received an initial batch.
            full = client.get('/api/sessions').json()
            self.assertEqual(full['remaining_restore_count'],0)
            self.assertEqual({row['session_id'] for row in full['sessions']}, set(original))
            self.assertEqual(set(main._SESSIONS), {third})
            broken = self.path / (second + '.json')
            broken.write_bytes(original[second][:100])
            with_issue = client.get('/api/sessions', headers=headers).json()
            self.assertIn(broken.name, with_issue['checkpoint_issues'])
            self.assertEqual({row['session_id'] for row in with_issue['sessions']},{first,third})
            broken.write_bytes(original[second])
            self.assertEqual(len(client.get('/api/sessions', headers=headers).json()['sessions']),3)
            for sid, expected in original.items():
                self.assertEqual((self.path / (sid + '.json')).read_bytes(),expected)

    def test_large_checkpoints_arriving_after_startup_are_listed_incrementally(self):
        first = self.seed('a')
        with patch.object(checkpoint_codec, 'ARCHIVE_COMPRESSION_MIN_BYTES', 1):
            arrivals = [self.seed(suffix) for suffix in ('b', 'c', 'd')]
        peer = self.root / 'peer'
        peer.mkdir()
        expected = {}
        for sid in arrivals:
            file = self.path / (sid + '.json')
            expected[sid] = file.read_bytes()
            self.assertTrue(expected[sid].startswith(session_store._LARGE_FIXED_PREFIX))
            file.rename(peer / file.name)
        main._SESSIONS.clear()
        headers = {'X-GenTactix-Session-List':'incremental'}
        with patch.object(session_store, '_LARGE_FIXED_MIN_BYTES', 1), TestClient(main.app) as client:
            self.assertEqual([row['session_id'] for row in client.get('/api/sessions',headers=headers).json()['sessions']], [first])
            for staged in peer.iterdir():
                staged.rename(self.path / staged.name)
            def listed(ids, pending, reply):
                self.assertEqual(reply.status_code, 200, reply.text)
                listing = reply.json()
                self.assertEqual(listing['remaining_restore_count'],pending)
                self.assertEqual({row['session_id'] for row in listing['sessions']}, set(ids))
                self.assertFalse(listing['checkpoint_issues'])
                self.assertEqual(set(main._SESSIONS), {first})

            listed((first,arrivals[0]),2,client.get('/api/sessions',headers=headers))
            with ThreadPoolExecutor(max_workers=1) as pool:
                # Another window can open one archive while the list continues
                # with the next readable late arrival.
                with main._archive_load_lock(arrivals[1]):
                    pending = pool.submit(client.get,'/api/sessions',headers=headers)
                    listed((first,arrivals[0],arrivals[2]),1,pending.result(timeout=5))
            listed((first,*arrivals),0,client.get('/api/sessions',headers=headers))
            listed((first,*arrivals),0,client.get('/api/sessions'))
            self.assertEqual(client.get('/api/sessions/' + arrivals[-1]).json()['turn_count'],1)
            self.assertEqual(set(main._SESSIONS), {first,arrivals[-1]})
            for sid, original in expected.items():
                self.assertEqual((self.path / (sid + '.json')).read_bytes(),original)

    def _parallel_archive_opens(self, client, sid, other=None, while_held=lambda: None, *, lead_path=None):
        original_load = session_store.load_checkpoint
        original_lock = main._archive_load_lock
        entered, follower, release = (threading.Event() for _ in range(3))
        counts = {'locks':0,'loads':0}
        guard = threading.Lock()

        def load(identity, **kwargs):
            saved = original_load(identity, **kwargs)
            if identity == sid:
                with guard:
                    counts['loads'] += 1
                    leader = counts['loads'] == 1
                if leader:
                    entered.set()
                    if not release.wait(timeout=12):
                        raise AssertionError('Test did not release the candidate')
            return saved

        def observe_lock(identity):
            lock = original_lock(identity)
            if identity == sid:
                with guard:
                    counts['locks'] += 1
                    if counts['locks'] >= 2:
                        follower.set()
            return lock

        with patch.object(session_store, 'load_checkpoint', side_effect=load), \
                patch.object(main, '_archive_load_lock', side_effect=observe_lock), ThreadPoolExecutor(3) as pool:
            first = pool.submit(client.get, lead_path or '/api/sessions/' + sid)
            try:
                self.assertTrue(entered.wait(timeout=7), 'First read never decoded its candidate')
                second = pool.submit(client.get, '/api/sessions/' + sid)
                self.assertTrue(follower.wait(timeout=7), 'Second read did not reach the same archive lock')
                self.assertFalse(second.done())
                if other is not None:
                    independent = pool.submit(client.get, '/api/sessions/' + other).result(timeout=7)
                    self.assertEqual(independent.status_code, 200, independent.text)
                    self.assertEqual(independent.json()['session_id'], other)
                while_held()
            finally:
                release.set()
            return first.result(timeout=7), second.result(timeout=7), counts['loads']

    def test_parallel_cold_open_decodes_once_without_blocking_a_different_archive(self):
        sid, other = self.seed('a'), self.seed('b')
        with TestClient(main.app) as client:
            original = {identity:(self.path/(identity+'.json')).read_bytes() for identity in (sid,other)}
            main._SESSIONS.clear()
            first, second, loads = self._parallel_archive_opens(client, sid, other)
            self.assertEqual(loads, 1)
            for response in (first,second):
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['turn_count'], 1)
            self.assertEqual(first.json()['archive_identity'], second.json()['archive_identity'])
            for identity, blob in original.items():
                self.assertEqual((self.path/(identity+'.json')).read_bytes(), blob)

    def test_parallel_refresh_adopts_a_later_checkpoint_once(self):
        sid = self.seed()
        with TestClient(main.app) as client:
            before = main._SESSIONS[sid].copy()
            advanced = client.post('/api/sessions/' + sid + '/next', json={'expected_turn':1})
            self.assertEqual(advanced.status_code, 200, advanced.text)
            self.assertEqual(advanced.json()['turn_count'], 2)
            main._SESSIONS[sid] = before
            first, second, loads = self._parallel_archive_opens(client, sid)
            self.assertEqual(loads, 1)
            for response in (first,second):
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['turn_count'], 2)

    def test_deferred_library_validation_hands_off_one_candidate_to_concurrent_open(self):
        sid = self.seed()
        with TestClient(main.app) as client:
            main._SESSIONS.clear()
            main._DEFERRED_FIXED_IDS.add(sid)
            first, second, loads = self._parallel_archive_opens(client, sid, lead_path='/api/sessions')
            self.assertEqual(loads, 1)
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual([row['session_id'] for row in first.json()['sessions']], [sid])
            self.assertEqual(second.status_code, 200, second.text)
            self.assertEqual(second.json()['turn_count'], 1)

    def test_library_candidate_is_not_handed_off_after_removal(self):
        sid = self.seed()
        with TestClient(main.app) as client:
            main._SESSIONS.clear()
            main._DEFERRED_FIXED_IDS.add(sid)
            path = self.path/(sid+'.json')
            first, second, loads = self._parallel_archive_opens(
                client, sid, while_held=path.unlink, lead_path='/api/sessions')
            self.assertEqual(loads, 1)
            self.assertEqual(first.status_code, 200, first.text)
            self.assertIn(path.name, first.json()['checkpoint_issues'])
            self.assertEqual(second.status_code, 404, second.text)
            self.assertNotIn(sid, main._SESSIONS)

    def test_waiting_archive_open_does_not_resurrect_a_removed_candidate(self):
        sid = self.seed()
        with TestClient(main.app) as client:
            main._SESSIONS.clear()
            path = self.path/(sid+'.json')
            original = path.read_bytes()
            first, second, loads = self._parallel_archive_opens(client, sid, while_held=path.unlink)
            self.assertEqual(loads, 1)
            self.assertNotIn(sid, main._SESSIONS)
            self.assertFalse(path.exists())
            self.assertEqual([first.status_code, second.status_code], [404,404])
            path.write_bytes(original)
            reopened = client.get('/api/sessions/' + sid)
            self.assertEqual(reopened.status_code, 200, reopened.text)
            self.assertEqual(reopened.json()['turn_count'], 1)

    def test_recovery_will_not_adopt_a_file_removed_after_its_scan(self):
        sid = self.seed('b')
        self.disconnect()
        original_load = session_store.load_all
        def remove_after_load(**values):
            result = original_load(**values)
            (self.path / (sid + '.json')).unlink()
            return result

        with TestClient(main.app) as client:
            self.path.unlink()
            self.saved_dir.rename(self.path)
            with patch.object(session_store, 'load_all', side_effect=remove_after_load):
                self.assert_unavailable(client.get('/api/sessions'))
            self.assertNotIn(sid, main._SESSIONS)
            self.assertEqual(client.get('/api/sessions').json()['sessions'], [])
            self.assertEqual(client.get('/api/sessions/' + sid).json()['detail']['code'], 'saved_session_missing')

    def test_direct_resume_recovers_and_does_not_overwrite_a_live_session(self):
        sid = self.seed('c')
        other = self.seed('d')
        live = copy.deepcopy(main._SESSIONS[sid])
        live['scenario_input'] = '新窗口本机状态'
        self.disconnect()
        with TestClient(main.app) as client:
            self.assert_unavailable(client.get('/api/sessions/' + other))
            main._SESSIONS[sid] = live
            self.path.unlink()
            self.saved_dir.rename(self.path)
            # Do not reach the list endpoint before opening this other archive.
            restored = client.get('/api/sessions/' + other)
            self.assertEqual(restored.status_code, 200, restored.text)
            self.assertEqual(restored.json()['turn_count'], 1)
            self.assertIs(main._SESSIONS[sid], live)

    def test_list_does_not_reparse_or_adopt_unchanged_editable_checkpoint(self):
        with TestClient(main.app) as client:
            created = client.post('/api/sessions', json={'scenario':'isolated editable checkpoint fixture'})
            self.assertEqual(created.status_code,200,created.text)
            identity = created.json()['session_id']
            checkpoint = main._SESSIONS.pop(identity)
            with patch.object(session_store,'load_checkpoint',wraps=session_store.load_checkpoint) as load:
                for _ in range(2):
                    self.assertEqual(client.get('/api/sessions').json()['sessions'], [])
                self.assertEqual(load.call_count,1)
                checkpoint['scenario_input'] = 'isolated edited checkpoint fixture'
                session_store.save(checkpoint)
                self.assertEqual(client.get('/api/sessions').json()['sessions'], [])
                self.assertEqual(load.call_count,2)
            self.assertEqual(client.get('/api/sessions/' + identity).status_code,409)
            self.assertNotIn(identity,main._SESSIONS)

    def test_live_discovery_does_not_adopt_a_checkpoint_detached_during_read(self):
        identity = self.seed('e')
        path = self.path / (identity + '.json')
        detached = self.root / 'detached-checkpoint'
        original_load = session_store.load_checkpoint
        with TestClient(main.app) as client:
            main._SESSIONS.pop(identity)

            def detach_after_load(sid, **kwargs):
                result = original_load(sid,**kwargs)
                path.rename(detached)
                return result

            with patch.object(session_store,'load_checkpoint',side_effect=detach_after_load):
                self.assertEqual(client.get('/api/sessions').json()['sessions'], [])
            self.assertNotIn(identity,main._SESSIONS)
            self.assertEqual(client.get('/api/sessions/'+identity).status_code,404)
            detached.rename(path)
            rows = client.get('/api/sessions').json()['sessions']
            self.assertEqual([row['session_id'] for row in rows], [identity])
            self.assertEqual(rows[0]['turn_count'],1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
