#!/usr/bin/env python3
"""Project-local launch support. MCP itself remains the vendored upstream server."""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[2]

DEFAULT_TIMEOUT_SECONDS = 120.0
MAX_TIMEOUT_SECONDS = 7 * 24 * 3600.0
TIMEOUT_ENV = 'GENTACTIX_AFSIM_TIMEOUT_SECONDS'
ENGINE_ENV = 'GENTACTIX_AFSIM_ENGINE'
RUNTIME_ROOT_ENV = 'GENTACTIX_AFSIM_RUNTIME_ROOT'
ENGINE_CHOICES = ('auto', 'native', 'linux', 'windows', 'wine')
RUNTIME_DIRS = {'linux': 'runtime/afsim-2.9.0-linux-x86_64',
                'windows': 'runtime/afsim-2.9.0-win64'}


def _runtime_kind_from_override(override):
    """A pinned runtime root decides its platform from what it actually contains."""
    mission = Path(override) / 'bin/mission'
    mission_exe = Path(override) / 'bin/mission.exe'
    if mission.is_file() and os.access(mission, os.X_OK):
        return 'linux'
    if mission_exe.is_file():
        return 'windows'
    if mission.exists():
        # Present but not executable: keep the pinned target so status reports it.
        return 'linux'
    if mission_exe.exists():
        return 'windows'
    return 'linux'


def layout(project=None, *, platform=None, engine=None, runtime_root=None, source=None):
    """Select one runtime without mutating the parent environment or old state."""
    env = os.environ if source is None else source
    platform = platform or sys.platform
    if platform not in ('linux', 'win32'):
        raise RuntimeError('AFSIM 启动器仅支持 Linux 与 Windows')
    project = Path(project if project is not None else env.get('GENTACTIX_PROJECT_ROOT', PROJECT)).resolve()
    code = Path(getattr(sys, '_MEIPASS', PROJECT))
    vendor = project / 'vendor/afsim'
    configured = env.get('GENTACTIX_AFSIM_ROOT')
    if configured:
        candidate = Path(configured).expanduser().resolve()
        if (candidate / 'local/afsim').is_dir():
            local = candidate / 'local/afsim'
        elif (candidate / 'runtime').is_dir():
            local = candidate
        else:
            local = candidate / 'local/afsim'
    else:
        local = vendor / 'local/afsim'
    requested = engine or env.get(ENGINE_ENV, 'auto')
    if requested not in ENGINE_CHOICES:
        raise ValueError('AFSIM 引擎模式须为 auto、native、linux、windows 或 wine')
    if requested == 'linux' and platform != 'linux':
        raise RuntimeError('Linux AFSIM 不能在 Windows 中直接运行')
    if requested == 'wine' and platform != 'linux':
        raise RuntimeError('Wine 兼容模式仅适用于 Linux；Windows 请使用原生运行包')
    roots = {kind: local / relative for kind, relative in RUNTIME_DIRS.items()}
    # The public repository and desktop packages ship the native Linux runtime
    # directly under vendor/afsim/runtime. An explicitly installed local runtime
    # in vendor/afsim/local still wins when both are present.
    bundled_candidates = [vendor / 'runtime']
    for kind, relative in RUNTIME_DIRS.items():
        if roots[kind].is_dir():
            continue
        for bundled in bundled_candidates:
            candidate_runtime = bundled / Path(relative).name
            if candidate_runtime.is_dir():
                roots[kind] = candidate_runtime
                break
    override = runtime_root or env.get(RUNTIME_ROOT_ENV)
    if requested in ('linux', 'native'):
        kind = 'linux' if platform == 'linux' else 'windows'
    elif requested in ('windows', 'wine') or platform == 'win32':
        kind = 'windows'
    elif override:
        kind = _runtime_kind_from_override(override)
    else:
        native_mission = roots['linux'] / 'bin/mission'
        kind = ('linux' if native_mission.is_file() and os.access(native_mission, os.X_OK)
                else 'windows')
    runtime = (Path(override).expanduser() if override else roots[kind]).resolve()
    mode = ('native-linux' if kind == 'linux' else
            'native-windows' if platform == 'win32' else 'wine-cli')
    # Code assets (proxy/upstream MCP) live in the installation; the project
    # argument may be a separate data root (GENTACTIX_AFSIM_ROOT / runtime root).
    data_root = (getattr(sys, '_MEIPASS', None) is not None or bool(configured) or bool(override)
                 or requested != 'auto' or (project / 'vendor/afsim/local/afsim').is_dir())
    mcp_root = code if data_root else project
    return {'project': project, 'vendor': vendor, 'local': local, 'runtime': runtime,
            'mission': runtime / ('bin/mission' if kind == 'linux' else 'bin/mission.exe'),
            'runtime_kind': kind, 'mode': mode, 'engine': requested,
            'compat': local / 'compat',
            'wine': local / 'compat/usr/lib/wine/wine64',
            'prefix': local / 'wineprefix', 'state': local / 'state',
            'workspace': local / 'workspace',
            'proxy': code / 'tools/afsim/mission_proxy.py',
            'mcp': mcp_root / 'vendor/afsim/afsim-mcp/transport/stdio.py'}


def mission_command(paths, arguments, platform=None):
    platform = platform or sys.platform
    native = [str(paths['mission']), *map(str, arguments)]
    if paths.get('runtime_kind', 'windows') == 'linux':
        if platform != 'linux':
            raise RuntimeError('Linux AFSIM 可执行文件不能在其他平台直接运行')
        return native
    if platform == 'win32':
        return native
    if platform == 'linux':
        return [str(paths['wine']), *native]
    raise RuntimeError('AFSIM 启动器仅支持 Linux 原生、Windows 原生或 Linux/Wine')


def _native_inherited_paths(value, paths):
    """Do not reuse this project's Wine loader paths for an ELF process."""
    compat = str(paths['compat'])
    return [p for p in value.split(os.pathsep)
            if p and not (p == compat or p.startswith(compat + os.sep))]


def execution_env(paths, source=None, platform=None):
    env = dict(os.environ if source is None else source)
    for name in list(env):
        if name.startswith('DSH_') or name in ('DEEPSEEK_API_KEY', 'OPENAI_API_KEY', 'GENTACTIX_LLM_API_KEY'):
            env.pop(name)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    platform = platform or sys.platform
    if platform == 'linux' and paths.get('runtime_kind') == 'linux':
        for name in list(env):
            if name.startswith('WINE'):
                env.pop(name)
        libraries = [str(paths['runtime'] / part) for part in ('bin', 'lib', 'lib64')]
        env['LD_LIBRARY_PATH'] = os.pathsep.join(
            libraries + _native_inherited_paths(env.get('LD_LIBRARY_PATH', ''), paths))
        env['PATH'] = os.pathsep.join(
            [str(paths['runtime'] / 'bin')] + _native_inherited_paths(env.get('PATH', ''), paths))
    elif platform == 'linux':
        compat = paths['compat']
        lib = compat / 'usr/lib/x86_64-linux-gnu'
        env.update(WINEPREFIX=str(paths['prefix']), WINEARCH='win64', WINEDEBUG='-all',
                   WINEDLLPATH=str(lib / 'wine'),
                   LD_LIBRARY_PATH=os.pathsep.join([str(lib), str(lib / 'wine')]),
                   PATH=os.pathsep.join([str(compat / 'usr/lib/wine'), str(compat / 'usr/bin'),
                                         env.get('PATH', '')]))
    return env


def mcp_env(paths, source=None, platform=None):
    env = execution_env(paths, source, platform)
    platform = platform or sys.platform
    if platform == 'linux' and paths.get('runtime_kind') == 'linux':
        # The Python MCP server must not load AFSIM's runtime shared objects;
        # only mission_proxy -> run_mission gets the native library path.
        inherited = os.environ if source is None else source
        libraries = _native_inherited_paths(inherited.get('LD_LIBRARY_PATH', ''), paths)
        if libraries:
            env['LD_LIBRARY_PATH'] = os.pathsep.join(libraries)
        else:
            env.pop('LD_LIBRARY_PATH', None)
    env.update(GENTACTIX_PROJECT_ROOT=str(paths['project']),
               GENTACTIX_AFSIM_RUNTIME_ROOT=str(paths['runtime']),
               GENTACTIX_AFSIM_ENGINE=('linux' if paths.get('runtime_kind') == 'linux' else
                                       'windows' if platform == 'win32' else 'wine'))
    env.update(AFSIM_ROOT=str(paths['runtime']), AFSIM_BIN=str(paths['runtime'] / 'bin'),
               AFSIM_DEMOS_DIR=str(paths['runtime'] / 'demos'),
               AFSIM_PROJECT_ROOT=str(paths['workspace']),
               AFSIM_MCP_CONFIG_DIR=str(paths['state'] / 'config'),
               AFSIM_MCP_STATE_DIR=str(paths['state'] / 'mcp'),
               AFSIM_MISSION_PATH=str(paths['mission'] if platform == 'win32' else paths['proxy']))
    return env


def status(paths=None, platform=None):
    platform = platform or sys.platform
    if platform not in ('win32', 'linux'):
        note = '此系统不在本地运行包支持范围内。'
        return {'available': False, 'verified': False, 'missing': [], 'errors': [note],
                'mode': 'unsupported', 'runtime': '', 'runtime_kind': '',
                'note': note}
    paths = paths or layout()
    required = [paths['mission'], paths['mcp']]
    native_linux = platform == 'linux' and paths.get('runtime_kind') == 'linux'
    if platform == 'linux' and not native_linux:
        required += [paths['wine'], paths['prefix'] / 'drive_c/windows/system32/zlib1.dll']
    missing = [str(path) for path in required if not path.is_file()]
    errors = []
    if native_linux and not paths['mission'].is_file() and (paths['runtime'] / 'mission').is_file():
        errors.append('该目录是构建目录（mission 位于根目录），不能直接作为运行包；'
                      '请运行 tools/afsim/install_native_runtime.py 组装到 bin/mission')
    if native_linux and paths['mission'].is_file():
        if not os.access(paths['mission'], os.X_OK):
            errors.append('Linux mission 文件没有执行权限')
        try:
            with paths['mission'].open('rb') as stream:
                header = stream.read(20)
            if len(header) != 20 or header[:6] != b'\x7fELF\x02\x01' or header[18:20] != b'>\x00':
                errors.append('Linux mission 须为 x86_64 ELF 可执行文件；源码目录不能直接作为运行包')
        except OSError:
            errors.append('Linux mission 文件不可读')
    return {'available': not missing and not errors, 'verified': False, 'missing': missing,
            'errors': errors,
            'mode': ('native-linux' if native_linux else
                     'native-windows' if platform == 'win32' else 'wine-cli'),
            'runtime': str(paths['runtime']),
            'runtime_kind': paths.get('runtime_kind', 'windows'),
            'note': '文件存在仅代表已配置；实际执行须检查退出码、版本和结果证据。'}


def prepare_mcp(paths=None):
    """Prepare only this project's state paths; never changes the global MCP config."""
    paths = paths or layout()
    for directory in (paths['workspace'], paths['state'] / 'config', paths['state'] / 'mcp'):
        directory.mkdir(parents=True, exist_ok=True)
    env = mcp_env(paths)
    if getattr(sys, 'frozen', False) and sys.platform == 'linux':
        import shlex
        proxy = paths['state'] / 'mission-proxy'
        proxy.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) + ' --afsim-mission-proxy "$@"\n')
        proxy.chmod(0o700)
        env['AFSIM_MISSION_PATH'] = str(proxy)
    return env


def prepare_runtime(paths=None):
    """Recreate a project-owned Wine prefix for a Wine runtime; native needs nothing."""
    paths = paths or layout()
    if sys.platform == 'win32' or paths.get('runtime_kind') == 'linux':
        return
    import shutil
    target = paths['prefix'] / 'drive_c/windows/system32/zlib1.dll'
    if target.is_file():
        return
    env = execution_env(paths)
    env['WINEDLLOVERRIDES'] = 'mscoree,mshtml='
    subprocess.run([str(paths['wine']), 'wineboot.exe', '-u'], env=env, cwd=paths['local'], timeout=90, check=True)
    source = next((p for p in paths['compat'].rglob('zlib1.dll') if 'x86_64' in str(p)), None)
    if source is None or not target.parent.is_dir():
        raise RuntimeError('项目内Wine兼容层或zlib组件不完整')
    shutil.copy2(source, target)


def _validated_timeout(raw, name):
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{name}必须是有限正数') from exc
    if isinstance(raw, bool) or not math.isfinite(value) or not 0 < value <= MAX_TIMEOUT_SECONDS:
        raise ValueError(f'{name}必须在0与{int(MAX_TIMEOUT_SECONDS)}秒之间')
    return value


def configured_timeout_seconds(default=DEFAULT_TIMEOUT_SECONDS):
    return _validated_timeout(os.environ.get(TIMEOUT_ENV, default), TIMEOUT_ENV)


def run_mission(arguments, *, paths=None, cwd=None, timeout=None):
    timeout = configured_timeout_seconds() if timeout is None else _validated_timeout(timeout, 'timeout')
    paths = paths or layout()
    checked = status(paths)
    if not checked['available']:
        raise RuntimeError('AFSIM 本地组件缺失或不可执行：' +
                           ', '.join(checked['missing'] + checked['errors']))
    working = Path(cwd or Path.cwd()).resolve()
    process = subprocess.Popen(mission_command(paths, arguments), cwd=working,
        env=execution_env(paths), start_new_session=sys.platform != 'win32')

    def terminate(*_args):
        if process.poll() is None:
            if sys.platform == 'win32':
                process.terminate()
            else:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if sys.platform == 'win32':
                process.kill()
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.wait()

    previous = signal.signal(signal.SIGTERM, lambda *_args: (terminate(), sys.exit(143)))
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        terminate()
        print('AFSIM 命令行运行超时；本次运行未被标记为成功。', file=sys.stderr)
        return 124
    except KeyboardInterrupt:
        terminate()
        return 130
    finally:
        signal.signal(signal.SIGTERM, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--status', action='store_true')
    parser.add_argument('--mcp', action='store_true')
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--run', type=Path)
    parser.add_argument('--timeout', type=float, help=f'运行秒数上限，未指定时读取 {TIMEOUT_ENV}')
    parser.add_argument('--engine', choices=ENGINE_CHOICES,
                        help='auto（Linux 优先原生，回退 Wine）、native、linux、windows、wine')
    parser.add_argument('--runtime-root', type=Path, help='覆盖选定的 AFSIM 运行包目录')
    args = parser.parse_args()
    try:
        paths = layout(engine=args.engine, runtime_root=args.runtime_root)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    if args.prepare:
        prepare_runtime(paths)
        report = status(paths)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['available'] else 2
    if args.status or not (args.mcp or args.run):
        report = status(paths)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['available'] else 2
    try:
        timeout = configured_timeout_seconds() if args.timeout is None else _validated_timeout(args.timeout, '--timeout')
    except ValueError as exc:
        parser.error(str(exc))
    if args.mcp:
        os.execve(sys.executable, [sys.executable, str(paths['mcp'])], prepare_mcp(paths))
    scenario = args.run.resolve()
    if not scenario.is_file():
        parser.error('场景文件不存在')
    return run_mission(['-es', '-sm', scenario.name], paths=paths, cwd=scenario.parent, timeout=timeout)


if __name__ == '__main__':
    raise SystemExit(main())
