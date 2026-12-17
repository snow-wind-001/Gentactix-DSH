"""Native Linux, native Windows and Wine selection must share one host adapter.

Covers auto/native/linux/windows/wine selection, explicit errors, Wine loader
state cleanup, MCP environment/overlay contracts and the H17 wall-clock limit.
Real native/Wine execution and MCP tool calls are exercised separately in QA.
"""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parent
NATIVE_NAME = 'afsim-2.9.0-linux-x86_64'
WINDOWS_NAME = 'afsim-2.9.0-win64'


def write_elf(path, executable=True):
    header = bytearray(64)
    header[:6] = b'\x7fELF\x02\x01'
    struct.pack_into('<H', header, 18, 62)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header)
    path.chmod(0o755 if executable else 0o644)


class AfsimRuntimePlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            'dual_afsim_launch', ROOT / 'tools/afsim/launch.py')
        cls.launch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.launch)
        install_spec = importlib.util.spec_from_file_location(
            'native_runtime_install', ROOT / 'tools/afsim/install_native_runtime.py')
        cls.install = importlib.util.module_from_spec(install_spec)
        install_spec.loader.exec_module(cls.install)

    def runtimes(self, project, *, linux=True, windows=True, executable=True):
        base = project / 'vendor/afsim/local/afsim/runtime'
        native = base / NATIVE_NAME
        win = base / WINDOWS_NAME
        if linux:
            write_elf(native / 'bin/mission', executable=executable)
        if windows:
            binary = win / 'bin/mission.exe'
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_bytes(b'MZ')
        return native, win

    def test_linux_prefers_available_native_binary_without_wine(self):
        with tempfile.TemporaryDirectory(prefix='gentactix native ') as tmp:
            root = Path(tmp)
            native, _ = self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            self.assertEqual(paths['runtime'], native)
            self.assertEqual(paths['runtime_kind'], 'linux')
            self.assertEqual(paths['mode'], 'native-linux')
            self.assertEqual(self.launch.mission_command(paths, ['case with spaces.afsim']),
                             [str(native / 'bin/mission'), 'case with spaces.afsim'])
            value = self.launch.status(paths)
            self.assertEqual(value['mode'], 'native-linux')
            self.assertEqual(value['runtime_kind'], 'linux')
            self.assertTrue(value['available'])

    def test_auto_keeps_wine_compatibility_when_only_windows_is_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, win = self.runtimes(root, linux=False)
            paths = self.launch.layout(root, platform='linux', source={})
            self.assertEqual(paths['runtime'], win)
            self.assertEqual(paths['runtime_kind'], 'windows')
            self.assertEqual(paths['mode'], 'wine-cli')

    def test_auto_falls_back_when_native_binary_is_not_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.runtimes(root, executable=False)
            win = root / 'vendor/afsim/local/afsim/runtime' / WINDOWS_NAME
            paths = self.launch.layout(root, platform='linux', source={})
            self.assertEqual(paths['runtime'], win)
            self.assertEqual(paths['mode'], 'wine-cli')

    def test_windows_selects_its_native_executable_even_if_linux_is_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, win = self.runtimes(root)
            paths = self.launch.layout(root, platform='win32', source={})
            self.assertEqual(paths['runtime'], win)
            self.assertEqual(paths['mode'], 'native-windows')
            self.assertEqual(self.launch.mission_command(paths, ['-h'], platform='win32'),
                             [str(win / 'bin/mission.exe'), '-h'])
            self.assertEqual(self.launch.status(paths, platform='win32')['mode'], 'native-windows')

    def test_explicit_engines_force_the_requested_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native, win = self.runtimes(root)
            for engine in ('linux', 'native'):
                with self.subTest(engine=engine):
                    paths = self.launch.layout(root, platform='linux', engine=engine, source={})
                    self.assertEqual(paths['runtime'], native)
                    self.assertEqual(paths['mode'], 'native-linux')
            for engine in ('wine', 'windows'):
                with self.subTest(engine=engine):
                    paths = self.launch.layout(root, platform='linux', engine=engine, source={})
                    self.assertEqual(paths['runtime'], win)
                    self.assertEqual(paths['mode'], 'wine-cli')
            with self.subTest('env linux'):
                paths = self.launch.layout(root, platform='linux',
                                           source={'GENTACTIX_AFSIM_ENGINE': 'linux'})
                self.assertEqual(paths['runtime'], native)
            with self.subTest('env wine'):
                paths = self.launch.layout(root, platform='linux',
                                           source={'GENTACTIX_AFSIM_ENGINE': 'wine'})
                self.assertEqual(paths['runtime'], win)
            with self.subTest('native on windows'):
                paths = self.launch.layout(root, platform='win32', engine='native', source={})
                self.assertEqual(paths['mode'], 'native-windows')
                self.assertEqual(paths['runtime_kind'], 'windows')

    def test_explicit_wine_keeps_the_existing_runtime_and_proxy_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, win = self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', engine='wine', source={})
            self.assertEqual(self.launch.mission_command(paths, ['-h']),
                             [str(paths['wine']), str(win / 'bin/mission.exe'), '-h'])
            env = self.launch.mcp_env(paths, {}, platform='linux')
            self.assertTrue(Path(env['WINEPREFIX']).is_relative_to(root))
            self.assertEqual(env['GENTACTIX_AFSIM_ENGINE'], 'wine')
            with patch.dict(os.environ, env, clear=True):
                child = self.launch.layout()
            self.assertEqual(child['runtime'], win)
            self.assertEqual(child['mode'], 'wine-cli')
            self.assertEqual(Path(env['AFSIM_MISSION_PATH']), paths['proxy'])

    def test_selected_installation_is_pinned_before_the_default_link_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native, _ = self.runtimes(root)
            original = native.with_name('linux-build-original')
            native.rename(original)
            native.symlink_to(original, target_is_directory=True)
            paths = self.launch.layout(root, platform='linux', source={})
            replacement = native.with_name('linux-build-replacement')
            replacement.mkdir()
            native.unlink()
            native.symlink_to(replacement, target_is_directory=True)
            self.assertEqual(paths['runtime'], original)
            self.assertEqual(self.launch.mission_command(paths, []), [str(original / 'bin/mission')])

    def test_runtime_root_override_selects_kind_from_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native, win = self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', engine='linux', runtime_root=native, source={})
            self.assertEqual(paths['runtime'], native)
            self.assertEqual(paths['mode'], 'native-linux')
            auto_native = self.launch.layout(root, platform='linux', runtime_root=native, source={})
            self.assertEqual(auto_native['runtime_kind'], 'linux')
            auto_win = self.launch.layout(root, platform='linux', runtime_root=win, source={})
            self.assertEqual(auto_win['runtime_kind'], 'windows')
            self.assertEqual(auto_win['mode'], 'wine-cli')
            env_override = self.launch.layout(
                root, platform='linux', source={'GENTACTIX_AFSIM_RUNTIME_ROOT': str(native)})
            self.assertEqual(env_override['runtime'], native)
            self.assertEqual(env_override['mode'], 'native-linux')

    def test_explicit_linux_source_directory_is_not_a_ready_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.runtimes(root, linux=False)
            source = root / 'afsim-source'
            source.mkdir()
            paths = self.launch.layout(root, platform='linux', engine='linux',
                                       runtime_root=source, source={})
            self.assertEqual(paths['runtime'], source)
            value = self.launch.status(paths)
            self.assertFalse(value['available'])
            self.assertFalse(value['verified'])
            self.assertIn(str(source / 'bin/mission'), value['missing'])
            build_shape = root / 'build-shape'
            write_elf(build_shape / 'mission')
            build_paths = self.launch.layout(root, platform='linux', engine='linux',
                                             runtime_root=build_shape, source={})
            build_status = self.launch.status(build_paths)
            self.assertFalse(build_status['available'])
            self.assertIn('构建目录', ' '.join(build_status['errors']))

    def test_gentactix_afsim_root_contract_remains_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native, _ = self.runtimes(root)
            other = root / 'data-project'
            other.mkdir()
            candidate = root / 'vendor/afsim'
            paths = self.launch.layout(other, platform='linux',
                                       source={'GENTACTIX_AFSIM_ROOT': str(candidate)})
            self.assertEqual(paths['runtime'], native)
            self.assertEqual(paths['mode'], 'native-linux')
            direct = self.launch.layout(other, platform='linux',
                                        source={'GENTACTIX_AFSIM_ROOT': str(root / 'vendor/afsim/local/afsim')})
            self.assertEqual(direct['runtime'], native)
            empty = self.launch.layout(other, platform='linux', source={'GENTACTIX_AFSIM_ROOT': ''})
            self.assertEqual(empty['runtime_kind'], 'windows')

    def test_platform_and_selector_errors_are_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            for kwargs in ({'platform': 'linux', 'engine': 'wrong'},
                           {'platform': 'win32', 'engine': 'linux'},
                           {'platform': 'win32', 'engine': 'wine'},
                           {'platform': 'darwin'}):
                with self.subTest(kwargs=kwargs), self.assertRaises((ValueError, RuntimeError)):
                    self.launch.layout(Path(tmp), source={}, **kwargs)

    def test_status_reports_errors_for_non_executable_or_non_elf_native_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native, _ = self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            binary = native / 'bin/mission'
            binary.chmod(0o644)
            status = self.launch.status(paths)
            self.assertFalse(status['available'])
            self.assertIn('执行权限', ' '.join(status['errors']))
            binary.chmod(0o755)
            binary.write_text('not an ELF executable')
            status = self.launch.status(paths)
            self.assertFalse(status['available'])
            self.assertIn('ELF', ' '.join(status['errors']))

    def test_status_contract_unsupported_platform_and_wine_missing_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = self.launch.layout(root, platform='linux', source={})
            keys = {'available', 'verified', 'missing', 'errors', 'mode', 'runtime',
                    'runtime_kind', 'note'}
            self.assertEqual(set(self.launch.status(paths)), keys)
            unsupported = self.launch.status(paths, platform='darwin')
            self.assertEqual(unsupported['mode'], 'unsupported')
            self.assertFalse(unsupported['available'])
            self.assertEqual(unsupported['missing'], [])
            self.assertTrue(unsupported['errors'])
            required = [paths['mission'], paths['mcp'], paths['wine'],
                        paths['prefix'] / 'drive_c/windows/system32/zlib1.dll']
            for path in required:
                path.mkdir(parents=True)
            report = self.launch.status(paths, platform='linux')
            self.assertFalse(report['available'])
            self.assertEqual(set(report['missing']), set(map(str, required)))
            for path in required:
                path.rmdir()
                path.touch()
            report = self.launch.status(paths, platform='linux')
            self.assertTrue(report['available'])
            self.assertEqual(report['mode'], 'wine-cli')
            self.assertEqual(report['runtime_kind'], 'windows')

    def test_native_environment_is_detached_and_removes_wine_loader_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            compat = paths['compat']
            original = {'PATH': os.pathsep.join(['/usr/bin', str(compat / 'usr/bin')]),
                        'HOME': '/keep-home', 'WINEPREFIX': '/old', 'WINEDEBUG': '+all',
                        'WINEDLLPATH': '/old-libs', 'WINEARCH': 'win64',
                        'LD_LIBRARY_PATH': os.pathsep.join([str(compat / 'usr/lib/x86_64-linux-gnu'), '/opt/keep']),
                        'DEEPSEEK_API_KEY': 'test-only', 'DSH_SYSTEM_PROMPT': 'test-only'}
            before = copy.deepcopy(original)
            env = self.launch.execution_env(paths, original, platform='linux')
            self.assertEqual(original, before)
            self.assertEqual(env['HOME'], '/keep-home')
            self.assertFalse(any(key.startswith('WINE') or key.startswith('DSH_') for key in env))
            self.assertNotIn('DEEPSEEK_API_KEY', env)
            self.assertEqual(env['LD_LIBRARY_PATH'].split(os.pathsep)[:4],
                             [str(paths['runtime'] / 'bin'), str(paths['runtime'] / 'lib'),
                              str(paths['runtime'] / 'lib64'), '/opt/keep'])
            self.assertEqual(env['PATH'].split(os.pathsep)[0], str(paths['runtime'] / 'bin'))
            self.assertNotIn(str(compat), env['PATH'])

    def test_wine_environment_still_uses_the_project_local_compatibility_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, win = self.runtimes(root, linux=False)
            paths = self.launch.layout(root, platform='linux', engine='wine', source={})
            env = self.launch.execution_env(paths, {'HOME': '/keep-home', 'PATH': '/usr/bin',
                                                    'DEEPSEEK_API_KEY': 'secret'}, platform='linux')
            self.assertTrue(Path(env['WINEPREFIX']).is_relative_to(root))
            self.assertEqual(env['WINEDEBUG'], '-all')
            self.assertEqual(env['WINEDLLPATH'], str(paths['compat'] / 'usr/lib/x86_64-linux-gnu' / 'wine'))
            self.assertEqual(env['LD_LIBRARY_PATH'].split(os.pathsep),
                             [str(paths['compat'] / 'usr/lib/x86_64-linux-gnu'),
                              str(paths['compat'] / 'usr/lib/x86_64-linux-gnu/wine')])
            self.assertNotIn('DEEPSEEK_API_KEY', env)
            self.assertEqual(self.launch.mission_command(paths, ['-h'])[0], str(paths['wine']))

    def test_native_preparation_never_initializes_a_wine_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            with patch.object(self.launch.subprocess, 'run', side_effect=AssertionError('Wine started')):
                self.launch.prepare_runtime(paths)
            self.assertFalse(paths['prefix'].exists())
            self.assertTrue(self.launch.status(paths)['available'])

    def test_wine_preparation_still_bootstraps_a_project_private_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, win = self.runtimes(root, linux=False)
            paths = self.launch.layout(root, platform='linux', engine='wine', source={})
            compat = paths['compat']
            wine = paths['wine']
            wine.parent.mkdir(parents=True)
            wine.write_text('#!/bin/sh\nexit 0\n')
            wine.chmod(0o755)
            zlib = compat / 'usr/lib/x86_64-linux-gnu/zlib1.dll'
            zlib.parent.mkdir(parents=True)
            zlib.write_bytes(b'zlib fixture')
            target = paths['prefix'] / 'drive_c/windows/system32'
            target.mkdir(parents=True)
            with patch.object(self.launch.subprocess, 'run') as run:
                self.launch.prepare_runtime(paths)
            args, kwargs = run.call_args
            self.assertEqual(args[0], [str(wine), 'wineboot.exe', '-u'])
            self.assertTrue(Path(kwargs['env']['WINEPREFIX']).is_relative_to(root))
            self.assertEqual(kwargs['env']['WINEDLLOVERRIDES'], 'mscoree,mshtml=')
            self.assertEqual(target.joinpath('zlib1.dll').read_bytes(), b'zlib fixture')

    def test_proxy_uses_code_assets_and_explicit_data_root_for_native_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native, _ = self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            self.assertEqual(paths['proxy'], self.launch.PROJECT / 'tools/afsim/mission_proxy.py')
            self.assertEqual(paths['mcp'], self.launch.PROJECT / 'vendor/afsim/afsim-mcp/transport/stdio.py')
            env = self.launch.mcp_env(paths, {}, platform='linux')
            self.assertNotIn('LD_LIBRARY_PATH', env,
                             'Native engine libraries must not be injected into the Python MCP server')
            self.assertEqual(env['GENTACTIX_PROJECT_ROOT'], str(root))
            self.assertEqual(env['GENTACTIX_AFSIM_RUNTIME_ROOT'], str(native))
            self.assertEqual(env['GENTACTIX_AFSIM_ENGINE'], 'linux')
            self.assertEqual(Path(env['AFSIM_ROOT']), native)
            self.assertEqual(Path(env['AFSIM_BIN']), native / 'bin')
            self.assertEqual(Path(env['AFSIM_DEMOS_DIR']), native / 'demos')
            self.assertEqual(Path(env['AFSIM_PROJECT_ROOT']), paths['workspace'])
            self.assertTrue(Path(env['AFSIM_MCP_CONFIG_DIR']).is_relative_to(root))
            self.assertTrue(Path(env['AFSIM_MCP_STATE_DIR']).is_relative_to(root))
            self.assertEqual(Path(env['AFSIM_MISSION_PATH']), paths['proxy'])
            with patch.dict(os.environ, env, clear=True):
                child = self.launch.layout()
            self.assertEqual(child['project'], root)
            self.assertEqual(child['runtime'], native)
            self.assertEqual(child['mode'], 'native-linux')

    def test_prepare_mcp_creates_private_state_without_touching_global_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            env = self.launch.prepare_mcp(paths)
            self.assertTrue(paths['workspace'].is_dir())
            self.assertTrue((paths['state'] / 'config').is_dir())
            self.assertTrue((paths['state'] / 'mcp').is_dir())
            self.assertEqual(env['GENTACTIX_PROJECT_ROOT'], str(root))
            self.assertEqual(env['AFSIM_PROJECT_ROOT'], str(paths['workspace']))
            self.assertFalse((root / 'tools').exists())

    def test_native_run_uses_the_same_timeout_and_process_group_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native, _ = self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            process = Mock()
            process.wait.return_value = 0
            with patch.object(self.launch.subprocess, 'Popen', return_value=process) as spawn:
                self.assertEqual(self.launch.run_mission(['-h'], paths=paths, cwd=root, timeout=9), 0)
            args, kwargs = spawn.call_args
            self.assertEqual(args[0], [str(native / 'bin/mission'), '-h'])
            self.assertTrue(kwargs['start_new_session'])
            self.assertEqual(kwargs['env']['LD_LIBRARY_PATH'].split(os.pathsep)[:3],
                             [str(native / 'bin'), str(native / 'lib'), str(native / 'lib64')])
            process.wait.assert_called_once_with(timeout=9)

    def test_default_timeout_reads_environment_and_kills_native_process_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.runtimes(root)
            paths = self.launch.layout(root, platform='linux', source={})
            process = Mock()
            process.wait.return_value = 0
            with patch.object(self.launch.subprocess, 'Popen', return_value=process), \
                    patch.dict(os.environ, {self.launch.TIMEOUT_ENV: '450'}):
                self.assertEqual(self.launch.run_mission(['-h'], paths=paths, cwd=root), 0)
            process.wait.assert_called_once_with(timeout=450.0)

            process = Mock()
            process.pid = 4242
            process.poll.return_value = None
            process.wait.side_effect = [
                subprocess.TimeoutExpired(['mission'], 0.1),
                subprocess.TimeoutExpired(['mission'], 5),
                0,
            ]
            signals = []
            stderr = io.StringIO()
            with patch.object(self.launch.subprocess, 'Popen', return_value=process), \
                    patch.object(self.launch.signal, 'signal', return_value=None), \
                    patch.object(self.launch.os, 'killpg',
                                 side_effect=lambda pid, sig: signals.append((pid, sig))), \
                    contextlib.redirect_stderr(stderr):
                code = self.launch.run_mission(['-h'], paths=paths, cwd=root, timeout=0.1)
            self.assertEqual(code, 124)
            self.assertEqual(signals, [(4242, signal.SIGTERM), (4242, signal.SIGKILL)])
            self.assertIn('超时', stderr.getvalue())
            self.assertEqual(process.wait.call_count, 3)

    def test_h17_timeout_configuration_and_cli_validation_are_preserved(self):
        self.assertEqual(self.launch.DEFAULT_TIMEOUT_SECONDS, 120.0)
        self.assertEqual(self.launch.MAX_TIMEOUT_SECONDS, 7 * 24 * 3600.0)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(self.launch.TIMEOUT_ENV, None)
            self.assertEqual(self.launch.configured_timeout_seconds(), 120.0)
        for value, expected in (('0.125', 0.125), ('1801', 1801.0), ('604800', 604800.0)):
            with self.subTest(value=value), patch.dict(os.environ, {self.launch.TIMEOUT_ENV: value}):
                self.assertEqual(self.launch.configured_timeout_seconds(), expected)
        for bad in ('', ' ', '-1', '0', 'NaN', 'inf', '604800.01', 'invalid'):
            with self.subTest(bad=bad), patch.dict(os.environ, {self.launch.TIMEOUT_ENV: bad}):
                with self.assertRaises(ValueError):
                    self.launch.configured_timeout_seconds()
        proxy_source = (ROOT / 'tools/afsim/mission_proxy.py').read_text(encoding='utf-8')
        self.assertIn('configured_timeout_seconds', proxy_source)
        self.assertIn('timeout=timeout', proxy_source)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scenario = root / 'scene.afsim'
            scenario.write_text('end_time 1 s\n')
            env = {'GENTACTIX_PROJECT_ROOT': str(root)}
            for value in ('0', '604800.01', 'NaN', 'invalid'):
                with self.subTest(cli=value), patch.dict(os.environ, env, clear=True), \
                        patch.object(sys, 'argv', ['launch.py', '--run', str(scenario), '--timeout', value]), \
                        contextlib.redirect_stderr(io.StringIO()) as stderr:
                    with self.assertRaises(SystemExit) as raised:
                        self.launch.main()
                    self.assertEqual(raised.exception.code, 2)
                    self.assertIn('timeout', stderr.getvalue().lower())
            with patch.dict(os.environ, {**env, 'GENTACTIX_AFSIM_ENGINE': 'bogus'}, clear=True), \
                    patch.object(sys, 'argv', ['launch.py', '--status']), \
                    contextlib.redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit) as raised:
                    self.launch.main()
                self.assertEqual(raised.exception.code, 2)
                self.assertIn('AFSIM 引擎模式', stderr.getvalue())

    def test_sdk_overlay_uses_current_code_and_pins_runtime_from_separate_data_root(self):
        try:
            from backend import harness_engine as h
        except ImportError:
            self.skipTest('requires backend interpreter with deepseek_harness SDK')
        for engine in ('linux', 'wine'):
            with self.subTest(engine=engine), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                native, win = self.runtimes(root)
                private = root / 'sdk-home'
                private.mkdir()
                fake = Mock()
                with patch.dict(os.environ, {'GENTACTIX_PROJECT_ROOT': str(root),
                                            'GENTACTIX_AFSIM_ENGINE': engine,
                                            'GENTACTIX_DSH_PATCHES': '[]'}), \
                     patch.object(h, '_harness', None), patch.object(h, '_LLM_LOAD_ERROR', ''), \
                     patch.object(h, 'NATIVE_RUNTIME', True), patch.object(h, 'AFSIM_RUNTIME_ENABLED', True), \
                     patch.object(h, 'DSH_HOME', str(private)), \
                     patch.object(h, 'DSH_WORKSPACE', str(root / 'sdk-workspace')), \
                     patch.object(h, 'DeepSeekHarness', return_value=fake), \
                     patch.object(h.runtime_bridge, 'launch_env', return_value={}), \
                     patch.object(h.runtime_bridge, 'connect', return_value={}), \
                     patch.object(h, 'RUNTIME_STATUS', {}), patch.object(h.time, 'sleep'):
                    h.get_harness()
                config = json.loads((private / 'gentactix-afsim.patch.json').read_text())[0]['insert'][0]['config']
                self.assertEqual(config['args'], [str(ROOT / 'tools/afsim/launch.py'), '--mcp'])
                self.assertEqual(config['cwd'], str(root))
                self.assertEqual(config['env'], {
                    'GENTACTIX_PROJECT_ROOT': str(root), 'GENTACTIX_AFSIM_ENGINE': engine,
                    'GENTACTIX_AFSIM_RUNTIME_ROOT': str(native if engine == 'linux' else win)})

    def test_install_script_validates_sources_and_targets_without_writing_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'build'
            source.mkdir()
            with self.assertRaises(self.install.InstallError):
                self.install.validate_source(source)
            target = root / 'runtime'
            report = self.install.verify_target(target)
            self.assertFalse(report['passed'])
            self.assertTrue(report['problems'])
            self.assertEqual(self.install.DEFAULT_TARGET.name, NATIVE_NAME)
            self.assertIn('demos', self.install.DATA_DIRS)
            self.assertIn('documentation', self.install.DATA_DIRS)
            self.assertIn('resources', self.install.DATA_DIRS)


if __name__ == '__main__':
    unittest.main()
