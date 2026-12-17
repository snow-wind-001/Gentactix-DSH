"""Archive restart cleanup never touches live writers or published archives."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import session_store


@unittest.skipIf(session_store.fcntl is None, 'Cross-process archive locks require flock')
class FixedCheckpointStagingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        environment = patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':str(self.root)})
        environment.start()
        self.addCleanup(environment.stop)

    def candidate(self, sid):
        return session_store.fixed_checkpoint_staging(self.root/(sid+'.json'))

    def test_only_unlocked_archive_staging_is_removed(self):
        committed = self.root/('a'*12+'.json')
        committed.write_bytes(b'previous published checkpoint')
        abandoned = self.candidate('a'*12)
        abandoned.write_bytes(b'unpublished candidate')
        initial = self.candidate('b'*12)  # Interrupted before the first publish.
        initial.write_bytes(b'partial write')
        active = self.candidate('c'*12)
        active.write_bytes(b'currently being written by a peer')
        other = self.root/('d'*12+'.tmp')
        other.write_bytes(b'ordinary staging file with no fixed-reader lock')
        link = self.candidate('e'*12)
        link.symlink_to(committed)
        folder = self.candidate('f'*12)
        folder.mkdir()
        abandoned_commentary = self.root / ('a'*12+'.documentary.tmp')
        abandoned_commentary.write_bytes(b'unpublished commentary')
        active_commentary = self.root / ('1'*12+'.documentary.tmp')
        active_commentary.write_bytes(b'commentary being written by a peer')

        with session_store.archive_writer('c'*12), session_store.archive_writer('1'*12):
            session_store.discard_abandoned_archive_staging()
        self.assertFalse(abandoned.exists())
        self.assertFalse(initial.exists())
        self.assertEqual(active.read_bytes(),b'currently being written by a peer')
        self.assertFalse(abandoned_commentary.exists())
        self.assertEqual(active_commentary.read_bytes(),b'commentary being written by a peer')
        self.assertEqual(other.read_bytes(),b'ordinary staging file with no fixed-reader lock')
        self.assertEqual(committed.read_bytes(),b'previous published checkpoint')
        self.assertTrue(link.is_symlink())
        self.assertTrue(folder.is_dir())

        session_store.discard_abandoned_archive_staging()
        self.assertFalse(active.exists())
        self.assertFalse(active_commentary.exists())

    def test_missing_storage_does_not_prevent_startup_or_create_a_directory(self):
        absent = self.root/'missing'
        with patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':str(absent)}):
            session_store.discard_abandoned_archive_staging()
        self.assertFalse(absent.exists())


if __name__=='__main__':
    unittest.main()
