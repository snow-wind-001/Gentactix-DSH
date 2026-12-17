"""A desktop build must use the SDK/runtime versions declared for delivery."""
from contextlib import redirect_stderr
import importlib.metadata
from io import StringIO
import json
from pathlib import Path
import re
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent


class BuildDependencyTests(unittest.TestCase):
    def pins(self):
        text = (ROOT / 'requirements-dsh.txt').read_text()
        names = ('deepseek-harness-sdk', 'deepseek-harness-runtime-bin')
        return {name: re.search(r'^' + re.escape(name) + r'==([^\s#]+)', text, re.M)[1]
                for name in names}

    def build(self, versions, *, missing=None, backend_only=True, extra_args=()):
        def version(name):
            if name == missing:
                raise importlib.metadata.PackageNotFoundError(name)
            return versions[name]
        argv = ['build_linux.py', *(['--backend-only'] if backend_only else []), *extra_args]
        # The mock records the freezer's env argument. A failed assertion must
        # not print real credentials inherited from the caller's workstation.
        with patch('importlib.metadata.version', side_effect=version), \
                patch.dict('os.environ', {'PATH': '/usr/bin'}, clear=True), \
                patch.object(sys, 'argv', argv), \
                patch('subprocess.check_output', side_effect=('6.22.3',) if backend_only else ('v22.20.0', '6.22.3')), \
                patch('subprocess.run') as execute:
            self.execute = execute
            runpy.run_path(str(ROOT / 'tools/build_linux.py'), run_name='__main__')
        return execute

    def test_backend_only_freezes_then_validates_the_bundled_reader(self):
        execute = self.build(self.pins())
        self.assertEqual(execute.call_count, 2)
        freezer, reader = execute.call_args_list
        self.assertEqual(freezer.args[0][:3], [sys.executable, '-m', 'PyInstaller'])
        bundle = ROOT / 'dist-backend/gentactix-backend'
        self.assertEqual(reader.args[0], [sys.executable, str(ROOT / 'tools/qa/packaged_history_data.py'),
            str(bundle / '_internal/data'), '--frozen-reader', str(bundle / 'gentactix-backend')])
        self.assertTrue(freezer.kwargs.get('check'))
        self.assertTrue(reader.kwargs.get('check'))

    def test_run_path_uses_bundled_checksums_without_changing_import_path(self):
        original_path = list(sys.path)
        with patch.object(sys, 'path', original_path.copy()), \
                patch.dict(sys.modules, {'appimage_integrity': None}):
            calls = self.build(self.pins())
            self.assertEqual(sys.path, original_path)
        self.assertEqual(calls.call_count, 2)

    def test_linux_distribution_uses_the_same_python_for_packaging(self):
        execute = self.build(self.pins(), backend_only=False)
        self.assertEqual(execute.call_count, 2)
        _, distribution = execute.call_args_list
        self.assertEqual(distribution.args[0], ['npm', 'run', 'dist:linux'])
        self.assertEqual(distribution.kwargs['env']['GENTACTIX_BUILD_PYTHON'], sys.executable)
        self.assertTrue(distribution.kwargs.get('check'))

    def test_isolated_build_validates_its_own_output(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            calls = self.build(self.pins(), extra_args=('--output-root', directory)).call_args_list
        freezer, validation = (call.args[0] for call in calls)
        for flag, folder in (('--distpath', 'dist-backend'), ('--workpath', 'build-backend'),
                             ('--specpath', 'build-backend')):
            self.assertEqual(Path(freezer[freezer.index(flag) + 1]), root / folder)
        bundle = root / 'dist-backend/gentactix-backend'
        self.assertEqual(Path(validation[2]), bundle / '_internal/data')
        self.assertEqual(Path(validation[4]), bundle / 'gentactix-backend')

    def test_isolated_distribution_uses_the_isolated_backend_and_release_paths(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            calls = self.build(self.pins(), backend_only=False, extra_args=('--output-root', directory)).call_args_list
            generated = json.loads((root / 'electron-builder.json').read_text(encoding='utf-8'))
            self.assertEqual(generated['directories']['output'], str(root / 'release'))
            backend = next(entry for entry in generated['extraResources'] if entry['to'] == 'backend')
            self.assertEqual(Path(backend['from']), root / 'dist-backend/gentactix-backend')
        self.assertEqual(len(calls), 5)
        self.assertEqual(calls[1].args[0][4], str(root / 'dist-backend/gentactix-backend/gentactix-backend'))
        self.assertEqual([call.args[0] for call in calls[2:4]], [['npm', 'run', 'typecheck'], ['npm', 'run', 'build']])
        self.assertEqual(calls[-1].args[0][-2:], ['--publish', 'never'])

    def test_isolated_distribution_can_select_only_appimage(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            execute = self.build(self.pins(), backend_only=False, extra_args=(
                '--output-root', directory, '--target', 'AppImage', '--target', 'AppImage',
            ))
        self.assertEqual(execute.call_args.args[0][-4:], ['--linux', 'AppImage', '--publish', 'never'])

    def test_target_selection_rejects_the_normal_release_directory(self):
        message = StringIO()
        with redirect_stderr(message), self.assertRaises(SystemExit) as error:
            self.build(self.pins(), backend_only=False, extra_args=('--target', 'AppImage'))
        self.assertEqual(error.exception.code, 2)
        self.assertIn('requires an isolated --output-root', message.getvalue())
        self.assertEqual(self.execute.call_count, 0)

    def test_other_sdk_is_rejected_before_freezer_or_output_changes(self):
        versions = self.pins()
        versions['deepseek-harness-sdk'] = '0.0.0'
        message = StringIO()
        with redirect_stderr(message), self.assertRaises(SystemExit) as error:
            self.build(versions)
        self.assertEqual(error.exception.code, 2)
        self.assertIn('deepseek-harness-sdk: installed 0.0.0', message.getvalue())
        self.assertEqual(self.execute.call_count, 0)

    def test_missing_runtime_is_rejected_before_freezer(self):
        message = StringIO()
        with redirect_stderr(message), self.assertRaises(SystemExit) as error:
            self.build(self.pins(), missing='deepseek-harness-runtime-bin')
        self.assertEqual(error.exception.code, 2)
        self.assertIn('deepseek-harness-runtime-bin is missing', message.getvalue())
        self.assertEqual(self.execute.call_count, 0)

    def test_land_mask_bundle_excludes_optional_plotting_modules(self):
        execute = self.build(self.pins())
        command = execute.call_args_list[0].args[0]
        self.assertIn('--collect-data', command)
        data_index = command.index('--collect-data')
        self.assertEqual(command[data_index + 1:data_index + 2], ['global_land_mask'])
        self.assertIn('--hidden-import', command)
        self.assertIn('global_land_mask.globe', command)
        self.assertNotIn('global_land_mask.example_plot_globe_map', command)


if __name__ == '__main__':
    unittest.main()
