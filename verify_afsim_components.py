"""Project-local AFSIM launch contracts; real runtime validation is separate."""
import copy
import importlib.util
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch


def write_elf(path, executable=True):
    header = bytearray(64)
    header[:6] = b'\x7fELF\x02\x01'
    struct.pack_into('<H', header, 18, 62)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header)
    path.chmod(0o755 if executable else 0o644)


class AfsimComponentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('afsim_launch', Path(__file__).parent / 'tools/afsim/launch.py')
        cls.launch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.launch)

    def native_runtime(self, root, *, executable=True):
        runtime = root / 'vendor/afsim/local/afsim/runtime/afsim-2.9.0-linux-x86_64'
        write_elf(runtime / 'bin/mission', executable=executable)
        return runtime

    def windows_runtime(self, root):
        runtime = root / 'vendor/afsim/local/afsim/runtime/afsim-2.9.0-win64'
        mission = runtime / 'bin/mission.exe'
        mission.parent.mkdir(parents=True)
        mission.write_bytes(b'MZ')
        return runtime

    def test_windows_uses_native_runtime_without_wine(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.windows_runtime(Path(tmp))
            layout = self.launch.layout(Path(tmp), platform='win32', source={})
            self.assertEqual(layout['runtime_kind'], 'windows')
            self.assertEqual(layout['mode'], 'native-windows')
            cmd = self.launch.mission_command(layout, ['-h'], platform='win32')
            self.assertEqual(cmd, [str(layout['mission']), '-h'])

    def test_linux_auto_prefers_the_native_runtime_without_wine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = self.native_runtime(root)
            self.windows_runtime(root)
            layout = self.launch.layout(root, platform='linux', source={})
            self.assertEqual(layout['runtime'], native)
            self.assertEqual(layout['runtime_kind'], 'linux')
            self.assertEqual(layout['mode'], 'native-linux')
            cmd = self.launch.mission_command(layout, ['case.afsim'], platform='linux')
            self.assertEqual(cmd, [str(native / 'bin/mission'), 'case.afsim'])
            self.assertEqual(self.launch.status(layout)['mode'], 'native-linux')

    def test_linux_auto_falls_back_to_wine_when_native_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            win = self.windows_runtime(root)
            layout = self.launch.layout(root, platform='linux', source={})
            self.assertEqual(layout['runtime'], win)
            self.assertEqual(layout['runtime_kind'], 'windows')
            self.assertEqual(layout['mode'], 'wine-cli')
            cmd = self.launch.mission_command(layout, ['case.afsim'], platform='linux')
            self.assertEqual(cmd, [str(layout['wine']), str(win / 'bin/mission.exe'), 'case.afsim'])
            self.assertTrue(all(Path(cmd[i]).is_relative_to(root) for i in (0, 1)))

    def test_linux_auto_ignores_a_non_executable_native_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.native_runtime(root, executable=False)
            win = self.windows_runtime(root)
            layout = self.launch.layout(root, platform='linux', source={})
            self.assertEqual(layout['runtime'], win)
            self.assertEqual(layout['mode'], 'wine-cli')

    def test_explicit_linux_and_wine_engines_select_the_requested_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = self.native_runtime(root)
            win = self.windows_runtime(root)
            for engine in ('linux', 'native'):
                with self.subTest(engine=engine):
                    layout = self.launch.layout(root, platform='linux', engine=engine, source={})
                    self.assertEqual(layout['runtime'], native)
                    self.assertEqual(layout['mode'], 'native-linux')
            for engine in ('wine', 'windows'):
                with self.subTest(engine=engine):
                    layout = self.launch.layout(root, platform='linux', engine=engine, source={})
                    self.assertEqual(layout['runtime'], win)
                    self.assertEqual(layout['mode'], 'wine-cli')
                    self.assertEqual(self.launch.mission_command(layout, ['-h'])[:2],
                                     [str(layout['wine']), str(win / 'bin/mission.exe')])
            env = self.launch.layout(root, platform='linux', source={'GENTACTIX_AFSIM_ENGINE': 'wine'})
            self.assertEqual((env['mode'], env['runtime']), ('wine-cli', win))

    def test_environment_is_detached_and_stores_state_inside_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = {'PATH': '/usr/bin', 'HOME': '/preserve-me', 'DEEPSEEK_API_KEY': 'private', 'DSH_SYSTEM_PROMPT': 'private'}
            before = copy.deepcopy(original)
            self.windows_runtime(Path(tmp))
            layout = self.launch.layout(Path(tmp), platform='linux', source={})
            env = self.launch.execution_env(layout, original, platform='linux')
            self.assertEqual(original, before)
            self.assertEqual(env['HOME'], '/preserve-me')
            self.assertNotIn('DEEPSEEK_API_KEY', env)
            self.assertNotIn('DSH_SYSTEM_PROMPT', env)
            self.assertTrue(Path(env['WINEPREFIX']).is_relative_to(Path(tmp)))
            self.assertEqual(env['WINEDEBUG'], '-all')
            self.assertEqual(env['WINEARCH'], 'win64')
            self.assertTrue(Path(env['WINEDLLPATH']).is_relative_to(Path(tmp)))

    def test_native_environment_removes_wine_loader_state_and_prepends_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = self.native_runtime(root)
            layout = self.launch.layout(root, platform='linux', source={})
            compat = layout['compat']
            original = {'PATH': os.pathsep.join(['/usr/bin', str(compat / 'usr/bin')]),
                        'HOME': '/preserve-me', 'WINEPREFIX': '/old', 'WINEDEBUG': '+all',
                        'WINEDLLPATH': '/old-libs', 'WINEARCH': 'win32',
                        'LD_LIBRARY_PATH': os.pathsep.join([str(compat / 'usr/lib/x86_64-linux-gnu'), '/opt/keep']),
                        'DEEPSEEK_API_KEY': 'private', 'DSH_SYSTEM_PROMPT': 'private'}
            before = copy.deepcopy(original)
            env = self.launch.execution_env(layout, original, platform='linux')
            self.assertEqual(original, before)
            self.assertEqual(env['HOME'], '/preserve-me')
            self.assertFalse(any(key.startswith('WINE') for key in env))
            self.assertFalse(any(key.startswith('DSH_') for key in env))
            self.assertNotIn('DEEPSEEK_API_KEY', env)
            paths = env['LD_LIBRARY_PATH'].split(os.pathsep)
            self.assertEqual(paths[:3], [str(native / 'bin'), str(native / 'lib'), str(native / 'lib64')])
            self.assertEqual(paths[3:], ['/opt/keep'])
            self.assertEqual(env['PATH'].split(os.pathsep)[0], str(native / 'bin'))
            self.assertNotIn(str(compat), env['PATH'])

    def test_mcp_uses_existing_upstream_transport_and_separate_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.windows_runtime(root)
            layout = self.launch.layout(root, platform='linux', source={})
            env = self.launch.mcp_env(layout, {}, platform='linux')
            self.assertEqual(Path(env['AFSIM_ROOT']), layout['runtime'])
            self.assertEqual(Path(env['AFSIM_BIN']), layout['runtime'] / 'bin')
            self.assertEqual(Path(env['AFSIM_DEMOS_DIR']), layout['runtime'] / 'demos')
            self.assertEqual(Path(env['AFSIM_PROJECT_ROOT']), layout['workspace'])
            self.assertTrue(Path(env['AFSIM_MCP_CONFIG_DIR']).is_relative_to(Path(tmp)))
            self.assertTrue(Path(env['AFSIM_MCP_STATE_DIR']).is_relative_to(Path(tmp)))
            self.assertEqual(Path(env['AFSIM_MISSION_PATH']), layout['proxy'])
            self.assertEqual(env['GENTACTIX_PROJECT_ROOT'], str(root))
            self.assertEqual(env['GENTACTIX_AFSIM_RUNTIME_ROOT'], str(layout['runtime']))
            self.assertEqual(env['GENTACTIX_AFSIM_ENGINE'], 'wine')

    def test_native_mcp_env_pins_runtime_without_injecting_engine_libraries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = self.native_runtime(root)
            layout = self.launch.layout(root, platform='linux', source={})
            env = self.launch.mcp_env(layout, {'LD_LIBRARY_PATH': os.pathsep.join(
                [str(layout['compat'] / 'usr/lib'), '/opt/keep'])}, platform='linux')
            self.assertEqual(env.get('LD_LIBRARY_PATH'), '/opt/keep')
            self.assertEqual(env['GENTACTIX_AFSIM_ENGINE'], 'linux')
            self.assertEqual(env['GENTACTIX_AFSIM_RUNTIME_ROOT'], str(native))
            self.assertEqual(env['GENTACTIX_PROJECT_ROOT'], str(root))
            self.assertEqual(Path(env['AFSIM_MISSION_PATH']), layout['proxy'])
            self.assertEqual(env['PATH'].split(os.pathsep)[0], str(native / 'bin'))
            with patch.dict(os.environ, env, clear=True):
                child = self.launch.layout()
            self.assertEqual(child['runtime'], native)
            self.assertEqual(child['mode'], 'native-linux')

    def test_missing_runtime_is_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            value = self.launch.status(self.launch.layout(Path(tmp), platform='win32', source={}), platform='win32')
            self.assertFalse(value['available'])
            self.assertIn('mission.exe', value['missing'][0])
            self.assertEqual(value['errors'], [])
            self.assertEqual(value['runtime_kind'], 'windows')

    def test_upstream_sources_have_license_and_pinned_commit(self):
        import json
        root = Path(__file__).parent / 'vendor/afsim'
        lock = json.loads((root / 'dependencies.lock.json').read_text())
        for component in lock['components']:
            if component.get('license') == 'MIT':
                self.assertEqual(len(component['commit']), 40)
                self.assertTrue((root / component['license_file']).is_file())


if __name__ == '__main__':
    unittest.main()
