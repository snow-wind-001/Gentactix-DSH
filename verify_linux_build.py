"""The Linux packaging preflight rejects incompatible runtimes before freezing."""
import contextlib
from importlib import metadata
import io
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent
PINS = dict(line.split('==', 1) for line in (ROOT / 'requirements-dsh.txt').read_text().splitlines()
            if line.startswith(('deepseek-harness-sdk==', 'deepseek-harness-runtime-bin==')))


class LinuxBuildTests(unittest.TestCase):
    def preflight(self, *args, node='v22.20.0', sdk=None, freezer_error=None):
        build = ROOT / 'tools/build_linux.py'
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            staging = Path(folder) / 'must-not-be-created'
            argv = [str(build), '--check-environment', '--output-root', str(staging), *args]
            versions = {**PINS, **({'deepseek-harness-sdk': sdk} if sdk else {})}

            def version_check(command, **kwargs):
                if command == ['node', '--version']:
                    return node
                self.assertEqual(command, [sys.executable, '-m', 'PyInstaller', '--version'])
                self.assertNotIn('PYTHONPATH', kwargs['env'])
                self.assertNotIn('ROS_DISTRO', kwargs['env'])
                self.assertEqual(kwargs['env'].get('PYTHONNOUSERSITE'), '1')
                if freezer_error:
                    raise subprocess.CalledProcessError(1, command, output=freezer_error)
                return '6.22.3'

            with (
                patch.object(sys, 'argv', argv), patch.object(subprocess, 'check_output', side_effect=version_check) as runtime,
                patch.dict('os.environ', {'PATH': '/usr/bin', 'PYTHONPATH': '/old-ros', 'ROS_DISTRO': 'test'}, clear=True),
                patch.object(metadata, 'version', side_effect=versions.__getitem__),
                patch.object(subprocess, 'run', side_effect=AssertionError('preflight must not start a build')),
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), self.assertRaises(SystemExit) as stop,
            ):
                runpy.run_path(str(build), run_name='__main__')
            self.assertFalse(staging.exists())
        return stop.exception.code, output.getvalue(), [call.args[0] for call in runtime.call_args_list]

    def test_old_node_is_rejected_before_freezing(self):
        code, output, calls = self.preflight(node='v12.22.9')
        self.assertEqual((code, calls), (2, [['node', '--version']]))
        self.assertIn('needs Node.js 22 or newer in PATH (found v12.22.9)', output)

    def test_supported_node_passes_without_building(self):
        code, output, calls = self.preflight()
        self.assertEqual((code, len(calls)), (0, 2))
        self.assertIn('Required build runtimes are available', output)

    def test_backend_only_does_not_require_node(self):
        code, _, calls = self.preflight('--backend-only', node='v12.22.9')
        self.assertEqual((code, calls), (0, [[sys.executable, '-m', 'PyInstaller', '--version']]))

    def test_incompatible_sdk_is_rejected_before_checking_node(self):
        code, output, calls = self.preflight(sdk='0.2.1rc2')
        self.assertEqual((code, calls), (2, []))
        self.assertIn('deepseek-harness-sdk: installed 0.2.1rc2', output)

    def test_reports_freezer_start_failure_before_creating_artifacts(self):
        code, output, calls = self.preflight('--backend-only', freezer_error="The 'enum34' package is obsolete")
        self.assertEqual((code, len(calls)), (2, 1))
        self.assertIn('PyInstaller cannot start', output)
        self.assertIn("The 'enum34' package is obsolete", output)
        self.assertNotIn('Required build runtimes are available', output)


if __name__ == '__main__':
    unittest.main(verbosity=2)
