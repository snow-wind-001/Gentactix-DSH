"""Keep an active extracted AppImage usable after another instance exits."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest.mock import patch

from tools import install_linux


class DesktopLauncherTests(unittest.TestCase):
    def test_xdg_desktop_directory_honors_spaces_and_localized_folder(self):
        with tempfile.TemporaryDirectory(prefix='gentactix-launcher-') as temporary:
            root = Path(temporary)
            home = root / 'Home folder'
            config = root / 'Config folder'
            config.mkdir()
            custom = config / 'user-dirs.dirs'
            with patch.dict(os.environ, {'HOME': str(home), 'XDG_CONFIG_HOME': str(config)}, clear=True):
                self.assertEqual(install_linux.desktop_directory(), home / 'Desktop')
                custom.write_text('XDG_DESKTOP_DIR="$HOME/课堂桌面 resources"\n', encoding='utf-8')
                self.assertEqual(install_linux.desktop_directory(), home / '课堂桌面 resources')
                custom.write_text('XDG_DESKTOP_DIR="$HOME/"\n', encoding='utf-8')
                self.assertEqual(install_linux.desktop_directory(), home)
                custom.write_text(f'XDG_DESKTOP_DIR="{root / "Other desktop"}"\n', encoding='utf-8')
                self.assertEqual(install_linux.desktop_directory(), root / 'Other desktop')

    def test_desktop_renderer_only_opens_on_its_intended_backend(self):
        qa = Path(__file__).resolve().parent / 'tools/qa/desktop_backend_ownership.cjs'
        result = subprocess.run(['node', str(qa)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_second_launch_does_not_remove_running_instance_resources(self):
        with tempfile.TemporaryDirectory(prefix='gentactix-launcher-') as temporary:
            root = Path(temporary)
            source = root / 'fake.AppImage'
            # Model the observed runtime boundary: extraction is shared, while
            # a second Electron process can exit before the first process does.
            source.write_text(f'#!{sys.executable}\n' + textwrap.dedent('''\
                import os, shutil, sys, time
                from pathlib import Path
                root = Path(os.environ['GTX_LAUNCH_TEST_STATE'])
                payload = root / 'shared-extraction'
                try:
                    if os.environ['GTX_LAUNCH_TEST_ROLE'] == 'first':
                        payload.mkdir(exist_ok=True)
                        (payload / 'battle.json').write_text('available')
                        (root / 'ready').touch()
                        deadline = time.monotonic() + 10
                        while not (root / 'release').exists():
                            if time.monotonic() > deadline:
                                sys.exit(90)
                            time.sleep(.02)
                        sys.exit(0 if (payload / 'battle.json').exists() else 91)
                finally:
                    if os.environ.get('NO_CLEANUP') != '1':
                        shutil.rmtree(payload, ignore_errors=True)
                '''))
            source.chmod(0o755)
            data = root / 'user data'
            desktop = root / 'Desktop'
            with patch.dict(os.environ, {'XDG_DATA_HOME': str(data)}), \
                    patch.object(sys, 'argv', ['install_linux.py', str(source)]), \
                    patch.object(install_linux.shutil, 'which', return_value=None), \
                    patch.object(install_linux.subprocess, 'run',
                                 return_value=subprocess.CompletedProcess([], 0)), \
                    patch.object(install_linux, 'desktop_directory', return_value=desktop), \
                    patch.object(install_linux, 'validate_appimage'), \
                    contextlib.redirect_stdout(io.StringIO()):
                install_linux.main()
            launcher = data / 'GenTactix-DSH/launch.sh'
            env = dict(os.environ, GTX_LAUNCH_TEST_STATE=str(root),
                       GTX_LAUNCH_TEST_ROLE='first')
            env.pop('NO_CLEANUP', None)
            first = subprocess.Popen([str(launcher)], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 5
                while not (root / 'ready').exists():
                    self.assertIsNone(first.poll(), 'First application exited early')
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                second = subprocess.run([str(launcher)],
                                        env=dict(env, GTX_LAUNCH_TEST_ROLE='second'),
                                        capture_output=True, timeout=5)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertTrue((root / 'shared-extraction/battle.json').is_file(),
                                'Second launch removed the active application resources')
            finally:
                (root / 'release').touch()
                first.communicate(timeout=5)
            self.assertEqual(first.returncode, 0,
                             'Running application lost resources after second launch')


if __name__ == '__main__':
    unittest.main()
