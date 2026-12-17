"""Recover a held documentary launch after a managed Linux desktop crash."""

import argparse
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.desktop_exit_lifecycle import ROOT, alive, is_descendant, ports, process_stat
from tools.qa.document_commentary_receipt import BATTLE, VERSION
from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for


def verify(out, frontend, baseline=False, shell=None, annotations=False, *, live=None, import_archive=None,
           backend_reconnect=False, bundled=None, appimage_launcher=None, evidence_navigation=False,
           cold_progress_archive=None, reconnect_identity=False):
    if reconnect_identity and not backend_reconnect:
        raise ValueError('The identity probe requires the real backend reconnect fixture')
    packaged = bundled is not None or appimage_launcher is not None
    first_launch = bool(live and live.get('first_launch'))
    advance_cancel = bool(live and live.get('advance_cancel'))
    if live and (sum((annotations,first_launch,advance_cancel))!=1 or baseline):
        raise ValueError('Live verification requires exactly one public documentary workflow')
    if evidence_navigation and (not annotations or baseline):
        raise ValueError('Evidence navigation requires the current documentary annotation build')
    if cold_progress_archive is not None and (live or import_archive or annotations or backend_reconnect or
            not re.fullmatch(r'[a-f0-9]{12}\.json', cold_progress_archive.name) or not cold_progress_archive.is_file()):
        raise ValueError('The cold progress probe needs one isolated documentary checkpoint')
    if (bundled is not None and appimage_launcher is not None) or (packaged and (
            not (live or cold_progress_archive) or frontend is not None or shell is not None or
            import_archive is not None or backend_reconnect)):
        raise ValueError('Use one packaged desktop for an isolated documentary verification')
    frozen = None
    if bundled is not None:
        binary = bundled.resolve(strict=True)
        frozen = binary.parent / 'resources/backend/gentactix-backend'
        if not (binary.is_file() and frozen.is_file() and (binary.parent / 'resources/app.asar').is_file()):
            raise ValueError('Use an extracted packaged desktop with a frozen backend')
    elif appimage_launcher is not None:
        binary = appimage_launcher.resolve(strict=True)
        if not binary.is_file() or not os.access(binary, os.X_OK):
            raise ValueError('Use the executable launcher from an isolated AppImage installation')
    else:
        binary = ROOT / 'frontend/node_modules/electron/dist/electron'
    out.mkdir(parents=True, exist_ok=False)
    if not packaged:
        staged = out / 'frontend'
        shutil.copytree(shell or ROOT / 'frontend/electron', staged / 'electron')
        shutil.copytree(frontend, staged / 'dist')
        shutil.copytree(ROOT / 'frontend/public/icons', staged / 'public/icons')
        shutil.copy2(ROOT / 'frontend/package.json', staged / 'package.json')
        shim = out / 'fixture-python'
        shim.write_text(f'#!{sys.executable}\nimport os, sys\n'
                        "args=['tools.qa.desktop_documentary_receipt_fixture:app' if x=='backend.main:app' else x for x in sys.argv[1:]]\n"
                        f'os.execv({sys.executable!r}, [{sys.executable!r}, *args])\n', encoding='utf-8')
        shim.chmod(0o700)
    model_data = out / 'project'
    model_data.mkdir()
    desktop_data = out / 'desktop'
    desktop_data.mkdir()
    backend_port, debug_port = ports()
    backend_url = f'http://127.0.0.1:{backend_port}'
    env = {'GENTACTIX_PORT':str(backend_port),
           'GENTACTIX_NATIVE_RUNTIME':'0','GENTACTIX_PROJECT_ROOT':str(model_data),
           'GENTACTIX_DESKTOP_DATA':str(desktop_data), 'GENTACTIX_SESSION_DIR':str(desktop_data/'sessions'),
           'GENTACTIX_TRACE_DIR':str(out/'traces'), 'GENTACTIX_DSH_HOME':str(out/'dsh-home'),
           'GENTACTIX_DSH_WORKSPACE':str(out/'dsh-workspace'), 'GENTACTIX_ROLE_INDEX':str(out/'role-index.json'),
           'GENTACTIX_LLM_CONFIG':str(out/'model.enc'), 'GENTACTIX_VAULT_KEY_FILE':str(out/'vault.key'),
           'GENTACTIX_LLM_BASE_URL':'http://127.0.0.1:9/v1', 'GENTACTIX_LLM_API_KEY':'offline-desktop-qa',
           'GENTACTIX_LLM_MODEL':'offline-desktop-qa'}
    if not packaged:
        env = {**os.environ, **env, 'PYTHONPATH':str(ROOT), 'GENTACTIX_PYTHON':str(shim),
               'GENTACTIX_QA_DOCUMENTARY_DESKTOP':'1'}
    else:
        isolated_home = out / 'home'
        isolated_home.mkdir()
        env.update(PATH=os.defpath, LANG='C.UTF-8', HOME=str(isolated_home))
    if backend_reconnect:
        env['GENTACTIX_QA_DOCUMENTARY_RECONNECT'] = '1'
    if live:
        env.update(GENTACTIX_NATIVE_RUNTIME='1',
                   GENTACTIX_LLM_BASE_URL=live['relay'], GENTACTIX_LLM_MODEL=live['model'],
                   GENTACTIX_LLM_API_KEY='documentary-relay-placeholder', GENTACTIX_DSH_PATCHES='[]',
                   GENTACTIX_REQUEST_TIMEOUT_SECONDS='75', GENTACTIX_CONSOLE_ERR_ONLY='1')
        env.pop('GENTACTIX_QA_DOCUMENTARY_DESKTOP',None)
        if not packaged:
            env['GENTACTIX_PYTHON'] = sys.executable
    runner = ['playwright-cli', '-s=documentary-desktop-receipt-'+str(os.getpid()), '--raw']
    test = ('documentary_live_first_browser.js' if first_launch else
            'desktop_documentary_advance_cancel_browser.js' if advance_cancel else
            'desktop_documentary_cold_progress_browser.js' if cold_progress_archive else
            'documentary_import_receipt_browser.js' if import_archive else
            'desktop_documentary_annotation_reopen_browser.js' if annotations else 'desktop_documentary_launch_reopen_browser.js')
    browser_source = Path(__file__).with_name(test).read_text()
    app = None
    appimage_tmp = None
    desktop_owner = None

    def browser(*args, check=True):
        process = subprocess.run([*runner, *args], capture_output=True, text=True, timeout=220 if live else 50)
        with (out/'browser.log').open('a', encoding='utf-8') as log:
            log.write(process.stdout + process.stderr + '\n')
        if check and (process.returncode or '### Error' in process.stdout):
            raise RuntimeError('Desktop fixture browser failed. See browser.log')
        return process.stdout

    def read(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = Request(backend_url + path, data=data, headers={'Content-Type':'application/json'})
        with urlopen(request, timeout=5 if body is not None else 1) as response:
            return json.load(response)

    def health():
        try:
            return read('/api/health')
        except OSError:
            return None

    def boot(label):
        nonlocal app, desktop_owner
        args = [str(binary), f'--remote-debugging-port={debug_port}', '--proxy-server=http://127.0.0.1:9']
        if not packaged:
            args.append(str(staged))
        with (out/(label+'.log')).open('wb') as log:
            app = subprocess.Popen(args, env=env, cwd=ROOT, stdout=log, stderr=log, start_new_session=True)
        def started():
            if app.poll() is not None:
                raise RuntimeError(f'Desktop exited before readiness ({app.returncode})')
            return health()

        data=wait_for(started,seconds=45 if appimage_launcher is not None else 20)
        pid=data['build']['pid']
        info=process_stat(pid)
        assert info and data['runtime']['enabled']==bool(live) and not data['harness_started']
        owner = int(info[1])
        if appimage_launcher is not None:
            assert is_descendant(owner, app.pid), 'The backend is not owned by this AppImage desktop'
            desktop_binary = Path(f'/proc/{owner}/exe').resolve(strict=True)
            expected = desktop_binary.parent / 'resources/backend/gentactix-backend'
            assert desktop_binary.name == 'gentactix-dsh' and desktop_binary.is_relative_to(appimage_tmp.name)
            assert Path(f'/proc/{pid}/exe').resolve(strict=True) == expected.resolve(strict=True)
            desktop_owner = (owner, process_stat(owner)[19])
        else:
            assert owner==app.pid
        if frozen is not None and Path(f'/proc/{pid}/exe').resolve(strict=True) != frozen.resolve(strict=True):
            raise RuntimeError('The desktop did not start its packaged backend')

        def renderer_ready():
            try:
                with urlopen(f'http://127.0.0.1:{debug_port}/json/list',timeout=.7) as response:
                    return any(item['url'].startswith('file://') for item in json.load(response))
            except OSError:
                return False

        wait_for(renderer_ready,seconds=15)
        browser('attach','--cdp',f'http://127.0.0.1:{debug_port}')
        return pid, info[19], data['build']['launch_id']

    def end(original, kill=False):
        assert app is not None
        if kill:
            if appimage_launcher is not None:
                assert alive(*desktop_owner)
                os.kill(desktop_owner[0], signal.SIGKILL)
            else:
                app.kill()
        else:
            browser('run-code','async page => page.evaluate(() => { setTimeout(() => window.close(), 200); })')
        code = app.wait(timeout=14)
        expected_codes = (-signal.SIGKILL, 127) if kill and appimage_launcher is not None else (-signal.SIGKILL if kill else 0,)
        assert code in expected_codes, code
        wait_for(lambda:not alive(original[0],original[1]) and not health(),seconds=12)
        browser('detach',check=False)
        return code

    def exercise(**values):
        if first_launch or advance_cancel:
            response = json.loads(browser('run-code', 'async page => {try { return await (' + browser_source
                + ')(page,' + json.dumps(values) + '); } catch (e) {return {probeError:String(e.stack || e)};}}'))
            if 'probeError' in response:
                raise RuntimeError(f"Public documentary browser phase {values['phase']} failed: {response['probeError']}")
            return response
        return json.loads(browser('run-code',f'async page => ({browser_source})(page,{json.dumps(values)})'))

    def exercise_backend_reconnect(first):
        opened = read('/api/sessions/documentary-launch', {'launch_id':uuid4().hex,'battle':BATTLE,
            'historical_source_version':VERSION,'scenario':'公开文书档案后端重连验收','product_mode':'analysis',
            'execution_backend':'narrative','simulation_mode':'replay','history_source_only':False})
        sid = opened['session_id']
        assert opened['turn_count'] == 0
        foreign = None
        if reconnect_identity:
            foreign = read('/api/sessions/documentary-launch',{'launch_id':uuid4().hex,'battle':BATTLE,
                'historical_source_version':VERSION,'scenario':'公开文书的独立档案','product_mode':'analysis',
                'execution_backend':'narrative','simulation_mode':'replay','history_source_only':False})
            assert foreign['archive_identity']['instance'] != opened['archive_identity']['instance']
            assert foreign['archive_identity']['dataset_hash'] == opened['archive_identity']['dataset_hash']
        cli = shutil.which('playwright-cli')
        if not cli:
            raise RuntimeError('Make playwright-cli available before running this test')
        module = Path(cli).resolve().parent / 'node_modules/playwright-core'
        scope = dict(api=backend_url,debug=f'http://127.0.0.1:{debug_port}',sid=sid,out=str(out),
                     checkpoint=str(desktop_data/'sessions'/(sid+'.json')),baseline=baseline,
                     otherId=foreign['session_id'] if foreign else None)
        with (out/'reconnect-browser.log').open('w') as log:
            probe = subprocess.Popen(['node',str(Path(__file__).with_name('desktop_documentary_backend_reconnect.mjs')),
                                      str(module),json.dumps(scope)],cwd=ROOT,stdout=log,stderr=log)
            try:
                def captured():
                    if probe.poll() is not None:
                        raise RuntimeError('Browser stopped before capturing the real reply. See reconnect-browser.log')
                    return (out/'advance-awaiting-reply').is_file()

                wait_for(captured,seconds=25)
                assert read('/api/sessions/'+sid)['turn_count'] == 1
                info = process_stat(first[0])
                assert info and info[19] == first[1] and int(info[1]) == app.pid
                os.kill(first[0],signal.SIGKILL)
                wait_for(lambda:not alive(first[0],first[1]),seconds=8)
                assert probe.wait(timeout=55) == 0, 'See reconnect-browser.log'
            finally:
                if probe.poll() is None:
                    probe.kill()
                    probe.wait(timeout=8)
        result = json.loads((out/'browser-result.json').read_text())
        current = health()
        new_pid = current['build']['pid']
        info = process_stat(new_pid)
        assert new_pid != first[0] and info and int(info[1]) == app.pid and not current['harness_started']
        result.update(actualBackendTerminated=True,reconnectedToNewManagedBackend=True,
                      originalPid=first[0],restartedPid=new_pid,desktopStayedOpen=True)
        end((new_pid,info[19],current['build']['launch_id']))
        (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        print(result,flush=True)
        return result

    display = subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','1600x1000x24','-nolisten','tcp'],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        assert select.select([display.stdout],[],[],8)[0], 'No isolated X display'
        env['DISPLAY'] = ':'+display.stdout.readline().decode().strip()
        if appimage_launcher is not None:
            appimage_tmp = tempfile.TemporaryDirectory(prefix='gtx-doc-')
            env['TMPDIR'] = appimage_tmp.name
        if live and not first_launch:
            fixture=live['archive']
            (desktop_data/'sessions').mkdir()
            shutil.copyfile(fixture,desktop_data/'sessions'/fixture.name)
        if cold_progress_archive is not None:
            sessions = desktop_data/'sessions'
            sessions.mkdir()
            shutil.copyfile(cold_progress_archive,sessions/cold_progress_archive.name)
        first=boot('before-crash')
        if cold_progress_archive is not None:
            sid = cold_progress_archive.stem
            checkpoint = sessions/cold_progress_archive.name
            before = fingerprint(checkpoint)
            seeded = read('/api/sessions/'+sid)
            settings = seeded['settings']
            assert (settings.get('product_mode') == 'analysis' and settings.get('execution_backend') == 'narrative'
                    and not settings.get('history_source_only') and seeded['history_commentary']['cursor'] == seeded['turn_count'])
            peer = read('/api/sessions/fixed-launch',{'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION})
            peer_id = peer['session_id']
            peer_file = sessions/(peer_id+'.json')
            peer_before = fingerprint(peer_file)
            scope = dict(api=backend_url, id=sid, peerId=peer_id, entry=seeded['turn_count']+1,
                         baseline=baseline, out=str(out))
            prepared = exercise(phase='prepare',**scope)
            marker = desktop_data/'last-session.json'
            wait_for(lambda:marker.exists() and json.loads(marker.read_text())['id']==sid,seconds=8)
            crash_exit = end(first,kill=True)
            second = boot('cold-reopen')
            assert second[0]!=first[0] and second[2]!=first[2]
            result = exercise(phase='restore',**scope)
            assert not health()['runtime']['enabled'] and not health()['harness_started']
            normal_exit = end(second)
            assert fingerprint(checkpoint)==before and fingerprint(peer_file)==peer_before
            assert checkpoint.read_bytes()==cold_progress_archive.read_bytes()
            assert json.loads(marker.read_text())['id']==sid
            artifact = 'installed-AppImage' if appimage_launcher else 'bundled-directory' if bundled else 'source'
            result.update(artifact=artifact, originalOpened=prepared['originalOpened'],
                          bothCheckpointsUnchanged=True, nativeSelectionPreserved=True, relaunchedBackend=True,
                          frozenBackendVerified=packaged, runtimeNeverEnabled=True,
                          launcherCrashExitCode=crash_exit, normalExitCode=normal_exit)
            (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            return result
        if backend_reconnect:
            return exercise_backend_reconnect(first)
        if advance_cancel:
            from backend.checkpoint_codec import decode_checkpoint_text

            sid=fixture.stem
            checkpoint=desktop_data/'sessions'/(sid+'.json')
            session=lambda:decode_checkpoint_text(checkpoint.read_text(encoding='utf-8'))
            original=session()
            opened=read('/api/sessions/'+sid)
            assert opened['turn_count']==opened['history_commentary']['cursor']==1
            assert opened['war_state']['history_replay']['battle']==BATTLE
            scope=dict(api=backend_url,id=sid,relay=live['relay'].removesuffix('/v1'),dropCancelAck=bool(live.get('drop_cancel_ack')))
            cancelled=exercise(phase='cancel',**scope)
            after_cancel=session()
            original_audit=original.pop('failed_operations',[])
            new_audit=after_cancel.pop('failed_operations',[])
            assert after_cancel==original and new_audit[:-1]==original_audit and len(new_audit)==len(original_audit)+1
            assert new_audit[-1]['operation_id']==cancelled['operationId'] and new_audit[-1]['cancelled'] is True
            retried=exercise(phase='retry',**scope)
            saved=session()
            assert (saved['turn_count']==saved['history_commentary']['cursor']==2 and
                    saved['history_commentary']['source']=='dsh_native_runtime' and health()['harness_started'])
            before=fingerprint(checkpoint)
            live['before_cold']()
            crash_exit=end(first,kill=True)
            second=boot('cold-reopen')
            assert second[0]!=first[0] and second[2]!=first[2] and not health()['harness_started']
            recovered=exercise(phase='cold',**scope)
            assert fingerprint(checkpoint)==before and not health()['harness_started']
            normal_exit=end(second)
            result={'artifact':'installed-AppImage' if appimage_launcher else 'bundled-directory' if bundled else 'source',
                    'cancelled':cancelled,'retried':retried,'reopened':recovered,'checkpointUnchangedOnColdOpen':True,
                    'frozenBackendVerified':packaged,'readingStateUnchangedOnCancel':True,'singleCancellationAudit':True,
                    'coldHarnessNotStarted':True,'replacedBackend':True,'launcherCrashExitCode':crash_exit,
                    'launcherNormalExitCode':normal_exit}
            (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            return result
        if first_launch:
            from backend.checkpoint_codec import decode_checkpoint_text

            assert not read('/api/sessions')['sessions']
            opened=exercise(phase='launch',api=backend_url,model=live['model'],version=VERSION,battle=BATTLE,
                            checkFocus=bool(live.get('check_first_focus')))
            if live.get('check_first_focus'):
                assert opened['firstFocusVerified'] is True
            sid=opened['id']
            opened_snapshot=read('/api/sessions/'+sid)
            assert opened_snapshot['turn_count']==0 and opened_snapshot['history_commentary']['cursor']==0
            checkpoint=desktop_data/'sessions'/(sid+'.json')
            saved=decode_checkpoint_text(checkpoint.read_text(encoding='utf-8'))
            assert saved['history_commentary']['source']=='dsh_native_runtime' and health()['harness_started']
            before=fingerprint(checkpoint)
            live['before_cold']()
            crash_exit=end(first,kill=True)
            second=boot('cold-reopen')
            assert second[2]!=first[2] and not health()['harness_started']
            recovered=exercise(phase='cold',api=backend_url,id=sid,version=VERSION)
            cold=read('/api/sessions/'+sid)
            assert cold['history_commentary']==opened_snapshot['history_commentary']
            assert cold['archive_identity']==opened_snapshot['archive_identity']
            assert fingerprint(checkpoint)==before and not health()['harness_started']
            end(second)
            artifact='installed-AppImage' if appimage_launcher else 'bundled-directory' if bundled else 'source'
            result={'artifact':artifact,'created':opened,'reopened':recovered,
                    'checkpointUnchanged':True,'coldHarnessNotStarted':True,'firstBackendReplaced':True,
                    'launcherCrashExitCode':crash_exit,'frozenBackendVerified':packaged}
            (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            return result
        if annotations:
            if live:
                opened=read('/api/sessions/'+fixture.stem)
                archive=opened['war_state']['history_replay']
                assert opened['turn_count']==2 and '终战诏书' in archive['event']['event'] and not opened['chat_messages']
            else:
                opened=read('/api/sessions/documentary-launch',{'launch_id':uuid4().hex,'battle':BATTLE,
                    'historical_source_version':VERSION,'scenario':'公开文书档案冷恢复验收','product_mode':'analysis',
                    'execution_backend':'narrative','simulation_mode':'replay','history_source_only':False})
            sid=opened['session_id']
            checkpoint=desktop_data/'sessions'/(sid+'.json')
            cut_evidence = {}
            release = live.get('release_question_interruption') if live else None
            if release:
                from backend.checkpoint_codec import decode_checkpoint_text

                original=decode_checkpoint_text(checkpoint.read_text(encoding='utf-8'))
                stop_retry=bool(live.get('stop_question_retry'))
                rejected=exercise(phase='interrupt-question',id=sid,modelLive=True,entry=opened['turn_count']+1,
                                  stopQuestionRetry=stop_retry,loseQuestionProgress=bool(live.get('lose_question_progress')),
                                  peerRelay=live['relay'] if live.get('parallel_conflict') else None)
                saved=decode_checkpoint_text(checkpoint.read_text(encoding='utf-8'))
                previous_errors=original.pop('failed_operations',[])
                recorded_errors=saved.pop('failed_operations',[])
                assert saved==original, 'An incomplete question changed saved archive content'
                assert len(recorded_errors)==len(previous_errors)+1 and recorded_errors[:-1]==previous_errors
                record=recorded_errors[-1]
                assert record['phase']=='chat' and record['status']=='not_committed' and record['cancelled'] is stop_retry
                assert health()['build']['pid']==first[0], 'The desktop backend exited during the aborted stream'
                cut_evidence={**rejected,'archiveContentUnchangedOnStreamCut':True,'onlyFailureAuditAppended':True,
                              'backendSurvivedStreamCut':True,**release()}
            deny_browser_storage = os.environ.get('GENTACTIX_QA_DENY_ANNOTATION_BROWSER_STORE') == '1'
            pending=exercise(phase='prepare',id=sid,baseline=baseline,modelLive=bool(live),entry=opened['turn_count']+1,
                             readerAlreadyOpen=bool(release),denyBrowserStorage=deny_browser_storage)
            if deny_browser_storage:
                assert not baseline and not live and pending['nativeOnlyMarker'] is True
            if release:
                assert pending['questionId']==cut_evidence.pop('questionRequestId')
                cut_evidence['explicitRetryReusedQuestionRequest']=True
            before=fingerprint(checkpoint)
            marker=desktop_data/f'pending-documentary-annotations-{backend_port}.json'
            if baseline:
                assert not marker.exists()
            else:
                tickets=json.loads(marker.read_text())
                assert len(tickets)==2 and set(tickets.values())=={pending['questionId'],pending['reviewId']}
                assert all(len(key)==64 for key in tickets) and marker.stat().st_mode & 0o777 == 0o600
            if live:
                assert health()['harness_started']
                recorded=read('/api/sessions/'+sid)
                assert recorded['war_state']==opened['war_state'] and recorded['history_commentary']==opened['history_commentary']
                live['before_cold']()
            crash_exit = end(first,kill=True)
            second=boot('cold-reopen')
            assert second[2]!=first[2]
            result=exercise(phase='restore',baseline=baseline,entry=opened['turn_count']+1,
                            evidenceNavigation=evidence_navigation,**pending)
            if cut_evidence:
                result['questionStreamInterruption']=cut_evidence
            assert (fingerprint(checkpoint)==before) != baseline
            if not baseline:
                wait_for(lambda: json.loads(marker.read_text()) == {}, seconds=8)
            result.update(checkpointUnchanged=not baseline,crashExitCode=-9,backendRelaunched=True,
                          durableMarkersCleared=not baseline,markerIsUserOnly=not baseline,
                          scopedMarkerIPC=pending['ipcScoped'])
            if deny_browser_storage:
                result['nativeOnlyMarker'] = True
            if live:
                assert not health()['harness_started']
                result.update(model=live['model'],sourceUnchanged=True,coldHarnessNotStarted=True)
            if bundled is not None:
                result.update(artifact='bundled-directory', frozenBackendVerified=True)
            elif appimage_launcher is not None:
                result.update(artifact='installed-AppImage', frozenBackendVerified=True, launcherCrashExitCode=crash_exit)
            (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            print(result,flush=True)
            end(second)
            return result
        earlier=read('/api/sessions/fixed-launch',{'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION})
        old_id=earlier['session_id']
        if import_archive:
            config=dict(api=backend_url,archive=str(import_archive),oldId=old_id,baseline=baseline)
            pending=exercise(phase='prepare',hold=True,**config)
            checkpoint=desktop_data/'sessions'/(pending['id']+'.json')
            before=fingerprint(checkpoint)
            marker=desktop_data/f'pending-fixed-import-{backend_port}.json'
            if baseline:
                assert not marker.exists()
            else:
                ticket=json.loads(marker.read_text())
                assert ticket['reader']=='dsh' and ticket['request_id']==pending['requestId'] and ticket['session_id']==pending['id']
                assert marker.stat().st_mode & 0o777 == 0o600
            end(first,kill=True)
            second=boot('cold-reopen')
            assert second[2]!=first[2]
            result=exercise(phase='restore',**config,**pending)
            assert fingerprint(checkpoint)==before and not health()['harness_started']
            if not baseline:
                wait_for(lambda: json.loads(marker.read_text()) is None, seconds=8)
            result.update(checkpointUnchanged=True,crashExitCode=-9,backendRelaunched=True,
                          durableMarkerCleared=not baseline,markerIsUserOnly=not baseline)
            (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            print(result,flush=True)
            end(second)
            return result
        pending=exercise(phase='prepare',oldId=old_id,baseline=baseline)
        checkpoint=desktop_data/'sessions'/(pending['id']+'.json')
        before=fingerprint(checkpoint)
        marker=desktop_data/f'pending-documentary-launch-{backend_port}.json'
        if baseline:
            assert not marker.exists()
        else:
            assert json.loads(marker.read_text())['launch_id']==pending['ticket']
            assert marker.stat().st_mode & 0o777 == 0o600
        assert json.loads((desktop_data/'last-session.json').read_text())['id']==old_id
        end(first,kill=True)
        second=boot('cold-reopen')
        assert second[2]!=first[2]
        result=exercise(phase='restore',oldId=old_id,baseline=baseline, ticket=pending['ticket'],id=pending['id'])
        assert fingerprint(checkpoint)==before
        if not baseline:
            wait_for(lambda: json.loads(marker.read_text()) is None, seconds=8)
        result.update(checkpointUnchanged=True,crashExitCode=-9,backendRelaunched=True,
                      durableMarkerCleared=not baseline,markerIsUserOnly=not baseline)
        (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        print(result,flush=True)
        end(second)
    finally:
        if app and app.poll() is None:
            os.killpg(app.pid,signal.SIGKILL)
            app.wait(timeout=10)
        display.terminate()
        display.wait(timeout=10)
        if appimage_tmp is not None:
            appimage_tmp.cleanup()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    target=p.add_mutually_exclusive_group(required=True)
    target.add_argument('--frontend',type=Path)
    target.add_argument('--appimage-launcher',type=Path)
    p.add_argument('--baseline',action='store_true')
    variants=p.add_mutually_exclusive_group()
    variants.add_argument('--annotations',action='store_true')
    variants.add_argument('--import-archive',type=Path)
    p.add_argument('--evidence-navigation',action='store_true',help='Follow recovered question and review citations without saving')
    variants.add_argument('--backend-reconnect',action='store_true')
    p.add_argument('--reconnect-identity',action='store_true',
        help='During a real backend restart, replay responses from another archive registration')
    variants.add_argument('--cold-progress-archive',type=Path)
    p.add_argument('--shell',type=Path,help='Earlier Electron main/preload snapshots for a baseline')
    args=p.parse_args()
    verify(args.out.resolve(),args.frontend.resolve() if args.frontend else None,args.baseline,
           args.shell.resolve() if args.shell else None,args.annotations,
           import_archive=args.import_archive.resolve() if args.import_archive else None,
           evidence_navigation=args.evidence_navigation,
           backend_reconnect=args.backend_reconnect,appimage_launcher=args.appimage_launcher,
           cold_progress_archive=args.cold_progress_archive.resolve() if args.cold_progress_archive else None,
           reconnect_identity=args.reconnect_identity)
