"""Install an AppImage, icon and Ubuntu menu/desktop entries for the current user.

No sudo is needed. For system installation use the .deb package instead.
"""
import argparse
from contextlib import ExitStack
import errno
import fcntl
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import tempfile

if __package__:
    from .appimage_integrity import read_image_checksum, sha256_file
else:
    from appimage_integrity import read_image_checksum, sha256_file

ROOT = Path(__file__).resolve().parents[1]
ELF64_HEADER_SIZE = 64
ELF64_SECTION_SIZE = 64
SQUASHFS_SUPERBLOCK_SIZE = 96


def desktop_quote(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$').replace('%', '%%') + '"'


def desktop_directory():
    home = Path.home()
    config = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config')
    value = os.environ.get('XDG_DESKTOP_DIR', '')
    try:
        for line in (config / 'user-dirs.dirs').read_text(encoding='utf-8').splitlines():
            name, sep, assignment = line.partition('=')
            if sep and name.strip() == 'XDG_DESKTOP_DIR':
                words = shlex.split(assignment, comments=True)
                if len(words) == 1:
                    value = words[0]
    except (OSError, ValueError):
        pass
    # XDG user directories allow an absolute path or a path relative to $HOME.
    # Only expand that variable and never source the configuration as shell code.
    for prefix in ('$HOME', '${HOME}'):
        if value == prefix or value.startswith(prefix + '/'):
            value = str(home) + value[len(prefix):]
            break
    candidate = Path(value)
    return candidate.resolve() if candidate.is_absolute() else home / 'Desktop'


def validate_appimage(path):
    """Check the packaged Linux release format without running the new executable."""
    with path.open('rb') as image:
        size = os.fstat(image.fileno()).st_size
        elf = image.read(ELF64_HEADER_SIZE)
        if (len(elf) != ELF64_HEADER_SIZE or not elf.startswith(b'\x7fELF\x02\x01\x01') or
                elf[8:11] != b'AI\x02'):
            raise ValueError('Expected a 64-bit Linux Type 2 AppImage')
        section_start, = struct.unpack_from('<Q', elf, 40)  # e_shoff
        section_size, section_count = struct.unpack_from('<HH', elf, 58)
        section_end = section_start + section_size * section_count
        if (section_start < ELF64_HEADER_SIZE or section_size != ELF64_SECTION_SIZE or
                not section_count or section_end > size):
            raise ValueError('AppImage runtime header is incomplete or invalid')

        # Type 2 puts SquashFS after the runtime, which can end with its last
        # section or with the section header table. Padding may follow SquashFS.
        image.seek(section_end - section_size)
        section_offset, section_length = struct.unpack_from('<QQ', image.read(section_size), 24)
        payload = max(section_end, section_offset + section_length)
        if payload + SQUASHFS_SUPERBLOCK_SIZE > size:
            raise ValueError('AppImage payload is incomplete')
        image.seek(payload)
        superblock = image.read(SQUASHFS_SUPERBLOCK_SIZE)
        if superblock[:4] != b'hsqs' or struct.unpack_from('<HH', superblock, 28) != (4, 0):
            raise ValueError('AppImage SquashFS header is missing or invalid')
        bytes_used, = struct.unpack_from('<Q', superblock, 40)
        if not SQUASHFS_SUPERBLOCK_SIZE < bytes_used <= size - payload:
            raise ValueError('AppImage payload is incomplete or invalid; download the complete package and retry')
        return payload


def verify_appimage_contents(path, payload_offset, expected_sha256):
    if expected_sha256 is not None:
        if sha256_file(path) != expected_sha256:
            raise ValueError('AppImage SHA-256 mismatch; download the matching package and retry')
        print('AppImage SHA-256 verified.')
        return
    unpacker = shutil.which('unsquashfs')
    if unpacker:
        try:
            help_result = subprocess.run([unpacker,'-help'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                         timeout=10,check=False)
            can_stream = re.search(rb'^\s*-pf\s',help_result.stdout,re.MULTILINE) is not None
            if can_stream:
                # Stream decompressed contents to a discard sink. Do not run
                # the candidate AppImage or extract its files into the host.
                verified = subprocess.run([unpacker,'-no-progress','-no-xattrs','-processors','2',
                                           '-data-queue','32','-frag-queue','32','-strict-errors',
                                           '-offset',str(payload_offset),'-pf','-',str(path)],
                                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=180,check=False)
                if verified.returncode != 0:
                    raise ValueError('AppImage payload cannot be read completely; download an intact package and retry')
                print('AppImage filesystem contents checked. No SHA-256 was supplied.')
                return
        except subprocess.TimeoutExpired as exc:
            raise ValueError('AppImage payload check timed out; use the published --sha256 to verify and retry') from exc
    print('Only the AppImage structure was checked. Use the published --sha256 or a matching .AppImage.sha256 sidecar.',
          file=sys.stderr)


def checksum_argument(value):
    if not re.fullmatch(r'[0-9a-fA-F]{64}',value):
        raise argparse.ArgumentTypeError('expected exactly 64 hexadecimal SHA-256 characters')
    return value.lower()


def installed_project_root(wrapper):
    """Read the literal project path from the launchers this installer generates."""
    header = '#!/bin/sh\nexport APPIMAGE_EXTRACT_AND_RUN=1\n'
    prefix = 'export GENTACTIX_PROJECT_ROOT='
    try:
        if not wrapper.is_file():
            return None
        with wrapper.open(encoding='utf-8') as stream:
            launcher = stream.read(64 * 1024)
        if not launcher.startswith(header):
            return None
        body = launcher[len(header):].removeprefix('export NO_CLEANUP=1\n')
        if not body.startswith(prefix):
            return None
        tokens = shlex.shlex(body[len(prefix):], posix=True)
        tokens.whitespace_split = True
        tokens.commenters = ''
        project, next_token = tokens.get_token(), tokens.get_token() or ''
        if (project and '\x00' not in project and Path(project).is_absolute() and
                (next_token == 'exec' or next_token.startswith('gtx_program='))):
            return Path(project)
    except (OSError, UnicodeError, ValueError):
        pass  # A missing, unreadable, or custom launcher is not an installer setting.
    return None


def launcher_script(executable, project_root=None):
    # Keep extraction around while any other desktop window can still use it.
    lines = ['#!/bin/sh', 'export APPIMAGE_EXTRACT_AND_RUN=1', 'export NO_CLEANUP=1']
    if project_root:
        lines.append('export GENTACTIX_PROJECT_ROOT=' + shlex.quote(str(project_root.absolute())))
    lines.append('gtx_program=' + shlex.quote(str(executable)))
    lines.extend([
        '# Leave room for Chromium\'s scoped directory and Unix socket name.',
        '# Use a short private alias without moving the chosen temporary storage.',
        'case ${TMPDIR:-} in',
        '  /*)',
        '    if [ -d "$TMPDIR" ] && [ "$(printf \'%s\' "$TMPDIR" | wc -c)" -gt 72 ]; then',
        '      gtx_alias_dir=$(mktemp -d /tmp/gtx-tmp.XXXXXXXX) || exit 1',
        '      trap \'rm -f -- "$gtx_alias_dir/t"; rmdir -- "$gtx_alias_dir"\' 0',
        '      ln -s -- "$TMPDIR" "$gtx_alias_dir/t" || exit 1',
        '      export TMPDIR="$gtx_alias_dir/t"',
        '      "$gtx_program" "$@"',
        '      exit "$?"',
        '    fi',
        '    ;;',
        'esac',
        'exec "$gtx_program" "$@"',
    ])
    return '\n'.join(lines) + '\n'


def refresh_desktop_cache(name, *arguments):
    command = shutil.which(name)
    if not command:
        return
    try:
        if subprocess.run([command, *arguments]).returncode == 0:
            return
    except OSError:
        pass
    print(f'Desktop cache update failed ({name}); the launcher files are still usable.', file=sys.stderr)


def prepare_replacements(files):
    """Keep the old directory entries until every new file is published."""
    replacements = []
    for prepared, target in files:
        try:
            mode = target.lstat().st_mode
        except FileNotFoundError:
            backup = None
        else:
            backup = prepared.with_name('.previous-' + target.name)
            if stat.S_ISLNK(mode):
                backup.symlink_to(target.readlink())
            elif stat.S_ISREG(mode):
                # Both names are on the same filesystem. The previous image
                # may be large and need not be copied a second time.
                try:
                    os.link(target, backup, follow_symlinks=False)
                except OSError as error:
                    if error.errno not in {errno.EMLINK, errno.ENOSYS, errno.EOPNOTSUPP, errno.EPERM, errno.EXDEV}:
                        raise
                    shutil.copy2(target, backup, follow_symlinks=False)
            else:
                raise ValueError(f'Installation target is not a file: {target}')
        replacements.append((prepared, target, backup))
    return replacements


def publish_replacements(replacements, retained):
    published = []
    try:
        for prepared, target, backup in replacements:
            prepared.replace(target)
            published.append((target, backup))
    except OSError as error:
        rollback = list(reversed(published))
        for index, (target, backup) in enumerate(rollback):
            try:
                if backup is None:
                    target.unlink(missing_ok=True)
                else:
                    backup.replace(target)
            except OSError as restore_error:
                # Do not undo dependencies of an entry we could not undo.
                # An installed launcher still needs the runnable new image.
                retained.update(previous.parent for _, previous in rollback[index:] if previous is not None)
                recovery = f' (previous file kept at {backup})' if backup is not None else ''
                raise OSError(f'{error}. Rollback incomplete. {target}: {restore_error}{recovery}') from error
        detail = 'Previous installation restored' if published else 'No installed file was replaced'
        raise OSError(f'{error}. {detail}') from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('appimage', type=Path)
    parser.add_argument('--sha256', type=checksum_argument, help='Verify against a trusted SHA-256 before replacing any file')
    project_option = parser.add_mutually_exclusive_group()
    project_option.add_argument('--project-root', type=Path, help='Use this existing project for encrypted model settings')
    project_option.add_argument('--clear-project-root', action='store_true',
                                help='Use the default model settings location instead of the previous project')
    args = parser.parse_args()
    try:
        source = args.appimage.resolve(strict=True)
    except OSError as exc:
        parser.error(f'Cannot read the AppImage: {exc}')
    if source.suffix != '.AppImage' or not source.is_file():
        parser.error('Expected a built .AppImage file')
    project = None
    if args.project_root is not None:
        try:
            project = args.project_root.resolve(strict=True)
        except OSError as exc:
            parser.error(f'Invalid --project-root: {exc}')
        if not project.is_dir():
            parser.error('--project-root must be an existing directory')
    xdg_data = Path(os.environ.get('XDG_DATA_HOME', ''))
    data = (xdg_data if xdg_data.is_absolute() else Path.home() / '.local/share').resolve()
    install = data / 'GenTactix-DSH'
    executable = install / 'GenTactix-DSH.AppImage'
    icon = data / 'icons/hicolor/512x512/apps/gentactix-dsh.png'
    wrapper = install / 'launch.sh'
    entry = '\n'.join([
        '[Desktop Entry]', 'Version=1.0', 'Type=Application', 'Name=GenTactix-DSH',
        'Name[zh_CN]=GenTactix 战役推演', 'Comment=历史战役推演 · 沈阳理工大学装备工程学院深度学习实验室',
        'Exec=' + desktop_quote(wrapper), 'Icon=' + str(icon), 'Terminal=false',
        'Categories=Education;', 'StartupWMClass=gentactix-dsh', 'StartupNotify=true', '',
    ])
    menu = data / 'applications/gentactix-dsh.desktop'
    desktop = desktop_directory()
    shortcut = desktop / menu.name if desktop != Path.home().resolve() else None
    publishing = False
    retained = set()
    try:
        with ExitStack() as staging:
            install.mkdir(parents=True, exist_ok=True)
            directory = os.open(install, os.O_RDONLY | os.O_DIRECTORY)
            staging.callback(os.close, directory)
            # Serialize upgrades to the same installation, including the
            # settings path inherited from its existing launcher.
            fcntl.flock(directory, fcntl.LOCK_EX)
            if project is None and not args.clear_project_root:
                project = installed_project_root(wrapper)
            parents = {}

            def clean_stage(directory):
                if directory in retained:
                    return
                try:
                    shutil.rmtree(directory)
                except OSError as error:
                    print(f'Could not remove installer staging files at {directory}: {error}', file=sys.stderr)

            def stage(target):
                if target.parent not in parents:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    parent = Path(tempfile.mkdtemp(prefix='.gtx-install-', dir=target.parent))
                    parents[target.parent] = parent
                    staging.callback(clean_stage, parent)
                return parents[target.parent] / target.name

            expected = args.sha256 if args.sha256 is not None else read_image_checksum(source)
            new_executable = stage(executable)
            shutil.copyfile(source, new_executable)
            offset = validate_appimage(new_executable)
            verify_appimage_contents(new_executable, offset, expected)
            new_executable.chmod(0o755)
            new_wrapper = stage(wrapper)
            new_wrapper.write_text(launcher_script(executable, project), encoding='utf-8')
            new_wrapper.chmod(0o755)
            new_icon = stage(icon)
            shutil.copyfile(ROOT / 'frontend/public/icons/linux/512x512.png', new_icon)
            new_menu = stage(menu)
            new_menu.write_text(entry, encoding='utf-8')
            new_menu.chmod(0o755)
            validator = shutil.which('desktop-file-validate')
            if validator:
                subprocess.run([validator, str(new_menu)], check=True)
            # Every visible entry must have a complete executable and launcher,
            # even if the installer is killed and cannot roll anything back.
            # Keep the previous project selection until the new image is ready.
            replacements = [(new_executable, executable), (new_wrapper, wrapper),
                            (new_icon, icon), (new_menu, menu)]
            if shortcut is not None:
                new_shortcut = stage(shortcut)
                shutil.copyfile(new_menu, new_shortcut)
                new_shortcut.chmod(0o755)
                replacements.append((new_shortcut, shortcut))

            backups = prepare_replacements(replacements)
            publishing = True
            publish_replacements(backups, retained)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        action = 'replace' if publishing else 'prepare'
        detail = '' if publishing else ' No installed file was replaced.'
        parser.exit(1, f'Could not {action} the installation: {exc}.{detail}\n')

    # Refresh optional desktop integration only after publishing the files.
    refresh_desktop_cache('gtk-update-icon-cache', '--force', '--ignore-theme-index',
                          str(data / 'icons/hicolor'))
    refresh_desktop_cache('update-desktop-database', str(menu.parent))
    if shortcut is not None:
        # GNOME may require a trusted launcher; failure does not affect the menu.
        # Conda's gio may lack Ubuntu's GVfs metadata backend. Use the host tool
        # so the desktop shortcut can be trusted in the user's actual session.
        gio = shutil.which('gio', path='/usr/bin:/bin') or shutil.which('gio')
        trusted = False
        if gio:
            try:
                trusted = subprocess.run([gio, 'set', str(shortcut), 'metadata::trusted', 'true'],
                                         capture_output=True).returncode == 0
            except OSError:
                pass
        print('Desktop shortcut:', shortcut, '(trusted)' if trusted else '(GNOME may require Allow Launching)')
    print('Applications menu entry:', menu)
    print('Executable:', executable)


if __name__ == '__main__':
    main()
