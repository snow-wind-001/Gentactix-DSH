"""Require the packaged reader to contain the current archive API and storage code."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from tools.qa.packaged_history_data import READER_MODULES, check_reader_modules


class PackagedHistoryCodeTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.modules = {}
        for module in READER_MODULES:
            path = self.root.joinpath(*module.split('.')).with_suffix('.py')
            path.parent.mkdir(parents=True, exist_ok=True)
            source = 'def read_archive():\n    return "current"\n'
            path.write_text(source, encoding='utf-8')
            self.modules[module] = compile(source, module + '.py', 'exec', dont_inherit=True)
        self.archive = SimpleNamespace(toc=self.modules, extract=self.modules.__getitem__)

    def test_current_reader_payload_matches(self):
        self.assertEqual(check_reader_modules(self.archive, self.root), [])

    def test_current_frontend_cannot_hide_an_old_frozen_archive_api(self):
        self.modules['backend.main'] = compile('def read_archive():\n    return "old"\n',
                                               'backend.main.py', 'exec', dont_inherit=True)
        self.assertEqual(check_reader_modules(self.archive, self.root), ['changed frozen module backend.main'])

    def test_missing_documentary_module_blocks_the_package(self):
        del self.modules['backend.documentary_receipts']
        self.assertEqual(check_reader_modules(self.archive, self.root),
                         ['missing frozen module backend.documentary_receipts'])

    def test_unreadable_module_reports_the_build_environment_requirement(self):
        def extract(module):
            if module == 'backend.session_store':
                raise ValueError('bad marshal data')
            return self.modules[module]

        self.archive.extract = extract
        self.assertEqual(check_reader_modules(self.archive, self.root),
                         ['unreadable frozen module backend.session_store; inspect with the Python environment used to build it'])


if __name__ == '__main__':
    unittest.main()
