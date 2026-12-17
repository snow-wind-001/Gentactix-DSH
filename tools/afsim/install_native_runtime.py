#!/usr/bin/env python3
"""Assemble the project-local native Linux AFSIM runtime from the existing build.

Only reads the build and the provided source package; all writes go to the
target runtime directory.  The build directory and source package are never
modified.  Re-run with --check to validate an existing installation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

PROJECT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = PROJECT / 'vendor/afsim/local/afsim/build/linux-2.9.0-ubuntu22'
DEFAULT_TARGET = PROJECT / 'vendor/afsim/local/afsim/runtime/afsim-2.9.0-linux-x86_64'
DEFAULT_DATA_SOURCE = PROJECT / 'afsim-2.9.0-kylin_v10_sp1_x86_64'
DATA_DIRS = ('demos', 'documentation', 'resources')
REQUIRED_LIBS = ('libwsf_ln12m64.so', 'libutil_ln12m64.so', 'libutil_script_ln12m64.so',
                 'libgeodata_ln12m64.so', 'libwsf_mil_ln12m64.so')
SYSTEM_LIB_PREFIXES = ('/lib/', '/lib64/', '/usr/lib/', '/usr/lib64/', '/usr/local/lib/')
MANIFEST_NAME = 'installation.json'
PT_LOAD = 1
PT_DYNAMIC = 2
DT_NULL = 0
DT_STRTAB = 5
DT_RPATH = 15
DT_RUNPATH = 29


class InstallError(RuntimeError):
    pass


def _elf_header(path):
    """Return (class, data, machine) or raise InstallError for non-ELF."""
    try:
        with Path(path).open('rb') as stream:
            header = stream.read(64)
    except OSError as exc:
        raise InstallError(f'无法读取 ELF 文件：{path}（{exc}）') from exc
    if len(header) < 64 or header[:4] != b'\x7fELF':
        raise InstallError(f'不是 ELF 文件：{path}')
    return header[4], header[5], struct.unpack_from('<H', header, 18)[0]


def check_x86_64_elf(path, *, executable=False):
    elf_class, elf_data, machine = _elf_header(path)
    if (elf_class, elf_data, machine) != (2, 1, 62):
        raise InstallError(f'须为 x86-64 小端 ELF：{path}（class={elf_class}, data={elf_data}, machine={machine}）')
    if executable and not os.access(path, os.X_OK):
        raise InstallError(f'文件没有执行权限：{path}')


def _vaddr_to_offset(segments, address):
    for offset, vaddr, filesz in segments:
        if vaddr <= address < vaddr + filesz:
            return offset + (address - vaddr)
    raise InstallError(f'ELF 虚拟地址 {address:#x} 不在任何 PT_LOAD 段内')


def read_elf_runpath(path):
    """Read DT_RUNPATH/DT_RPATH strings from a 64-bit ELF using only stdlib."""
    original = Path(path).read_bytes()
    if len(original) < 64 or original[:4] != b'\x7fELF' or original[4:6] != b'\x02\x01':
        return None
    e_phoff = struct.unpack_from('<Q', original, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from('<HH', original, 54)
    segments, dynamic = [], None
    for index in range(e_phnum):
        start = e_phoff + index * e_phentsize
        if start + 56 > len(original):
            break
        p_type = struct.unpack_from('<I', original, start)[0]
        p_offset, p_vaddr, _paddr, p_filesz = struct.unpack_from('<QQQQ', original, start + 8)
        if p_type == PT_LOAD:
            segments.append((p_offset, p_vaddr, p_filesz))
        elif p_type == PT_DYNAMIC:
            dynamic = (p_offset, p_filesz)
    if dynamic is None:
        return None
    entries = []
    for offset in range(dynamic[0], dynamic[0] + dynamic[1], 16):
        if offset + 16 > len(original):
            break
        tag, value = struct.unpack_from('<qQ', original, offset)
        if tag == DT_NULL:
            break
        entries.append((tag, value))
    strtab_addr = next((value for tag, value in entries if tag == DT_STRTAB), None)
    if strtab_addr is None:
        return None
    strtab_offset = _vaddr_to_offset(segments, strtab_addr)
    for tag, value in entries:
        if tag in (DT_RUNPATH, DT_RPATH):
            start = strtab_offset + value
            end = original.find(b'\x00', start)
            if end < 0:
                raise InstallError(f'ELF 字符串表损坏：{path}')
            return {'tag': tag, 'offset': start, 'raw': original[start:end].decode('utf-8', 'replace'),
                    'string_end': end}
    return None


def patch_elf_runpath(path, new_runpath):
    """Replace RUNPATH/RPATH in place when the new string fits (no external tool)."""
    info = read_elf_runpath(path)
    if info is None:
        return {'before': None, 'after': None, 'changed': False, 'reason': 'no RUNPATH/RPATH'}
    encoded = new_runpath.encode('utf-8')
    old_len = info['string_end'] - info['offset']
    if len(encoded) > old_len:
        return {'before': info['raw'], 'after': info['raw'], 'changed': False,
                'reason': f'新 RUNPATH 更长（{len(encoded)} > {old_len}），未原地改写'}
    data = bytearray(Path(path).read_bytes())
    data[info['offset']:info['string_end']] = encoded + b'\x00' * (old_len - len(encoded))
    Path(path).write_bytes(data)
    return {'before': info['raw'], 'after': new_runpath, 'changed': True, 'reason': ''}


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_runpath(target, file_path, lib_dir):
    relative = os.path.relpath(lib_dir, Path(file_path).parent).replace(os.sep, '/')
    return '$ORIGIN' if relative == '.' else f'$ORIGIN/{relative}'


def _patchelf_available():
    return shutil.which('patchelf')


def _set_runpath(path, new_runpath, mode):
    info = read_elf_runpath(path)
    before = info['raw'] if info else None
    if mode == 'keep':
        return {'before': before, 'after': before, 'changed': False, 'reason': 'keep'}
    tool = _patchelf_available()
    if tool:
        result = subprocess.run([tool, '--set-rpath', new_runpath, str(path)],
                                capture_output=True, text=True)
        if result.returncode == 0:
            after = read_elf_runpath(path)
            return {'before': before, 'after': after['raw'] if after else None,
                    'changed': True, 'reason': 'patchelf'}
        return {'before': before, 'after': before, 'changed': False,
                'reason': f'patchelf 失败：{result.stderr.strip()[:200]}'}
    return patch_elf_runpath(path, new_runpath)


def validate_source(source):
    source = Path(source).resolve()
    if not source.is_dir():
        raise InstallError(f'构建目录不存在：{source}')
    mission = source / 'mission'
    if not mission.is_file():
        raise InstallError(f'构建目录缺少 mission：{mission}')
    check_x86_64_elf(mission, executable=True)
    plugins = sorted((source / 'mission_plugins').glob('*.so'))
    if not plugins:
        raise InstallError(f'构建目录缺少 mission_plugins/*.so：{source / "mission_plugins"}')
    wsf_plugins = sorted((source / 'wsf_plugins').glob('*.so'))
    if not wsf_plugins:
        raise InstallError(f'构建目录缺少 wsf_plugins/*.so：{source / "wsf_plugins"}')
    libraries = sorted(source.glob('*.so'))
    if not libraries:
        raise InstallError(f'构建目录缺少 lib/*.so（根目录共享库）：{source}')
    missing_required = [name for name in REQUIRED_LIBS if not (source / name).is_file()]
    if missing_required:
        raise InstallError('构建目录缺少关键共享库：' + ', '.join(missing_required))
    analyzer = source / 'wsf_scenario_analyzer_data'
    if not analyzer.is_dir():
        raise InstallError(f'构建目录缺少 wsf_scenario_analyzer_data：{analyzer}')
    return {'mission': mission, 'mission_plugins': plugins, 'wsf_plugins': wsf_plugins,
            'libraries': libraries, 'analyzer': analyzer}


def _ldd_resolved(path, env):
    result = subprocess.run(['ldd', str(path)], capture_output=True, text=True, env=env, timeout=120)
    resolved, missing = [], []
    for line in result.stdout.splitlines():
        line = line.strip()
        if 'not found' in line:
            missing.append(line)
            continue
        if '=>' not in line:
            continue
        target = line.split('=>', 1)[1].strip().split(' (', 1)[0].strip()
        if not target or target == 'not found':
            continue
        resolved.append(target)
    if result.returncode != 0 and not resolved and not missing:
        raise InstallError(f'ldd 执行失败：{path}：{result.stderr.strip()[:200]}')
    return resolved, missing


def discover_external_libraries(components, data_source):
    """Find libraries the copied ELF files need beyond build root and system dirs."""
    source = components['mission'].parent
    files = [components['mission'], *components['mission_plugins'], *components['wsf_plugins'],
             *components['libraries']]
    base_env = {key: value for key, value in os.environ.items()
                if key not in ('LD_LIBRARY_PATH', 'LD_PRELOAD', 'WINEPREFIX', 'WINEARCH', 'WINEDEBUG')}
    base_env['PATH'] = '/usr/local/bin:/usr/bin:/bin'
    extras, seen, missing = [], {}, []
    queue = list(files)
    scanned = set()
    while queue:
        path = queue.pop(0)
        if path in scanned:
            continue
        scanned.add(path)
        env = dict(base_env)
        if path not in files:
            env['LD_LIBRARY_PATH'] = os.pathsep.join([str(path.parent), str(path.parent.parent / 'lib')])
        resolved, unresolved = _ldd_resolved(path, env)
        missing += [f'{path.name}: {item}' for item in unresolved]
        for target in resolved:
            target_path = Path(target)
            if target_path.parent == source:
                continue
            if str(target_path).startswith(SYSTEM_LIB_PREFIXES):
                continue
            if target_path.name in seen:
                if seen[target_path.name] != target_path:
                    raise InstallError(f'外部依赖重名冲突：{target_path} 与 {seen[target_path.name]}')
                continue
            if not target_path.is_file():
                missing.append(f'{path.name}: 外部依赖不可读 {target_path}')
                continue
            seen[target_path.name] = target_path
            extras.append(target_path)
            queue.append(target_path)
    if missing:
        raise InstallError('构建目录依赖不闭合：' + '; '.join(missing[:10]))
    return extras


def validate_data_source(data_source):
    data_source = Path(data_source).resolve()
    if not data_source.is_dir():
        raise InstallError(f'数据源目录不存在：{data_source}')
    missing = [name for name in DATA_DIRS if not (data_source / name).is_dir()]
    if missing:
        raise InstallError('数据源缺少目录：' + ', '.join(missing))
    command_index = data_source / 'documentation/html/command_index.idx'
    if not command_index.is_file():
        raise InstallError(f'数据源缺少 documentation/html/command_index.idx（afsim_command 需要）：{command_index}')
    return data_source


def _copy_file(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _install_data(target, data_source, mode):
    info = {}
    for name in DATA_DIRS:
        source = data_source / name
        destination = target / name
        if mode == 'symlink':
            destination.symlink_to(source.resolve(), target_is_directory=True)
            info[name] = {'mode': 'symlink', 'source': str(source.resolve())}
        else:
            shutil.copytree(source, destination)
            info[name] = {'mode': 'copy', 'source': str(source.resolve())}
    return info


def _ldd_report(executable, env, target, source, patched):
    resolved, missing = _ldd_resolved(executable, env)
    bad = []
    if patched:
        target_prefix = str(target) + os.sep
        for path in resolved:
            if path.startswith(str(source) + os.sep) or not (
                    path.startswith(target_prefix) or path.startswith(SYSTEM_LIB_PREFIXES)):
                bad.append(path)
    return {'missing': missing, 'source_references': bad,
            'lines': len(resolved) + len(missing)}


def verify_target(target, source=None, data_source=None, rpath_mode='relative'):
    """Validate a target runtime without modifying it."""
    target = Path(target).resolve()
    problems = []
    mission = target / 'bin/mission'
    try:
        check_x86_64_elf(mission, executable=True)
    except InstallError as exc:
        problems.append(str(exc))
    libraries = sorted((target / 'lib').glob('*.so')) if (target / 'lib').is_dir() else []
    mission_plugins = sorted((target / 'bin/mission_plugins').glob('*.so')) if (target / 'bin/mission_plugins').is_dir() else []
    wsf_plugins = sorted((target / 'bin/wsf_plugins').glob('*.so')) if (target / 'bin/wsf_plugins').is_dir() else []
    if not libraries:
        problems.append(f'缺少 lib/*.so：{target / "lib"}')
    else:
        for name in REQUIRED_LIBS:
            if not (target / 'lib' / name).is_file():
                problems.append(f'缺少关键共享库：{name}')
    if not mission_plugins:
        problems.append(f'缺少 bin/mission_plugins/*.so：{target / "bin/mission_plugins"}')
    if not wsf_plugins:
        problems.append(f'缺少 bin/wsf_plugins/*.so：{target / "bin/wsf_plugins"}')
    if not (target / 'wsf_scenario_analyzer_data').is_dir():
        problems.append(f'缺少 wsf_scenario_analyzer_data：{target / "wsf_scenario_analyzer_data"}')
    for name in DATA_DIRS:
        path = target / name
        if name == 'documentation':
            if not (path / 'html/command_index.idx').is_file():
                problems.append(f'缺少 documentation/html/command_index.idx：{path}')
        elif not path.is_dir():
            problems.append(f'缺少数据目录：{path}')

    rpaths = {}
    for path in [mission, *mission_plugins, *wsf_plugins, *libraries]:
        if not path.is_file():
            continue
        try:
            info = read_elf_runpath(path)
        except InstallError as exc:
            problems.append(str(exc))
            continue
        rpaths[str(path.relative_to(target))] = info['raw'] if info else None
    patched = rpath_mode == 'relative'
    base_env = {key: value for key, value in os.environ.items()
                if key not in ('LD_LIBRARY_PATH', 'LD_PRELOAD', 'WINE', 'WINEPREFIX')}
    base_env['PATH'] = '/usr/local/bin:/usr/bin:/bin'
    ldd = {}
    ldd_missing = []
    ldd_source_refs = []
    for path in [mission, *libraries, *mission_plugins, *wsf_plugins]:
        if not path.is_file():
            continue
        env = dict(base_env)
        if not patched:
            env['LD_LIBRARY_PATH'] = os.pathsep.join([str(target / 'bin'), str(target / 'lib'), str(target / 'lib64')])
        report = _ldd_report(path, env, target, Path(source).resolve() if source else Path('/nonexistent-build'), patched)
        ldd[str(path.relative_to(target))] = {'missing': len(report['missing']),
                                              'lines': report['lines']}
        ldd_missing += [f'{path.name}: {item}' for item in report['missing']]
        ldd_source_refs += [f'{path.name}: {item}' for item in report['source_references']]
    if ldd_missing:
        problems.append('动态库链接缺失：' + '; '.join(ldd_missing[:10]))
    if patched and ldd_source_refs:
        problems.append('修补后仍引用构建目录：' + '; '.join(ldd_source_refs[:10]))
    if patched:
        for relative, value in rpaths.items():
            # Libraries without any RUNPATH (e.g. bundled third-party helper libs)
            # rely on the loader searching the already-loaded target/lib path.
            if value is not None and not value.startswith('$ORIGIN'):
                problems.append(f'RUNPATH 未指向相对路径：{relative} -> {value}')
    return {'target': str(target), 'passed': not problems, 'problems': problems,
            'counts': {'libraries': len(libraries), 'mission_plugins': len(mission_plugins),
                       'wsf_plugins': len(wsf_plugins)},
            'rpath': rpaths, 'ldd': ldd, 'source': str(source) if source else None}


def install(source, target, data_source, *, data_mode='symlink', rpath_mode='relative', force=False):
    source = Path(source).resolve()
    target = Path(target).resolve()
    data_source = validate_data_source(data_source)
    if target == source or target == data_source or target == Path('/'):
        raise InstallError(f'拒绝写入目标：{target}')
    if source.is_relative_to(target) or data_source.is_relative_to(target):
        raise InstallError(f'目标目录不能包含构建/数据源：{target}')
    if not target.is_relative_to(PROJECT):
        # Allowed for reproducible staging/tests, but make the side effect explicit.
        print(f'注意：目标位于项目目录之外：{target}', file=sys.stderr)
    if target.exists():
        if not force:
            raise InstallError(f'目标已存在：{target}；如确认重建请加 --force')
        if target.is_symlink() or target.is_file():
            target.unlink()
        else:
            shutil.rmtree(target)
    components = validate_source(source)
    extras = discover_external_libraries(components, data_source)
    target.mkdir(parents=True)
    (target / 'bin/mission_plugins').mkdir(parents=True)
    (target / 'bin/wsf_plugins').mkdir(parents=True)
    (target / 'lib').mkdir(parents=True)

    _copy_file(components['mission'], target / 'bin/mission')
    for path in components['mission_plugins']:
        _copy_file(path, target / 'bin/mission_plugins' / path.name)
    for path in components['wsf_plugins']:
        _copy_file(path, target / 'bin/wsf_plugins' / path.name)
    for path in components['libraries']:
        _copy_file(path, target / 'lib' / path.name)
    for path in extras:
        destination = target / 'lib' / path.name
        if destination.exists():
            raise InstallError(f'目标库重名：{path.name}')
        _copy_file(path, destination)
    shutil.copytree(components['analyzer'], target / 'wsf_scenario_analyzer_data')
    data_info = _install_data(target, data_source, data_mode)

    rpath_changes = {}
    for path in [target / 'bin/mission',
                 *sorted((target / 'bin/mission_plugins').glob('*.so')),
                 *sorted((target / 'bin/wsf_plugins').glob('*.so')),
                 *sorted((target / 'lib').glob('*.so'))]:
        desired = _relative_runpath(target, path, target / 'lib')
        change = _set_runpath(path, desired, rpath_mode)
        rpath_changes[str(path.relative_to(target))] = change
    os.chmod(target / 'bin/mission', 0o755)

    verification = verify_target(target, source=source, data_source=data_source, rpath_mode=rpath_mode)
    if not verification['passed']:
        raise InstallError('安装后校验失败：' + '；'.join(verification['problems']))
    files = {}
    for path in sorted(target.rglob('*')):
        if path.is_file() and not path.is_symlink() and path.name != MANIFEST_NAME:
            files[str(path.relative_to(target))] = {'size': path.stat().st_size, 'sha256': _sha256(path)}
    manifest = {
        'schema': 1,
        'installed_at': time.strftime('%Y-%m-%d %H:%M:%S%z'),
        'source': str(source),
        'target': str(target),
        'data_source': str(data_source),
        'data_mode': data_mode,
        'rpath_mode': rpath_mode,
        'data': data_info,
        'external_libraries': [{'source': str(path), 'target': str(target / 'lib' / path.name)} for path in extras],
        'rpath': rpath_changes,
        'verification': verification,
        'files': files,
    }
    (target / MANIFEST_NAME).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
                                         encoding='utf-8')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--target', type=Path, default=DEFAULT_TARGET)
    parser.add_argument('--data-source', type=Path, default=DEFAULT_DATA_SOURCE)
    parser.add_argument('--data-mode', choices=('symlink', 'copy'), default='symlink')
    parser.add_argument('--rpath-mode', choices=('relative', 'keep'), default='relative')
    parser.add_argument('--force', action='store_true', help='重建已存在的目标目录')
    parser.add_argument('--check', action='store_true', help='仅校验已有目标，不写入')
    args = parser.parse_args()
    try:
        if args.check:
            report = verify_target(args.target, source=args.source,
                                   data_source=args.data_source, rpath_mode=args.rpath_mode)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report['passed'] else 1
        manifest = install(args.source, args.target, args.data_source, data_mode=args.data_mode,
                           rpath_mode=args.rpath_mode, force=args.force)
    except InstallError as exc:
        print(f'错误：{exc}', file=sys.stderr)
        return 2
    print(json.dumps({'installed': manifest['target'], 'source': manifest['source'],
                      'data_mode': manifest['data_mode'], 'rpath_mode': manifest['rpath_mode'],
                      'counts': manifest['verification']['counts'],
                      'ldd_missing': sum(v['missing'] for v in manifest['verification']['ldd'].values()),
                      'manifest': str(Path(manifest['target']) / MANIFEST_NAME)},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
