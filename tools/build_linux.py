"""Build the bundled Python backend, then the Linux desktop packages.

Run with the Python environment containing requirements.txt, requirements-dsh.txt
and PyInstaller. No local .env, model key or session cache is packaged.
"""
import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import re
from runpy import run_path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def validate_runtime_dependencies():
    """Reject packaging an untested SDK instead of trusting pip's ABI check."""
    lines = (ROOT / 'requirements-dsh.txt').read_text(encoding='utf-8').splitlines()
    for package in ('deepseek-harness-sdk', 'deepseek-harness-runtime-bin'):
        pins = [line.split('==', 1)[1].strip() for line in lines
                if line.startswith(package + '==')]
        if len(pins) != 1:
            raise RuntimeError(package + ' must have one exact delivery version')
        try:
            installed = metadata.version(package)
        except metadata.PackageNotFoundError as exc:
            raise RuntimeError(package + ' is missing; install requirements-dsh.txt before building') from exc
        if installed != pins[0]:
            raise RuntimeError(f'{package}: installed {installed}, declared {pins[0]}; '
                               'use the declared build environment before packaging')


def validate_frontend_runtime():
    try:
        version = subprocess.check_output(['node', '--version'], text=True,
                                          stderr=subprocess.STDOUT, timeout=10).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError('Linux desktop packaging needs Node.js 22 or newer in PATH.') from exc
    match = re.fullmatch(r'v(\d+)\.\d+\.\d+(?:[-+].*)?', version)
    if not match or int(match[1]) < 22:
        raise RuntimeError(f'Linux desktop packaging needs Node.js 22 or newer in PATH (found {version}).')


def build_environment():
    env = os.environ.copy()
    # ROS/system variables can leak unrelated packages into a frozen application.
    for key in ('PYTHONPATH', 'AMENT_PREFIX_PATH', 'COLCON_PREFIX_PATH',
                'ROS_DISTRO', 'ROS_VERSION', 'ROS_PYTHON_VERSION',
                'ROS_LOCALHOST_ONLY'):
        env.pop(key, None)
    env['PYTHONNOUSERSITE'] = '1'
    return env


def validate_freezer(env):
    try:
        subprocess.check_output([sys.executable, '-m', 'PyInstaller', '--version'],
                                cwd=ROOT, env=env, text=True, stderr=subprocess.STDOUT, timeout=15)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError('PyInstaller cannot start in this build environment. '
                           'Use a clean Python environment with requirements-desktop-build.txt.\n'
                           + (exc.output or '').strip()) from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('Could not start the PyInstaller preflight in this build environment.') from exc


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--backend-only', action='store_true', help='Freeze Python without rebuilding Electron artifacts')
parser.add_argument('--output-root', type=Path, help='Write backend build and Linux release artifacts under this path')
parser.add_argument('--target', action='append', choices=('AppImage', 'tar.gz', 'deb'),
                    help='Build only the selected Linux format, with a separate --output-root')
parser.add_argument('--check-environment', action='store_true', help='Check required build runtimes without creating artifacts')
args = parser.parse_args()
if args.target and (args.backend_only or args.output_root is None):
    parser.error('--target requires an isolated --output-root and a desktop build')
targets = tuple(dict.fromkeys(args.target or ('AppImage', 'tar.gz', 'deb')))
env = build_environment()
try:
    validate_runtime_dependencies()
    if not args.backend_only:
        validate_frontend_runtime()
    validate_freezer(env)
except RuntimeError as error:
    parser.error(str(error))
if args.check_environment:
    print('Required build runtimes are available.')
    raise SystemExit(0)
if __package__:
    from .appimage_integrity import snapshot_appimages, write_appimage_checksums
else:
    # Direct and embedded script execution use the helper beside this file.
    helper = run_path(str(Path(__file__).resolve().with_name('appimage_integrity.py')))
    snapshot_appimages = helper['snapshot_appimages']
    write_appimage_checksums = helper['write_appimage_checksums']
output_root = args.output_root.resolve() if args.output_root is not None else ROOT
dist_dir = output_root / 'dist-backend'
build_dir = output_root / 'build-backend'
release_dir = output_root / 'release'
previous_images = snapshot_appimages(release_dir) if not args.backend_only and 'AppImage' in targets else None
command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
           '--name', 'gentactix-backend', '--distpath', str(dist_dir),
           '--workpath', str(build_dir), '--specpath', str(build_dir),
           '--paths', str(ROOT), '--collect-all', 'deepseek_harness',
           '--collect-all', 'deepseek_harness_runtime', '--collect-data', 'global_land_mask',
           '--hidden-import', 'global_land_mask.globe',
           '--copy-metadata', 'deepseek-harness-sdk', '--copy-metadata', 'deepseek-harness-runtime-bin',
           '--hidden-import', 'uvicorn.logging', '--hidden-import', 'uvicorn.loops.auto',
           '--hidden-import', 'uvicorn.protocols.http.auto', '--hidden-import', 'uvicorn.protocols.websockets.auto',
           '--hidden-import', 'uvicorn.lifespan.on']
for name in ('corpus', 'adjudication', 'plugins'):
    command += ['--add-data', f'{ROOT / name}:{name}']
for entry in sorted((ROOT / 'data').iterdir()):
    if entry.name != 'military-symbols-v2':
        command += ['--add-data', f'{entry}:data/{entry.name}' if entry.is_dir() else f'{entry}:data']
command += ['--add-data', f'{ROOT / "vendor/afsim/afsim-mcp"}:vendor/afsim/afsim-mcp',
            '--add-data', f'{ROOT / "vendor/afsim/afsim-skill/SKILL.md"}:vendor/afsim/afsim-skill',
            '--add-data', f'{ROOT / "vendor/afsim/afsim-skill/LICENSE.md"}:vendor/afsim/afsim-skill',
            '--add-data', f'{ROOT / "tools/afsim"}:tools/afsim']
# The upstream MCP server is loaded as source in a dedicated frozen-process
# mode; collect its standard-library imports without bundling private runtimes.
import ast
stdlib = set()
for source in (ROOT / 'vendor/afsim/afsim-mcp').rglob('*.py'):
    if 'tests' in source.parts:
        continue
    for node in ast.walk(ast.parse(source.read_text(encoding='utf-8'))):
        names = [item.name for item in node.names] if isinstance(node, ast.Import) else [node.module or ''] if isinstance(node, ast.ImportFrom) and not node.level else []
        stdlib.update(name.split('.')[0] for name in names if name.split('.')[0] in sys.stdlib_module_names)
for name in sorted(stdlib):
    command += ['--hidden-import', name]
for name in ('unit_types.json', 'korean_anchors.json', 'long_march_anchors.json', 'anti_japanese_war_anchors.json', 'missions.json', 'military_symbols.json', 'military_symbol_reference.json'):
    command += ['--add-data', f'{ROOT / "gentactix" / name}:gentactix']
command += [str(ROOT / 'tools' / 'desktop_backend.py')]
subprocess.run(command, cwd=ROOT, env=env, check=True)
frozen_root = dist_dir / 'gentactix-backend'
if args.backend_only or args.output_root is not None:
    subprocess.run([sys.executable, str(ROOT / 'tools/qa/packaged_history_data.py'),
                    str(frozen_root / '_internal/data'), '--frozen-reader',
                    str(frozen_root / 'gentactix-backend')], check=True)
if not args.backend_only and args.output_root is None:
    env['GENTACTIX_BUILD_PYTHON'] = sys.executable
    subprocess.run(['npm', 'run', 'dist:linux'], cwd=ROOT / 'frontend', env=env, check=True)
elif not args.backend_only:
    frontend = ROOT / 'frontend'
    configuration = json.loads((frontend / 'package.json').read_text(encoding='utf-8'))['build']
    configuration['directories']['output'] = str(output_root / 'release')
    resources = configuration['extraResources']
    backend_resources = [entry for entry in resources if entry.get('to') == 'backend']
    if len(backend_resources) != 1:
        raise RuntimeError('Expected one frozen backend resource in the desktop build configuration')
    backend_resources[0]['from'] = str(frozen_root)
    config_file = output_root / 'electron-builder.json'
    config_file.write_text(json.dumps(configuration, ensure_ascii=False, indent=2), encoding='utf-8')
    for script in ('typecheck', 'build'):
        subprocess.run(['npm', 'run', script], cwd=frontend, env=env, check=True)
    subprocess.run([str(frontend / 'node_modules/.bin/electron-builder'), '--config', str(config_file),
                    '--linux', *targets, '--publish', 'never'],
                   cwd=frontend, env=env, check=True)
if previous_images is not None:
    write_appimage_checksums(release_dir,previous_images)
