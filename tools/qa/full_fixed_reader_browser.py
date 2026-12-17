"""Drive 67 fixed archive entries through Chromium and verify read-only place lists."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from urllib.request import urlopen

from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (ROOT / 'tools/qa/full_fixed_reader_browser.js').read_text()


def run(out, engines=(), browser_cache=None, transfer_source=None, expanded_export=False, interrupt_transfer=False,
        narrow_controls=False, inventory_retry=False, archive_comparison=False, complete_reader=False, paused_receipt=False,
        history_panel_load=False, resume_mirror=False, saved_list_retry=False, saved_list_stall=False,
        map_base_keyboard=False, export_identity=False, import_preview_binding=False, delete_receipt_binding=False,
        missing_session_identity=False, advance_response_binding=False, progress_session_binding=False, map_base_fallback=None,
        narrow_map_focus=None, frontend=None):
    cli = shutil.which('playwright-cli')
    frontend = (frontend or ROOT/'frontend'/'dist').resolve()
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available first')
    if (expanded_export or interrupt_transfer) and transfer_source is None:
        raise ValueError('The expanded and interruption tests need a private completed --transfer-source')
    reader_cases = (narrow_controls,inventory_retry,archive_comparison,complete_reader,paused_receipt,
                    history_panel_load,resume_mirror,saved_list_retry,saved_list_stall,map_base_keyboard,export_identity,
                    import_preview_binding,delete_receipt_binding,missing_session_identity,advance_response_binding,
                    progress_session_binding, bool(map_base_fallback), bool(narrow_map_focus))
    if any(reader_cases) and (not engines or transfer_source is not None):
        raise ValueError('The reader controls and inventory tests need engines and a new private reader')
    if sum(reader_cases) > 1:
        raise ValueError('Select one fixed-reader case per run')
    if paused_receipt and not sys.platform.startswith('linux'):
        raise ValueError('The process-suspension test needs Linux')
    out.mkdir(parents=True, exist_ok=True)
    store = Path(tempfile.mkdtemp(prefix='full-browser-', dir=out)).resolve()
    if transfer_source is not None:
        if not engines or len(set(engines)) != len(engines):
            raise ValueError('Select distinct browser engines for the private archive transfer test')
        from tools.qa.fixed_reader_library_cold import seed
        fixtures = seed(transfer_source,store/'sessions',len(engines))
        (store/'transfer-fixtures.json').write_text(json.dumps(dict(zip(engines,fixtures)))+'\n',encoding='utf-8')
    with socket.socket() as api_socket, socket.socket() as preview_socket:
        for server in (api_socket, preview_socket):
            server.bind(('127.0.0.1', 0))
        api_port, preview_port = api_socket.getsockname()[1], preview_socket.getsockname()[1]
    api = f'http://127.0.0.1:{api_port}'
    preview_url = f'http://127.0.0.1:{preview_port}'
    env = {'PATH':os.defpath, 'HOME':str(store), 'LANG':'C.UTF-8',
           'GENTACTIX_NATIVE_RUNTIME':'0', 'GENTACTIX_SESSION_DIR':str(store/'sessions'),
           'GENTACTIX_TRACE_DIR':str(store/'traces'), 'GENTACTIX_LLM_CONFIG':str(store/'model.enc'),
           'GENTACTIX_VAULT_KEY_FILE':str(store/'vault.key'),
           'GENTACTIX_DSH_HOME':str(store/'dsh-home'), 'GENTACTIX_DSH_WORKSPACE':str(store/'dsh-workspace'),
           'GENTACTIX_LLM_BASE_URL':'http://127.0.0.1:18998/v1','GENTACTIX_LLM_MODEL':'offline-browser-qa',
           'GENTACTIX_LLM_API_KEY':''}
    session = f'full-fixed-reader-{os.getpid()}'
    backend = preview = None

    def reachable(url, owner):
        if owner.poll() is not None:
            raise AssertionError(f'Isolated QA process exited with {owner.returncode}')
        try:
            with urlopen(url, timeout=1) as response:
                return response.read()
        except OSError:
            return None

    def boot(logfile, app='backend.main:app'):
        launch = uuid.uuid4().hex
        with (store / logfile).open('wb') as log:
            process = subprocess.Popen([sys.executable,'-m','uvicorn',app,'--host','127.0.0.1',
                                        '--port',str(api_port)],cwd=ROOT,stdout=log,stderr=log,
                                       env={**env,'GENTACTIX_BACKEND_LAUNCH_ID':launch})
        try:
            health = json.loads(wait_for(lambda: reachable(api+'/api/health',process), seconds=20))
            assert health['build']['pid'] == process.pid and health['build']['launch_id'] == launch
            assert health['runtime']['enabled'] is False and not health['harness_started']
            if paused_receipt and logfile == 'initial-backend.log':
                (store/'pause-owner.json').write_text(json.dumps({'pid':process.pid,'launch':launch}),encoding='utf-8')
        except BaseException:
            stop(process)
            raise
        return process

    def stop(process):
        if process is not None and process.poll() is None:
            if paused_receipt:
                process.send_signal(signal.SIGCONT)  # Also clean up after a timed-out test client.
            process.terminate()
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    def browser(*args):
        call = subprocess.run([cli,f'-s={session}','--raw',*args],cwd=ROOT,capture_output=True,text=True,timeout=50)
        with (store/'browser.log').open('a') as log:
            print(call.stdout, call.stderr, file=log)
        if call.returncode or '### Error' in call.stdout:
            raise AssertionError(f'Browser failed, see {store/"browser.log"}')
        return call.stdout.strip()

    def exercise(**action):
        response = json.loads(browser('run-code',f'async page => await ({SCRIPT})(page,{json.dumps(action)})'))
        with (store/'browser-entries.jsonl').open('a') as receipts:
            print(json.dumps(response,ensure_ascii=False),file=receipts)
        return response

    def cross_browser(phase):
        playwright = Path(cli).resolve().parent/'node_modules/playwright-core'
        browser_env = os.environ.copy()
        if browser_cache is not None:
            browser_env['PLAYWRIGHT_BROWSERS_PATH'] = str(browser_cache.resolve())
        result = subprocess.run(['node',str(ROOT/'tools/qa/cross_browser_reader.js'),str(playwright),
                                 preview_url,api,str(store),phase,','.join(engines)],
                                cwd=ROOT,env=browser_env,capture_output=True,text=True,
                                timeout=max(240,180*len(engines)) if phase=='complete' else 420 if expanded_export else 240)
        (store/(phase+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
        assert result.returncode==0, f'Cross-browser runner stopped, see {store/(phase+".log")}'
        rows = json.loads(result.stdout)
        assert len(rows)==len(engines) and all('error' not in row for row in rows), rows
        return rows

    try:
        with (store/'preview.log').open('wb') as log:
            preview = subprocess.Popen([sys.executable,'-m','http.server',str(preview_port),'--bind','127.0.0.1',
                                        '--directory',str(frontend)],cwd=ROOT,stdout=log,stderr=log)
        wait_for(lambda: reachable(preview_url,preview), seconds=10)
        fixture = ('tools.qa.archive_export_fault_fixture:app' if interrupt_transfer else
                   'tools.qa.archive_cancel_fixture:app' if narrow_controls else 'backend.main:app')
        backend = boot('initial-backend.log',fixture)
        if engines:
            phase = 'transfer' if transfer_source is not None else 'read'
            if expanded_export:
                phase = 'expanded-interrupted' if interrupt_transfer else 'expanded'
            elif interrupt_transfer:
                phase = 'interrupted'
            elif narrow_controls:
                phase = 'reflow'
            elif inventory_retry:
                phase = 'inventory'
            elif archive_comparison:
                phase = 'comparison'
            elif complete_reader:
                phase = 'complete'
            elif paused_receipt:
                phase = 'paused-receipt'
            elif history_panel_load:
                phase = 'history-panel-load'
            elif resume_mirror:
                phase = 'resume-mirror'
            elif saved_list_retry:
                phase = 'saved-list-retry'
            elif saved_list_stall:
                phase = 'saved-list-stall'
            elif map_base_keyboard:
                phase = 'map-base-keyboard'
            elif map_base_fallback:
                phase = 'map-base-fallback-' + map_base_fallback
            elif narrow_map_focus:
                phase = 'narrow-map-focus-' + narrow_map_focus
            elif export_identity:
                phase = 'export-identity'
            elif import_preview_binding:
                phase = 'import-preview-binding'
            elif delete_receipt_binding:
                phase = 'delete-receipt-binding'
            elif missing_session_identity:
                phase = 'missing-session-identity'
            elif advance_response_binding:
                phase = 'advance-response-binding'
            elif progress_session_binding:
                phase = 'progress-session-binding'
            opened = cross_browser(phase)
            if interrupt_transfer:
                logs = (store/'initial-backend.log').read_text()
                expected_exports = 3 if expanded_export else 2
                for entry in opened:
                    assert logs.count(f'GET /api/sessions/{entry["id"]}/export?') == expected_exports, entry
            checks = {store/'sessions'/(entry['id']+'.json') for entry in opened}
            assert len(checks)==len(engines)
            fingerprints = {check:fingerprint(check) for check in checks}
            stop(backend)
            backend = boot('cold-backend.log')
            restored = cross_browser('restored')
            assert all(fingerprint(check)==value for check,value in fingerprints.items())
            assert 'POST /api/sessions' not in (store/'cold-backend.log').read_text()
            result = {'opened':opened,'afterBackendRestart':restored,'checkpointsUnchanged':True,
                      'evidence':str(store.relative_to(out.resolve()))}
            (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            return result
        browser('open',preview_url+'/?backend='+api)
        first = exercise(phase='begin')
        scope = {'id':first['id'],'identity':first['identity']}
        start = time.perf_counter()
        entries = []
        for current in range(1, 67, 6):
            chunk = exercise(phase='pages', **scope, **{'from':current,'to':min(67,current+6)})
            entries.append(chunk)
            print(f'reader reached {chunk["to"]}/67',file=sys.stderr,flush=True)
        assert [item['entry'] for chunk in entries for item in chunk['durations']] == list(range(2,68))
        assert sum(chunk['advances'] for chunk in entries) == 66
        seconds = round(time.perf_counter()-start,2)
        completed = exercise(phase='complete',screenshot=str(store/'complete-390.png'),**scope)
        checkout = store / 'sessions' / (first['id']+'.json')
        before = fingerprint(checkout)
        place_previews = exercise(phase='places',**scope)
        assert fingerprint(checkout) == before
        log = (store/'initial-backend.log').read_text()
        assert log.count(f'POST /api/sessions/{first["id"]}/next ') == 66
        stop(backend)
        backend = boot('cold-backend.log')
        recovered = exercise(phase='cold',width=1440,screenshot=str(store/'complete-1440.png'),**scope)
        cold_place_previews = exercise(phase='places',width=1440,**scope)
        assert cold_place_previews['entries'] == place_previews['entries']
        assert recovered['pid'] != completed['pid'] and fingerprint(checkout) == before
        with urlopen(api+'/api/sessions/'+first['id']+'/export?compact=true',timeout=25) as response:
            wire = response.read()
        saved = json.loads(wire)
        assert saved['format'] == 'gentactix-session-v2' and saved['session']['turn_count'] == 66
        assert saved['session']['id'] == first['id'] and fingerprint(checkout) == before
        assert 'POST /api/sessions' not in (store/'cold-backend.log').read_text()
        result = {'initial':first,'entries_advanced':66,'normal_seconds':seconds,'completed':completed,
                  'cold_reopen':recovered,'checkpoint_unchanged':True,'export_bytes':len(wire),
                  'place_previews':[place_previews,cold_place_previews],
                  'first_keyboard_focus_preserved':entries[0]['keyboardFocus'][0],
                  'evidence':str(store.relative_to(out.resolve()))}
        (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        return result
    finally:
        if not engines:
            try: browser('close')
            except (AssertionError,subprocess.SubprocessError):
                pass
        stop(backend)
        stop(preview)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,help='Use an immutable candidate build instead of frontend/dist')
    parser.add_argument('--engines',nargs='+',choices=('chromium','firefox','webkit'),
                        help='Test fixed reading and cold recovery in the selected installed engines')
    parser.add_argument('--browser-cache',type=Path,help='Separate Playwright browser installation used for --engines')
    parser.add_argument('--transfer-source',type=Path,help='Run a real download and re-import of a private completed archive fixture')
    parser.add_argument('--expanded-export',action='store_true',help='Download expanded JSON and verify the real import size warning')
    parser.add_argument('--interrupt-transfer',action='store_true',
                        help='Sever the HTTP connection mid-download, then manually retry (also cancel mid-body with --expanded-export)')
    parser.add_argument('--narrow-controls',action='store_true',help='Check fixed reader controls at a 320 CSS pixel viewport')
    parser.add_argument('--inventory-retry',action='store_true',help='Check fixed-archive version lookup timeout and retry')
    parser.add_argument('--archive-comparison',action='store_true',help='Check read-only provenance comparison and version changes')
    parser.add_argument('--complete-reader',action='store_true',help='Read every entry and verify terminal keyboard focus and backup')
    parser.add_argument('--paused-receipt',action='store_true',help='Pause the private local backend after a committed final page')
    parser.add_argument('--history-panel-load',action='store_true',help='Check fixed reading and backup import without separate core frontend assets')
    parser.add_argument('--resume-mirror',action='store_true',help='Check cold recovery with a damaged browser archive selection')
    parser.add_argument('--saved-list-retry',action='store_true',help='Check keyboard recovery after failed and timed-out saved-list refreshes')
    parser.add_argument('--saved-list-stall',action='store_true',help='Check that saved-list hydration stops polling when results stop progressing')
    parser.add_argument('--map-base-keyboard',action='store_true',help='Check keyboard focus when switching the fixed reader base map')
    parser.add_argument('--map-base-fallback', choices=('baseline', 'fixed'),
                        help='Check the fixed reader after complete tile failure or a stalled provider')
    parser.add_argument('--narrow-map-focus', choices=('baseline','fixed'),
                        help='Check whether a narrow fixed-reader drawer leaves covered map controls in the tab order')
    parser.add_argument('--export-identity',action='store_true',help='Check that intact downloads from a different archive are rejected')
    parser.add_argument('--import-preview-binding',action='store_true',help='Check that confirmation can only restore the verified file')
    parser.add_argument('--delete-receipt-binding',action='store_true',help='Check that an unrelated success reply cannot hide a saved archive')
    parser.add_argument('--missing-session-identity',action='store_true',help='Check that a 404 for another archive cannot discard a saved selection')
    parser.add_argument('--advance-response-binding',action='store_true',help='Check that a mismatched page advance reply cannot invent saved reading progress')
    parser.add_argument('--progress-session-binding',action='store_true',help='Check that a foreign status cannot close a fixed reader')
    args = parser.parse_args()
    print(json.dumps(run(args.out,args.engines or (),args.browser_cache,args.transfer_source,
                         args.expanded_export,args.interrupt_transfer,args.narrow_controls,args.inventory_retry,
                         args.archive_comparison,args.complete_reader,args.paused_receipt,args.history_panel_load,
                         args.resume_mirror,args.saved_list_retry,args.saved_list_stall,args.map_base_keyboard,
                         args.export_identity,args.import_preview_binding,args.delete_receipt_binding,
                         args.missing_session_identity,args.advance_response_binding,args.progress_session_binding,
                         args.map_base_fallback,args.narrow_map_focus,args.frontend),ensure_ascii=False))
