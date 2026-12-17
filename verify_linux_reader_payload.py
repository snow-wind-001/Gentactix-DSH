"""Cross-format verification must reject old or incomplete reader payloads."""
from io import BytesIO
from pathlib import Path
import tarfile
import tempfile
import unittest

from tools.qa.linux_reader_payload import candidate_payload, compare, directory_payload


class LinuxReaderPayloadTests(unittest.TestCase):
    def test_diff_reports_missing_changed_and_unexpected_resources(self):
        entries = {
            'app.asar': b'app',
            'backend/gentactix-backend': b'frozen',
            'backend/_internal/data/archives.json': b'history',
            'backend/_internal/corpus/card.md': b'citation',
        }
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            reference = base / 'resources'
            for name, body in entries.items():
                target = reference / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(body)
            normal = base / 'reader.tar.gz'
            defective = base / 'old.tar.gz'
            old = {**entries, 'app.asar': b'old-app'}
            old.pop('backend/_internal/corpus/card.md')
            old['backend/_internal/data/unexpected.json'] = b'older'
            for path, payload in ((normal, entries), (defective, old)):
                with tarfile.open(path, 'w:gz') as archive:
                    for name, body in {**payload, '../not-a-reader-file': b'ignored'}.items():
                        info = tarfile.TarInfo('GenTactix/resources/' + name)
                        info.size = len(body)
                        archive.addfile(info, BytesIO(body))
            expected = directory_payload(reference)
            self.assertEqual(compare(expected, candidate_payload(normal)), [])
            self.assertEqual(compare(expected, candidate_payload(defective)), [
                'app.asar', 'backend/_internal/corpus/card.md', 'backend/_internal/data/unexpected.json'])


if __name__ == '__main__':
    unittest.main()
