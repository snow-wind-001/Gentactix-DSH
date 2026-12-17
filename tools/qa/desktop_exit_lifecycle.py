"""Exercise managed Electron shutdown and archived progress in an isolated Linux desktop."""
import argparse
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from uuid import uuid4

from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for


ROOT = Path(__file__).resolve().parents[2]
READER = (ROOT / 'tools/qa/desktop_exit_archive_browser.js').read_text()


def ports():
    with socket.socket() as backend, socket.socket() as cdp:
        for listener in (backend, cdp):
            listener.bind(('127.0.0.1', 0))
        return backend.getsockname()[1], cdp.getsockname()[1]


def process_stat(pid):
    try:
        return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    except (FileNotFoundError, ProcessLookupError):
        # The PID can disappear either before opening stat or during its read.
        return None


def alive(pid, identity):
    actual = process_stat(pid)
    return actual and actual[0] != 'Z' and actual[19] == identity


def is_descendant(pid, ancestor):
    while pid > 1:
        if pid == ancestor:
            return True
        info = process_stat(pid)
        if not info:
            return False
        pid = int(info[1])
    return False


def run(evidence, bundled, appimage_launcher=None, read_only_install=False, verify_replacement=False,
        verify_export=False, verify_import_receipt=False, verify_storage_reconnect=False,
        verify_renderer_exit=False, verify_fixed_launch_reopen=False, verify_fixed_import_reopen=False,
        verify_fixed_delete_reopen=False, verify_archive_fullscreen=False, verify_long_reader=False,
        native_export_source=None, verify_export_dialog_crash=False, verify_export_write_failure=False,
        verify_export_disk_full=False, verify_appimage_long_tmpdir=False, verify_startup_assets=False,
        verify_native_expanded=False, verify_checkpoint_disk_full=False, verify_narrow_archive_focus=False,
        appimage_upgrade=None, verify_import_encoding=False, verify_cold_port_conflict=False,
        verify_slow_cold_start=False, verify_corrupt_resume_marker=False,
        verify_checkpoint_resume_outcomes=False, verify_library_startup_warnings=False, verify_model_key_draft=False,
        verify_model_config_peer=False, verify_archive_open_focus=None, archive_open_focus_baseline=False,
        verify_launcher_shortcuts=False, backup_format_mode=None, backup_format_documentary_source=None,
        export_copy_crash_mode=None, export_no_link_mode=None, export_sync_mode=None, verify_portable_default_project=False,
        verify_import_order=False, legacy_import_order_marker=False, verify_model_gateway_receipt=False):
    cli = shutil.which('playwright-cli')
    xvfb = shutil.which('Xvfb')
    if not cli or not xvfb:
        raise RuntimeError('This probe requires playwright-cli and Xvfb')
    if verify_long_reader and (bundled or appimage_launcher):
        raise ValueError('Use the source desktop for the long-reader lifecycle')
    if verify_cold_port_conflict and not (bundled or appimage_launcher):
        raise ValueError('The cold occupied port probe needs a packaged desktop')
    if verify_slow_cold_start and (not bundled or read_only_install or verify_cold_port_conflict):
        raise ValueError('Use a writable unpacked package for the slow cold start probe on its own')
    if verify_long_reader and native_export_source:
        raise ValueError('Run the long lifecycle and the native save check separately')
    if verify_startup_assets and (bundled or appimage_launcher or native_export_source or verify_long_reader):
        raise ValueError('Use an isolated copy of the source desktop for startup asset recovery')
    export_faults = sum((verify_export_dialog_crash,verify_export_write_failure,verify_export_disk_full,
                         bool(export_copy_crash_mode),bool(export_no_link_mode),bool(export_sync_mode)))
    if export_faults and native_export_source is None:
        raise ValueError('The native export fault probes require --native-export-source')
    if export_faults>1:
        raise ValueError('Run the native export fault scenarios separately')
    for source_export_probe in (export_copy_crash_mode,export_no_link_mode,export_sync_mode):
        if source_export_probe is not None and (source_export_probe not in ('baseline','verify') or bundled or appimage_launcher):
            raise ValueError('Use an isolated source desktop for these export publication probes')
    if verify_appimage_long_tmpdir and (not appimage_launcher or not native_export_source or export_faults):
        raise ValueError('Use an installed AppImage and fixed archive fixture for the long TMPDIR test')
    if verify_native_expanded and (not native_export_source or bundled or appimage_launcher or export_faults):
        raise ValueError('Use the source desktop and a completed archive for the expanded transfer probe')
    if verify_checkpoint_disk_full and (not (bundled or appimage_launcher) or native_export_source or
                                       export_faults or verify_long_reader or verify_startup_assets):
        raise ValueError('Run the checkpoint volume probe on its own with a packaged Linux desktop')
    if verify_narrow_archive_focus and (native_export_source or verify_checkpoint_disk_full or
                                       verify_startup_assets or verify_long_reader):
        raise ValueError('Run native narrow archive focus in the normal desktop reader lifecycle')
    if appimage_upgrade and (bundled or appimage_launcher or native_export_source or
                            verify_checkpoint_disk_full or verify_startup_assets or verify_long_reader):
        raise ValueError('The upgrade probe owns both AppImage installs and their isolated user profile')
    if verify_model_config_peer and (not (bundled or appimage_launcher) or read_only_install or appimage_upgrade):
        raise ValueError('Use a private packaged desktop for the two-backend configuration check')
    if verify_model_gateway_receipt and (not (bundled or appimage_launcher) or appimage_upgrade or read_only_install):
        raise ValueError('Use a private packaged desktop for the gateway receipt check')
    if verify_portable_default_project and (not bundled or appimage_launcher or read_only_install or native_export_source):
        raise ValueError('Use a writable private portable extraction for the default-project check')
    if archive_open_focus_baseline and verify_archive_open_focus is None:
        raise ValueError('Choose a native archive focus width when recording a baseline')
    if verify_archive_open_focus is not None and (not (bundled or appimage_launcher) or appimage_upgrade or native_export_source):
        raise ValueError('Use a private packaged desktop with an empty archive library')
    if verify_launcher_shortcuts and (bundled or appimage_launcher or appimage_upgrade or native_export_source or verify_startup_assets):
        raise ValueError('Use the unchanged source desktop for the native launcher shortcut check')
    if backup_format_mode is not None and (backup_format_mode not in ('baseline','verify')
                                           or not appimage_launcher or appimage_upgrade or native_export_source):
        raise ValueError('Use a private installed AppImage for the backup format check')
    if backup_format_documentary_source is not None and backup_format_mode != 'verify':
        raise ValueError('Supply a private public-documentary checkpoint only for backup format verification')
    evidence.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix='isolated-desktop-', dir=evidence)).resolve()
    (profile / 'home').mkdir()
    (profile / 'project').mkdir()
    volume = None
    if verify_export_disk_full:
        from tools.qa.private_export_volume import PrivateExportVolume
        volume = PrivateExportVolume(profile/'home')
    if verify_checkpoint_disk_full:
        from tools.qa.private_export_volume import PrivateExportVolume
        session_volume = profile / 'desktop/sessions'
        session_volume.mkdir(parents=True)
        volume = PrivateExportVolume(session_volume, limit_mib=8)
    backend_port, debug_port = ports()
    health_url = f'http://127.0.0.1:{backend_port}/api/health'
    backend_log = profile / 'desktop/logs/backend.log'
    env = {
        'PATH': os.defpath, 'HOME': str(profile / 'home'), 'LANG': 'C.UTF-8',
        'GENTACTIX_PYTHON': sys.executable, 'GENTACTIX_DESKTOP_DATA': str(profile / 'desktop'),
        'GENTACTIX_PORT': str(backend_port), 'GENTACTIX_NATIVE_RUNTIME': '0',
        'GENTACTIX_PROJECT_ROOT': str(profile / 'project'), 'GENTACTIX_SESSION_DIR': str(profile / 'desktop/sessions'),
        'GENTACTIX_LLM_CONFIG': str(profile / 'model.enc'), 'GENTACTIX_VAULT_KEY_FILE': str(profile / 'vault.key'),
        'GENTACTIX_TRACE_DIR': str(profile / 'traces'), 'GENTACTIX_ROLE_INDEX': str(profile / 'roles.json'),
        'GENTACTIX_DSH_HOME': str(profile / 'dsh-home'), 'GENTACTIX_DSH_WORKSPACE': str(profile / 'dsh-workspace'),
        'GENTACTIX_LLM_BASE_URL': 'http://127.0.0.1:18998/v1', 'GENTACTIX_LLM_MODEL': 'offline-qa',
    }
    if verify_model_config_peer:
        env.update(GENTACTIX_LLM_CONFIG=str(profile/'shared/llm_config'),
                   GENTACTIX_VAULT_KEY_FILE=str(profile/'shared/vault_key_file'))
    upgrade_store = None
    if appimage_upgrade:
        from tools.qa.linux_reader_payload import digest

        upgrade_store = tempfile.TemporaryDirectory(prefix='gtx-upgrade-')
        upgrade_data = Path(upgrade_store.name)/'课程 安装'
        upgrade_project = profile/"配置 课程's 项目"
        upgrade_project.mkdir()
        env.update(XDG_DATA_HOME=str(upgrade_data), XDG_CONFIG_HOME=str(profile/'home/.config'),
                   XDG_DESKTOP_DIR=str(profile/'home/Desktop'))
        for override in ('GENTACTIX_PROJECT_ROOT', 'GENTACTIX_LLM_CONFIG', 'GENTACTIX_VAULT_KEY_FILE'):
            env.pop(override)
        appimage_launcher = upgrade_data/'GenTactix-DSH/launch.sh'
        upgrade_binary = appimage_launcher.with_name('GenTactix-DSH.AppImage')

        def sha(file):
            with file.open('rb') as stream:
                return digest(stream)

        def install_upgrade_image(image, phase, options=()):
            with (profile / f'{phase}-installer.log').open('w', encoding='utf-8') as log:
                subprocess.run([sys.executable, str(ROOT/'tools/install_linux.py'), str(image), *options],
                               cwd=ROOT, env=env, stdout=log, stderr=log, check=True, timeout=35)
            installed = sha(upgrade_binary)
            assert installed == sha(image), 'The user installer did not publish the expected AppImage'
            return installed

        old_upgrade_hash = install_upgrade_image(appimage_upgrade['old'], 'old', ('--project-root', str(upgrade_project)))

    artifact = 'installed-AppImage' if appimage_launcher else 'bundled-directory' if bundled else 'source'
    appimage_tmp = None
    if appimage_launcher:
        # Own the extraction cache even for a first-launch-only test.
        # Electron also uses this directory for its singleton socket.
        scratch = tempfile.gettempdir()
        if len(os.fsencode(scratch)) > 54:
            scratch = '/tmp'
        appimage_tmp = tempfile.TemporaryDirectory(prefix='gtx-appi-', dir=scratch)
        env['TMPDIR'] = appimage_tmp.name
        if verify_appimage_long_tmpdir:
            long_tmp = Path(appimage_tmp.name)/('课程 临时目录 ' * 9)/'AppImage Temp'
            long_tmp.mkdir(parents=True,mode=0o700)
            env['TMPDIR'] = str(long_tmp)
            assert len(os.fsencode(long_tmp))>107
    native_seed = None
    if native_export_source:
        from backend import checkpoint_codec
        raw = native_export_source.read_bytes()
        saved = checkpoint_codec.decode_checkpoint_text(raw)
        replay = saved['war_state']['history_replay']
        sid = saved.get('id')
        identity = {'instance':saved.get('_local_archive_instance'),'dataset_hash':replay['dataset_hash']}
        if (saved.get('history_source_only') is not True or saved['turn_count']!=66 or replay['status']!='completed'
                or not isinstance(sid,str) or not re.fullmatch('[a-f0-9]{12}',sid)
                or not isinstance(identity['instance'],str) or not re.fullmatch('[a-f0-9]{32}',identity['instance'])):
            raise ValueError('Use a private checkpoint for a completed 67-entry fixed reader')
        sessions = Path(env['GENTACTIX_SESSION_DIR'])
        sessions.mkdir(parents=True)
        (sessions/(sid+'.json')).write_bytes(raw)
        (sessions.parent/'last-session.json').write_text(json.dumps({'id':sid,'archiveIdentity':identity}))
        (profile/'home/Downloads').mkdir()
        env.update(XDG_CONFIG_HOME=str(profile/'home/.config'), GSETTINGS_BACKEND='memory')
        native_seed = {'id':sid,'digest':identity['dataset_hash'],'instance':identity['instance'],
                       'version':saved['war_state']['historical_initial']['version'],
                       'packaged':artifact!='source'}
        del raw, saved, replay
    if verify_native_expanded:
        shim = profile/'export-fixture-python'
        shim.write_text(f'#!{sys.executable}\nimport os, sys\n'
                        "args=['tools.qa.archive_export_fault_fixture:app' if x=='backend.main:app' else x for x in sys.argv[1:]]\n"
                        f'os.execv({sys.executable!r}, [{sys.executable!r}, *args])\n')
        shim.chmod(0o700)
        env.update(GENTACTIX_PYTHON=str(shim),PYTHONPATH=str(ROOT))
    expected_install_config = None
    if read_only_install or verify_portable_default_project:
        if not bundled:
            raise ValueError('Use --bundled with a private extracted installation')
        install_dir = bundled.parent.resolve()
        if any((parent/'AGENTS.md').exists() and (parent/'gentactix').exists()
               for parent in (install_dir,*install_dir.parents)[:5]):
            raise ValueError('Extract outside the source tree to test the installation fallback')
        if os.access(install_dir,os.W_OK) == read_only_install:
            raise ValueError('The extracted directory does not have the requested write permissions')
        project = profile/'desktop/project' if read_only_install else install_dir
        expected_install_config = project/'.gentactix-llm.enc'
        if expected_install_config.exists() or expected_install_config.is_symlink():
            raise ValueError('Use an extracted installation with no existing test configuration')
        env.pop('GENTACTIX_PROJECT_ROOT')
        env.pop('GENTACTIX_LLM_CONFIG')
    binary = appimage_launcher or bundled or ROOT / 'frontend/node_modules/electron/dist/electron'
    staged_frontend = None
    if verify_startup_assets or export_copy_crash_mode or export_no_link_mode or export_sync_mode:
        staged_frontend = profile/'renderer-fixture'/'frontend'
        for relative in ('electron','dist','public/icons'):
            shutil.copytree(ROOT/'frontend'/relative,staged_frontend/relative)
        shutil.copy2(ROOT/'frontend/package.json',staged_frontend/'package.json')
        env['PYTHONPATH'] = str(ROOT)
        if export_copy_crash_mode or export_no_link_mode or export_sync_mode:
            prefix = 'require(' + json.dumps(str(ROOT/'tools/qa/desktop_export_copy_crash_shim.cjs')) + ');\n'
            staged_main = staged_frontend/'electron/main.cjs'
            staged_main.write_text(prefix + staged_main.read_text(encoding='utf-8'), encoding='utf-8')
            env['GENTACTIX_QA_EXPORT_DESTINATION'] = str(profile/'home')
            if export_no_link_mode:
                env['GENTACTIX_QA_EXPORT_NO_LINK'] = '1'
            if export_sync_mode:
                env['GENTACTIX_QA_EXPORT_SYNC'] = '1'
    source = [] if bundled or appimage_launcher else [str(staged_frontend or ROOT / 'frontend')]
    command = [str(binary), f'--remote-debugging-port={debug_port}',
               '--proxy-server=http://127.0.0.1:9', *source]
    if volume:
        command = [*volume.desktop_prefix(), *command]
    app = None
    main_process = None
    known = {}
    session = f'desktop-exit-qa-{os.getpid()}'
    browser_commands = [cli, f'-s={session}', '--raw']

    def browser(*args, expect=True, timeout=45):
        result = subprocess.run([*browser_commands, *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        with (profile / 'browser.log').open('a') as log:
            print(result.stdout, result.stderr, file=log)
        if expect and (result.returncode or '### Error' in result.stdout):
            raise AssertionError('Desktop browser check failed, see ' + str(profile / 'browser.log'))
        return result.stdout.strip()

    def health():
        try:
            with urlopen(health_url, timeout=0.7) as response:
                return json.load(response)
        except OSError:
            return None

    def start_desktop(label):
        nonlocal app
        with (profile / (label + '.log')).open('wb') as log:
            app = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log, start_new_session=True)

    def observe_owned_backend(live, package=None):
        nonlocal main_process
        identity = live['build']
        pid = identity['pid']
        info = process_stat(pid)
        owner = int(info[1])
        assert is_descendant(owner, app.pid) if appimage_launcher else owner == app.pid, (
            'Backend is not owned by this desktop')
        main_process = (owner, process_stat(owner)[19])
        known[pid] = info[19]
        if package or bundled:
            expected = (package or bundled).parent / 'resources/backend/gentactix-backend'
            assert Path(f'/proc/{pid}/exe').resolve() == expected.resolve(), 'Bundle did not run the frozen API'
        if appimage_launcher:
            desktop_binary = Path(f'/proc/{owner}/exe').resolve()
            expected = desktop_binary.parent / 'resources/backend/gentactix-backend'
            assert desktop_binary.name == 'gentactix-dsh' and Path(f'/proc/{pid}/exe').resolve() == expected.resolve()
            assert b'--no-sandbox' not in Path(f'/proc/{owner}/cmdline').read_bytes().split(b'\0')
        assert identity.get('launch_id') and live['runtime']['enabled'] is False and not live['harness_started']
        return identity

    def attach_desktop_renderer(*, attach_cli=True):
        def renderer_ready():
            if app.poll() is not None:
                raise AssertionError(f'Desktop exited without a recovery window ({app.returncode})')
            try:
                with urlopen(f'http://127.0.0.1:{debug_port}/json/list', timeout=0.7) as response:
                    return any(item['url'].startswith('file://') for item in json.load(response))
            except OSError:
                return False
        wait_for(renderer_ready, seconds=12)
        if attach_cli and native_seed is None:
            browser('attach', '--cdp', f'http://127.0.0.1:{debug_port}')

    def boot(label, attach_renderer=True):
        start_desktop(label)

        def check_started():
            if app.poll() is not None:
                raise AssertionError(f'Desktop exited before readiness ({app.returncode})')
            return health()

        # A fresh AppImage can still be extracting when an unpacked desktop
        # would already be ready. Its extraction precedes Electron's timeout.
        identity = observe_owned_backend(wait_for(check_started, seconds=45 if appimage_launcher else 20))
        if attach_renderer:
            attach_desktop_renderer()
        return identity

    def interact(action):
        return json.loads(browser('run-code', f'async page => await ({READER})(page, {json.dumps(action)})'))

    def api(path, method='GET', value=None):
        url = f'http://127.0.0.1:{backend_port}/api/{path}'
        body = None if value is None else json.dumps(value).encode()
        with urlopen(Request(url, method=method, data=body, headers={'Content-Type': 'application/json'}), timeout=3) as reply:
            return json.load(reply)

    def model_config(method='GET', value=None):
        return api('llm/config', method, value)

    def prepare_portable_reader():
        created = api('sessions/fixed-launch', 'POST', {'launch_id':uuid4().hex,
            'battle':'抗日战争-第二次长沙会战-1941.09.07至1941.10.09', 'source_version':'1.2.4'})
        sid = created['session_id']
        route = 'sessions/' + sid
        opened = api(route+'/next', 'POST', {'expected_turn':0})
        assert opened['turn_count'] == 1
        portable = api(route+'/export')
        assert portable['format']=='gentactix-session-v1'
        assert api(route, 'DELETE')['ok']
        return portable

    def prepare_import_encoding():
        portable = prepare_portable_reader()
        raw = json.dumps(portable, ensure_ascii=False, separators=(',',':')).encode('utf-8')
        prefix = b'"scenario_input":"'
        offset = raw.index(prefix) + len(prefix)
        assert raw[offset] >= 0xc0, 'Expected a Chinese description in the real portable archive'
        corrupt = raw[:offset] + b'\xff' + raw[offset+1:]
        invalid_path = profile/'受损的备份.json'
        valid_path = profile/'有效的备份.json'
        invalid_path.write_bytes(corrupt)
        valid_path.write_bytes(b'\xef\xbb\xbf'+raw)
        return {'id':portable['session']['id'], 'scenario':portable['session']['scenario_input'],
                'invalidPath':str(invalid_path), 'validPath':str(valid_path)}

    def expect_exit(identity):
        pid = identity['pid']
        start = time.monotonic()
        wait_for(lambda: not alive(pid, known[pid]) and not health(), seconds=10)
        assert 'Desktop launcher disconnected' in backend_log.read_text()
        if native_seed is None:
            browser('detach', expect=False)
        return round(time.monotonic() - start, 3)

    def cold_port_conflict(first, prepared, checkpoint, marker, saved):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Thread

        request_paths = []

        class ExistingService(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def answer(self):
                request_paths.append((self.command,self.path))
                data = b'{"fixture":"occupied port"}'
                self.send_response(200 if self.path == '/api/health' else 404)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_OPTIONS = do_POST = answer

        def close_window():
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0

        proof = (ROOT/'tools/qa/desktop_cold_port_browser.js').read_text()
        scope = {'api':f'http://127.0.0.1:{backend_port}', 'sid':prepared['id'],
                 'shot':str(evidence.resolve()/'occupied-port.png')}
        original_selection = marker.read_bytes()
        close_window()
        expect_exit(first)
        with ThreadingHTTPServer(('127.0.0.1',backend_port),ExistingService) as occupant:
            worker = Thread(target=occupant.serve_forever,daemon=True)
            worker.start()
            try:
                start_desktop('cold-start-occupied')
                attach_desktop_renderer()
                blocked = json.loads(browser('run-code', f'async page => ({proof})(page,{json.dumps({**scope,"phase":"occupied"})})'))
                assert request_paths == [('GET','/api/health')]*2, request_paths
                assert fingerprint(checkpoint)==saved and marker.read_bytes()==original_selection
            finally:
                occupant.shutdown()
                worker.join(timeout=3)
        offset = backend_log.stat().st_size
        restored = json.loads(browser('run-code', f'async page => ({proof})(page,{json.dumps({**scope,"phase":"restore"})})'))
        new = observe_owned_backend(wait_for(health,seconds=15))
        assert new['launch_id']!=first['launch_id'] and new['pid']!=first['pid']
        assert fingerprint(checkpoint)==saved and marker.read_bytes()==original_selection
        with backend_log.open('rb') as log:
            log.seek(offset)
            assert b'POST /api/sessions' not in log.read()
        advanced = interact('advance')
        assert advanced['entry']==3 and advanced['writes']==[f'/api/sessions/{prepared["id"]}/next']
        close_window()
        expect_exit(new)
        return {'artifact':artifact,'offline':blocked,'restore':restored,'explicitAdvanceEntry':3,
                'foreignRequests':request_paths,'previousBackendPid':first['pid'],'recoveredBackendPid':new['pid'],
                'unchangedCheckpointBeforeExplicitAdvance':True,'normalExitCode':0}

    def corrupt_resume_marker(first, prepared, checkpoint, marker, saved):
        proof = (ROOT/'tools/qa/desktop_resume_marker_browser.js').read_text()
        alternate = api('sessions/fixed-launch','POST',{'launch_id':uuid4().hex,
                        'battle':'抗日战争-第二次长沙会战-1941.09.07至1941.10.09','source_version':'1.2.4'})
        selected = alternate['session_id']
        assert selected!=prepared['id']
        alternate_file = checkpoint.with_name(selected+'.json')
        alternate_saved = fingerprint(alternate_file)
        corrupt = b'{"id":"' + selected.encode('ascii') + b'","archiveIdentity":'

        def close(identity):
            browser('run-code','async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15)==0
            expect_exit(identity)

        def act(phase):
            scope = {'api':f'http://127.0.0.1:{backend_port}', 'previous':prepared['id'], 'selected':selected,
                     'phase':phase,'shot':str(evidence.resolve()/'unreadable-marker.png') if phase=='blocked' else None}
            return json.loads(browser('run-code',f'async page => ({proof})(page,{json.dumps(scope)})'))

        close(first)
        marker.write_bytes(corrupt)
        offset = backend_log.stat().st_size
        second = boot('corrupt-resume-marker')
        blocked = act('blocked')
        assert marker.read_bytes()==corrupt
        with backend_log.open('rb') as log:
            log.seek(offset)
            assert f'GET /api/sessions/{prepared["id"]} HTTP'.encode() not in log.read(), 'Read the stale browser pointer'
        chosen = act('choose')
        new_marker = marker.read_bytes()
        assert json.loads(new_marker)['id']==selected
        close(second)
        third = boot('explicit-resume-after-repair')
        reopened = act('reopened')
        assert marker.read_bytes()==new_marker
        close(third)

        marker.unlink()
        fourth = boot('migrate-absent-resume-marker')
        migrated = act('migrated')
        assert marker.read_bytes()==new_marker
        close(fourth)

        marker.write_bytes(b'null')
        offset = backend_log.stat().st_size
        fifth = boot('explicitly-cleared-resume-marker')
        cleared = act('cleared')
        assert marker.read_bytes()==b'null'
        with backend_log.open('rb') as log:
            log.seek(offset)
            assert f'GET /api/sessions/{selected} HTTP'.encode() not in log.read(), 'Read an explicitly cleared pointer'
        assert fingerprint(checkpoint)==saved and fingerprint(alternate_file)==alternate_saved
        close(fifth)
        return {'artifact':artifact,'blocked':blocked,'chosen':chosen,'reopened':reopened,
                'absentMarkerMigration':migrated,'explicitClearHonored':cleared,
                'preservedCorruptMarkerBeforeExplicitSelection':True,
                'staleBrowserMirrorNotRead':True,'bothCheckpointsUnchanged':True,'normalExitCode':0}

    def checkpoint_resume_outcomes(first, prepared, checkpoint, marker, saved):
        from urllib.error import HTTPError

        proof = (ROOT/'tools/qa/desktop_checkpoint_resume_browser.js').read_text()
        original = checkpoint.read_bytes()
        original_selection = marker.read_bytes()
        alternate = api('sessions/fixed-launch','POST',{'launch_id':uuid4().hex,
                        'battle':'抗日战争-第二次长沙会战-1941.09.07至1941.10.09','source_version':'1.2.4'})
        selected = alternate['session_id']
        assert selected!=prepared['id']
        alternate_file = checkpoint.with_name(selected+'.json')
        alternate_saved = fingerprint(alternate_file)
        damage = b'{"incomplete":'

        def close(identity):
            browser('run-code','async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15)==0
            expect_exit(identity)

        def act(phase, choice):
            scope = {'api':f'http://127.0.0.1:{backend_port}', 'selected':choice, 'phase':phase}
            return json.loads(browser('run-code', f'async page => ({proof})(page,{json.dumps(scope)})'))

        def expect_read_error(status, code):
            try:
                api('sessions/'+prepared['id'])
            except HTTPError as error:
                assert error.code==status and json.load(error)['detail']['code']==code
            else:
                raise AssertionError('The private fixture did not fail with '+code)

        close(first)
        checkpoint.write_bytes(damage)
        second = boot('selected-checkpoint-unreadable')
        expect_read_error(409,'saved_session_checkpoint_unreadable')
        unreadable = act('unreadable',prepared['id'])
        assert checkpoint.read_bytes()==damage and marker.read_bytes()==original_selection
        staged = checkpoint.with_suffix('.qa-original')
        staged.write_bytes(original)
        staged.replace(checkpoint)
        resumed = act('resume',prepared['id'])
        assert fingerprint(checkpoint)==saved and marker.read_bytes()==original_selection
        close(second)

        checkpoint.unlink()
        third = boot('selected-checkpoint-missing')
        expect_read_error(404,'saved_session_missing')
        alternative = act('missing',selected)
        assert not checkpoint.exists() and fingerprint(alternate_file)==alternate_saved
        assert json.loads(marker.read_text())['id']==selected
        close(third)
        return {'artifact':artifact,'unreadable':unreadable,'resumed':resumed,'alternative':alternative,
                'nativePointerPreservedBeforeRepair':True,'nativePointerClearedOnlyForMissingArchive':True,
                'alternateCheckpointUnchanged':True,'normalExitCode':0}

    def capture_reader_payload(result):
        if not (bundled or appimage_launcher):
            return
        from tools.qa.linux_reader_payload import directory_payload

        package = Path(f'/proc/{main_process[0]}/exe').resolve(strict=True)
        payload = directory_payload(package.parent / 'resources')
        assert {'app.asar', 'backend/gentactix-backend'}.issubset(payload)
        manifest = profile / 'reader-payload.json'
        manifest.write_text(json.dumps(payload, sort_keys=True) + '\n', encoding='utf-8')
        result['readerPayloadManifest'] = str(manifest.relative_to(evidence.resolve()))

    def native_backup_formats(first):
        from backend import checkpoint_codec, documentary_text, session_store
        from tools.qa.legacy_import_pairing import fixtures, format_fixtures

        # While the dedicated CDP client owns the file chooser, a second
        # client would retain unhandled modal events from that chooser.
        attach_desktop_renderer(attach_cli=False)

        def fixture(name, value):
            path = profile/name
            path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
            return str(path)

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        document, companion, _ = fixtures()
        local, future, _, _ = format_fixtures(document, companion)
        scope = dict(mode=backup_format_mode, api=f'http://127.0.0.1:{backend_port}', debug=f'http://127.0.0.1:{debug_port}',
                     local=fixture('本机检查点.json', local), future=fixture('未知版本备份.json', future),
                     companion=fixture('旧版配套快照.json', companion), out=str(profile))
        if backup_format_mode == 'verify':
            portable = prepare_portable_reader()
            sid = portable['session']['id']
            malformed = {**portable, 'session':{**portable['session'], 'historical_definition':'错误字段'}}
            world = portable['session']['war_state']
            replay = world['history_replay']
            assert type(replay['cursor']) is int and replay['cursor'] == 1
            wrong_frame = {**world, 'history_replay':{**replay, 'cursor':True}}
            wrong_position = {**portable, 'session':{**portable['session'], 'war_state':wrong_frame}}
            scope.update(valid=fixture('有效的固定史料备份.json', portable),
                         malformed=fixture('字段损坏的备份.json', malformed),
                         wrongPosition=fixture('条号损坏的备份.json', wrong_position), sid=sid)
            if backup_format_documentary_source is not None:
                document = checkpoint_codec.decode_checkpoint_text(backup_format_documentary_source.read_text(encoding='utf-8'))
                assert session_store.is_documentary(document) and document['id'] != sid
                saved_commentary = document['history_commentary']
                assert documentary_text.has_body(saved_commentary['explanation'])
                document['history_commentary'] = {**saved_commentary, 'explanation':'\ufeff \u200b'}
                scope['blankCommentary'] = fixture('空白文书讲解备份.json', checkpoint_codec.encode(document))
        assert not api('sessions')['sessions']
        module = Path(cli).resolve().parent/'node_modules/playwright-core'
        command = ['node', str(ROOT/'tools/qa/desktop_backup_formats_browser.mjs'), str(module), json.dumps(scope)]
        observed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=65)
        log_path = profile/'native-backup-formats.log'
        log_path.write_text(observed.stdout+observed.stderr, encoding='utf-8')
        if observed.returncode:
            raise AssertionError(f'Native backup format check failed, see {log_path}')
        warm = json.loads(observed.stdout)
        result = dict(artifact=artifact, warm=warm, frozenBackendVerified=True)
        capture_reader_payload(result)
        attach_desktop_renderer()
        if backup_format_mode == 'baseline':
            assert not api('sessions')['sessions'] and not list(Path(env['GENTACTIX_SESSION_DIR']).glob('*.json'))
            close(first)
            return {**result, 'normalExitCode':0}
        assert [row['session_id'] for row in api('sessions')['sessions']] == [sid]
        checkpoint = Path(env['GENTACTIX_SESSION_DIR'])/(sid+'.json')
        assert list(checkpoint.parent.glob('*.json')) == [checkpoint]
        before = fingerprint(checkpoint)
        close(first)
        offset = backend_log.stat().st_size
        second = boot('backup-format-cold')
        cold = interact('restore')
        assert cold['id'] == sid and cold['entry'] == 2 and not cold['writes']
        assert second['pid'] != first['pid'] and second['launch_id'] != first['launch_id']
        assert fingerprint(checkpoint) == before
        with backend_log.open('rb') as log:
            log.seek(offset)
            assert b'POST /api/sessions' not in log.read()
        close(second)
        return {**result, 'cold':cold, 'checkpointUnchanged':True, 'backendRestarted':True, 'normalExitCode':0}

    def archive_open_focus(first):
        from tools.qa.x11_native_save import resize_owned_reader

        assert health()['session_count'] == 0 and alive(*main_process)
        width = verify_archive_open_focus
        bounds = resize_owned_reader(env, main_process[0], width, 780 if width == 960 else 900)
        module = Path(cli).resolve().parent/'node_modules/playwright-core'
        scope = {'api':f'http://127.0.0.1:{backend_port}','nativeDebug':f'http://127.0.0.1:{debug_port}',
                 'width':width,'engine':'chromium','out':str(profile),'baseline':archive_open_focus_baseline}
        observed = subprocess.run(['node',str(ROOT/'tools/qa/archive_open_focus.mjs'),str(module),json.dumps(scope)],
                                  capture_output=True,text=True,timeout=80,cwd=ROOT)
        (profile/'native-archive-open-focus.log').write_text(observed.stdout+observed.stderr,encoding='utf-8')
        if observed.returncode:
            raise AssertionError(f'Native archive focus check failed, see {profile / "native-archive-open-focus.log"}')
        warm = json.loads(observed.stdout)
        assert warm['nativeRenderer'] and warm['width'] == bounds['width'] and not warm['pageErrors']
        if archive_open_focus_baseline:
            assert not warm['first']['summary'] and not warm['reopened']['summary']
        else:
            assert warm['modalFocusPreserved'] and warm['tabReachedAdvance']
            assert all(warm[phase]['ariaGroupVerified'] for phase in ('first','reopened','returned'))
        sid = warm['id']
        assert warm['writes'] == ['/api/sessions/fixed-launch', f'/api/sessions/{sid}/next']
        checkpoint = Path(env['GENTACTIX_SESSION_DIR'])/(sid+'.json')
        before = fingerprint(checkpoint)
        result = {'artifact':artifact, 'warm':warm, 'nativeBounds':bounds, 'frozenBackendVerified':True}
        capture_reader_payload(result)

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        close(first)
        offset = backend_log.stat().st_size
        second = boot('archive-open-focus-cold')
        assert first['pid'] != second['pid'] and first['launch_id'] != second['launch_id']
        cold = browser('run-code', '''async page => {
          await page.locator('.workspace-clock').getByText('史料事件 2',{exact:true}).waitFor();
          return {entry:2};
        }''')
        assert json.loads(cold) == {'entry':2} and not health()['harness_started']
        assert api(f'sessions/{sid}')['turn_count'] == 1 and fingerprint(checkpoint) == before
        close(second)
        assert not re.search(rb'"(?:POST|DELETE|PUT|PATCH) /api/', backend_log.read_bytes()[offset:])
        return {**result, 'restoredEntry':2, 'checkpointUnchangedOnCold':True, 'coldWrites':0, 'normalExitCode':0}

    def launcher_shortcuts(first):
        from tools.qa.document_commentary_receipt import BATTLE, VERSION
        from tools.qa.x11_native_save import resize_owned_reader

        assert health()['session_count'] == 0 and alive(*main_process)
        seed = api('sessions/fixed-launch', 'POST', {'launch_id':uuid4().hex,
                   'battle':BATTLE, 'source_version':VERSION})
        sid = seed['session_id']
        checkpoint = Path(env['GENTACTIX_SESSION_DIR']) / f'{sid}.json'
        before = fingerprint(checkpoint)
        offset = backend_log.stat().st_size
        bounds = resize_owned_reader(env, main_process[0], 1440, 900)
        module = Path(cli).resolve().parent / 'node_modules/playwright-core'
        scope = {'api':f'http://127.0.0.1:{backend_port}', 'debug':f'http://127.0.0.1:{debug_port}',
                 'uri':(ROOT/'frontend/dist/index.html').as_uri(), 'owner':main_process[0],
                 'bounds':bounds, 'archive':sid, 'python':sys.executable, 'out':str(profile)}
        run = subprocess.run([shutil.which('node') or 'node', str(ROOT/'tools/qa/desktop_launcher_shortcuts.mjs'),
                              str(module), json.dumps(scope)], env=env, cwd=ROOT, capture_output=True,
                             text=True, timeout=60)
        log = profile/'launcher-shortcuts-browser.log'
        log.write_text(run.stdout + run.stderr, encoding='utf-8')
        if run.returncode:
            raise AssertionError(f'Native launcher shortcut check failed, see {log}')
        warm = json.loads(run.stdout)
        assert all(warm[key] is True for key in ('opensSettings', 'modalStayedOpen', 'reopenedCollapsedLauncher',
                   'settingsInputKeptFocus', 'importerStayedOpen', 'titleFocused',
                   'draftEditionPreserved', 'returnedToOriginalArchive'))
        assert warm['duplicateSettingsRead'] is False and warm['stackedSettingsDialog'] is False
        assert warm['writes'] == warm['pageErrors'] == []

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        close(first)
        second = boot('launcher-shortcuts-cold')
        assert first['launch_id'] != second['launch_id'] and first['pid'] != second['pid']
        checked = browser('run-code', '''async page => {
          await page.locator('.workspace-clock').getByText('史料事件 1',{exact:true}).waitFor();
          return page.evaluate(() => ({archive:localStorage.getItem('gentactix-session'), entry:1}));
        }''')
        assert json.loads(checked) == {'archive':sid, 'entry':1}
        assert health()['session_count'] == 1 and not health()['harness_started']
        assert api(f'sessions/{sid}')['turn_count'] == 0 and fingerprint(checkpoint) == before
        close(second)
        assert not re.search(rb'"(?:POST|DELETE|PUT|PATCH) /api/', backend_log.read_bytes()[offset:])
        return {'artifact':artifact, 'nativeBounds':bounds, 'nativeShortcuts':['Ctrl+,','Ctrl+N'],
                'warm':warm, 'restoredEntry':1, 'checkpointUnchanged':True,
                'newBackend':True, 'archiveWrites':0, 'normalExitCode':0}

    def library_startup_warnings(first):
        from tools.qa.archive_startup_warnings import INVALID
        from tools.qa.document_commentary_receipt import BATTLE, VERSION

        created = api('sessions/fixed-launch', 'POST', {'launch_id': uuid4().hex,
                      'battle': BATTLE, 'source_version': VERSION})
        sid = created['session_id']
        assert api(f'sessions/{sid}/next', 'POST', {'expected_turn': 0})['turn_count'] == 1
        store = Path(env['GENTACTIX_SESSION_DIR'])
        checkpoint = store / f'{sid}.json'
        original = checkpoint.read_bytes()

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        close(first)
        # Limit the fixture to the private store. No genuine user preferences or archives enter this run.
        (profile / 'quarantine').mkdir()
        for filename, content in INVALID.items():
            (store / filename).write_bytes(content)
        cold = boot('cold-library-warnings')
        module = Path(cli).resolve().parent / 'node_modules/playwright-core'
        scope = {'api': f'http://127.0.0.1:{backend_port}', 'debug': f'http://127.0.0.1:{debug_port}',
                 'folder': str(profile), 'store': str(store), 'sid': sid, 'pid': cold['pid'],
                 'engine': 'chromium', 'files': list(INVALID)}
        check = subprocess.run(['node', str(ROOT / 'tools/qa/archive_startup_warnings.mjs'), str(module),
                                json.dumps(scope)], capture_output=True, text=True, timeout=55, cwd=ROOT)
        (profile / 'library-warnings-browser.log').write_text(check.stdout + check.stderr, encoding='utf-8')
        if check.returncode:
            raise AssertionError('Desktop saved-library check failed, see ' + str(profile / 'library-warnings-browser.log'))
        result = json.loads(check.stdout)
        assert result['fileRenderer'] and result['sameBackend'] and result['staleWorkspaceWarnings'] == 0
        assert checkpoint.read_bytes() == original
        assert all((profile / 'quarantine' / name).read_bytes() == data for name, data in INVALID.items())
        capture_reader_payload(result)
        close(cold)
        return {'artifact': artifact, **result, 'frozenBackendVerified': bool(bundled or appimage_launcher),
                'checkpointsUnchanged': True, 'normalExitCode': 0}

    def native_model_key_draft(first):
        module = Path(cli).resolve().parent / 'node_modules/playwright-core'
        scope = {'api': f'http://127.0.0.1:{backend_port}', 'debug': f'http://127.0.0.1:{debug_port}',
                 'engine': 'chromium', 'baseline': False, 'screenshot': str(profile / 'model-settings.png')}
        check = subprocess.run(['node', str(ROOT / 'tools/qa/model_key_draft.mjs'), str(module), json.dumps(scope)],
                               capture_output=True, text=True, timeout=65, cwd=ROOT)
        (profile / 'model-settings-browser.log').write_text(check.stdout + check.stderr, encoding='utf-8')
        if check.returncode:
            raise AssertionError('Desktop model settings check failed, see ' + str(profile / 'model-settings-browser.log'))
        result = json.loads(check.stdout)
        assert result['fileRenderer'] and result['nativeLayout']['aligned'] and result['localSaveCount'] == 2
        assert result['providerRequests'] == 0 and not result['pageErrors']
        assert not result['oldDraftFollowedAddress'] and not result['changedAddressSavedWithOldDraft']

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        saved = model_config()
        keys = ('base_url', 'model', 'api_key_configured')
        assert saved['api_key_configured'] and 'api_key' not in saved and not health()['harness_started']
        vault = Path(env['GENTACTIX_LLM_CONFIG'])
        ciphertext = vault.read_bytes()
        close(first)
        second = boot('model-settings-cold')
        restored = model_config()
        assert first['pid'] != second['pid'] and not health()['harness_started']
        assert all(restored[key] == saved[key] for key in keys) and 'api_key' not in restored
        value = browser('run-code', '''async page => {
          await page.getByRole('navigation',{name:'应用菜单'}).getByRole('button',{name:'模型配置'}).press('Enter');
          const settings=page.getByRole('dialog',{name:'DSH · LLM配置'});
          const password=settings.locator('#llm-key');
          await settings.getByText('API Key · 已配置',{exact:true}).waitFor();
          return {masked:(await password.inputValue())==='', endpoint:await settings.locator('#llm-url').inputValue()};
        }''')
        assert json.loads(value) == {'masked': True, 'endpoint': saved['base_url']}
        assert vault.read_bytes() == ciphertext and not health()['harness_started']
        capture_reader_payload(result)
        close(second)
        return {'artifact': artifact, **result, 'coldConfigUnchanged': True, 'coldSecretNotDisplayed': True,
                'frozenBackendVerified': bool(bundled or appimage_launcher), 'normalExitCode': 0}

    def native_model_config_peer(first):
        from cryptography.fernet import Fernet
        from backend.llm_settings import HEADER
        from tools.qa.documentary_backup_transfer import archive_api
        from tools.qa.model_config_peer import save

        frozen = Path(f'/proc/{first["pid"]}/exe').resolve(strict=True)
        desktop_api = f'http://127.0.0.1:{backend_port}'
        vault = Path(env['GENTACTIX_LLM_CONFIG'])
        proof = (ROOT/'tools/qa/desktop_model_config_peer_browser.js').read_text(encoding='utf-8')

        def exercise(**values):
            script = f'async page => ({proof})(page,{json.dumps(dict(api=desktop_api, **values))})'
            return json.loads(browser('run-code', script, timeout=65))

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        assert health()['session_count'] == 0 and not vault.exists()
        status, seeded = save(desktop_api, model_config(), model='fixture-native-first', timeout_seconds=69,
                              api_key='native-desktop-fixture')
        assert status == 200 and seeded['api_key_configured']
        with archive_api(profile/'peer', 'initial', config_directory=vault.parent, frozen=frozen) as (peer, pid):
            assert first['pid'] != pid
            warm = exercise(phase='warm', peer=peer)
            assert warm['statuses'] == [422, 409, 200]
        snapshot = model_config()
        assert snapshot['model'] == 'fixture-native-peer' and snapshot['timeout_seconds'] == 71
        ciphertext = vault.read_bytes()
        cipher = Fernet(Path(env['GENTACTIX_VAULT_KEY_FILE']).read_bytes())
        assert json.loads(cipher.decrypt(ciphertext[len(HEADER):]))['api_key'] == 'native-peer-fixture'
        close(first)
        second = boot('model-settings-cold')
        assert first['pid'] != second['pid'] and first['launch_id'] != second['launch_id']
        cold = exercise(phase='cold')
        assert cold['writeCount'] == 0 and vault.read_bytes() == ciphertext
        assert not health()['harness_started'] and health()['session_count'] == 0
        result = {'artifact':artifact, 'warm':warm, 'cold':cold, 'bothBackendsFrozen':True,
                  'latestKeyRetained':True, 'coldConfigUnchanged':True, 'normalExitCode':0}
        capture_reader_payload(result)
        close(second)
        return result

    def slow_cold_start(first, prepared, checkpoint, marker, saved):
        proof = (ROOT/'tools/qa/desktop_slow_start_browser.js').read_text()
        original_selection = marker.read_bytes()
        delay_pid = profile/'desktop/qa-delay-pid'
        delay_gate = profile/'desktop/qa-release-backend'
        scope = {'api':f'http://127.0.0.1:{backend_port}', 'sid':prepared['id']}

        def act(phase, photo=False):
            shot = str(evidence.resolve()/f'{phase}.png') if photo else None
            return json.loads(browser('run-code', f'async page => ({proof})(page,{json.dumps({**scope,"phase":phase,"shot":shot})})',
                                      timeout=80 if phase=='timeout' else 30))

        def close_window(identity):
            browser('run-code','async page => page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15)==0
            expect_exit(identity)

        def unchanged():
            assert fingerprint(checkpoint)==saved and marker.read_bytes()==original_selection

        close_window(first)
        # Only rename link entries in a private sibling of the supplied bundle.
        # Leave the input bundle and its real backend binary untouched.
        with tempfile.TemporaryDirectory(prefix='qa-slow-', dir=bundled.parent.parent) as scratch:
            private_bundle = Path(scratch)/'bundle'
            shutil.copytree(bundled.parent,private_bundle,copy_function=os.link,symlinks=True)
            exe = private_bundle/'resources/backend/gentactix-backend'
            preserved = exe.with_name(exe.name+'.qa-original')
            command[0] = str(private_bundle/bundled.name)

            def delayed_boot(label, photo):
                delay_pid.unlink(missing_ok=True)
                delay_gate.unlink(missing_ok=True)
                exe.rename(preserved)
                exe.write_text('#!/bin/sh\n'
                               'printf "%s\\n" "$$" > "$GENTACTIX_DESKTOP_DATA/qa-delay-pid"\n'
                               'while [ ! -f "$GENTACTIX_DESKTOP_DATA/qa-release-backend" ]; do sleep 0.05; done\n'
                               'exec "$0" "$@"\n')
                exe.chmod(0o700)
                started = time.monotonic()
                start_desktop(label)
                attach_desktop_renderer()
                wait_for(lambda: delay_pid.is_file() and bool(delay_pid.read_text().strip()),seconds=8)
                pid = int(delay_pid.read_text())
                info = process_stat(pid)
                assert info and int(info[1])==app.pid, 'Expected an owned, still unready process'
                known[pid] = info[19]
                waiting = act('waiting',photo)
                assert health() is None
                unchanged()
                return started,pid,waiting

            started,slow_pid,waiting = delayed_boot('cold-start-timeout',True)
            timeout = act('timeout',True)
            seconds = round(time.monotonic()-started,2)
            assert 58<=seconds<=70, seconds
            wait_for(lambda:not alive(slow_pid,known[slow_pid]),seconds=8)
            assert health() is None
            unchanged()

            # Restore the real executable before using the same native window's retry.
            preserved.replace(exe)
            offset = backend_log.stat().st_size
            recovered = act('retry')
            new = observe_owned_backend(wait_for(health,seconds=15), package=private_bundle/bundled.name)
            assert new['pid'] not in (first['pid'],slow_pid)
            unchanged()
            close_window(new)

            _,slow_pid,automatic_wait = delayed_boot('cold-start-warms-up',False)
            preserved.replace(exe)
            delay_gate.touch()
            automatic = act('ready')
            warmed = observe_owned_backend(wait_for(health,seconds=15), package=private_bundle/bundled.name)
            assert warmed['pid']==slow_pid, 'A slow but healthy startup must not spawn a replacement'
            unchanged()
            with backend_log.open('rb') as log:
                log.seek(offset)
                requests = log.read()
                assert b'POST /api/sessions' not in requests
                # A restored reader may fetch its saved snapshot again while
                # checking outstanding work. Catalogue bootstrap runs once.
                catalog_reads = requests.count(b'GET /api/battles HTTP')
                assert catalog_reads==2, catalog_reads
            advanced = interact('advance')
            assert advanced['entry']==3 and advanced['writes']==[f'/api/sessions/{prepared["id"]}/next']
            close_window(warmed)
        return {'artifact':artifact, 'waiting':waiting, 'timeout':timeout, 'timeoutSecondsFromLaunch':seconds,
                'retry':recovered, 'automaticWaiting':automatic_wait, 'automaticReady':automatic,
                'sameOwnedBackendAfterWarmup':True,'catalogueBootstrapsAcrossBothRestores':catalog_reads,
                'unchangedCheckpointBeforeExplicitAdvance':True,'explicitAdvanceEntry':3,'normalExitCode':0}

    def appimage_upgrade_case(first):
        configured = model_config('PUT', {'base_url':'http://127.0.0.1:9/v1', 'model':'offline-upgrade-project',
                                         'timeout_seconds':47, 'api_key':'qa-local-placeholder-'+uuid4().hex})
        cfg_path = upgrade_project/'.gentactix-llm.enc'
        key_path = profile/'home/.config/GenTactix-DSH/vault.key'
        assert configured['storage']['path'] == str(cfg_path) and configured['api_key_configured']
        assert 'api_key' not in configured and cfg_path.is_file() and key_path.is_file()
        prepared = interact('prepare')
        sid = prepared['id']
        checkpoint = profile/'desktop/sessions'/(sid+'.json')
        marker = profile/'desktop/last-session.json'
        original = fingerprint(checkpoint)
        config_before, key_before = fingerprint(cfg_path), fingerprint(key_path)
        resume = json.loads(marker.read_text())
        assert resume['id'] == sid

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(),250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        close(first)
        incomplete = {}
        interrupted = {}
        if appimage_upgrade.get('truncated') or appimage_upgrade.get('corrupt'):
            installed_files = (upgrade_binary, appimage_launcher,
                               upgrade_data/'applications/gentactix-dsh.desktop',
                               upgrade_data/'icons/hicolor/512x512/apps/gentactix-dsh.png',
                               profile/'home/Desktop/gentactix-dsh.desktop')
            before = [sha(path) for path in installed_files]

            def rejection(candidate, phase, message):
                failed = subprocess.run([sys.executable, str(ROOT/'tools/install_linux.py'), str(candidate)],
                                        cwd=ROOT, env=env, capture_output=True, text=True, timeout=55)
                (profile/f'{phase}-installer.log').write_text(failed.stdout + failed.stderr, encoding='utf-8')
                assert failed.returncode == 1 and message in failed.stderr, failed.stderr
                assert 'No installed file was replaced' in failed.stderr
                assert [sha(path) for path in installed_files] == before and before[0] == old_upgrade_hash
                assert fingerprint(checkpoint) == original and not list(upgrade_data.rglob('.gtx-install-*'))
                return failed.returncode

            if appimage_upgrade.get('truncated'):
                with appimage_upgrade['new'].open('rb') as stream:
                    prefix = stream.read(1024 * 1024)
                assert len(prefix) < appimage_upgrade['new'].stat().st_size
                candidate = Path(upgrade_store.name)/'Incomplete update.AppImage'
                candidate.write_bytes(prefix)
                incomplete = {'incompleteArchiveBytes':len(prefix), 'incompleteInstallerExit':
                              rejection(candidate, 'incomplete', 'download the complete package')}
            else:
                from tools.appimage_integrity import checksum_path
                from tools.install_linux import validate_appimage

                candidate = Path(upgrade_store.name)/'损坏但长度相同.AppImage'
                shutil.copyfile(appimage_upgrade['new'], candidate)
                filesystem = validate_appimage(candidate)
                with candidate.open('rb+') as stream:
                    stream.seek(filesystem + 96)
                    block = stream.read(32)
                    assert len(block) == 32
                    stream.seek(filesystem + 96)
                    stream.write(bytes(value ^ 0xFF for value in block))
                assert candidate.stat().st_size == appimage_upgrade['new'].stat().st_size
                assert validate_appimage(candidate) == filesystem
                payload_exit = rejection(candidate, 'corrupt-payload', 'payload cannot be read completely')
                checksum_path(candidate).write_text(sha(appimage_upgrade['new'])+'\n', encoding='ascii')
                checksum_exit = rejection(candidate, 'corrupt-checksum', 'SHA-256 mismatch')
                incomplete = {'sameLengthCorruptArchiveBytes':candidate.stat().st_size,
                              'corruptPayloadInstallerExit':payload_exit, 'corruptChecksumInstallerExit':checksum_exit}
            unchanged = boot('after-rejected-update')
            recovered = interact('restore')
            assert recovered['id'] == sid and recovered['entry'] == 2 and not recovered['writes']
            assert fingerprint(checkpoint) == original and json.loads(marker.read_text()) == resume
            assert model_config()['storage']['path'] == str(cfg_path)
            close(unchanged)
            incomplete.update(installedFilesUnchanged=len(installed_files), oldAppRestoredEntry=recovered['entry'],
                              oldAppColdWrites=len(recovered['writes']))
        interrupt = appimage_upgrade.get('interrupt')
        if interrupt:
            from tools.install_linux import installed_project_root

            alternate_project = profile/'备用 配置项目'
            alternate_project.mkdir()
            boundary = {'image':upgrade_binary.name,'launcher':appimage_launcher.name}[interrupt]
            cut_after_replace = '''
import os, signal, sys
from pathlib import Path
from tools import install_linux
target_name = sys.argv.pop(1)
original = Path.replace
def replace(path, target):
    result = original(path, target)
    if path.name == target_name == Path(target).name and path.parent.name.startswith('.gtx-install-'):
        os.kill(os.getpid(), signal.SIGKILL)
    return result
Path.replace = replace
install_linux.main()
'''
            with (profile/'interrupted-installer.log').open('w', encoding='utf-8') as log:
                cut = subprocess.run([sys.executable, '-c', cut_after_replace, boundary, str(appimage_upgrade['new']),
                                      '--project-root', str(alternate_project)], cwd=ROOT, env=env,
                                     stdout=log, stderr=log, timeout=35)
            assert cut.returncode == -signal.SIGKILL, cut.returncode
            expected_project = upgrade_project if interrupt=='image' else alternate_project
            assert sha(upgrade_binary) == sha(appimage_upgrade['new'])
            assert installed_project_root(appimage_launcher) == expected_project
            assert fingerprint(checkpoint) == original and json.loads(marker.read_text()) == resume
            assert fingerprint(cfg_path) == config_before and fingerprint(key_path) == key_before
            interrupted_app = boot('after-interrupted-install')
            recovered = interact('restore')
            settings = model_config()
            assert settings['storage']['path'] == str(expected_project/'.gentactix-llm.enc')
            assert recovered['entry'] == 2 and not recovered['writes'] and recovered['id'] == sid
            assert fingerprint(checkpoint) == original and json.loads(marker.read_text()) == resume
            assert not health()['harness_started']
            close(interrupted_app)
            interrupted = {'interruptedAfter':interrupt, 'interruptedInstallerExit':cut.returncode,
                           'interruptedAppUsedCompleteNewPackage':True, 'interruptedAppProjectConfirmed':True,
                           'interruptedAppRetainedPreviousProject':expected_project == upgrade_project,
                           'interruptedAppRestoredEntry':recovered['entry'], 'interruptedAppColdWrites':len(recovered['writes'])}
        options = ('--project-root',str(upgrade_project)) if interrupt else ()
        new_hash = install_upgrade_image(appimage_upgrade['new'], 'upgrade', options)
        assert old_upgrade_hash != new_hash
        assert fingerprint(checkpoint) == original and fingerprint(cfg_path) == config_before
        second = boot('after-upgrade')
        assert second['pid'] != first['pid'] and second['launch_id'] != first['launch_id']
        restored = interact('restore')
        settings = model_config()
        preserved = (settings['storage']['path'] == str(cfg_path) and settings['model'] == configured['model'] and
                     settings['timeout_seconds'] == 47 and settings['api_key_configured'])
        assert 'api_key' not in settings and fingerprint(cfg_path) == config_before and fingerprint(key_path) == key_before
        assert restored['entry'] == 2 and not restored['writes'] and restored['id'] == sid
        assert json.loads(marker.read_text()) == resume and fingerprint(checkpoint) == original
        assert preserved != appimage_upgrade.get('baseline', False), 'The upgrade did not have the expected project route'
        advanced = interact('advance')
        assert advanced['entry'] == 3 and fingerprint(checkpoint) != original
        assert not health()['harness_started']
        close(second)
        return {'artifact':'installed-AppImage-upgrade','profile':str(profile),'oldArtifactSha256':old_upgrade_hash,
                'newArtifactSha256':new_hash,'configurationPreserved':preserved, 'encryptedConfigurationUnchanged':True,
                'userVaultKeyUnchanged':True,'checkpointUnchangedUntilExplicitAdvance':True,
                'resumeSelectionPreserved':True,'restoredEntry':restored['entry'],'coldWrites':len(restored['writes']),
                'explicitAdvanceEntry':advanced['entry'],'noModelRuntimeStarted':True, **incomplete, **interrupted}

    def checkpoint_disk_fault(first):
        from tools.qa.document_commentary_receipt import BATTLE, VERSION

        script = (ROOT/'tools/qa/desktop_checkpoint_disk_browser.js').read_text(encoding='utf-8')
        sid = api('sessions/fixed-launch', 'POST', {'launch_id':uuid4().hex, 'battle':BATTLE,
                                                  'source_version':VERSION})['session_id']
        checkpoint = session_volume / (sid + '.json')
        original = fingerprint(checkpoint)
        address = f'http://127.0.0.1:{backend_port}'

        def perform(phase):
            action = json.dumps({'api':address, 'sid':sid, 'phase':phase})
            return json.loads(browser('run-code', f'async page => await ({script})(page, {action})'))

        def close(identity):
            browser('run-code', 'async page => page.evaluate(() => { setTimeout(() => window.close(),250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(identity)

        assert perform('prepare')['entry'] == 1
        marker = profile/'desktop/last-session.json'
        wait_for(lambda: marker.is_file() and json.loads(marker.read_text()).get('id') == sid, seconds=5)
        filler = session_volume/'qa-capacity-filler'
        capacity = os.statvfs(session_volume)
        with filler.open('xb') as stream:
            os.posix_fallocate(stream.fileno(), 0, capacity.f_bavail * capacity.f_frsize)
        assert os.statvfs(session_volume).f_bavail == 0
        failed = perform('fault')
        assert failed['saveStatus'] == 507 and fingerprint(checkpoint) == original
        assert not list(session_volume.glob('*.tmp'))
        assert alive(*main_process)
        os.kill(main_process[0], signal.SIGKILL)
        crash_code = app.wait(timeout=12)
        assert crash_code in (-signal.SIGKILL, 127) if appimage_launcher else crash_code == -signal.SIGKILL
        expect_exit(first)

        second = boot('cold-while-full')
        cold = perform('cold')
        assert cold['entry'] == 1 and cold['writes'] == 0 and fingerprint(checkpoint) == original
        assert os.statvfs(session_volume).f_bavail == 0
        filler.unlink()
        assert os.statvfs(session_volume).f_bavail > 0 and perform('cold')['writes'] == 0
        retried = perform('retry')
        committed = fingerprint(checkpoint)
        assert retried['entry'] == 2 and committed != original
        close(second)
        third = boot('cold-after-retry')
        restored = perform('saved')
        assert restored['entry'] == 2 and restored['writes'] == 0 and fingerprint(checkpoint) == committed
        close(third)
        assert len({first['pid'],second['pid'],third['pid']}) == 3
        assert len({first['launch_id'],second['launch_id'],third['launch_id']}) == 3
        assert len({item['archiveInstance'] for item in (failed,cold,retried,restored)}) == 1
        status = re.findall(rf'"POST /api/sessions/{sid}/next HTTP/1\.1" (\d+)', backend_log.read_text())
        assert status == ['507','200'], 'The installed backend recorded a duplicate or unexpected advance'
        return {'artifact':artifact, 'profile':str(profile), 'privateTmpfsMiB':8, 'crashSignal':9,
                'crashExitCode':crash_code, 'normalExitCode':0, 'frozenBackendVerified':True,
                'coldWhileFull':cold, 'retry':retried, 'coldAfterRetry':restored,
                'oldCheckpointPreserved':True, 'advanceStatuses':[int(code) for code in status]}

    def startup_assets(first, prepared, checkpoint, marker, saved):
        from tools.qa.x11_native_save import dialog_keys, renderer_recovery_dialog, window_tree

        source_dist = ROOT/'frontend/dist'
        staged_dist = staged_frontend/'dist'
        index = (staged_dist/'index.html').read_text(encoding='utf-8')
        targets = re.findall(r'(?:src|href)="\./(assets/index-[\w-]+\.(?:js|css))"',index)
        assert {Path(f).suffix for f in targets} == {'.js','.css'}
        original_assets = {f:fingerprint(source_dist/f) for f in targets}
        assert original_assets == {f:fingerprint(staged_dist/f) for f in targets}
        saved_pointer = marker.read_bytes()

        def close_desktop():
            browser('run-code','async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15)==0

        def without_entry_assets(operation):
            withheld = []
            try:
                for target in targets:
                    original = staged_dist/target
                    moved = original.with_suffix(original.suffix+'.missing')
                    original.rename(moved)
                    withheld.append((moved,original))
                return operation()
            finally:
                for moved, original in withheld:
                    moved.rename(original)

        def fallback_state(screenshot):
            return json.loads(browser('run-code',f'''async page => {{
              const fallback = page.getByTestId('startup-fallback');
              const link = fallback.getByRole('link', {{name:'重新载入页面',exact:true}});
              await link.waitFor({{timeout:8000}});
              const info = await page.evaluate(() => ({{url:location.href, link:document.querySelector('[data-testid="startup-fallback"] a')?.href,
                backend:window.gentactix?.backendUrl}}));
              await page.screenshot({{path:{json.dumps(str(profile/screenshot))}}});
              return {{...info, workbenchHidden:!await page.getByTestId('map-workbench').isVisible()}};
            }}'''))

        close_desktop()
        expect_exit(first)
        offset = backend_log.stat().st_size
        def failed_start():
            return boot('startup-assets-missing'),fallback_state('startup-assets-missing.png')
        second,shown = without_entry_assets(failed_start)
        assert shown['url']==(staged_dist/'index.html').as_uri()==shown['link']
        assert shown['backend']==f'http://127.0.0.1:{backend_port}' and shown['workbenchHidden']
        assert fingerprint(checkpoint)==saved and marker.read_bytes()==saved_pointer
        browser('run-code', '''async page => await page.evaluate(() =>
          history.replaceState({classroom:true}, '', '#classroom'))''')

        restarted = json.loads(browser('run-code','''async page => {
          const fallback = page.getByTestId('startup-fallback');
          const link = fallback.getByRole('link', {name:'重新载入页面',exact:true});
          const active = page.getByTestId('map-workbench');
          const [frame] = await Promise.all([
            page.waitForEvent('framenavigated', frame => frame===page.mainFrame()),
            link.press('Enter'),
          ]);
          await active.waitFor();
          await fallback.waitFor({state:'hidden'});
          return {url:frame.url(), recovered:true, state:await page.evaluate(() => history.state)};
        }'''))
        assert restarted['url']==shown['url']+'#classroom' and restarted['state']=={'classroom':True}
        assert restarted['recovered'] and health()['build']==second
        restored = interact('restore')
        assert restored['id']==prepared['id'] and restored['entry']==2 and not restored['writes']
        assert fingerprint(checkpoint)==saved and marker.read_bytes()==saved_pointer and alive(*main_process)
        assert original_assets == {f:fingerprint(staged_dist/f) for f in targets} == {f:fingerprint(source_dist/f) for f in targets}
        with backend_log.open() as log:
            log.seek(offset)
            assert 'POST /api/sessions' not in log.read()

        close_desktop()
        exit_seconds = expect_exit(second)
        starting_document = staged_dist/'index.html'
        unavailable = staged_dist/'index.html.missing'
        offset = backend_log.stat().st_size
        starting_document.rename(unavailable)
        try:
            third = boot('startup-document-missing',attach_renderer=False)
            owner = main_process[0]
            window, _ = wait_for(lambda:renderer_recovery_dialog(env,owner),seconds=15)
            (profile/'startup-document-dialog-tree.log').write_text(window_tree(env),encoding='utf-8')
            assert fingerprint(checkpoint)==saved and marker.read_bytes()==saved_pointer
        finally:
            unavailable.rename(starting_document)
        dialog_keys(env,window,owner=owner,renderer_reopen=True)
        wait_for(lambda:renderer_recovery_dialog(env,owner) is None,seconds=8)
        browser('attach', '--cdp', f'http://127.0.0.1:{debug_port}')
        restored_from_dialog = interact('restore')
        reopened_document = json.loads(browser('run-code','async page => ({url:page.url()})'))
        assert reopened_document['url']==starting_document.as_uri()
        assert restored_from_dialog['id']==prepared['id'] and restored_from_dialog['entry']==2 and not restored_from_dialog['writes']
        assert fingerprint(checkpoint)==saved and marker.read_bytes()==saved_pointer and alive(*main_process)
        assert health()['build']==third and fingerprint(starting_document)==fingerprint(source_dist/'index.html')
        with backend_log.open() as log:
            log.seek(offset)
            assert 'POST /api/sessions' not in log.read()

        probe = (ROOT/'tools/qa/fixed_launch_reopen_browser.js').read_text(encoding='utf-8')
        pending = json.loads(browser('run-code',f'''async page => {{
          await page.evaluate(() => {{
            history.replaceState(history.state,'','#classroom');
            const original = Storage.prototype.setItem;
            Storage.prototype.setItem = function(key, value) {{
              if (this===sessionStorage && key.startsWith('gentactix-fixed-launch:'))
                throw new DOMException('QA tab persistence disabled','SecurityError');
              return original.call(this,key,value);
            }};
          }});
          const held = await ({probe})(page, {{phase:'prepare'}});
          return {{...held, url:page.url(), tabCopy:await page.evaluate(() =>
            sessionStorage.getItem('gentactix-fixed-launch:'+window.gentactix.backendUrl))}};
        }}'''))
        sid = pending['id']
        assert re.fullmatch('[a-f0-9]{12}',sid) and pending['writes']==1 and pending['tabCopy'] is None
        assert re.search(r'#classroom&gentactix-open=[a-f0-9]{32}$',pending['url'])
        pending_file = profile/'desktop'/f'pending-fixed-launch-{backend_port}.json'
        assert json.loads(pending_file.read_text())['launch_id']==pending['ticket']
        pending_checkpoint = profile/'desktop/sessions'/(sid+'.json')
        pending_digest = fingerprint(pending_checkpoint)
        assert marker.read_bytes()==saved_pointer
        offset = backend_log.stat().st_size

        def fail_pending_start():
            browser('run-code',"async page => { await page.reload({waitUntil:'domcontentloaded'}); }")
            return fallback_state('startup-pending-receipt.png')

        with_pending = without_entry_assets(fail_pending_start)
        assert with_pending['url']==with_pending['link']==pending['url'] and with_pending['workbenchHidden']
        recovery = json.loads(browser('run-code',f'''async page => {{
          const link = page.getByTestId('startup-fallback').getByRole('link',{{name:'重新载入页面',exact:true}});
          await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),link.press('Enter')]);
          if (page.url()!=={json.dumps(pending['url'])}) throw Error('Pending recovery address was lost');
          const restored = await ({probe})(page,{json.dumps({'id':sid,'ticket':pending['ticket'],'phase':'restore'})});
          await page.waitForFunction(() => location.hash==='#classroom' &&
            !Object.keys(localStorage).some(key=>key.startsWith('gentactix-archive-launch-fallback:')));
          return restored;
        }}'''))
        assert recovery['id']==sid and not recovery['writes'] and recovery['entry']==1
        assert fingerprint(pending_checkpoint)==pending_digest and fingerprint(checkpoint)==saved
        wait_for(lambda:json.loads(marker.read_text())['id']==sid and json.loads(pending_file.read_text()) is None,seconds=4)
        assert health()['build']==third
        with backend_log.open() as log:
            log.seek(offset)
            assert 'POST /api/sessions' not in log.read()
        close_desktop()
        document_exit_seconds = expect_exit(third)
        return {'artifact':artifact,'profile':str(profile),'missingAssets':targets,'startupFallbackVisible':True,
                'reloadStayedOnOriginalFile':True,'keyboardReloadRestoredReader':True,'reloadPreservedFragment':True,
                'sameBackendAfterReload':True,'savedMarkerUnchanged':True,'checkpointUnchanged':True,
                'sourceAssetsUnchanged':True,'ownedBackendExitedSeconds':exit_seconds,'restored':restored,
                'pendingStartupReceipt':{**recovery,'confirmedWrites':1,'destinationCheckpointUnchanged':True,
                    'priorCheckpointUnchanged':True,'nativeMarkerCleared':True,'tabStorageDenied':True},
                'missingIndex':{'nativeDialogVisible':True,'keyboardReopenedTrustedRenderer':True,
                    'sameBackendAfterReload':True,'ownedBackendExitedSeconds':document_exit_seconds,
                    'restored':restored_from_dialog}}

    def long_reader(first):
        full = (ROOT/'tools/qa/full_fixed_reader_browser.js').read_text()
        desktop = (ROOT/'tools/qa/desktop_long_archive_browser.js').read_text()

        def act(script, **arguments):
            payload = json.dumps({'width':1440,**arguments})
            return json.loads(browser('run-code',f'async page => await ({script})(page,{payload})',timeout=55))

        def close():
            browser('run-code','async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15)==0

        started = act(full,phase='begin')
        scope = {'id':started['id'],'identity':started['identity']}
        assert started['total']==67 and started['pid']==first['pid']
        checkpoint = profile/'desktop/sessions'/(started['id']+'.json')
        marker = profile/'desktop/last-session.json'
        advances = 0

        def read(first_entry, last_entry):
            nonlocal advances
            for cursor in range(first_entry,last_entry,6):
                result = act(full,phase='pages',**scope,**{'from':cursor,'to':min(last_entry,cursor+6)})
                advances += result['advances']
                print(f'desktop reader reached {result["to"]}/67',file=sys.stderr,flush=True)

        read(1,34)
        saved_midpoint = fingerprint(checkpoint)
        selection = json.loads(marker.read_text())
        assert selection['id']==started['id'] and selection['archiveIdentity']==started['identity']
        assert alive(*main_process)
        os.kill(main_process[0],signal.SIGKILL)
        assert app.wait(timeout=10)==-signal.SIGKILL
        crashed = expect_exit(first)

        before_reopen = backend_log.stat().st_size
        second = boot('long-reader-after-desktop-exit')
        midpoint = act(full,phase='saved',entry=34,**scope)
        assert midpoint['pid']==second['pid'] and fingerprint(checkpoint)==saved_midpoint
        with backend_log.open() as log:
            log.seek(before_reopen)
            assert 'POST /api/sessions' not in log.read()
        read(34,60)

        saved_before_interruption = fingerprint(checkpoint)
        old = second['pid']
        assert alive(old,known[old]) and is_descendant(old,main_process[0])
        os.kill(old,signal.SIGSTOP)
        try:
            pending = act(desktop,phase='pending',entry=60,**scope)
            assert pending['requestSent']
        finally:
            if alive(old,known[old]):
                os.kill(old,signal.SIGKILL)
        wait_for(lambda:not alive(old,known[old]) and not health(),seconds=10)
        assert alive(*main_process)
        recovered = act(desktop,phase='recover',entry=60,oldPid=old,**scope)
        current = health()['build']
        assert current['pid']==recovered['pid'] and current['launch_id']==recovered['launch']
        assert process_stat(current['pid'])[1]==str(main_process[0])
        known[current['pid']] = process_stat(current['pid'])[19]
        assert fingerprint(checkpoint)==saved_before_interruption
        read(60,67)
        assert advances==66
        finished = act(full,phase='complete',**scope)
        export = act(desktop,phase='export',entry=67,**scope)
        at_end = fingerprint(checkpoint)
        close()
        quit_latency = expect_exit(current)
        assert fingerprint(checkpoint)==at_end

        terminal = boot('long-reader-after-normal-quit')
        completed_again = act(full,phase='complete',**scope)
        assert terminal['pid']==completed_again['pid'] and fingerprint(checkpoint)==at_end
        close()
        expect_exit(terminal)
        return {'artifact':'source','profile':str(profile),'entries_advanced':advances,
                'desktop_crash':{'exit_code':-signal.SIGKILL,'backend_closed_seconds':crashed,'reopened':midpoint},
                'backend_interruption':recovered,'completed':finished,'desktop_export':export,
                'normal_exit':{'exit_code':0,'backend_closed_seconds':quit_latency,'reopened':completed_again},
                'checkpoints_unchanged_across_recovery':True}

    def native_reader_export(first):
        from tools.qa.x11_native_save import dialog_keys, overwrite_dialog, save_dialog, save_error_dialog, window_tree

        script = ROOT/'tools/qa/desktop_native_export_browser.js'
        node = shutil.which('node')
        playwright = Path(cli).resolve().parent/'node_modules/playwright-core'
        if not node or not playwright.is_dir():
            raise RuntimeError('Native save QA requires Node and the Playwright CLI package with playwright-core')

        def act(phase, **fields):
            payload = json.dumps({**native_seed,'phase':phase,**fields})
            result = subprocess.run([node,str(script),str(playwright),str(debug_port),payload],
                                    cwd=ROOT,capture_output=True,text=True,timeout=85)
            with (profile/'browser.log').open('a') as log:
                print(phase,result.stdout,result.stderr,file=log)
            if result.returncode:
                raise AssertionError(f'Native desktop browser phase {phase} failed, see {profile}/browser.log')
            return json.loads(result.stdout)

        def capture_dialog(label,overwrite=False,save_error=False,title=None):
            assert alive(*main_process)
            probe = save_error_dialog if save_error else (overwrite_dialog if overwrite else save_dialog)
            try:
                widget, properties = wait_for(lambda:save_error_dialog(env,main_process[0],title) if title is not None
                                             else probe(env,main_process[0]),seconds=15)
            finally:
                (profile/(label+'-tree.log')).write_text(window_tree(env))
                capture = shutil.which('import')
                if capture:
                    subprocess.run([capture,'-window','root',str(profile/(label+'.png'))],
                                   env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
            (profile/(label+'-properties.log')).write_text(properties)
            return widget

        assert b'--no-sandbox' not in Path(f'/proc/{main_process[0]}/cmdline').read_bytes().split(b'\0')
        backend_executable = str(Path(f'/proc/{first["pid"]}/exe').resolve())
        folder = profile/'home'
        destination = folder/'reader backup.json'
        downloads = folder/'Downloads'
        fragments = lambda: (
            list(folder.glob('.org.chromium.*')) + list(folder.glob('*.crdownload')) +
            list(folder.glob('.gentactix-export-*.tmp')) + list((profile/'desktop').glob('archive-export-*')))
        original = profile/'desktop/sessions'/(native_seed['id']+'.json')
        before = fingerprint(original)
        if export_sync_mode:
            data = profile/'desktop'
            log = data/'qa-export-sync.log'
            file_fault = data/'qa-export-sync-file'
            dir_fault = data/'qa-export-sync-directory'
            destination.write_bytes(b'previous classroom backup\n')
            destination.chmod(0o400)
            old = fingerprint(destination)
            file_fault.write_text('ENOSPC',encoding='ascii')
            expected = act('export')
            dialog_keys(env,capture_dialog('before-flush-choose'),destination=destination,owner=main_process[0])
            dialog_keys(env,capture_dialog('before-flush-overwrite',overwrite=True),owner=main_process[0],
                        overwrite=True,replace=True)

            def dismiss(label,title):
                box = capture_dialog(label,save_error=True,title=title)
                dialog_keys(env,box,owner=main_process[0],save_error=True,save_error_title=title)
                wait_for(lambda:not fragments(),seconds=8)
                assert not list(data.glob('archive-target-recovery-*.json'))

            receipt = {'artifact':artifact,'checkpointUnchanged':True,'expectedBytes':expected['bytes']}
            if export_sync_mode == 'baseline':
                wait_for(lambda:destination.stat().st_size==expected['bytes'] and not fragments(),seconds=18)
                assert file_fault.exists() and not log.exists()
                assert fingerprint(destination)==expected['digest']!=old
                receipt.update(oldBackupReplacedWithoutFileSync=True,unreportedFault='ENOSPC')
            else:
                dismiss('file-flush-no-space','备份磁盘空间不足')
                assert not file_fault.exists() and log.read_text().splitlines()==['file ENOSPC']
                assert fingerprint(destination)==old and destination.stat().st_mode & 0o777==0o400
                fresh = folder/'another reader backup.json'
                file_fault.write_text('EIO',encoding='ascii')
                assert act('export')==expected
                dialog_keys(env,capture_dialog('new-file-before-flush'),destination=fresh,owner=main_process[0])
                dismiss('new-file-flush-error','备份磁盘写入失败')
                assert not fresh.exists() and not file_fault.exists()

                dir_fault.write_text('EIO',encoding='ascii')
                assert act('export')==expected
                dialog_keys(env,capture_dialog('before-directory-sync-choose'),destination=destination,owner=main_process[0])
                dialog_keys(env,capture_dialog('before-directory-sync-overwrite',overwrite=True),owner=main_process[0],
                            overwrite=True,replace=True)
                dismiss('directory-sync-error','备份已保存，存储同步未确认')
                assert not dir_fault.exists() and fingerprint(destination)==expected['digest']
                assert destination.stat().st_mode & 0o777==0o400

                assert act('export')==expected
                dialog_keys(env,capture_dialog('sync-retry-new-location'),destination=fresh,owner=main_process[0])
                wait_for(lambda:fresh.is_file() and not fragments(),seconds=18)
                assert fingerprint(fresh)==expected['digest'] and not list(data.glob('archive-target-recovery-*.json'))
                assert log.read_text().splitlines()==['file ENOSPC','file EIO','file ok','directory EIO',
                                                      'file ok','directory ok']
                receipt.update(oldBackupPreservedOnFileSyncFailure=True,failedNewFileNotPublished=True,
                               finishedSaveReportedWhenDirectorySyncFailed=True,manualRetryVerified=True,
                               backupDigest=expected['digest'])
            assert fingerprint(original)==before and not list(downloads.iterdir())
            receipt['reader'] = act('saved')
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(first)
            (evidence/'result.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            return receipt
        if export_no_link_mode:
            data = profile/'desktop'
            (data/'qa-cut-export-copy').touch(exist_ok=False)
            exported = act('export')
            dialog_keys(env,capture_dialog('new-file-without-hardlinks'),destination=destination,owner=main_process[0])
            hit = data/'qa-link-rejected'
            wait_for(hit.is_file,seconds=15)
            partial = data/'qa-export-partial.json'
            owner = first
            result = {'artifact':artifact,'simulatedHardLinkFailure':'EPERM','expectedBytes':exported['bytes']}
            if export_no_link_mode=='baseline':
                wait_for(lambda:partial.exists() and partial.stat().st_size>0,seconds=12)
                proof = json.loads(partial.read_text())
                assert Path(proof['target'])==destination and destination.stat().st_size==proof['bytes']==1048576
                os.kill(main_process[0],signal.SIGKILL)
                code = app.wait(timeout=12)
                assert code==-signal.SIGKILL
                expect_exit(first)
                offset = backend_log.stat().st_size
                owner = boot('after-no-link-crash')
                state = act('saved')
                assert destination.stat().st_size==proof['bytes'] and b'/export?' not in backend_log.read_bytes()[offset:]
                result.update(desktopExitCode=code,partialFinalFileBytes=proof['bytes'],actualColdReader=state)
            else:
                wait_for(lambda:destination.is_file() and destination.stat().st_size==exported['bytes'],seconds=20)
                wait_for(lambda:not fragments(),seconds=8)
                assert (data/'qa-cut-export-copy').exists() and not partial.exists()
                assert fingerprint(destination)==exported['digest'] and fingerprint(original)==before
                destination.unlink()
                (data/'qa-race-export-destination').touch(exist_ok=False)
                assert act('export')==exported
                dialog_keys(env,capture_dialog('race-new-file-without-hardlinks'),destination=destination,owner=main_process[0])
                title = '目标备份已变化'
                error = capture_dialog('race-target-changed',save_error=True,title=title)
                tree = (profile/'race-target-changed-tree.log').read_text()
                assert any(line.lstrip().startswith(hex(error)+f' "{title}"') for line in tree.splitlines()), tree
                assert destination.read_bytes()==b'another application just saved here\n'
                assert destination.stat().st_mode & 0o777==0o600 and not partial.exists()
                dialog_keys(env,error,owner=main_process[0],save_error=True,save_error_title=title)
                wait_for(lambda:not fragments(),seconds=8)
                assert hit.read_text().splitlines()==['EPERM','EPERM']
                result.update(completeNewFile=True,digest=exported['digest'],concurrentFileUnchanged=True,
                              directCopyNeverStarted=True,actualColdReader=act('saved'))
            assert fingerprint(original)==before
            result['checkpointUnchanged'] = True
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(owner)
            return result
        if export_copy_crash_mode:
            destination.write_bytes(b'previous classroom backup\n')
            destination.chmod(0o600)
            previous = fingerprint(destination)
            unrelated = folder/'.gentactix-export-00000000-1111-2222-3333-444444444444.tmp'
            unrelated.write_bytes(b'unrelated file')
            body = act('export')
            dialog_keys(env,capture_dialog('before-copy-crash-choose'),destination=destination,owner=main_process[0])
            dialog_id = capture_dialog('before-copy-crash-confirm',overwrite=True)
            (profile/'desktop/qa-cut-export-copy').touch(exist_ok=False)
            dialog_keys(env,dialog_id,owner=main_process[0],overwrite=True,replace=True)
            reached = profile/'desktop/qa-export-partial.json'
            wait_for(lambda:reached.is_file() and reached.stat().st_size>0,seconds=15)
            partial = json.loads(reached.read_text())
            orphan = Path(partial['target'])
            assert orphan.is_relative_to(folder) and orphan.stat().st_size==partial['bytes']==1048576<body['bytes']
            assert fingerprint(destination)==previous and fingerprint(original)==before
            os.kill(main_process[0],signal.SIGKILL)
            code = app.wait(timeout=12)
            assert code==-signal.SIGKILL and orphan.is_file()
            expect_exit(first)
            offset = backend_log.stat().st_size
            second = boot('after-copy-crash')
            state = act('saved')
            assert b'/export?' not in backend_log.read_bytes()[offset:]
            assert state['entry']==67 and not state['writes'] and not state['pageErrors']
            assert fingerprint(destination)==previous and destination.stat().st_mode & 0o777==0o600
            assert fingerprint(original)==before and unrelated.read_bytes()==b'unrelated file'
            if export_copy_crash_mode=='verify':
                wait_for(lambda:not orphan.exists() and not list((profile/'desktop').glob('archive-target-recovery-*.json')),seconds=8)
            remained = orphan.exists()
            assert remained == (export_copy_crash_mode=='baseline')
            result = {'artifact':artifact,'desktopExitCode':code,'partialBytesBeforeExit':partial['bytes'],
                      'targetCopySurvivedColdReopen':remained,'originalBackupAndCheckpointUnchanged':True,
                      'unrelatedFilePreserved':True,'noAutomaticExport':True,'reopened':state}
            if not remained:
                assert not orphan.parent.exists() and not list((profile/'desktop').glob('archive-export-*'))
                retried = act('export')
                dialog_keys(env,capture_dialog('copy-crash-retry-choose'),destination=destination,owner=main_process[0])
                retry = capture_dialog('copy-crash-retry-replace',overwrite=True)
                dialog_keys(env,retry,owner=main_process[0],overwrite=True,replace=True)
                wait_for(lambda:destination.is_file() and destination.stat().st_size==retried['bytes'],seconds=18)
                assert retried==body and fingerprint(destination)==body['digest'] and fingerprint(original)==before
                assert unrelated.read_bytes()==b'unrelated file'
                result['manualRetry'] = {'bytes':body['bytes'],'digest':body['digest'],'checkpointUnchanged':True}
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(second)
            return result
        if verify_native_expanded:
            expanded = folder/'reader expanded.json'
            cancelled = act('expanded-cut',disconnect=False)
            assert not fragments() and not list(downloads.iterdir()) and not expanded.exists()
            assert save_dialog(env,main_process[0]) is None and fingerprint(original)==before
            interrupted = act('expanded-cut',disconnect=True)
            assert not fragments() and not list(downloads.iterdir()) and not expanded.exists()
            assert save_dialog(env,main_process[0]) is None and fingerprint(original)==before
            exported = act('export',expanded=True)
            assert exported['digest']==cancelled['digest']==interrupted['digest']
            assert exported['bytes']==cancelled['bytes']==interrupted['bytes']
            dialog_keys(env,capture_dialog('expanded-save'),destination=expanded,owner=main_process[0])
            wait_for(lambda:expanded.is_file() and expanded.stat().st_size==exported['bytes'],seconds=35)
            wait_for(lambda:not fragments(),seconds=10)
            assert fingerprint(expanded)==exported['digest'] and fingerprint(original)==before
            with expanded.open('rb') as payload:
                assert b'"format": "gentactix-session-v1"' in payload.read(256)
                payload.seek(-256,os.SEEK_END)
                assert payload.read().rstrip().endswith(b'}')
            rejected = act('reject-expanded',source=str(expanded))
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(first)
            second = boot('expanded-export-cold-reopen')
            restored = act('saved')
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(second)
            assert fingerprint(original)==before and fingerprint(expanded)==exported['digest']
            result = {'artifact':artifact,'profile':str(profile),'cancelled':cancelled,'interrupted':interrupted,
                      'nativeExport':exported,'expandedFile':str(expanded),'oversizedImport':rejected,
                      'coldReopen':restored,'checkpointUnchanged':True,'noPartialFiles':True}
            (evidence/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
            return result
        if verify_appimage_long_tmpdir:
            def socket_location():
                link = profile/'desktop/SingletonSocket'
                socket = Path(os.readlink(link))
                assert len(os.fsencode(socket))<=107
                assert socket.resolve(strict=True).is_relative_to(Path(env['TMPDIR']))
                return socket

            initial = act('saved')
            socket = socket_location()
            alias_directory = socket.parents[2]
            assert alias_directory.parent==Path('/tmp') and alias_directory.name.startswith('gtx-tmp.')
            process = main_process
            with (profile/'duplicate-launch.log').open('wb') as log:
                duplicate = subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=log,timeout=25)
            assert duplicate.returncode==0
            assert alive(*process) and health()['build']['pid']==first['pid']
            assert socket_location()==socket and act('saved')==initial
            assert fingerprint(original)==before
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(first)
            assert not alias_directory.exists(), 'Normal exit leaked the launcher alias'
            secondary = boot('after-long-tmp-reopen')
            new_socket = socket_location()
            assert new_socket!=socket
            assert act('saved')==initial and fingerprint(original)==before
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(secondary)
            assert not new_socket.parents[2].exists()
            return {'artifact':artifact,'profile':str(profile),'backendExecutable':backend_executable,
                    'nativeRuntimeEnabled':False,'configuredTmpdirBytes':len(os.fsencode(env['TMPDIR'])),
                    'actualSocketBytes':len(os.fsencode(socket)),'socketStayedOnConfiguredTempStorage':True,
                    'duplicateKeptDesktopAndBackend':True,'normalExitsRemovedAliases':True,
                    'checkpointUnchanged':True,'coldReopen':initial}
        if verify_export_disk_full:
            assert volume and os.stat(folder).st_dev!=os.stat(original).st_dev
            assert Path(f'/proc/{main_process[0]}/uid_map').read_text().split()[0]!=str(os.geteuid())
            destination.write_bytes(b'existing classroom backup\n')
            destination.chmod(0o600)
            old_digest = fingerprint(destination)
            exported = act('export')
            chooser = capture_dialog('full-volume-choose')
            dialog_keys(env,chooser,destination=destination,owner=main_process[0])
            confirm = capture_dialog('full-volume-confirm',overwrite=True)
            volume.constrain()
            limit = shutil.disk_usage(folder)
            assert limit.free<exported['bytes'] and limit.total==12*1024*1024
            dialog_keys(env,confirm,owner=main_process[0],overwrite=True,replace=True)
            problem = capture_dialog('full-volume-error',save_error=True)
            tree = (profile/'full-volume-error-tree.log').read_text()
            assert any(line.lstrip().startswith(hex(problem)+' "备份磁盘空间不足"') for line in tree.splitlines())
            assert fingerprint(destination)==old_digest and destination.stat().st_mode & 0o777==0o600
            assert fingerprint(original)==before
            dialog_keys(env,problem,owner=main_process[0],save_error=True)
            wait_for(lambda:save_error_dialog(env,main_process[0]) is None,seconds=8)
            wait_for(lambda:not fragments(),seconds=8)
            assert list(folder.glob('*.json'))==[destination] and not list(downloads.iterdir())
            volume.expand()
            expanded = shutil.disk_usage(folder)
            assert expanded.free>exported['bytes']
            assert act('export')==exported
            dialog_keys(env,capture_dialog('expanded-volume-choose'),destination=destination,owner=main_process[0])
            confirm = capture_dialog('expanded-volume-confirm',overwrite=True)
            dialog_keys(env,confirm,owner=main_process[0],overwrite=True,replace=True)
            wait_for(lambda:destination.is_file() and destination.stat().st_size==exported['bytes'],seconds=18)
            wait_for(lambda:not fragments(),seconds=8)
            assert fingerprint(destination)==exported['digest'] and destination.stat().st_mode & 0o777==0o600
            assert fingerprint(original)==before
            state = act('saved')
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(first)
            return {'artifact':artifact,'profile':str(profile),'isolatedFilesystem':'tmpfs',
                    'backendExecutable':backend_executable,'nativeRuntimeEnabled':False,
                    'before':{'bytesCapacity':limit.total,'bytesFree':limit.free,'keptExistingBackup':True,
                              'errorTitle':'备份磁盘空间不足','noTemporaryFragments':True},
                    'after':{'bytesCapacity':expanded.total,'bytesFree':expanded.free,'replacedAfterManualRetry':True},
                    'export':exported,'checkpointUnchanged':True,'restoredReader':state}
        if verify_export_write_failure:
            destination.write_bytes(b'original classroom backup\n')
            destination.chmod(0o600)
            expected = fingerprint(destination)
            scenarios = []
            for phase, title, mode in (('read-only','备份目录不可写',0o600),('changed','目标备份已变化',0o640),
                                       ('edited','目标备份已变化',0o640),('removed','目标备份已变化',None)):
                exported = act('export')
                chooser = capture_dialog('fault-choose-'+phase)
                dialog_keys(env,chooser,destination=destination,owner=main_process[0])
                confirm = capture_dialog('fault-confirm-'+phase,overwrite=True)
                assert fingerprint(destination)==expected
                try:
                    if phase=='read-only':
                        folder.chmod(0o500)
                        assert not os.access(folder,os.W_OK), 'Use the probe with a regular Linux account'
                    elif phase=='changed':
                        substitute = folder/'from-editor.tmp'
                        substitute.write_bytes(b'independent newer edit\n')
                        substitute.chmod(0o640)
                        substitute.replace(destination)
                        expected = fingerprint(destination)
                    elif phase=='edited':
                        inode = destination.stat().st_ino
                        destination.write_bytes(b'updated in place by an editor\n')
                        assert destination.stat().st_ino==inode
                        expected = fingerprint(destination)
                    else:
                        destination.unlink()
                        expected = None
                    dialog_keys(env,confirm,owner=main_process[0],overwrite=True,replace=True)
                    problem = capture_dialog('fault-error-'+phase,save_error=True)
                    windows = (profile/('fault-error-'+phase+'-tree.log')).read_text()
                    row = next(line for line in windows.splitlines() if line.lstrip().startswith(hex(problem)+' '))
                    assert fingerprint(original)==before
                    if mode is None:
                        assert not destination.exists(), 'A removed target must not be recreated'
                    else:
                        assert fingerprint(destination)==expected and destination.stat().st_mode & 0o777==mode
                    scenarios.append({'fault':phase,'destinationUnchanged':True,'errorTitle':row.split('"')[1],
                                      'specificMessage':f'"{title}"' in row})
                    dialog_keys(env,problem,owner=main_process[0],save_error=True)
                    wait_for(lambda:save_error_dialog(env,main_process[0]) is None,seconds=8)
                    wait_for(lambda:not fragments(),seconds=8)
                finally:
                    if phase=='read-only':
                        folder.chmod(0o755)
            retried = act('export')
            assert retried==exported
            output = folder/'retry backup.json'
            dialog_keys(env,capture_dialog('retry-after-write-failures'),destination=output,owner=main_process[0])
            wait_for(lambda:output.is_file() and output.stat().st_size==retried['bytes'],seconds=18)
            wait_for(lambda:not fragments(),seconds=8)
            assert fingerprint(output)==retried['digest'] and not destination.exists()
            assert not list(downloads.iterdir()) and fingerprint(original)==before
            state = act('saved')
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(first)
            result = {'artifact':artifact,'profile':str(profile),'scenarios':scenarios,
                      'backendExecutable':backend_executable,'nativeRuntimeEnabled':False,
                      'retry':retried,'checkpointUnchanged':True,'readerAfterRetry':state}
            (profile/'write-failure.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
            assert all(scenario['specificMessage'] for scenario in scenarios), 'Unclear native write-failure feedback'
            return result
        if verify_export_dialog_crash:
            def staged():
                return sorted(p for p in (profile/'desktop').glob('archive-export-*/archive.json')
                              if not p.parent.is_symlink())

            unrelated = profile/'desktop/archive-export-Other1'
            unrelated.mkdir(mode=0o700)
            keep = unrelated/'personal-note.txt'
            keep.write_bytes(b'leave this alone')
            pointer = profile/'desktop/archive-export-Link01'
            pointing_to = profile/'project/archive.json'
            pointing_to.write_bytes(b'not an export staging file')
            pointer.symlink_to(pointing_to.parent,target_is_directory=True)
            earlier_partial = profile/'desktop/archive-export-Old123'
            earlier_partial.mkdir(mode=0o700)
            (earlier_partial/'archive.json.crdownload').write_bytes(b'private interrupted export')
            destination.write_bytes(b'previous class backup\n')
            destination.chmod(0o600)
            prior = fingerprint(destination)
            phases = []
            owner = first
            for phase in ('chooser','overwrite'):
                exported = act('export')
                chooser = capture_dialog('before-crash-'+phase)
                if phase=='overwrite':
                    dialog_keys(env,chooser,destination=destination,owner=main_process[0])
                    capture_dialog('before-crash-confirmation',overwrite=True)
                candidates = [p for p in staged() if p.stat().st_size==exported['bytes']]
                assert candidates and all(fingerprint(p)==exported['digest'] for p in candidates)
                assert fingerprint(destination)==prior and not list(folder.glob('.gentactix-export-*.tmp'))
                assert alive(*main_process) and is_descendant(main_process[0],app.pid)
                os.kill(main_process[0],signal.SIGKILL)
                code = app.wait(timeout=12)
                assert code in (-signal.SIGKILL,127) if appimage_launcher else code==-signal.SIGKILL
                expect_exit(owner)
                assert fingerprint(destination)==prior and fingerprint(original)==before
                before_reopen = backend_log.stat().st_size
                remaining_after_exit = len(staged())
                owner = boot('after-crash-'+phase)
                restored = act('saved')
                assert save_dialog(env,main_process[0]) is None and overwrite_dialog(env,main_process[0]) is None
                assert b'/export?' not in backend_log.read_bytes()[before_reopen:]
                assert fingerprint(destination)==prior and destination.stat().st_mode & 0o777==0o600
                assert fingerprint(original)==before and keep.read_bytes()==b'leave this alone'
                assert pointer.is_symlink() and pointing_to.read_bytes()==b'not an export staging file'
                assert not list(downloads.iterdir()) and not list(folder.glob('.gentactix-export-*.tmp'))
                assert list(folder.glob('*.json'))==[destination]
                phases.append({'interruptedAt':phase,'launcherExitCode':code,'desktopSignal':signal.SIGKILL.value,
                               'stagedAfterExit':remaining_after_exit,
                               'stagedAfterColdReopen':len(staged()),'originalAndExistingBackupUnchanged':True,
                               'noAutomaticExport':True,'reopened':restored})
            retried = act('export')
            retry_path = folder/'retry backup.json'
            dialog_keys(env,capture_dialog('retry-after-crashes'),destination=retry_path,owner=main_process[0])
            wait_for(lambda:retry_path.is_file() and retry_path.stat().st_size==retried['bytes'],seconds=18)
            assert fingerprint(retry_path)==retried['digest'] and fingerprint(original)==before
            assert fingerprint(destination)==prior and not list(downloads.iterdir())
            if not any(phase['stagedAfterColdReopen'] for phase in phases):
                wait_for(lambda:not staged(),seconds=8)
            act('close')
            assert app.wait(timeout=15)==0
            expect_exit(owner)
            result = {'artifact':artifact,'profile':str(profile),'crashes':phases,'unrelatedDirectoryPreserved':True,
                      'backendExecutable':backend_executable,'nativeRuntimeEnabled':False,
                      'unrelatedSymlinkPreserved':True,'startupRemovedPartialDownload':not earlier_partial.exists(),
                      'manualRetry':{'bytes':retried['bytes'],'digest':retried['digest'],'originalFilesUnchanged':True}}
            (profile/'crash-restart.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
            assert all(phase['stagedAfterColdReopen']==0 for phase in phases), 'Abandoned export bytes survived restart'
            assert result['startupRemovedPartialDownload'], 'A recognised partial export survived restart'
            return result
        cancelled = act('export')
        dialog_keys(env,capture_dialog('cancel'),owner=main_process[0])
        wait_for(lambda:save_dialog(env,main_process[0]) is None,seconds=8)
        wait_for(lambda:not fragments(),seconds=8)
        assert not destination.exists() and not list(folder.glob('*.json')) and not list(downloads.iterdir())

        assert act('export')==cancelled
        dialog_keys(env,capture_dialog('save-new'),destination=destination,owner=main_process[0])
        try:
            wait_for(lambda:destination.is_file() and destination.stat().st_size==cancelled['bytes'],seconds=18)
        except AssertionError:
            (profile/'save-new-unconfirmed-tree.log').write_text(window_tree(env))
            capture = shutil.which('import')
            if capture:
                subprocess.run([capture,'-window','root',str(profile/'save-new-unconfirmed.png')],
                               env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
            raise
        wait_for(lambda:not fragments(),seconds=8)
        assert fingerprint(destination)==cancelled['digest']

        # An existing file survives declining the app's overwrite confirmation.
        prior_file = b'{"fixture":"pre-existing backup"}\n'
        destination.write_bytes(prior_file)
        destination.chmod(0o600)
        assert act('export')==cancelled
        chooser = capture_dialog('overwrite-choose')
        dialog_keys(env,chooser,destination=destination,owner=main_process[0])
        prompt = capture_dialog('overwrite-confirmation',overwrite=True)
        assert destination.read_bytes()==prior_file
        dialog_keys(env,prompt,owner=main_process[0],overwrite=True)
        wait_for(lambda:overwrite_dialog(env,main_process[0]) is None,seconds=8)
        wait_for(lambda:save_dialog(env,main_process[0]) is None,seconds=8)
        wait_for(lambda:not fragments(),seconds=8)
        assert (destination.read_bytes()==prior_file and destination.stat().st_mode & 0o777==0o600
                and not list(downloads.iterdir()) and fingerprint(original)==before)

        saved = act('export')
        assert saved==cancelled
        dialog_keys(env,capture_dialog('replace-choose'),destination=destination,owner=main_process[0])
        confirm = capture_dialog('replace-confirmation',overwrite=True)
        assert destination.read_bytes()==prior_file
        dialog_keys(env,confirm,owner=main_process[0],overwrite=True,replace=True)
        wait_for(lambda:destination.is_file() and destination.stat().st_size==saved['bytes'],seconds=18)
        wait_for(lambda:overwrite_dialog(env,main_process[0]) is None,seconds=8)
        wait_for(lambda:save_dialog(env,main_process[0]) is None,seconds=8)
        wait_for(lambda:not fragments(),seconds=8)
        assert fingerprint(destination)==saved['digest'] and list(folder.glob('*.json'))==[destination]
        assert destination.stat().st_mode & 0o777==0o600
        assert not list(downloads.iterdir()) and fingerprint(original)==before
        guard = urlencode({'expected_archive_instance':native_seed['instance'],
                           'expected_dataset_hash':native_seed['digest']})
        assert api(f'sessions/{native_seed["id"]}?{guard}',method='DELETE')['ok'] and not original.exists()
        imported = act('import',source=str(destination))
        roundtrip_checkpoint = fingerprint(original)
        act('close')
        assert app.wait(timeout=15)==0
        expect_exit(first)
        second = boot('native-export-reimport-cold')
        restored = act('saved')
        assert fingerprint(original)==roundtrip_checkpoint and fingerprint(destination)==saved['digest']
        act('close')
        assert app.wait(timeout=15)==0
        expect_exit(second)
        return {'artifact':artifact,'profile':str(profile),'nativeDialogExercised':True,'cancelLeftNoFile':True,
                'backendExecutable':backend_executable,'nativeRuntimeEnabled':False,
                'createdNewFile':True,'declinedOverwritePreservedExistingFile':True,'explicitlyReplacedExistingFile':True,
                'preservedExistingPermissions':True,
                'savedFile':str(destination),'export':saved,'originalUnchangedUntilExplicitRemoval':True,
                'reimported':imported,'coldReopen':restored}

    server = subprocess.Popen([xvfb, '-displayfd', '1', '-screen', '0', '1600x1000x24', '-nolisten', 'tcp'],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        if not select.select([server.stdout], [], [], 5)[0]:
            raise AssertionError('No display allocated for the private X server')
        display = server.stdout.readline().decode().strip()
        assert display.isdigit()
        env['DISPLAY'] = ':' + display
        first = boot('before-crash', attach_renderer=not backup_format_mode)
        if backup_format_mode:
            return native_backup_formats(first)
        if verify_launcher_shortcuts:
            return launcher_shortcuts(first)
        if appimage_upgrade:
            return appimage_upgrade_case(first)
        if verify_library_startup_warnings:
            return library_startup_warnings(first)
        if verify_model_key_draft:
            return native_model_key_draft(first)
        if verify_model_config_peer:
            return native_model_config_peer(first)
        if verify_model_gateway_receipt:
            probe = (ROOT/'tools/qa/desktop_model_gateway_receipt.js').read_text(encoding='utf-8')
            def exercise(phase):
                scope = dict(api=f'http://127.0.0.1:{backend_port}',phase=phase)
                return json.loads(browser('run-code',f'async page => await ({probe})(page, {json.dumps(scope)})'))
            def close(current):
                browser('run-code','async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
                assert app.wait(timeout=15)==0
                expect_exit(current)

            warm = exercise('warm')
            vault = Path(model_config()['storage']['path']).resolve()
            assert vault.is_relative_to(profile)
            before = fingerprint(vault)
            assert not health()['harness_started'] and health()['session_count']==0
            close(first)
            after = boot('after-model-gateway-receipt')
            cold = exercise('cold')
            assert first['launch_id']!=after['launch_id'] and fingerprint(vault)==before
            assert not health()['harness_started'] and health()['session_count']==0
            close(after)
            return dict(artifact='installed-AppImage' if appimage_launcher else 'bundled-directory',warm=warm,cold=cold,
                        sameEncryptedConfiguration=True,newBackend=True,noModelCalls=True,noArchives=True)
        if verify_archive_open_focus is not None:
            return archive_open_focus(first)
        if verify_checkpoint_disk_full:
            return checkpoint_disk_fault(first)
        if native_seed is not None:
            return native_reader_export(first)
        if verify_long_reader:
            return long_reader(first)
        install_config_ui = None
        if expected_install_config is not None:
            configured_model = 'offline-packaged-fixture'
            assert Path(model_config()['storage']['path']) == expected_install_config
            script = (ROOT/'tools/qa/desktop_package_config_save_browser.js').read_text(encoding='utf-8')
            scope = dict(api=f'http://127.0.0.1:{backend_port}',model=configured_model,expectedPath=str(expected_install_config))
            install_config_ui = json.loads(browser('run-code',f'async page => await ({script})(page,{json.dumps(scope)})'))
            assert install_config_ui['savedThroughButton'] and expected_install_config.is_file()
            config_digest = fingerprint(expected_install_config)
        prepared = interact('prepare')
        checkpoint = profile / 'desktop/sessions' / (prepared['id'] + '.json')
        marker = profile / 'desktop/last-session.json'
        resume = json.loads(marker.read_text())
        if bundled or appimage_launcher:
            if isinstance(resume, str):  # Also checks previously built release candidates.
                assert resume == prepared['id']
            else:
                assert resume['id'] == prepared['id'] and resume['archiveIdentity']['dataset_hash'] == prepared['digest']
        else:
            assert resume['id'] == prepared['id'] and resume['archiveIdentity']['dataset_hash'] == prepared['digest']
            assert len(resume['archiveIdentity']['instance']) == 32, 'Resume marker did not pin the archive registration'
        saved = fingerprint(checkpoint)
        if verify_cold_port_conflict:
            return cold_port_conflict(first,prepared,checkpoint,marker,saved)
        if verify_slow_cold_start:
            return slow_cold_start(first,prepared,checkpoint,marker,saved)
        if verify_corrupt_resume_marker:
            return corrupt_resume_marker(first,prepared,checkpoint,marker,saved)
        if verify_checkpoint_resume_outcomes:
            return checkpoint_resume_outcomes(first,prepared,checkpoint,marker,saved)
        if verify_startup_assets:
            return startup_assets(first,prepared,checkpoint,marker,saved)
        narrow_focus_result = None
        if verify_narrow_archive_focus:
            from tools.qa.x11_native_save import resize_owned_reader
            probe = (ROOT / 'tools/qa/desktop_narrow_reader_focus.js').read_text()
            original_window = None
            narrow_focus_result = []
            for phase, width, height in (('wide-start',1440,900),('narrow',960,780),('wide-again',1440,900)):
                assert alive(*main_process), 'The native resize lost ownership of the reader'
                bounds = resize_owned_reader(env, main_process[0], width, height)
                if original_window is None:
                    original_window = bounds['window']
                assert bounds['window'] == original_window, 'Resize opened a different X11 window'
                action = {'phase':phase, 'width':width, 'height':height, 'api':f'http://127.0.0.1:{backend_port}',
                          'screenshot':str(evidence.resolve()/'narrow-reader-960.png') if phase == 'narrow' else None}
                row = json.loads(browser('run-code', f'async page => await ({probe})(page, {json.dumps(action)})'))
                assert (row['width'] == bounds['width'] and bounds['height']-80 <= row['height'] <= bounds['height']
                        and row['writes'] == 0)
                assert fingerprint(checkpoint) == saved and json.loads(marker.read_text()) == resume
                narrow_focus_result.append({**row, 'nativeBounds':bounds})
        fullscreen_result = None
        if verify_archive_fullscreen:
            probe = (ROOT / 'tools/qa/archive_fullscreen_browser.js').read_text()
            fullscreen_result = json.loads(browser('run-code',
                f'async page => await ({probe})(page, {json.dumps(prepared["id"])})'))
            assert fullscreen_result['entry'] == 2 and fullscreen_result['browserWrites'] == 0
            assert fingerprint(checkpoint) == saved and json.loads(marker.read_text()) == resume
        renderer_result = None
        if verify_renderer_exit:
            offset = backend_log.stat().st_size
            start = time.monotonic()
            fault = browser('run-code', """async page => {
              if (!page.url().startsWith('file://') ||
                  !await page.getByTestId('map-workbench').isVisible()) throw Error('Use the isolated desktop reader');
              const channel = await page.context().newCDPSession(page);
              const crashed = page.waitForEvent('crash',{timeout:6000});
              void channel.send('Page.crash').catch(() => {});
              await crashed;
              return {rendererCrashed:true};
            }""", expect=False)
            # The CLI can end the in-flight run as soon as its target reports
            # the injected renderer crash, before the callback returns.
            assert '"rendererCrashed":true' in fault or 'Error: Target crashed' in fault, fault
            assert alive(*main_process) and health()['build']['pid'] == first['pid'], 'Renderer exit also stopped the desktop or backend'
            browser('detach', expect=False)
            try:
                attached = browser('attach', '--cdp', f'http://127.0.0.1:{debug_port}', expect=False, timeout=12)
                visible_again = browser('run-code', """async page => {
                  await page.getByTestId('map-workbench').waitFor({timeout:8000});
                  return {readerVisible:true};
                }""", expect=False, timeout=12) if '### Error' not in attached else ''
            except subprocess.TimeoutExpired:
                visible_again = ''
            live = health()
            assert '"readerVisible":true' in visible_again, (
                'Renderer exited but the window did not recover; '
                f'same backend still responding: {live is not None and live["build"] == first}')
            visible = interact('restore')
            assert visible['id'] == prepared['id'] and visible['entry'] == 2
            assert alive(*main_process) and health()['build'] == first
            assert fingerprint(checkpoint) == saved and json.loads(marker.read_text()) == resume
            with backend_log.open() as log:
                log.seek(offset)
                assert 'POST /api/sessions' not in log.read()
            renderer_result = {'rendererCrashed':True, 'sameDesktop':True, 'sameBackend':True,
                               'checkpointUnchanged':True, 'seconds':round(time.monotonic()-start,3), **visible}
        export_result = None
        if verify_export:
            export_result = json.loads(browser('run-code', """async page => {
              const sid = await page.evaluate(() => localStorage.getItem('gentactix-session'));
              const address = await page.evaluate(() => window.gentactix.backendUrl);
              const digest = await page.evaluate(async ({address,sid}) => {
                const response = await fetch(address + '/api/sessions/' + sid + '/export?compact=true');
                const field = response.headers.get('X-GenTactix-Archive-Sha256');
                await response.body?.cancel();
                return response.ok && /^[a-f0-9]{64}$/.test(field ?? '') ? field : null;
              }, {address,sid});
              if (!digest) throw Error('File-origin renderer could not read the archive digest');
              // This CDP fixture does not observe the native save event.
              // Capture the candidate passed to the save handoff.
              await page.evaluate(() => {
                const urls = new Map(), create = URL.createObjectURL, click = HTMLAnchorElement.prototype.click;
                window.__qaArchiveCandidate = new Promise((resolve,reject) => {
                  URL.createObjectURL = function(blob) {
                    const address = create.call(this,blob);
                    urls.set(address,blob);
                    return address;
                  };
                  HTMLAnchorElement.prototype.click = function() {
                    const blob = urls.get(this.href);
                    if (!blob || !this.download) return click.call(this);
                    URL.createObjectURL = create;
                    HTMLAnchorElement.prototype.click = click;
                    blob.arrayBuffer().then(bytes => crypto.subtle.digest('SHA-256',bytes)).then(hash => {
                      const hex = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,'0')).join('');
                      resolve({name:this.download,hex});
                    },reject);
                  };
                });
              });
              await page.getByTestId('top-controls').click();
              const menu = page.getByRole('navigation',{name:'工作台菜单'});
              await menu.getByRole('button',{name:'导出紧凑史料存档',exact:true}).click();
              const candidate = await page.evaluate(() => window.__qaArchiveCandidate);
              if (candidate?.hex !== digest || !candidate.name.endsWith('_compact.json'))
                throw Error('Desktop renderer did not hand off the verified bytes');
              return {digestReadable:true,candidateVerified:true,nativeDialogNotExercised:true};
            }"""))
            assert fingerprint(checkpoint) == saved
        duplicate = None
        if appimage_launcher:
            with (profile / 'duplicate-launch.log').open('wb') as log:
                duplicate = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=log, timeout=25)
            assert duplicate.returncode == 0 and app.poll() is None
            assert health()['build']['pid'] == first['pid'], 'Duplicate launch replaced the existing backend'
            browser('run-code', "async page => { await page.reload(); await page.getByTestId('map-workbench').waitFor(); }")
            assert interact('restore')['id'] == prepared['id'], 'Duplicate launch disturbed the original window'
            assert fingerprint(checkpoint) == saved
        assert alive(*main_process)
        os.kill(main_process[0], signal.SIGKILL)
        crash_exit = app.wait(timeout=10)
        assert not alive(*main_process)
        if not appimage_launcher:
            assert crash_exit == -signal.SIGKILL
        crash_latency = expect_exit(first)
        assert fingerprint(checkpoint) == saved

        before_restore = backend_log.stat().st_size
        second = boot('after-crash')
        if expected_install_config is not None:
            settings = model_config()
            assert settings['model'] == configured_model and Path(settings['storage']['path']) == expected_install_config
            assert fingerprint(expected_install_config) == config_digest, 'Saved configuration changed on restart'
        restored = interact('restore')
        assert restored['id'] == prepared['id'] and restored['digest'] == prepared['digest']
        assert len({first['pid'], second['pid']}) == len({first['launch_id'], second['launch_id']}) == 2
        with backend_log.open() as log:
            log.seek(before_restore)
            assert 'POST /api/sessions' not in log.read()
        browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
        assert app.wait(timeout=15) == 0
        quit_latency = expect_exit(second)
        assert fingerprint(checkpoint) == saved

        third = boot('after-quit')
        advanced = interact('advance')
        assert advanced['id'] == restored['id'] and advanced['digest'] == restored['digest']
        assert len({first['pid'], second['pid'], third['pid']}) == 3
        assert len({first['launch_id'], second['launch_id'], third['launch_id']}) == 3
        replacement_result = None
        if verify_replacement:
            sid = prepared['id']
            original = json.loads(marker.read_text())
            browser('run-code', f"""async page => {{
              await page.route('**/api/sessions/{sid}/progress', route => route.fulfill({{
                status:200, json:{{active:false,progress:{{}}}}, headers:{{'access-control-allow-origin':'*'}},
              }}));
            }}""")
            created = api('sessions', 'POST', {
                'scenario': '课堂固定史料', 'battle': '抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
                'product_mode': 'analysis', 'simulation_mode': 'replay', 'history_source_only': True,
                'historical_source_version': '1.2.0',
            })
            new_id = created['session_id']
            api(f'sessions/{new_id}/init', 'POST')
            portable = api(f'sessions/{new_id}/export')
            portable['session']['id'] = sid
            api(f'sessions/{sid}', 'DELETE')
            api('sessions/import', 'POST', {'export': portable})
            replacement = api(f'sessions/{sid}')['archive_identity']
            assert replacement['dataset_hash'] != original['archiveIdentity']['dataset_hash']
            assert json.loads(marker.read_text()) == original, 'Replacement became selected before restart'
            replacement_bytes = fingerprint(checkpoint)
        browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
        assert app.wait(timeout=15) == 0
        expect_exit(third)
        if verify_replacement:
            fourth = boot('after-replacement')
            assert fourth['pid'] != third['pid']
            browser('run-code', f"""async page => {{
              await page.getByTestId('archive-was-replaced').waitFor();
              if (await page.getByTestId('map-workbench').isVisible()) throw Error('Opened a replacement on startup');
              await page.getByRole('tab',{{name:/已保存战局/}}).click();
              await page.locator('[data-session-id="{sid}"]').getByRole('button',{{name:/打开战局/}}).click();
              await page.getByTestId('map-workbench').waitFor();
              await page.getByTestId('archive-reader-edition').filter({{hasText:'1.2.0'}}).waitFor({{state:'attached'}});
            }}""")
            assert json.loads(marker.read_text()) == {'id': sid, 'archiveIdentity': replacement}
            assert fingerprint(checkpoint) == replacement_bytes
            replacement_result = {'backendPid': fourth['pid'], 'blockedAutomaticOpen': True,
                                  'explicitEdition': '1.2.0', 'checkpointUnchanged': True}
            browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(fourth)
        import_result = None
        if verify_import_receipt:
            probe = (ROOT / 'tools/qa/desktop_import_receipt_browser.js').read_text()
            import_owner = boot('before-import-receipt')
            imported = json.loads(browser('run-code', f'async page => await ({probe})(page)'))
            imported_file = profile / 'desktop/sessions' / (imported['id'] + '.json')
            imported_hash = fingerprint(imported_file)
            resume = json.loads(marker.read_text())
            assert resume['id'] == imported['id'] and resume['archiveIdentity']['instance'] == imported['instance']
            browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(import_owner)
            before_import_restore = backend_log.stat().st_size
            import_reopened = boot('after-import-receipt')
            assert import_reopened['launch_id'] != import_owner['launch_id']
            restored_import = json.loads(browser('run-code', f'async page => await ({probe})(page, {json.dumps(imported)})'))
            with backend_log.open() as log:
                log.seek(before_import_restore)
                assert 'POST /api/sessions' not in log.read()
            assert fingerprint(imported_file) == imported_hash
            browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(import_reopened)
            import_result = {'imported': imported, 'restored': restored_import, 'checkpointUnchanged': True}
        storage_result = None
        if verify_storage_reconnect:
            original = json.loads(marker.read_text())
            assert isinstance(original, dict) and original.get('archiveIdentity'), 'A pinned fixed archive is required'
            sid = original['id']
            store = profile / 'desktop/sessions'
            detached = profile / 'desktop/detached-sessions'
            current_file = store / (sid + '.json')
            original_hash = fingerprint(current_file)
            store.rename(detached)
            try:
                store.write_text('test fixture: unavailable session directory')
                storage_owner = boot('storage-detached')
                browser('run-code', f"""async page => {{
                  await page.getByRole('tab',{{name:/已保存战局/}}).click();
                  await page.getByTestId('archive-storage-unavailable').waitFor();
                  if (await page.getByText(/暂无已保存战局/).isVisible() ||
                      await page.evaluate(() => localStorage.getItem('gentactix-session')) !== {json.dumps(sid)})
                    throw Error('Directory failure looked like an empty store or erased the selection');
                }}""")
                assert json.loads(marker.read_text()) == original
            finally:
                if store.is_file():
                    store.unlink()
                if detached.is_dir() and not store.exists():
                    detached.rename(store)
            recovery_log_start = backend_log.stat().st_size
            browser('run-code', f"""async page => {{
              await page.getByRole('button',{{name:'重试读取存档',exact:true}}).click();
              const row = page.locator('[data-session-id="{sid}"]');
              await row.getByRole('button',{{name:/打开战局/}}).click();
              await page.getByTestId('map-workbench').waitFor();
            }}""")
            assert health()['build']['pid'] == storage_owner['pid']
            assert json.loads(marker.read_text()) == original and fingerprint(current_file) == original_hash
            reopened = api('sessions/' + sid)
            assert reopened['archive_identity']['instance'] == original['archiveIdentity']['instance']
            with backend_log.open() as log:
                log.seek(recovery_log_start)
                assert 'POST /api/sessions' not in log.read()
            storage_result = {'sameBackend':True, 'originalSelectionRetained':True,
                              'checkpointUnchanged':True, 'entry':reopened['turn_count'] + 1}
            browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(storage_owner)
        fixed_launch_result = None
        if verify_fixed_launch_reopen:
            probe = (ROOT / 'tools/qa/fixed_launch_reopen_browser.js').read_text()
            before = boot('before-pending-fixed-launch')
            old_selection = json.loads(marker.read_text())
            pending = json.loads(browser('run-code', f'async page => await ({probe})(page, {{phase:"prepare"}})'))
            assert pending['withheld'] and pending['writes'] == 1
            assert json.loads(marker.read_text()) == old_selection, 'The unconfirmed archive replaced the existing selection'
            sid = pending['id']
            pending_file = profile / 'desktop' / f'pending-fixed-launch-{backend_port}.json'
            assert json.loads(pending_file.read_text())['launch_id'] == pending['ticket']
            archive_file = profile / 'desktop/sessions' / (sid + '.json')
            original = fingerprint(archive_file)
            os.kill(main_process[0], signal.SIGKILL)
            app.wait(timeout=10)
            expect_exit(before)
            offset = backend_log.stat().st_size
            after = boot('after-pending-fixed-launch')
            assert before['launch_id'] != after['launch_id']
            verified = json.loads(browser('run-code', f'async page => await ({probe})(page, '
                                                       f'{json.dumps({**pending,"phase":"restore"})})'))
            assert verified['id'] == sid and verified['entry'] == 1 and verified['writes'] == 0
            assert fingerprint(archive_file) == original
            assert json.loads(pending_file.read_text()) is None
            with backend_log.open() as log:
                log.seek(offset)
                assert 'POST /api/sessions' not in log.read()
            fixed_launch_result = {**verified,'checkpointUnchanged':True,'pendingMarkerCleared':True}
            browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(after)
        fixed_delete_result = None
        if verify_fixed_delete_reopen:
            probe = (ROOT / 'tools/qa/fixed_delete_reopen_browser.js').read_text()
            before = boot('before-pending-fixed-delete')
            old_selection = json.loads(marker.read_text())
            deny_browser_storage = os.environ.get('GENTACTIX_QA_DENY_DELETE_BROWSER_STORE') == '1'
            setup = {'phase':'prepare','denyBrowserStorage':deny_browser_storage}
            pending = json.loads(browser('run-code', f'async page => await ({probe})(page, {json.dumps(setup)})'))
            assert pending['held'] and pending['writes'] == 1 and pending['survivor'] == old_selection['id']
            if deny_browser_storage:
                assert pending['nativeOnlyMarker'] is True
            assert json.loads(marker.read_text()) == old_selection
            sid = pending['id']
            pending_file = profile / 'desktop' / f'pending-fixed-deletes-{backend_port}.json'
            assert [ticket['session_id'] for ticket in json.loads(pending_file.read_text())] == [sid]
            archive_file = profile / 'desktop/sessions' / (sid + '.json')
            survivor_file = profile / 'desktop/sessions' / (pending['survivor'] + '.json')
            assert not archive_file.exists()
            original = fingerprint(survivor_file)
            os.kill(main_process[0], signal.SIGKILL)
            app.wait(timeout=10)
            expect_exit(before)
            offset = backend_log.stat().st_size
            after = boot('after-pending-fixed-delete')
            assert before['launch_id'] != after['launch_id']
            recovered = json.loads(browser('run-code', f'async page => await ({probe})(page, '
                                                        f'{json.dumps({**pending,"phase":"restore"})})'))
            assert recovered['lookupOnly'] and recovered['writes'] == 0 and recovered['id'] == sid
            assert not archive_file.exists() and fingerprint(survivor_file) == original
            assert json.loads(marker.read_text()) == old_selection
            wait_for(lambda: json.loads(pending_file.read_text()) == [], seconds=3)
            with backend_log.open() as log:
                log.seek(offset)
                assert 'DELETE /api/sessions' not in log.read()
            fixed_delete_result = {**recovered,'survivorUnchanged':True,'pendingMarkerCleared':True}
            if deny_browser_storage:
                fixed_delete_result['nativeOnlyMarker'] = True
            browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(after)
        fixed_import_result = None
        if verify_fixed_import_reopen or verify_import_encoding or verify_import_order:
            probe = (ROOT / 'tools/qa/fixed_import_reopen_browser.js').read_text()
            before = boot('before-pending-fixed-import')
            old_selection = json.loads(marker.read_text())
            setup = {'phase':'prepare', **({'encoding':prepare_import_encoding()} if verify_import_encoding else {})}
            pending = json.loads(browser('run-code', f'async page => await ({probe})(page, {json.dumps(setup)})'))
            assert pending['previewPosts'] == pending['importPosts'] == 1
            assert json.loads(marker.read_text()) == old_selection
            sid = pending['id']
            pending_file = profile / 'desktop' / f'pending-fixed-import-{backend_port}.json'
            ticket = json.loads(pending_file.read_text())
            if (bundled or appimage_launcher) and not verify_import_order:
                # Older candidates can still persist the legacy three fields.
                assert set(ticket) in ({'session_id','request_id','dataset_hash'},
                                       {'session_id','request_id','dataset_hash','revision'})
            else:
                assert set(ticket) == {'session_id','request_id','dataset_hash','revision'}
            if 'revision' in ticket:
                assert set(ticket['revision']) == {'sequence','tie'} and ticket['revision']['sequence'] > 0
                assert re.fullmatch('[a-f0-9]{16}',ticket['revision']['tie'])
            assert ticket['request_id'] == pending['ticket'] and ticket['session_id'] == sid
            stale_ticket = dict(ticket)
            if legacy_import_order_marker:
                # Persist an authentic older-format ticket before cold boot.
                # The live Electron preload/main must accept it independently
                # of the renderer, which will have no live tab copy on restart.
                del stale_ticket['revision']
                pending_file.write_text(json.dumps(stale_ticket),encoding='utf-8')
            archive_file = profile / 'desktop/sessions' / (sid + '.json')
            original = fingerprint(archive_file)
            if verify_import_encoding:
                assert pending['encodingProof']=={'invalidFilesRejectedLocally':2, 'validBomTitlePreserved':True}
                assert api('sessions/'+sid)['scenario']==setup['encoding']['scenario']
            os.kill(main_process[0], signal.SIGKILL)
            app.wait(timeout=10)
            expect_exit(before)
            offset = backend_log.stat().st_size
            after = boot('after-pending-fixed-import')
            assert before['launch_id'] != after['launch_id']
            recovered = json.loads(browser('run-code', f'async page => await ({probe})(page, '
                                                        f'{json.dumps({**pending,"phase":"restore"})})'))
            assert recovered['id'] == sid and recovered['entry'] == 2
            assert recovered['importPosts'] == recovered['previewPosts'] == 0
            assert json.loads(marker.read_text())['archiveIdentity']['instance'] == pending['instance']
            assert fingerprint(archive_file) == original
            wait_for(lambda: json.loads(pending_file.read_text()) is None, seconds=3)
            with backend_log.open() as log:
                log.seek(offset)
                assert 'POST /api/sessions' not in log.read()
            fixed_import_result = {**recovered,'checkpointUnchanged':True,'pendingMarkerCleared':True}
            if legacy_import_order_marker:
                fixed_import_result['legacyMarkerRecoveredAfterColdRestart'] = True
            if verify_import_encoding:
                assert api('sessions/'+sid)['scenario']==setup['encoding']['scenario']
                fixed_import_result.update(pending['encodingProof'],exactTitleAfterReopen=True)
            if verify_import_order:
                # Keep two genuine registrations and restore the older native
                # marker in this isolated profile to inject a stale disk copy.
                latest = json.loads(browser('run-code', f'async page => await ({probe})(page, {{"phase":"prepare"}})'))
                assert latest['old']==sid and latest['id']!=sid and latest['previewPosts']==latest['importPosts']==1
                newest_marker = json.loads(pending_file.read_text())
                tab_marker = json.loads(browser('run-code', '''async page => await page.evaluate(()=>
                  JSON.parse(sessionStorage.getItem('gentactix-fixed-import:'+window.gentactix.backendUrl)))'''))
                assert newest_marker==tab_marker and newest_marker['session_id']==latest['id']
                assert newest_marker['revision']['sequence']>ticket['revision']['sequence']
                pending_file.write_text(json.dumps(stale_ticket),encoding='utf-8')
                recent_file = profile/'desktop/sessions'/(latest['id']+'.json')
                latest_fingerprint = fingerprint(recent_file)
                offset = backend_log.stat().st_size
                browser('run-code', '''async page => {
                  await page.reload({waitUntil:'domcontentloaded'});
                  await page.getByTestId('map-workbench').waitFor();
                }''')
                ordered = json.loads(browser('run-code', f'async page => await ({probe})(page, '
                                                          f'{json.dumps({**latest,"phase":"restore"})})'))
                assert ordered['entry']==2 and ordered['id']==latest['id'] and ordered['lookupOnly']
                assert ordered['previewPosts']==ordered['importPosts']==0
                assert fingerprint(recent_file)==latest_fingerprint and fingerprint(archive_file)==original
                wait_for(lambda: json.loads(pending_file.read_text()) is None,seconds=3)
                with backend_log.open() as log:
                    log.seek(offset)
                    assert 'POST /api/sessions' not in log.read()
                fixed_import_result['receiptOrder'] = dict(ordered, sameRevisionInTabAndNative=True,
                    newerTabWon=True, bothCheckpointsUnchanged=True, staleNativeMarkerCleared=True,
                    oldMarkerWasUnversioned=legacy_import_order_marker)
            browser('run-code', 'async page => await page.evaluate(() => { setTimeout(() => window.close(), 250); })')
            assert app.wait(timeout=15) == 0
            expect_exit(after)
        return {
            'artifact': 'installed-AppImage' if appimage_launcher else 'bundled-directory' if bundled else 'source',
            'profile': str(profile), 'crashSignal': signal.SIGKILL.value, 'crashExitCode': crash_exit, 'normalExitCode': 0,
            'duplicateLauncherExitCode': duplicate.returncode if duplicate is not None else None,
            'readOnlyInstallUsedProfile': read_only_install,
            'portableDefaultUsedInstallDirectory': verify_portable_default_project,
            'installedConfigUnchangedAfterCrash': expected_install_config is not None,
            'installedConfigUI': install_config_ui,
            'waitAfterCrashSeconds': crash_latency, 'waitAfterQuitSeconds': quit_latency,
            'backendPids': [first['pid'], second['pid'], third['pid']],
            'checkpointUnchangedAcrossExits': True, 'prepared': prepared, 'restored': restored, 'advanced': advanced,
            'coldReplacement': replacement_result,
            'desktopExport': export_result,
            'desktopImportReceipt': import_result,
            'desktopStorageReconnect': storage_result,
            'desktopRendererExit': renderer_result,
            'desktopFixedLaunchReopen': fixed_launch_result,
            'desktopFixedImportReopen': fixed_import_result,
            'desktopFixedDeleteReopen': fixed_delete_result,
            'desktopArchiveFullscreen': fullscreen_result,
            'desktopNarrowArchiveFocus': narrow_focus_result,
        }
    finally:
        if app and app.poll() is None:
            os.killpg(app.pid, signal.SIGKILL)
            app.wait(timeout=10)
        if native_seed is None:
            browser('detach', expect=False)
        for pid, identity in known.items():
            if alive(pid, identity):
                os.kill(pid, signal.SIGTERM)
        server.terminate()
        server.wait(timeout=5)
        if appimage_tmp:
            appimage_tmp.cleanup()
        if upgrade_store:
            upgrade_store.cleanup()
        if volume:
            volume.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--bundled', type=Path, help='Already built, isolated Linux unpacked desktop executable')
    mode.add_argument('--appimage-launcher', type=Path, help='Launcher from an isolated AppImage test installation')
    parser.add_argument('--read-only-install', action='store_true',
                        help='Verify that a non-writable extracted installation saves settings in the profile')
    parser.add_argument('--verify-portable-default-project', action='store_true',
                        help='Verify default settings placement in a writable private portable extraction')
    parser.add_argument('--verify-replacement', action='store_true',
                        help='Reject automatic restore of a fixed archive replaced under the saved ID')
    parser.add_argument('--verify-export', action='store_true',
                        help='Verify the desktop export up to the renderer’s native save handoff')
    parser.add_argument('--verify-import-receipt', action='store_true',
                        help='Recover a held desktop import receipt and reopen the installed archive')
    parser.add_argument('--verify-storage-reconnect', action='store_true',
                        help='Open with a detached checkpoint directory, then recover without a backend restart')
    parser.add_argument('--verify-renderer-exit', action='store_true',
                        help='Terminate only the isolated Linux window renderer and verify read-only recovery')
    parser.add_argument('--verify-fixed-launch-reopen', action='store_true',
                        help='Reopen the desktop with a committed fixed launch whose reply never reached its window')
    parser.add_argument('--verify-fixed-import-reopen', action='store_true',
                        help='Reopen the desktop with a committed fixed import whose reply never reached its window')
    parser.add_argument('--verify-import-order', action='store_true',
                        help='Verify a retained tab import is selected ahead of a stale native marker after renderer reload')
    parser.add_argument('--legacy-import-order-marker', action='store_true',
                        help='With --verify-import-order, test a previous-format desktop receipt across a cold start')
    parser.add_argument('--verify-import-encoding', action='store_true',
                        help='Reject corrupt on-disk files, then import a valid UTF-8 backup and recover its held receipt')
    parser.add_argument('--verify-cold-port-conflict', action='store_true',
                        help='Recover a packaged desktop from an occupied startup port without opening the other service')
    parser.add_argument('--verify-slow-cold-start', action='store_true',
                        help='Verify visible waiting, expiry, retry and automatic readiness in a private unpacked Linux bundle')
    parser.add_argument('--verify-corrupt-resume-marker', action='store_true',
                        help='Verify damaged native resume data cannot authorize a stale browser selection')
    parser.add_argument('--verify-checkpoint-resume-outcomes', action='store_true',
                        help='Verify a corrupt or deleted checkpoint on native cold start')
    parser.add_argument('--verify-library-startup-warnings', action='store_true',
                        help='Verify that moving bad files updates the native library without warning in a healthy archive')
    parser.add_argument('--verify-model-key-draft', action='store_true',
                        help='Check the native model settings layout, key draft isolation and cold reopen with no model calls')
    parser.add_argument('--verify-model-config-peer', action='store_true',
                        help='Check invalid address rejection and two frozen backends sharing a private configuration')
    parser.add_argument('--verify-model-gateway-receipt', action='store_true',
                        help='Verify read-only recovery after a gateway 503 hides a committed settings save')
    parser.add_argument('--verify-archive-open-focus', type=int, choices=(960,1440), metavar='WIDTH',
                        help='Verify the saved entry gets keyboard focus in a real packaged window')
    parser.add_argument('--archive-open-focus-baseline', action='store_true',
                        help='Record the missing focus behavior of a previous package')
    parser.add_argument('--verify-launcher-shortcuts', action='store_true',
                        help='Run Ctrl+N and Ctrl+, on the owned source desktop through real X11 input')
    parser.add_argument('--verify-fixed-delete-reopen', action='store_true',
                        help='Reopen the desktop with a committed fixed deletion whose reply never reached its window')
    parser.add_argument('--verify-archive-fullscreen', action='store_true',
                        help='Verify keyboard fullscreen and offline notices in the isolated desktop reader')
    parser.add_argument('--verify-long-reader',action='store_true',
                        help='Run all 67 entries with a desktop exit, backend interruption and final export')
    parser.add_argument('--verify-startup-assets',action='store_true',
                        help='Restore the fixed reader after missing JS/CSS and HTML in a private source desktop copy')
    parser.add_argument('--native-export-source',type=Path,help='Private completed checkpoint for the real Linux save dialog')
    parser.add_argument('--verify-native-expanded',action='store_true',
                        help='Cancel and interrupt a large source desktop transfer, then save and check the expanded file')
    parser.add_argument('--verify-export-dialog-crash',action='store_true',
                        help='Interrupt the Linux save chooser and overwrite confirmation before writing the destination')
    parser.add_argument('--export-copy-crash-mode',choices=('baseline','verify'),
                        help='Interrupt the source desktop once the selected filesystem has a partial backup')
    parser.add_argument('--export-no-link-mode',choices=('baseline','verify'),
                        help='Simulate a destination without hard links in the isolated Linux desktop')
    parser.add_argument('--export-sync-mode',choices=('baseline','verify'),
                        help='Inject failures at file and destination-directory synchronization')
    parser.add_argument('--verify-export-write-failure',action='store_true',
                        help='Verify real Linux export write denial and a changed overwrite target')
    parser.add_argument('--verify-export-disk-full',action='store_true',
                        help='Exhaust a bounded private tmpfs and retry after expanding it inside the namespace')
    parser.add_argument('--verify-appimage-long-tmpdir',action='store_true',
                        help='Start and reopen an installed Linux AppImage with an overlong TMPDIR')
    parser.add_argument('--verify-checkpoint-disk-full', action='store_true',
                        help='Fill an isolated packaged reader checkpoint volume, crash, reopen, and retry')
    parser.add_argument('--verify-narrow-archive-focus', action='store_true',
                        help='Resize the same native X11 reader window and check fixed-archive keyboard focus')
    parser.add_argument('--backup-format-mode', choices=('baseline','verify'),
                        help='Check invalid backup formats in the isolated installed AppImage')
    parser.add_argument('--backup-format-documentary-source', type=Path,
                        help='Use an isolated public-documentary checkpoint to check blank commentary rejection')
    args = parser.parse_args()
    if args.legacy_import_order_marker and not args.verify_import_order:
        parser.error('--legacy-import-order-marker requires --verify-import-order')
    print(json.dumps(run(args.evidence, args.bundled, args.appimage_launcher, args.read_only_install,
                         args.verify_replacement, args.verify_export, args.verify_import_receipt,
                         args.verify_storage_reconnect, args.verify_renderer_exit, args.verify_fixed_launch_reopen,
                         args.verify_fixed_import_reopen, args.verify_fixed_delete_reopen, args.verify_archive_fullscreen,
                         args.verify_long_reader,args.native_export_source,args.verify_export_dialog_crash,
                         args.verify_export_write_failure,args.verify_export_disk_full,args.verify_appimage_long_tmpdir,
                         args.verify_startup_assets,args.verify_native_expanded,args.verify_checkpoint_disk_full,
                         args.verify_narrow_archive_focus,verify_import_encoding=args.verify_import_encoding,
                         verify_cold_port_conflict=args.verify_cold_port_conflict,
                         verify_slow_cold_start=args.verify_slow_cold_start,
                         verify_corrupt_resume_marker=args.verify_corrupt_resume_marker,
                         verify_checkpoint_resume_outcomes=args.verify_checkpoint_resume_outcomes,
                         verify_library_startup_warnings=args.verify_library_startup_warnings,
                         verify_model_key_draft=args.verify_model_key_draft,
                         verify_model_config_peer=args.verify_model_config_peer,
                         verify_archive_open_focus=args.verify_archive_open_focus,
                         archive_open_focus_baseline=args.archive_open_focus_baseline,
                         verify_launcher_shortcuts=args.verify_launcher_shortcuts,
                         backup_format_mode=args.backup_format_mode,
                         backup_format_documentary_source=args.backup_format_documentary_source,
                         export_copy_crash_mode=args.export_copy_crash_mode,
                         export_no_link_mode=args.export_no_link_mode,
                         export_sync_mode=args.export_sync_mode,
                         verify_portable_default_project=args.verify_portable_default_project,
                         verify_import_order=args.verify_import_order,
                         legacy_import_order_marker=args.legacy_import_order_marker,
                         verify_model_gateway_receipt=args.verify_model_gateway_receipt),
                     ensure_ascii=False, indent=2))
