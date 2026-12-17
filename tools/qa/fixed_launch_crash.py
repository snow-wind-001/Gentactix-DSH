"""Kill an isolated fixed-reader backend before first publication and retry in Chromium."""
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
import uuid
from urllib.request import urlopen

from backend.session_store import fixed_checkpoint_staging
from tools.qa.fixed_reader_process_lifecycle import ROOT, fingerprint, wait_for
from tools.qa.reader_load_smoke import ok, request


SCRIPT = (Path(__file__).parent/'fixed_launch_crash_browser.js').read_text(encoding='utf-8')


def run(out, expect_busy=False):
    cli = shutil.which('playwright-cli')
    if not cli or not (ROOT/'frontend/dist/index.html').is_file():
        raise RuntimeError('Build the frontend and install playwright-cli first')
    out.mkdir(parents=True)
    private = Path(tempfile.mkdtemp(prefix='launch-crash-',dir=out)).resolve()
    sessions = private/'sessions'
    with socket.socket() as primary, socket.socket() as secondary, socket.socket() as source:
        for listener in (primary,secondary,source): listener.bind(('127.0.0.1',0))
        main_port,peer_port,web_port = (listener.getsockname()[1] for listener in (primary,secondary,source))
    env = {'PATH':os.defpath,'HOME':str(private),'LANG':'C.UTF-8','GENTACTIX_NATIVE_RUNTIME':'0',
           'GENTACTIX_SESSION_DIR':str(sessions),'GENTACTIX_TRACE_DIR':str(private/'traces'),
           'GENTACTIX_ROLE_INDEX':str(private/'roles.json'),'GENTACTIX_LLM_CONFIG':str(private/'model.enc'),
           'GENTACTIX_VAULT_KEY_FILE':str(private/'vault.key'),'GENTACTIX_DSH_HOME':str(private/'dsh-home'),
           'GENTACTIX_DSH_WORKSPACE':str(private/'dsh-workspace')}
    browser_id = f'fixed-launch-crash-{os.getpid()}'
    children = []

    def spawn(name, cmd, child_env=None):
        with (private/(name+'.log')).open('wb') as log:
            child = subprocess.Popen(cmd,cwd=ROOT,env=child_env,stdout=log,stderr=log)
        children.append(child)
        return child

    def boot(port, name, *, fixture=False):
        launch = uuid.uuid4().hex
        app = 'tools.qa.archive_cancel_fixture:app' if fixture else 'backend.main:app'
        child = spawn(name,[sys.executable,'-m','uvicorn',app,'--host','127.0.0.1','--port',str(port)],
                      {**env,'GENTACTIX_BACKEND_LAUNCH_ID':launch})
        def healthy():
            if child.poll() is not None:
                raise AssertionError(f'Isolated backend exited, see {name}.log')
            try: return ok(request(port,'GET','/api/health'))
            except OSError: return None
        report = wait_for(healthy,seconds=15)
        assert report['build']['pid']==child.pid and report['build']['launch_id']==launch
        assert report['runtime']['enabled'] is False and not report['harness_started']
        return child

    def browser(*args):
        result = subprocess.run([cli,f'-s={browser_id}','--raw',*args],cwd=ROOT,capture_output=True,text=True,timeout=40)
        with (private/'browser.log').open('a',encoding='utf-8') as log:
            log.write(result.stdout+result.stderr+'\n')
        if result.returncode or '### Error' in result.stdout:
            raise AssertionError(f'Browser step failed, see {private/"browser.log"}')
        return result.stdout.strip()

    def exercise(**action):
        return json.loads(browser('run-code',f'async page=>await ({SCRIPT})(page,{json.dumps(action)})'))

    def available(url):
        try:
            with urlopen(url,timeout=1) as response: return response.status==200
        except OSError: return False

    try:
        frontend = f'http://127.0.0.1:{web_port}'
        spawn('frontend',[sys.executable,'-m','http.server',str(web_port),'--bind','127.0.0.1',
                          '--directory',str(ROOT/'frontend/dist')])
        wait_for(lambda: available(frontend),seconds=10)
        peer = boot(peer_port,'peer')
        child = boot(main_port,'before',fixture=True)
        browser('open',frontend+f'/?backend=http://127.0.0.1:{main_port}')
        payload = exercise(phase='hold')
        ticket = payload['launch_id']; sid = ticket[:12]
        hold = '/__qa/archive-hold/'+sid
        status = '/api/sessions/fixed-launch/'+ticket
        staged = fixed_checkpoint_staging(sessions/(sid+'.json'))
        saved = sessions/(sid+'.json')
        wait_for(lambda:ok(request(main_port,'GET',hold))['reached'],seconds=12)
        assert staged.is_file() and not saved.exists()
        traces = private/'traces'/sid
        canonical, = traces.glob('epoch-*/turn-000000.json')
        aborted_trace = fingerprint(canonical)
        assert ok(request(main_port,'GET',status))['state']=='pending'
        before = fingerprint(staged)
        peer_read = request(peer_port,'GET',status)
        peer_view = {'http':peer_read[0],'state':peer_read[1].get('state'),
                     'code': (peer_read[1].get('detail') or {}).get('code')}
        assert not ok(request(peer_port,'GET','/api/sessions'))['sessions'] and fingerprint(staged)==before
        assert request(peer_port,'POST','/api/sessions/fixed-launch',payload)[0]==409
        assert peer.poll() is None and child.poll() is None
        child.kill()
        assert child.wait(timeout=8)==-signal.SIGKILL and not saved.exists() and fingerprint(staged)==before
        recovered = boot(main_port,'after')
        assert recovered.pid!=child.pid and not staged.exists() and not saved.exists()
        assert ok(request(main_port,'GET',status))['state']=='missing'
        result = exercise(phase='retry',ticket=ticket,id=sid)
        recovered_trace, = traces.glob('epoch-*/turn-000000.uncommitted-*.json')
        assert fingerprint(recovered_trace)==aborted_trace and canonical.is_file() and fingerprint(canonical)!=aborted_trace
        assert saved.is_file() and not staged.exists()
        after = fingerprint(saved)
        stable = ok(request(peer_port,'GET',status))
        assert stable['state']=='ready' and stable['snapshot']['archive_progress']['entry']==1
        assert fingerprint(saved)==after and not ok(request(main_port,'GET','/api/health'))['harness_started']
        result.update(peerBeforePublish=peer_view,earlyExit=-signal.SIGKILL,stagingRemoved=True,
                      priorTracePreservedSeparately=True,peerReadAfterRetry=True,evidence=private.name)
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        if expect_busy:
            assert peer_view=={'http':409,'state':None,'code':'archive_writer_busy'},peer_view
        return result
    finally:
        try: browser('close')
        finally:
            for child in reversed(children):
                if child.poll() is None:
                    child.terminate()
                    try: child.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--expect-busy',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(args.out,expect_busy=args.expect_busy)))
