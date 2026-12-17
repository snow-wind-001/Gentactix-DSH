"""Exercise new-file publication on Linux, including conflicting writers."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import errno
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from tools.archive_publish_linux import main, publish


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux native save')
class ArchivePublishTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory(prefix='archive-publish-')
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.final = self.root/'课堂备份.json'

    def stage(self, body=b'whole backup', *, flat=False):
        candidate = self.root/f'.gentactix-export-{uuid4()}.tmp'
        if not flat:
            candidate.mkdir(mode=0o700)
            candidate /= 'archive.json'
        candidate.write_bytes(body)
        return candidate

    def test_native_operation_moves_one_complete_inode(self):
        candidate = self.stage()
        before = candidate.stat()
        publish(str(candidate),str(self.final))
        self.assertEqual(self.final.read_bytes(),b'whole backup')
        self.assertEqual(self.final.stat().st_ino,before.st_ino)
        self.assertFalse(candidate.exists())

    def test_compatibility_stage_can_publish_without_a_private_directory(self):
        publish(str(self.stage(flat=True)),str(self.final))
        self.assertEqual(self.final.read_bytes(),b'whole backup')

    def test_existing_file_and_symlink_are_never_overwritten(self):
        candidate = self.stage()
        original = self.root/'teacher backup.json'
        original.write_bytes(b'unrelated')
        for make in (lambda: self.final.write_bytes(b'previous'), lambda: self.final.symlink_to(original)):
            with self.subTest(make=make), self.assertRaises(OSError) as error:
                make()
                try:
                    publish(str(candidate),str(self.final))
                finally:
                    self.assertEqual(self.final.read_bytes(),b'unrelated' if self.final.is_symlink() else b'previous')
                    self.final.unlink()
            self.assertEqual(error.exception.errno,errno.EEXIST)
        self.assertEqual(candidate.read_bytes(),b'whole backup')
        self.assertEqual(original.read_bytes(),b'unrelated')

    def test_only_one_concurrent_writer_claims_a_new_name(self):
        def move(candidate):
            try:
                publish(str(candidate),str(self.final))
                return 0
            except OSError as error:
                return error.errno

        candidates = [self.stage(bytes([n])*1048576) for n in range(4)]
        with ThreadPoolExecutor(4) as pool:
            result = list(pool.map(move,candidates))
        self.assertEqual(sorted(result),[0,errno.EEXIST,errno.EEXIST,errno.EEXIST])
        self.assertEqual(self.final.read_bytes(),bytes([result.index(0)])*1048576)

    def test_linked_stage_and_unrelated_input_are_rejected(self):
        candidate = self.stage()
        prior = self.root/'nondownload.txt'
        candidate.rename(prior)
        candidate.symlink_to(prior)
        for invalid in (prior,candidate):
            with self.subTest(invalid=invalid), self.assertRaises(OSError) as error:
                publish(str(invalid),str(self.final))
            self.assertEqual(error.exception.errno,errno.EINVAL)
        self.assertFalse(self.final.exists())
        self.assertEqual(prior.read_bytes(),b'whole backup')

    def test_unsupported_kernel_does_not_start_a_copy_or_disclose_paths(self):
        candidate = self.stage()
        output = StringIO()
        with patch('tools.archive_publish_linux.ctypes.CDLL',return_value=object()),redirect_stdout(output):
            main([str(candidate),str(self.final)])
        self.assertEqual(json.loads(output.getvalue()),{'error':'ENOSYS'})
        self.assertEqual(candidate.read_bytes(),b'whole backup')
        self.assertFalse(self.final.exists())


if __name__ == '__main__':
    unittest.main()
