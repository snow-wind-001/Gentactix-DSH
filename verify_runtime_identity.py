"""Version verification must not turn a working service into an offline one."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend import runtime_identity as identity


class RuntimeIdentityTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / 'backend/a').mkdir(parents=True)
        (self.root / 'gentactix').mkdir()
        self.file = self.root / 'backend/a/version.py'
        self.file.write_bytes(b'source1')
        (self.root / 'backend/a.json').write_bytes(b'{}')
        (self.root / 'backend/.py').write_bytes(b'ignored extensionless dotfile')
        (self.root / 'gentactix/a.yml').write_bytes(b'a')
        (self.root / 'gentactix/tmp.pyc').write_bytes(b'ignored')
        for override in (patch.object(identity, 'ROOT', self.root), patch.object(identity, '_cache', None)):
            override.start()
            self.addCleanup(override.stop)

    def legacy_digest(self):
        digest = hashlib.sha256()
        for folder in ('backend', 'gentactix', 'plugins'):
            for path in sorted((self.root / folder).rglob('*')):
                if path.is_file() and path.suffix in ('.py', '.json', '.yml', '.mjs'):
                    digest.update(str(path.relative_to(self.root)).encode())
                    digest.update(path.read_bytes())
        return digest.hexdigest()[:16]

    def test_warm_and_concurrent_checks_reuse_compatible_digest(self):
        expected = self.legacy_digest()
        with patch.object(identity, 'time_ns', return_value=identity.time_ns() + identity._FRESH_STAT_NS):
            self.assertEqual(identity.source_revision(), expected)
        with patch.object(Path, 'read_bytes', side_effect=AssertionError('warm check read file contents')):
            with ThreadPoolExecutor(max_workers=4) as workers:
                self.assertEqual(list(workers.map(lambda _: identity.source_revision(), range(12))),
                                 [expected] * 12)

    def test_manifest_detects_add_remove_and_same_size_update(self):
        initial = identity.source_revision()
        before = self.file.stat()
        replacement = self.file.with_suffix('.tmp')
        replacement.write_bytes(b'source2')
        os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
        replacement.replace(self.file)
        edited = identity.source_revision()
        self.assertNotEqual(edited, initial)
        self.assertEqual(edited, self.legacy_digest())
        added = self.root / 'gentactix/new.mjs'
        added.write_bytes(b'added')
        self.assertNotEqual(identity.source_revision(), edited)
        added.unlink()
        self.assertEqual(identity.source_revision(), edited)

    def test_concurrent_edit_during_hash_never_publishes_mixed_digest(self):
        read = Path.read_bytes

        def change_while_reading(path):
            data = read(path)
            if path == self.file and data == b'source1':
                self.file.write_bytes(b'new source version')
            return data

        with patch.object(Path, 'read_bytes', change_while_reading):
            digest = identity.source_revision()
        self.assertEqual(digest, self.legacy_digest())

    def test_rapid_same_size_edit_with_identical_timestamps_is_not_cached(self):
        manifest = identity._source_manifest(self.root)
        latest_write = max(max(info[-2:]) for _, info in manifest)
        with patch.object(identity, '_source_manifest', return_value=manifest), \
             patch.object(identity, 'time_ns', return_value=latest_write + 1):
            first = identity.source_revision()
            self.file.write_bytes(b'changed')
            self.assertNotEqual(identity.source_revision(), first)
            self.assertEqual(identity.source_revision(), self.legacy_digest())

    def test_unreadable_source_preserves_loaded_identity_and_recovers(self):
        initial = identity.source_revision()
        with patch.object(identity, 'LOADED_REVISION', initial):
            with patch.object(identity, 'source_revision', side_effect=PermissionError):
                status = identity.status()
                self.assertEqual(status['revision_status'], 'unavailable')
                self.assertEqual(status['loaded_revision'], initial)
                self.assertIsNone(status['disk_revision'])
                self.assertIs(status['restart_required'], True)
            self.assertEqual(identity.status()['revision_status'], 'current')
            self.file.write_bytes(b'changed')
            status = identity.status()
            self.assertEqual(status['revision_status'], 'changed')
            self.assertIs(status['restart_required'], True)
            self.assertEqual(status['loaded_revision'], initial)
            self.assertNotEqual(status['disk_revision'], initial)

    def test_unknown_start_version_cannot_be_verified_after_recovery(self):
        with patch.object(identity, 'LOADED_REVISION', None):
            status = identity.status()
            self.assertEqual(status['revision_status'], 'unavailable')
            self.assertIsNotNone(status['disk_revision'])
            self.assertIs(status['restart_required'], True)


if __name__ == '__main__':
    unittest.main()
