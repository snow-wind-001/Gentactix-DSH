"""Check import preview and confirmation in two independent local reader processes."""
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.error import HTTPError
from unittest.mock import patch
from uuid import uuid4

from verify_documentary_concurrency import BATTLE, VERSION, backend, fcntl, read, submit

IMPORT = '/api/sessions/import'


class ArchiveDirectoryTests(unittest.TestCase):
    def test_without_posix_locks_only_first_use_initialises_storage(self):
        from backend import session_store
        with TemporaryDirectory() as folder, patch.object(session_store,'fcntl',None):
            parent = Path(folder)/'library'
            sid = 'f'*12
            with patch.object(session_store,'directory',return_value=parent):
                with session_store.archive_writer(sid,create=True):
                    self.assertTrue(parent.is_dir())
                    parent.rmdir()
                    with self.assertRaises(FileNotFoundError):
                        session_store.save({'id':sid,'history_source_only':False})
                with self.assertRaises(session_store.ArchiveLockUnavailable):
                    with session_store.archive_writer(sid):
                        self.fail('A disconnected library must not be recreated')
                self.assertFalse(parent.exists())


def seed(origin, fixed):
    sid = submit(origin, '/api/sessions', {
        'scenario': '公开文书校对', 'battle': BATTLE, 'product_mode': 'analysis',
        'simulation_mode': 'replay', 'historical_source_version': VERSION,
        'history_source_only': fixed})['session_id']
    path = '/api/sessions/' + sid
    submit(origin, path + '/init', {})
    submit(origin, path + '/next', {'expected_turn': 0})
    return sid, path


@unittest.skipIf(fcntl is None, 'requires shared POSIX archive locks')
class ImportPeerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.root = Path(stack.enter_context(TemporaryDirectory()))
        cls.first = stack.enter_context(backend(cls.root, 'first'))
        cls.peer = stack.enter_context(backend(cls.root, 'peer'))

    def removed(self, fixed):
        sid, path = seed(self.first, fixed)
        old = read(self.peer, path)['archive_identity']
        package = read(self.first, path+'/export?compact=true')
        self.assertTrue(read(self.peer, path, method='DELETE')['ok'])
        return sid, path, old, {'document_json':json.dumps(package, ensure_ascii=False)}

    def test_preview_after_peer_delete_keeps_disk_untouched(self):
        for fixed in (False,True):
            with self.subTest(fixed=fixed):
                sid, path, old, data = self.removed(fixed)
                file = self.root/'session_dir'/(sid+'.json')
                self.assertFalse(file.exists())
                preview = submit(self.first, IMPORT+'/preview', {**data,'preview_request_id':uuid4().hex})
                self.assertFalse(file.exists())
                self.assertFalse(preview['conflict'])
                self.assertFalse(preview['disk_only_conflict'])
                request = uuid4().hex
                data.update(import_request_id=request,
                            expected_preview_fingerprints=preview['preview_binding']['file_fingerprints'])
                receipt = submit(self.first, IMPORT, data)
                self.assertNotEqual(receipt['archive_identity']['instance'], old['instance'])
                saved = file.read_bytes()
                self.assertEqual(submit(self.first, IMPORT, data), receipt)
                self.assertEqual(read(self.peer, IMPORT+'/receipts/'+sid+'/'+request)['receipt'], receipt)
                self.assertEqual(saved, file.read_bytes())

    def test_confirmation_without_request_id_after_peer_delete(self):
        for fixed in (False,True):
            with self.subTest(fixed=fixed):
                sid, path, old, data = self.removed(fixed)
                receipt = submit(self.first, IMPORT, data)
                self.assertEqual(receipt['session_id'], sid)
                self.assertNotEqual(receipt['archive_identity']['instance'], old['instance'])
                self.assertEqual(read(self.peer, path)['turn_count'], 1)

    def test_peer_reimport_between_preview_and_confirm_never_overwrites(self):
        sid, path, old, data = self.removed(False)
        self.assertFalse(submit(self.first, IMPORT+'/preview', data)['conflict'])
        receipt = submit(self.peer, IMPORT, {**data,'import_request_id':uuid4().hex})
        file = self.root/'session_dir'/(sid+'.json')
        saved = file.read_bytes()
        with self.assertRaises(HTTPError) as error:
            submit(self.first, IMPORT, {**data,'import_request_id':uuid4().hex})
        self.assertEqual(error.exception.status,409)
        self.assertEqual(json.load(error.exception)['detail']['code'],'import_target_exists')
        self.assertTrue(submit(self.first, IMPORT+'/preview', data)['conflict'])
        self.assertEqual(file.read_bytes(), saved)
        self.assertEqual(read(self.first, path)['archive_identity'],receipt['archive_identity'])

    def test_missing_library_not_misreported_as_deleted_or_occupied(self):
        sid, path, old, data = self.removed(False)
        folder = self.root/'session_dir'
        held = self.root/'temporarily-offline'
        folder.rename(held)
        try:
            with self.assertRaises(HTTPError) as error:
                submit(self.first, IMPORT+'/preview',data)
            self.assertEqual(error.exception.status,503)
            self.assertFalse(folder.exists())
        finally:
            held.rename(folder)
        self.assertFalse(submit(self.first, IMPORT+'/preview',data)['conflict'])

    def test_dangling_checkpoint_still_blocks_preview(self):
        sid, path, old, data = self.removed(True)
        file = self.root/'session_dir'/(sid+'.json')
        file.symlink_to('missing-file')
        try:
            preview = submit(self.peer, IMPORT+'/preview', data)
            self.assertTrue(preview['conflict'] and preview['disk_only_conflict'])
            self.assertTrue(file.is_symlink())
        finally:
            file.unlink()

    def test_confirm_cannot_recreate_disconnected_library_after_preview(self):
        # Keep a separate backend so a failing implementation cannot affect
        # another case by publishing into a new directory.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with backend(root, 'owner') as owner:
                seed(owner, True)
                sid, path = seed(owner, False)
                data = {'document_json':json.dumps(read(owner,path+'/export?compact=true')),
                        'import_request_id':uuid4().hex}
                self.assertTrue(read(owner,path,method='DELETE')['ok'])
                self.assertFalse(submit(owner,IMPORT+'/preview',data)['conflict'])
                directory = root/'session_dir'
                held = root/'disconnected'
                directory.rename(held)
                try:
                    with self.assertRaises(HTTPError) as err:
                        submit(owner,IMPORT,data)
                    self.assertIn(err.exception.status,(502,503))
                    self.assertFalse(directory.exists())
                finally:
                    if directory.exists():
                        directory.rename(root/'unexpected-copy')
                    held.rename(directory)
                self.assertEqual(submit(owner,IMPORT,data)['session_id'],sid)
                self.assertTrue((directory/(sid+'.json')).is_file())

    def test_shutdown_during_outage_preserves_original_checkpoint(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with backend(root, 'offline') as owner:
                sid, path = seed(owner, False)
                directory = root/'session_dir'
                held = root/'offline-library'
                original = (directory/(sid+'.json')).read_bytes()
                directory.rename(held)
                with self.assertRaises(HTTPError) as err:
                    submit(owner,'/api/sessions/checkpoint',{})
                self.assertEqual(err.exception.status,503)
            self.assertFalse(directory.exists())
            self.assertNotIn('Traceback', (root/'offline.log').read_text())
            self.assertEqual((held/(sid+'.json')).read_bytes(),original)
            held.rename(directory)
            with backend(root, 'reopened') as fresh:
                self.assertEqual(read(fresh,path)['turn_count'],1)

    def test_numeric_id_is_a_file_error_and_not_an_internal_error(self):
        sid, path = seed(self.first,False)
        document = read(self.first,path+'/export')
        document['session']['id'] = 123456789012
        for suffix in ('/preview',''):
            with self.subTest(suffix=suffix):
                with self.assertRaises(HTTPError) as error:
                    submit(self.first,IMPORT+suffix,{'document_json':json.dumps(document)})
                self.assertEqual(error.exception.status,422)
        self.assertFalse((self.root/'session_dir/123456789012.json').exists())
