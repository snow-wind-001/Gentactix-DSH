"""Two real backends must not overwrite a shared public-document commentary archive."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from backend import checkpoint_codec, session_store
from backend.session_store import fcntl
from tools.qa.document_commentary_receipt import BATTLE, VERSION, seeded_session, submit

ROOT = Path(__file__).resolve().parent


@contextmanager
def backend(root, label, *, hold_launch=False, hold_question=False, review_receipt=False, release_question=False):
    config = {**os.environ, 'GENTACTIX_NATIVE_RUNTIME': '0'}
    config['GENTACTIX_QA_HOLD_DOCUMENTARY_LAUNCH'] = '1' if hold_launch else '0'
    config['GENTACTIX_QA_HOLD_DOCUMENTARY_QUESTION'] = '1' if hold_question else '0'
    config['GENTACTIX_QA_RELEASE_DOCUMENTARY_QUESTION'] = '1' if release_question else '0'
    config['GENTACTIX_QA_REVIEW_RECEIPT'] = '1' if review_receipt else '0'
    for key in ('SESSION_DIR', 'TRACE_DIR', 'ROLE_INDEX', 'LLM_CONFIG', 'VAULT_KEY_FILE',
                'DSH_HOME', 'DSH_WORKSPACE'):
        config['GENTACTIX_' + key] = str(root / key.lower())
    with socket.socket() as listener, (root / (label + '.log')).open('w') as log:
        listener.bind(('127.0.0.1', 0))
        origin = f'http://127.0.0.1:{listener.getsockname()[1]}'
        fd = listener.fileno()
        proc = subprocess.Popen([sys.executable, '-m', 'tools.qa.document_commentary_receipt',
                                 '--fixture-fd', str(fd)], cwd=ROOT, env=config,
                                pass_fds=(fd,), stdout=log, stderr=log)
        try:
            for _ in range(150):
                if proc.poll() is not None:
                    raise RuntimeError(f'{label} exited during startup')
                try:
                    with urlopen(origin + '/api/health', timeout=.4):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise TimeoutError(f'{label} did not start')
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


def read(origin, path, method='GET'):
    with urlopen(Request(origin + path, method=method), timeout=8) as response:
        return json.load(response)


def advance(origin, path, turn):
    try:
        result = submit(origin, path + '/next', {'expected_turn': turn})
        return 200, result['turn_count']
    except HTTPError as error:
        return error.status, json.load(error)['detail']['code']


@unittest.skipIf(fcntl is None, 'Shared POSIX archive writer locks require fcntl')
class DocumentaryConcurrencyTests(unittest.TestCase):
    def test_reinitializing_at_the_same_source_entry_changes_identity_across_workers(self):
        with TemporaryDirectory(prefix='documentary-restart-window-') as directory:
            root = Path(directory)
            with backend(root, 'owner') as owner, backend(root, 'other') as other:
                sid = seeded_session(owner)
                path = '/api/sessions/' + sid
                submit(owner, path + '/init', {})
                before = read(other, path)
                original = before['archive_identity']
                bound = {'expected_turn':0, 'expected_archive_instance':original['instance'],
                         'expected_dataset_hash':original['dataset_hash']}
                reset = submit(owner, path + '/init', bound)
                actual = reset['archive_identity']
                self.assertEqual(before['turn_count'], reset['turn_count'])
                self.assertEqual(original['dataset_hash'], actual['dataset_hash'])
                self.assertNotEqual(original['instance'], actual['instance'])
                checkpoint = root / 'session_dir' / (sid + '.json')
                before_requests = checkpoint.read_bytes()
                # The first POST makes the old worker see the new disk copy.
                # A second stale browser request must still be rejected.
                for endpoint in ('/chat', '/review', '/init'):
                    payload = {**bound, 'message':'旧窗口的文书问题。'} if endpoint == '/chat' else bound
                    with self.assertRaises(HTTPError) as err:
                        submit(other, path + endpoint, payload)
                    self.assertEqual(err.exception.status, 409)
                    self.assertEqual(json.load(err.exception)['detail']['code'], 'archive_identity_changed')
                self.assertEqual(checkpoint.read_bytes(), before_requests)
                reopened = read(other, path)
                self.assertEqual(reopened['archive_identity'], actual)
                self.assertEqual(reopened['chat_messages'], [])

    def test_same_id_reimport_rejects_operations_bound_to_the_original_registration(self):
        with TemporaryDirectory(prefix='documentary-replacement-') as directory:
            root = Path(directory)
            with backend(root, 'owner') as owner, backend(root, 'stale') as stale:
                sid = seeded_session(owner)
                path = '/api/sessions/' + sid
                original = read(stale, path)['archive_identity']
                expected = {'expected_archive_instance': original['instance'],
                            'expected_dataset_hash': original['dataset_hash']}
                query = '?' + urlencode(expected)
                backup = read(owner, path + '/export?' + urlencode({**expected, 'compact': 'true'}))
                self.assertNotIn('_local_archive_instance', checkpoint_codec.decode(backup))
                self.assertTrue(read(owner, path + query, method='DELETE')['ok'])
                restored = submit(owner, '/api/sessions/import', {'document_json': json.dumps(backup)})
                replacement = restored['archive_identity']
                self.assertEqual(replacement['dataset_hash'], original['dataset_hash'])
                self.assertNotEqual(replacement['instance'], original['instance'])
                checkpoint = root / 'session_dir' / (sid + '.json')
                replaced_bytes = checkpoint.read_bytes()
                for op, route in (('GET', path + query),
                                  ('GET', path + '/export' + query),
                                  ('GET', path + '/export?' + urlencode({**expected, 'compact': 'true'})),
                                  ('GET', path + '/history-events/2?' + urlencode({
                                      'dataset_hash': original['dataset_hash'],
                                      'expected_archive_instance': original['instance']})),
                                  ('DELETE', path + query)):
                    with self.subTest(op=op, route=route):
                        with self.assertRaises(HTTPError) as err:
                            read(stale, route, method=op)
                        self.assertEqual(err.exception.status, 409)
                        self.assertEqual(json.load(err.exception)['detail']['code'], 'archive_identity_changed')
                with self.assertRaises(HTTPError) as err:
                    submit(stale, path + '/next', {'expected_turn': 1, **expected})
                self.assertEqual(err.exception.status, 409)
                self.assertEqual(json.load(err.exception)['detail']['code'], 'archive_identity_changed')
                question = '请说明当前公开文书的出处。'
                for suffix, body in (('/chat', {'message':question, **expected}), ('/review', expected)):
                    with self.assertRaises(HTTPError) as err:
                        submit(stale, path + suffix, {'expected_turn':1, **body})
                    self.assertEqual(err.exception.status, 409)
                    self.assertEqual(json.load(err.exception)['detail']['code'], 'archive_identity_changed')
                current_context = {'expected_archive_instance':replacement['instance'],
                                   'expected_dataset_hash':replacement['dataset_hash']}
                with self.assertRaises(HTTPError) as err:
                    submit(stale, path + '/chat', {'message':question, 'expected_turn':0, **current_context})
                self.assertEqual(err.exception.status, 409)
                self.assertEqual(json.load(err.exception)['detail']['code'], 'archive_cursor_changed')
                self.assertEqual(checkpoint.read_bytes(), replaced_bytes)
                self.assertEqual(read(stale, path)['archive_identity'], replacement)
                self.assertEqual(read(owner, path)['turn_count'], 1)
                self.assertFalse(read(owner, path)['chat_messages'])
                accepted = submit(stale, path + '/chat', {'message':question, 'expected_turn':1, **current_context})
                self.assertEqual([item['role'] for item in accepted['chat_messages']], ['user','assistant'])
                self.assertEqual(read(owner, path)['chat_messages'][0]['content'], question)
                delete_request = uuid4().hex
                current = '?' + urlencode({'expected_archive_instance': replacement['instance'],
                                           'expected_dataset_hash': replacement['dataset_hash'],
                                           'delete_request_id': delete_request})
                consent = read(owner, path + current, method='DELETE')
                self.assertEqual(consent['delete_request_id'], delete_request)
                self.assertEqual(consent['deleted_archive_identity'], replacement)
                self.assertFalse(checkpoint.exists())

    def test_earlier_backend_finds_new_and_imported_documentary_archives(self):
        with TemporaryDirectory(prefix='documentary-discovery-') as directory:
            root = Path(directory)
            external = root / 'external'
            external.mkdir()
            with backend(root, 'first') as first, backend(root, 'writer') as writer:
                def rows():
                    return {row['session_id']: row for row in read(first, '/api/sessions')['sessions']}

                self.assertEqual(rows(), {})
                new = submit(writer, '/api/sessions', {
                    'scenario': '公开史料新建回归', 'battle': BATTLE, 'product_mode': 'analysis',
                    'historical_source_version': VERSION, 'simulation_mode': 'replay',
                    'execution_backend': 'narrative', 'history_source_only': False,
                })['session_id']
                self.assertNotIn(new, rows(), 'An uninitialized registration must not be offered across backends')
                path = '/api/sessions/' + new
                submit(writer, path + '/init', {})
                self.assertEqual(advance(writer, path, 0), (200, 1))
                self.assertEqual(read(first, path)['history_commentary']['cursor'], 1)
                self.assertEqual(rows()[new]['archive_progress']['entry'], 2)
                self.assertEqual(advance(writer, path, 1), (200, 2))
                self.assertEqual(rows()[new]['archive_progress']['entry'], 3)

                with backend(external, 'export-source') as exporter:
                    imported = seeded_session(exporter)
                    package = read(exporter, '/api/sessions/' + imported + '/export?compact=true')
                preview = submit(first, '/api/sessions/import/preview', {'document_json':json.dumps(package)})
                self.assertEqual(preview['historical_replay']['reader'], 'dsh')
                self.assertIs(preview['historical_replay']['durable_import_receipt'], True)
                token = uuid4().hex
                restore = submit(writer, '/api/sessions/import', {
                    'document_json': json.dumps(package), 'import_request_id': token,
                })
                self.assertEqual(restore['session_id'], imported)
                receipt = read(first, '/api/sessions/import/receipts/' + imported + '/' + token)
                self.assertEqual(receipt['state'], 'ready')
                self.assertEqual(receipt['receipt']['session_id'], imported)
                self.assertEqual(rows()[imported]['archive_progress']['version'], VERSION)
                self.assertEqual(read(first, '/api/sessions/' + imported)['history_commentary']['cursor'], 1)

                self.assertTrue(read(writer, path, method='DELETE')['ok'])
                self.assertNotIn(new, rows())
                self.assertIn(imported, rows())

    def test_replaced_documentary_archive_can_be_read_while_another_question_is_running(self):
        with TemporaryDirectory(prefix='documentary-stale-receipt-') as directory:
            root = Path(directory)
            with backend(root, 'reader', hold_question=True) as reader, backend(root, 'peer') as peer:
                asking = '/api/sessions/' + seeded_session(reader)
                sid = seeded_session(peer)
                path = '/api/sessions/' + sid
                backup = read(peer, path+'/export?compact=true')
                self.assertTrue(read(peer, path, method='DELETE')['ok'])
                token = uuid4().hex
                payload = {'document_json':json.dumps(backup), 'import_request_id':token}
                first = submit(reader, '/api/sessions/import', payload)
                lookup = f'/api/sessions/import/receipts/{sid}/{token}'
                self.assertEqual(read(reader, lookup)['receipt'], first)
                self.assertEqual(read(reader, path)['turn_count'], 1)
                subject = read(reader, asking)
                identity = subject['archive_identity']
                old = first['archive_identity']
                old_query = urlencode({'expected_archive_instance':old['instance'], 'expected_dataset_hash':old['dataset_hash']})
                preview_query = urlencode({'expected_archive_instance':old['instance'], 'dataset_hash':old['dataset_hash']})

                def question():
                    try:
                        submit(reader, asking+'/chat', {'message':'请核对文书日期，取消测试。',
                            'expected_turn':1, 'expected_archive_instance':identity['instance'],
                            'expected_dataset_hash':identity['dataset_hash']})
                    except HTTPError as error:
                        return error.status,json.load(error)['detail']['code']

                with ThreadPoolExecutor(1) as tasks:
                    pending = tasks.submit(question)
                    operation_id = None
                    try:
                        for _ in range(60):
                            active = read(reader, asking+'/progress')
                            if active['active']:
                                operation_id = active['operation_id']
                                break
                            time.sleep(.05)
                        self.assertIsNotNone(operation_id)
                        self.assertEqual(advance(peer, path, 1), (200, 2))
                        advanced = read(peer, path+'/export?compact=true')
                        self.assertTrue(read(peer, path, method='DELETE')['ok'])
                        replacement = submit(peer, '/api/sessions/import', {'document_json':json.dumps(advanced),
                                                                          'import_request_id':uuid4().hex})
                        current = replacement['archive_identity']
                        self.assertNotEqual(current['instance'], old['instance'])
                        checkpoint = root/'session_dir'/(sid+'.json')
                        before = checkpoint.read_bytes()
                        with (patch.dict(os.environ, {'GENTACTIX_SESSION_DIR':str(root/'session_dir')}),
                              session_store.archive_writer(sid)):
                            with self.assertRaises(HTTPError) as error:
                                read(reader,path+'?'+old_query)
                            self.assertEqual(error.exception.status,409)
                            self.assertEqual(json.load(error.exception)['detail']['code'],'archive_writer_busy')
                        for route in (path+'?'+old_query, path+'/history-events/1?'+preview_query,
                                      path+'/export?'+old_query):
                            with self.subTest(route=route):
                                try:
                                    read(reader,route)
                                except HTTPError as error:
                                    self.assertEqual(error.status,409)
                                    self.assertEqual(json.load(error)['detail']['code'],'archive_identity_changed')
                                else:
                                    self.fail('The read was served from the replaced archive')
                        for method,args,code in ((read,(reader,lookup),'import_receipt_conflict'),
                                                 (submit,(reader,'/api/sessions/import',payload),'import_target_exists')):
                            with self.subTest(code=code):
                                with self.assertRaises(HTTPError) as error:
                                    method(*args)
                                self.assertEqual(error.exception.status,409)
                                self.assertEqual(json.load(error.exception)['detail']['code'],code)

                        reopened = read(reader,path)
                        self.assertEqual(reopened['archive_identity'],current)
                        self.assertEqual(reopened['history_commentary']['cursor'],2)
                        preview = read(reader, path+'/history-position?' + urlencode({'dataset_hash':current['dataset_hash']}))
                        self.assertEqual(preview['archive_identity'],current)
                        self.assertEqual(preview['committed_cursor'],2)
                        rows = read(reader,'/api/sessions')['sessions']
                        self.assertEqual(next(row['archive_progress']['entry'] for row in rows if row['session_id']==sid),3)
                        archive = read(reader, path+'/export?' + urlencode({'expected_archive_instance':current['instance'],
                                                                           'compact':'true'}))
                        self.assertEqual(checkpoint_codec.decode(archive)['turn_count'],2)
                        self.assertEqual(checkpoint.read_bytes(),before)
                        self.assertTrue(read(reader, asking+'/progress')['active'])
                    finally:
                        if operation_id:
                            self.assertTrue(submit(reader, asking+'/cancel', {'operation_id':operation_id})['accepted'])
                    self.assertEqual(pending.result(timeout=4),(409,'documentary_annotation_cancelled'))
                with self.assertRaises(HTTPError) as error:
                    read(reader,lookup)
                self.assertEqual(error.exception.status,409)
                self.assertEqual(json.load(error.exception)['detail']['code'],'import_receipt_conflict')
                self.assertEqual(read(reader,path)['archive_identity'],replacement['archive_identity'])
                self.assertEqual(checkpoint.read_bytes(),before)

    def test_documentary_delete_during_an_unrelated_question_preserves_other_archives(self):
        with TemporaryDirectory(prefix='documentary-delete-during-question-') as directory:
            root = Path(directory)
            with backend(root, 'reader', hold_question=True) as reader, backend(root, 'peer') as peer:
                asking_id, deleting_id = seeded_session(reader), seeded_session(reader)
                asking, deleting = '/api/sessions/'+asking_id, '/api/sessions/'+deleting_id
                original = read(reader, asking)
                before = (root/'session_dir'/(asking_id+'.json')).read_bytes()
                old = read(peer, deleting)['archive_identity']
                package = read(reader, deleting+'/export?compact=true')
                identity = original['archive_identity']
                looking = deleting+'?'+urlencode({'expected_archive_instance':old['instance'],
                    'expected_dataset_hash':old['dataset_hash'],'delete_request_id':uuid4().hex})

                def question():
                    try:
                        submit(reader, asking+'/chat', {'message':'请核对文书日期，取消测试。',
                            'expected_turn':1,'expected_archive_instance':identity['instance'],
                            'expected_dataset_hash':identity['dataset_hash']})
                    except HTTPError as error:
                        return error.status,json.load(error)['detail']['code']

                with ThreadPoolExecutor(1) as tasks:
                    pending = tasks.submit(question)
                    operation_id = None
                    try:
                        for _ in range(60):
                            active = read(reader, asking+'/progress')
                            if active['active']:
                                operation_id = active['operation_id']
                                break
                            time.sleep(.05)
                        self.assertIsNotNone(operation_id)
                        self.assertEqual(read(reader, looking, method='DELETE')['deleted_archive_identity'],old)
                        for server in (reader,peer):
                            with self.assertRaises(HTTPError) as error:
                                read(server,deleting+'/progress?check=deletion')
                            self.assertEqual(error.exception.status,404)
                            self.assertEqual(json.load(error.exception)['detail']['session_id'],deleting_id)
                        for server in (reader,peer):
                            with self.assertRaises(HTTPError) as error:
                                read(server,asking,method='DELETE')
                            self.assertEqual(error.exception.status,409)
                            self.assertEqual(json.load(error.exception)['detail']['code'],'archive_writer_busy')
                        self.assertTrue(read(reader, asking+'/progress')['active'])
                        self.assertEqual((root/'session_dir'/(asking_id+'.json')).read_bytes(),before)
                        replacement = submit(peer, '/api/sessions/import', {'export':package})
                        self.assertNotEqual(replacement['archive_identity']['instance'],old['instance'])
                        replacement_file = root/'session_dir'/(deleting_id+'.json')
                        replacement_bytes = replacement_file.read_bytes()
                        with self.assertRaises(HTTPError) as error:
                            read(reader,looking,method='DELETE')
                        self.assertEqual(error.exception.status,409)
                        self.assertEqual(json.load(error.exception)['detail']['code'],'archive_identity_changed')
                        self.assertEqual(replacement_file.read_bytes(),replacement_bytes)
                    finally:
                        if operation_id:
                            self.assertTrue(submit(reader, asking+'/cancel', {'operation_id':operation_id})['accepted'])
                    self.assertEqual(pending.result(timeout=4),(409,'documentary_annotation_cancelled'))
                restored = read(reader,asking)
                self.assertEqual(restored['chat_messages'],original['chat_messages'])
                self.assertEqual(restored['history_commentary'],original['history_commentary'])

    def test_two_backends_keep_the_latest_documentary_frame_and_trace(self):
        with TemporaryDirectory(prefix='documentary-concurrency-') as directory:
            root = Path(directory)
            with backend(root, 'first') as first:
                created = submit(first, '/api/sessions', {
                    'scenario': '公开史料并发回归', 'battle': BATTLE, 'product_mode': 'analysis',
                    'historical_source_version': VERSION, 'simulation_mode': 'replay',
                    'execution_backend': 'narrative', 'history_source_only': False,
                })
                sid = created['session_id']
                path = '/api/sessions/' + sid
                self.assertEqual(submit(first, path + '/init', {})['turn_count'], 0)
                checkpoint = root / 'session_dir' / (sid + '.json')
                traces = root / 'trace_dir' / sid / 'epoch-0'
                with backend(root, 'second') as second:
                    with backend(root, 'idle') as idle:
                        self.assertEqual(read(second, path)['turn_count'], 0)
                        with ThreadPoolExecutor(2) as pool:
                            tasks = [pool.submit(advance, server, path, 0) for server in (first, second)]
                            results = [task.result() for task in tasks]
                        self.assertEqual(sorted(status for status, _ in results), [200, 409])
                        self.assertIn(next(code for status, code in results if status == 409),
                                      ('archive_writer_busy', 'archive_cursor_changed'))
                        self.assertEqual(read(first, path)['turn_count'], 1)
                        self.assertEqual(advance(first, path, 1), (200, 2))
                        final_bytes = checkpoint.read_bytes()
                        trace_bytes = {file.name: file.read_bytes() for file in traces.glob('*.json')}
                        self.assertEqual(len(trace_bytes), 3)
                        self.assertEqual(advance(second, path, 0), (409, 'archive_cursor_changed'))
                        self.assertEqual(read(second, path)['turn_count'], 2)
                        self.assertEqual(read(second, path + '/export')['turn_count'], 2)
                        self.assertTrue(submit(idle, '/api/sessions/checkpoint', {})['ok'])
                        self.assertEqual(checkpoint.read_bytes(), final_bytes)
                    # The idle worker still cached the first frame when it shut down.
                    self.assertEqual(checkpoint.read_bytes(), final_bytes)
                    self.assertEqual({file.name: file.read_bytes() for file in traces.glob('*.json')}, trace_bytes)
                    final = checkpoint_codec.decode_checkpoint_text(checkpoint.read_text(encoding='utf-8'))
                    self.assertEqual(final['history_commentary']['cursor'], 2)
                    self.assertTrue(read(first, path, method='DELETE')['ok'])
                    self.assertTrue(submit(second, '/api/sessions/checkpoint', {})['ok'])
                    self.assertFalse(checkpoint.exists())
                self.assertFalse(checkpoint.exists(), 'An idle shutdown resurrected a deleted archive')


if __name__ == '__main__':
    unittest.main(verbosity=2)
