"""Exercise the installed Linux launcher without touching the real installation."""
import errno
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.appimage_integrity import checksum_path, sha256_file, snapshot_appimages, write_appimage_checksums
from tools.install_linux import installed_project_root, launcher_script, prepare_replacements


class AppImageInstallerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='gtx-install-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.home = self.root / '课堂 用户'
        self.home.mkdir()
        self.bin = self.root / 'minimal-bin'
        self.bin.mkdir()
        self.desktop = self.home / '课程桌面'
        self.source = self.root / 'Reader fixture.AppImage'
        self.source.write_bytes(b'#!/bin/sh\nprintf "%s\\n" "$1"\n')
        self.env = {'HOME': str(self.home), 'PATH': str(self.bin), 'LC_ALL': 'C',
                    'XDG_DESKTOP_DIR': str(self.desktop)}

    def install(self, xdg_data, *options, file_limit=None, check_format=False, fail_replace='', fail_restore='', crash_after=''):
        installer = Path(__file__).resolve().parent / 'tools/install_linux.py'
        args = [sys.executable, str(installer), str(self.source), *options]
        if not check_format:
            # Existing launcher tests use runnable shell doubles for the AppImage.
            runner = '''
import resource, signal, sys
from pathlib import Path
from unittest.mock import patch
limit = int(sys.argv.pop(1))
fail_replace, fail_restore, crash_after = sys.argv.pop(1), sys.argv.pop(1), sys.argv.pop(1)
sys.argv.pop(0)
sys.path.insert(0, str(Path(sys.argv[0]).resolve().parents[1]))
from tools import install_linux
if limit:
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
original_replace = Path.replace
def replace(path, target):
    if fail_replace and path.name == fail_replace and Path(target).name == fail_replace:
        raise PermissionError('fixture denied installation replacement')
    if fail_restore and path.name == '.previous-' + fail_restore:
        raise PermissionError('fixture denied rollback replacement')
    result = original_replace(path, target)
    if crash_after and path.name == crash_after == Path(target).name:
        import os
        os.kill(os.getpid(), signal.SIGKILL)
    return result
with patch.object(install_linux, 'validate_appimage'), patch.object(Path, 'replace', replace):
    install_linux.main()
'''
            args = [sys.executable, '-c', runner, str(file_limit or 0), fail_replace, fail_restore, crash_after, *args[1:]]
        return subprocess.run(args, cwd=self.root,
                              env=dict(self.env, XDG_DATA_HOME=xdg_data), text=True,
                              capture_output=True, timeout=10)

    def verify_installation(self, data, installed):
        self.assertEqual(installed.returncode, 0, installed.stderr)
        wrapper = data / 'GenTactix-DSH/launch.sh'
        menu = data / 'applications/gentactix-dsh.desktop'
        shortcut = self.desktop / 'gentactix-dsh.desktop'
        self.assertEqual(shortcut.read_bytes(), menu.read_bytes())
        self.assertIn(f'Exec="{wrapper}"', menu.read_text(encoding='utf-8'))
        self.assertTrue(os.access(shortcut, os.X_OK))
        self.assertTrue((data / 'icons/hicolor/512x512/apps/gentactix-dsh.png').is_file())
        started = subprocess.run([str(wrapper), 'fixed reader'], env=self.env, text=True,
                                 capture_output=True, timeout=5, cwd=self.root)
        self.assertEqual((started.returncode, started.stdout.strip()), (0, 'fixed reader'))

    def test_missing_desktop_utilities_still_install_a_working_launcher(self):
        data = self.home / '课程 data'
        installed = self.install(str(data))
        self.verify_installation(data, installed)
        self.assertIn('Only the AppImage structure was checked', installed.stderr)

    def test_empty_or_relative_xdg_data_uses_home_directory(self):
        for xdg_data in ('', 'relative data'):
            with self.subTest(xdg_data=xdg_data):
                self.verify_installation(self.home / '.local/share', self.install(xdg_data))
                self.assertFalse((self.root / 'GenTactix-DSH').exists())
                self.assertFalse((self.root / 'relative data').exists())

    def test_cache_failures_are_reported_without_aborting_installation(self):
        for name in ('gtk-update-icon-cache', 'update-desktop-database'):
            command = self.bin / name
            command.write_bytes(b'#!/bin/sh\nexit 23\n')
            command.chmod(0o700)
        validator = self.bin / 'desktop-file-validate'
        validator.write_bytes(b'#!/bin/sh\n[ -s "$1" ] || exit 24\nprintf "menu validated\\n"\n')
        validator.chmod(0o700)
        data = self.home / 'data'
        installed = self.install(str(data))
        self.verify_installation(data, installed)
        self.assertIn('menu validated', installed.stdout)
        for name in ('gtk-update-icon-cache', 'update-desktop-database'):
            self.assertIn(f'Desktop cache update failed ({name})', installed.stderr)

    def test_bad_project_root_cannot_replace_the_existing_appimage(self):
        data = self.home / 'data'
        self.verify_installation(data,self.install(str(data)))
        self.source.write_bytes(b'#!/bin/sh\nprintf "new version\\n"\n')
        rejected = self.install(str(data),'--project-root',str(self.home/'missing project'))
        self.assertNotEqual(rejected.returncode,0)
        self.assertEqual((data/'GenTactix-DSH/GenTactix-DSH.AppImage').read_bytes(),b'#!/bin/sh\nprintf "%s\\n" "$1"\n')
        self.assertIn('--project-root',rejected.stderr)

    def test_upgrade_without_project_flag_retains_the_configured_path(self):
        data = self.home / 'data'
        project = self.home / "课程 '$ 配置"
        project.mkdir()
        self.source.write_text('#!/bin/sh\nprintf "%s\\n" "$GENTACTIX_PROJECT_ROOT"\n', encoding='utf-8')
        installed = self.install(str(data),'--project-root',str(project))
        self.assertEqual(installed.returncode,0,installed.stderr)
        # An external project can be temporarily unavailable while upgrading.
        project.rmdir()
        updated = self.install(str(data))
        self.assertEqual(updated.returncode,0,updated.stderr)
        result = subprocess.run([str(data/'GenTactix-DSH/launch.sh')], env=self.env, capture_output=True,
                                text=True, timeout=5)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout.rstrip('\n'),str(project))

    def test_explicit_project_replacement_and_clear(self):
        data = self.home / 'data'
        first, second = self.home/'project one', self.home/'project two'
        first.mkdir()
        second.mkdir()
        wrapper = data/'GenTactix-DSH/launch.sh'
        for project in (first,second):
            updated = self.install(str(data),'--project-root',str(project))
            self.assertEqual(updated.returncode,0,updated.stderr)
            self.assertEqual(installed_project_root(wrapper),project)
        cleared = self.install(str(data),'--clear-project-root')
        self.assertEqual(cleared.returncode,0,cleared.stderr)
        self.assertIsNone(installed_project_root(wrapper))
        self.assertNotIn('export GENTACTIX_PROJECT_ROOT=',wrapper.read_text())

    def test_killed_when_launcher_changes_cannot_mix_old_package_and_new_project(self):
        data = self.home/'data'
        first, second = self.home/'previous project', self.home/'next project'
        first.mkdir()
        second.mkdir()
        self.source.write_text('#!/bin/sh\nprintf "old %s\\n" "$GENTACTIX_PROJECT_ROOT"\n', encoding='utf-8')
        installed = self.install(str(data),'--project-root',str(first))
        self.assertEqual(installed.returncode,0,installed.stderr)
        self.source.write_text('#!/bin/sh\nprintf "new %s\\n" "$GENTACTIX_PROJECT_ROOT"\n', encoding='utf-8')
        interrupted = self.install(str(data),'--project-root',str(second),crash_after='launch.sh')
        self.assertEqual(interrupted.returncode,-signal.SIGKILL,interrupted.stderr)
        wrapper = data/'GenTactix-DSH/launch.sh'
        started = subprocess.run([str(wrapper)],env=self.env,text=True,capture_output=True,timeout=5)
        self.assertEqual((started.returncode,started.stdout.rstrip('\n')),(0,'new '+str(second)))

    def test_killed_when_package_changes_leaves_existing_project_selected(self):
        data = self.home/'data'
        first, second = self.home/'previous project', self.home/'next project'
        first.mkdir()
        second.mkdir()
        self.verify_installation(data,self.install(str(data),'--project-root',str(first)))
        self.source.write_text('#!/bin/sh\nprintf "new %s\\n" "$GENTACTIX_PROJECT_ROOT"\n', encoding='utf-8')
        interrupted = self.install(str(data),'--project-root',str(second),crash_after='GenTactix-DSH.AppImage')
        self.assertEqual(interrupted.returncode,-signal.SIGKILL,interrupted.stderr)
        wrapper = data/'GenTactix-DSH/launch.sh'
        started = subprocess.run([str(wrapper)],env=self.env,text=True,capture_output=True,timeout=5)
        self.assertEqual((started.returncode,started.stdout.rstrip('\n')),(0,'new '+str(first)))
        retried = self.install(str(data),'--project-root',str(second))
        self.assertEqual(retried.returncode,0,retried.stderr)
        self.assertEqual(installed_project_root(wrapper),second)

    def test_killed_at_first_menu_publish_leaves_a_runnable_launcher(self):
        data = self.home/'data'
        interrupted = self.install(str(data),crash_after='gentactix-dsh.desktop')
        self.assertEqual(interrupted.returncode,-signal.SIGKILL,interrupted.stderr)
        wrapper = data/'GenTactix-DSH/launch.sh'
        self.assertTrue((data/'applications/gentactix-dsh.desktop').exists())
        started = subprocess.run([str(wrapper),'fixed reader'],env=self.env,text=True,capture_output=True,timeout=5)
        self.assertEqual((started.returncode,started.stdout.strip()),(0,'fixed reader'))

    def test_recognizes_the_earlier_installer_launcher_without_executing_it(self):
        wrapper = self.home/'old.sh'
        wrapper.write_text('#!/bin/sh\nexport APPIMAGE_EXTRACT_AND_RUN=1\n'
                           "export GENTACTIX_PROJECT_ROOT='/mnt/课堂 项目'\n"
                           'exec /home/classroom/old.AppImage "$@"\n',encoding='utf-8')
        self.assertEqual(installed_project_root(wrapper),Path('/mnt/课堂 项目'))
        wrapper.write_text("#!/bin/sh\nexport GENTACTIX_PROJECT_ROOT='/mnt/other'\n",encoding='utf-8')
        self.assertIsNone(installed_project_root(wrapper))

    def test_partial_kernel_copy_error_does_not_leave_staging_or_update_old_package(self):
        data = self.home / 'data'
        installed = self.install(str(data))
        self.verify_installation(data,installed)
        install = data/'GenTactix-DSH'
        old = {p.name:p.read_bytes() for p in install.iterdir()}
        self.source.write_bytes(b'#!/bin/sh\n' + b'# large replacement\n' * 2048)
        rejected = self.install(str(data),file_limit=4096)
        self.assertNotEqual(rejected.returncode,0)
        self.assertEqual({p.name:p.read_bytes() for p in install.iterdir()},old)
        self.verify_installation(data,installed)

    def test_invalid_staged_menu_leaves_existing_files_intact(self):
        data = self.home / 'data'
        installed = self.install(str(data))
        self.verify_installation(data,installed)
        affected = [p for p in data.rglob('*') if p.is_file()] + [self.desktop/'gentactix-dsh.desktop']
        before = {p:p.read_bytes() for p in affected}
        self.source.write_bytes(b'#!/bin/sh\nprintf "replacement\\n"\n')
        validator = self.bin / 'desktop-file-validate'
        validator.write_bytes(b'#!/bin/sh\nexit 21\n')
        validator.chmod(0o700)
        rejected = self.install(str(data))
        self.assertNotEqual(rejected.returncode,0)
        self.assertEqual({p:p.read_bytes() for p in affected},before)
        self.verify_installation(data,installed)

    def test_menu_destination_directory_does_not_change_previous_project(self):
        data = self.home/'data'
        first, second = self.home/'old project', self.home/'new project'
        first.mkdir()
        second.mkdir()
        installed = self.install(str(data),'--project-root',str(first))
        self.verify_installation(data,installed)
        menu = data/'applications/gentactix-dsh.desktop'
        saved_menu = menu.with_suffix('.previous')
        menu.rename(saved_menu)
        menu.mkdir()
        (menu/'keep.txt').write_text('Classroom folder, not an installer file')
        wrapper = data/'GenTactix-DSH/launch.sh'
        before = wrapper.read_bytes()
        rejected = self.install(str(data),'--project-root',str(second))
        self.assertEqual(rejected.returncode,1,rejected.stderr)
        self.assertEqual(wrapper.read_bytes(),before)
        self.assertTrue((menu/'keep.txt').is_file())
        self.assertIn('No installed file was replaced',rejected.stderr)

    def test_late_menu_replace_error_restores_previous_files_and_project(self):
        data = self.home/'data'
        first, second = self.home/'old project', self.home/'new project'
        first.mkdir()
        second.mkdir()
        existing = self.install(str(data),'--project-root',str(first))
        self.verify_installation(data,existing)
        (data/'icons/hicolor/512x512/apps/gentactix-dsh.png').write_bytes(b'old icon')
        def contents():
            return {p:p.read_bytes() for root in (data,self.desktop) for p in root.rglob('*') if p.is_file()}
        before = contents()
        self.source.write_bytes(b'#!/bin/sh\nprintf "new application\n"\n')
        rejected = self.install(str(data),'--project-root',str(second),fail_replace='gentactix-dsh.desktop')
        self.assertEqual(rejected.returncode,1,rejected.stderr)
        self.assertEqual(contents(),before)
        self.assertIn('Previous installation restored',rejected.stderr)
        self.verify_installation(data,existing)
        retried = self.install(str(data),'--project-root',str(second))
        self.assertEqual(retried.returncode,0,retried.stderr)
        self.assertEqual(installed_project_root(data/'GenTactix-DSH/launch.sh'),second)

    def test_late_menu_replace_error_does_not_leave_a_first_install_launcher(self):
        data = self.home/'data'
        result = self.install(str(data),fail_replace='gentactix-dsh.desktop')
        self.assertEqual(result.returncode,1,result.stderr)
        self.assertFalse(any(p.is_file() or p.is_symlink() for root in (data,self.desktop) for p in root.rglob('*')))

    def test_rollback_denial_keeps_the_previous_launcher_for_recovery(self):
        data = self.home/'data'
        first, second = self.home/'old project', self.home/'new project'
        first.mkdir()
        second.mkdir()
        self.verify_installation(data,self.install(str(data),'--project-root',str(first)))
        install = data/'GenTactix-DSH'
        wrapper = install/'launch.sh'
        before = wrapper.read_bytes()
        replacement = b'#!/bin/sh\nprintf "still runnable\\n"\n'
        self.source.write_bytes(replacement)
        result = self.install(str(data),'--project-root',str(second),
                              fail_replace='gentactix-dsh.desktop',fail_restore='launch.sh')
        self.assertEqual(result.returncode,1,result.stderr)
        self.assertIn('Rollback incomplete',result.stderr)
        backups = list(install.glob('.gtx-install-*/.previous-launch.sh'))
        self.assertEqual(len(backups),1)
        self.assertIn(str(backups[0]),result.stderr)
        self.assertEqual(backups[0].read_bytes(),before)
        self.assertEqual((install/'GenTactix-DSH.AppImage').read_bytes(),replacement)
        started = subprocess.run([str(wrapper)],env=self.env,text=True,capture_output=True,timeout=5)
        self.assertEqual((started.returncode,started.stdout.strip()),(0,'still runnable'))

    def test_backup_preparation_does_not_require_hard_links(self):
        previous, stage = self.home/'previous-launch.sh', self.home/'staged-launch.sh'
        previous.write_bytes(b'original launcher')
        previous.chmod(0o700)
        stage.write_bytes(b'new launcher')
        with patch('tools.install_linux.os.link', side_effect=OSError(errno.EOPNOTSUPP,'No hard links')):
            [(prepared, target, backup)] = prepare_replacements([(stage, previous)])
        self.assertEqual((prepared, target),(stage, previous))
        self.assertEqual(backup.read_bytes(),previous.read_bytes())
        self.assertEqual(backup.stat().st_mode,previous.stat().st_mode)

    @staticmethod
    def layout_fixture():
        """Minimal headers for format checks, not an executable AppImage."""
        image = bytearray(320)
        image[:11] = b'\x7fELF\x02\x01\x01\x00AI\x02'
        struct.pack_into('<Q', image, 40, 64)  # ELF section table
        struct.pack_into('<HH', image, 58, 64, 1)
        struct.pack_into('<QQ', image, 64 + 24, 128, 32)  # last section extends past the table
        image[160:164] = b'hsqs'
        struct.pack_into('<HH', image, 160 + 28, 4, 0)
        struct.pack_into('<Q', image, 160 + 40, 128)  # filesystem extent, followed by padding
        return image

    def test_wrong_format_and_cut_off_download_preserve_all_installed_files(self):
        data = self.home / 'data'
        image = self.layout_fixture()
        self.source.write_bytes(image)
        existing = self.install(str(data), check_format=True)
        self.assertEqual(existing.returncode, 0, existing.stderr)
        installed = data / 'GenTactix-DSH/GenTactix-DSH.AppImage'
        self.assertEqual(installed.read_bytes(), image)
        roots = (data, self.desktop)
        before = {p: p.read_bytes() for root in roots for p in root.rglob('*') if p.is_file()}
        broken = {
            'renamed text': (b'not an AppImage', 'Type 2 AppImage'),
            'incomplete runtime': (image[:125], 'runtime header is incomplete'),
            'incomplete superblock': (image[:250], 'payload is incomplete'),
            'missing SquashFS header': (image[:160] + b'abcd' + image[164:], 'SquashFS header'),
            'truncated blocks after a valid header': (image[:287], 'download the complete package'),
        }
        for defect, (content, diagnosis) in broken.items():
            with self.subTest(defect=defect):
                self.source.write_bytes(content)
                rejected = self.install(str(data), check_format=True)
                self.assertEqual(rejected.returncode, 1, rejected.stderr)
                self.assertIn(diagnosis, rejected.stderr)
                self.assertIn('No installed file was replaced', rejected.stderr)
                self.assertEqual({p: p.read_bytes() for root in roots for p in root.rglob('*') if p.is_file()}, before)
                self.assertFalse(list(data.rglob('.gtx-install-*')))

    def test_truncated_first_install_creates_no_launcher(self):
        data = self.home / 'data'
        self.source.write_bytes(self.layout_fixture()[:287])
        rejected = self.install(str(data), check_format=True)
        self.assertEqual(rejected.returncode, 1, rejected.stderr)
        self.assertFalse(any(p.is_file() for p in data.rglob('*')))
        self.assertFalse(self.desktop.exists())

    def test_named_or_bare_sidecars_validate_complete_bytes_before_replacing(self):
        data = self.home / 'data'
        self.source = self.root / '课程 备份.AppImage'
        image = self.layout_fixture()
        self.source.write_bytes(image)
        expected = sha256_file(self.source)
        sidecar = checksum_path(self.source)
        sidecar.write_text(f'{expected.upper()} *{self.source.name}\r\n', encoding='utf-8')
        result = self.install(str(data), check_format=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('SHA-256 verified', result.stdout)
        before = {p:p.read_bytes() for root in (data, self.desktop) for p in root.rglob('*') if p.is_file()}

        modified = bytearray(image)
        modified[-1] ^= 1
        self.source.write_bytes(modified)
        for record, diagnosis in ((expected, 'SHA-256 mismatch'), ('', 'Invalid AppImage SHA-256 sidecar'),
                                  (expected+'  wrong.AppImage\n', 'package name mismatch'),
                                  (expected+'\n'+expected+'\n', 'Invalid AppImage SHA-256 sidecar')):
            with self.subTest(record=record):
                sidecar.write_text(record, encoding='ascii')
                rejected = self.install(str(data), check_format=True)
                self.assertEqual(rejected.returncode, 1, rejected.stderr)
                self.assertIn(diagnosis, rejected.stderr)
                self.assertEqual({p:p.read_bytes() for root in (data,self.desktop) for p in root.rglob('*')
                                  if p.is_file()}, before)

        invalid = self.install(str(data), '--sha256', 'invalid', check_format=True)
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertIn('64 hexadecimal', invalid.stderr)
        override = self.install(str(data), '--sha256', sha256_file(self.source), check_format=True)
        self.assertEqual(override.returncode, 0, override.stderr)
        target = data/'GenTactix-DSH/GenTactix-DSH.AppImage'
        self.assertEqual(target.read_bytes(), modified)

    def test_unpacker_rejects_unreadable_contents_without_executing_appimage(self):
        data = self.home / 'data'
        self.source.write_bytes(self.layout_fixture())
        self.assertEqual(self.install(str(data), check_format=True).returncode, 0)
        installed = data/'GenTactix-DSH/GenTactix-DSH.AppImage'
        before = installed.read_bytes()
        command = self.bin/'unsquashfs'
        command.write_bytes(b'#!/bin/sh\nif [ "$1" = "-help" ]; then printf "  -pf <file>\\n"; exit 1; fi\nexit 3\n')
        command.chmod(0o700)
        rejected = self.install(str(data), check_format=True)
        self.assertEqual(rejected.returncode, 1, rejected.stderr)
        self.assertIn('payload cannot be read completely', rejected.stderr)
        self.assertEqual(installed.read_bytes(), before)

    def test_packaging_writes_sidecars_for_new_or_changed_images_only(self):
        legacy = self.root/'legacy.AppImage'
        current = self.root/'latest.AppImage'
        legacy.write_bytes(b'unchanged')
        current.write_bytes(b'previous build')
        old_stamp = snapshot_appimages(self.root)
        current.write_bytes(b'new build with different size')
        newest = self.root/'新的.AppImage'
        newest.write_bytes(b'another platform')
        write_appimage_checksums(self.root, old_stamp)
        for package in (current, newest):
            self.assertEqual(checksum_path(package).read_text(encoding='ascii'), sha256_file(package)+'\n')
        self.assertFalse(checksum_path(legacy).exists())
        self.assertFalse(list(self.root.glob('.gtx-appimage-checksum-*')))


class AppImageLauncherTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='gtx-install-',dir='/tmp')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.project = self.root/"教师的 project"
        self.project.mkdir()
        program = self.root/"课程 导出's.AppImage"
        program.symlink_to(sys.executable)
        self.launcher = self.root/'launch.sh'
        self.launcher.write_text(launcher_script(program,self.project),encoding='utf-8')
        self.launcher.chmod(0o700)

    def launch(self, configured, code=0):
        env = {'PATH':os.defpath,'HOME':str(self.root)}
        if configured is not None:
            env['TMPDIR'] = str(configured)
        body = (
            'import json, os, sys; p=os.environ.get("TMPDIR"); '
            'print(json.dumps({"temp":p,"resolved":os.path.realpath(p) if p else None,'
            '"extract":os.environ["APPIMAGE_EXTRACT_AND_RUN"],"preserve":os.environ["NO_CLEANUP"],'
            '"project":os.environ["GENTACTIX_PROJECT_ROOT"],"arguments":sys.argv[1:]})); '
            f'sys.exit({code})'
        )
        run = subprocess.run([str(self.launcher),'-I','-c',body,'--flag','with space','$(not executed)'],
                             env=env,text=True,capture_output=True,timeout=8)
        self.assertEqual(run.returncode,code,run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result['project'],str(self.project))
        self.assertEqual((result['extract'],result['preserve']),('1','1'))
        self.assertEqual(result['arguments'],['--flag','with space','$(not executed)'])
        return result

    def test_short_or_unset_tmpdir_is_unchanged(self):
        short = self.root/'ordinary'
        short.mkdir()
        self.assertEqual(self.launch(short)['temp'],str(short))
        self.assertIsNone(self.launch(None)['temp'])

    def test_non_ascii_path_is_measured_in_bytes(self):
        configured = self.root/('课程临时目录' * 7)
        configured.mkdir()
        self.assertLess(len(str(configured)),73)
        self.assertGreater(len(os.fsencode(configured)),72)
        temp = self.launch(configured)
        self.assertEqual(temp['resolved'],str(configured))
        self.assertLess(len(os.fsencode(temp['temp'])),40)
        self.assertFalse(Path(temp['temp']).parent.exists())

    def test_failed_child_preserves_status_and_removes_only_alias(self):
        configured = self.root/('path-' * 25)
        configured.mkdir()
        guard = configured/'classroom-backup.json'
        guard.write_bytes(b'keep this backup')
        temp = self.launch(configured,17)
        self.assertEqual(temp['resolved'],str(configured))
        self.assertFalse(Path(temp['temp']).parent.exists())
        self.assertEqual(guard.read_bytes(),b'keep this backup')


if __name__ == '__main__':
    unittest.main()
