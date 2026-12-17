"""Check whether a held fixed-reader commit stalls another archive in one backend."""
import argparse
from concurrent.futures import ThreadPoolExecutor, TimeoutError
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for
from tools.qa.reader_load_smoke import _SHORT, advance, create, ok, request


def browser_commit(port, work, a, b, peer_port=None):
    cli = shutil.which('playwright-cli')
    dist = Path(__file__).resolve().parents[2]/'frontend'/'dist'
    if cli is None or not (dist/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available first')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        ui_port = sock.getsockname()[1]
    ui = f'http://127.0.0.1:{ui_port}'
    name = f'parallel-commit-{os.getpid()}'
    with (work/'preview.log').open('wb') as log:
        preview = subprocess.Popen([sys.executable,'-m','http.server',str(ui_port),'--bind','127.0.0.1',
                                    '--directory',str(dist)],stdout=log,stderr=log)

    def ready():
        if preview.poll() is not None:
            raise AssertionError(f'Preview exited: {preview.returncode}')
        try:
            with urlopen(ui,timeout=1) as response:
                return response.read()
        except OSError:
            return None

    def playwright(*args):
        result = subprocess.run([cli,f'-s={name}','--raw',*args],capture_output=True,text=True,timeout=65)
        log_path = work/'browser.log'
        with log_path.open('a',encoding='utf-8') as log:
            print(result.stdout,result.stderr,file=log)
        if result.returncode or '### Error' in result.stdout:
            raise AssertionError(f'Browser failed, see {log_path}')
        return result.stdout.strip()

    try:
        wait_for(ready,seconds=15)
        playwright('open','about:blank')
        script = Path(__file__).with_name('archive_parallel_commits_browser.js').read_text(encoding='utf-8')
        fixture = {'api':f'http://127.0.0.1:{port}','ui':ui,'a':a.rsplit('/',1)[1],'b':b.rsplit('/',1)[1],
                   'peer':f'http://127.0.0.1:{peer_port}' if peer_port else None}
        return json.loads(playwright('run-code',f'async page => await ({script})(page,{json.dumps(fixture)})'))
    finally:
        try:
            playwright('close')
        finally:
            if preview.poll() is None:
                preview.terminate()
                preview.wait(timeout=10)


def run(out, expect_independent, *, browser=False, peer_receipt=False, expect_peer_busy=False):
    out.mkdir(parents=True,exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='commit-isolation-',dir=out)).resolve()
    files = work/'sessions'
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        port = listener.getsockname()[1]
    env = {'PATH':os.defpath,'HOME':str(work),'GENTACTIX_NATIVE_RUNTIME':'0',
           'GENTACTIX_SESSION_DIR':str(files),'GENTACTIX_TRACE_DIR':str(work/'traces'),
           'GENTACTIX_LLM_CONFIG':str(work/'model.enc'),'GENTACTIX_VAULT_KEY_FILE':str(work/'vault.key')}
    process = peer = None
    peer_port = None

    def boot(log_name):
        nonlocal process
        with (work/log_name).open('wb') as log:
            process = subprocess.Popen([sys.executable,'-m','uvicorn','tools.qa.archive_cancel_fixture:app',
                                        '--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=log)

        def health():
            if process.poll() is not None:
                raise AssertionError(f'Isolated backend exited: {process.returncode}')
            try:
                return ok(request(port,'GET','/api/health'))
            except OSError:
                return None

        ready = wait_for(health,seconds=25)
        assert ready['build']['pid']==process.pid and not ready['runtime']['enabled'] and not ready['harness_started']

    try:
        boot('running.log')
        if peer_receipt:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0))
                peer_port = listener.getsockname()[1]
            with (work/'peer.log').open('wb') as log:
                peer = subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1',
                                         '--port',str(peer_port)],env=env,stdout=log,stderr=log)

            def peer_health():
                if peer.poll() is not None:
                    raise AssertionError('Peer exited during startup, see peer.log')
                try: return ok(request(peer_port,'GET','/api/health'))
                except OSError: return None

            ready = wait_for(peer_health,seconds=25)
            assert ready['build']['pid']==peer.pid and not ready['runtime']['enabled'] and not ready['harness_started']
        first_pid = process.pid
        cases = []
        expected = {}
        for phase in ('publish','replace'):
            (a,a_digest,_),(b,b_digest,_) = (create(port,_SHORT) for _ in range(2))
            sid = a.rsplit('/',1)[1]
            hold = '/__qa/archive-hold/'+sid
            a_file = files/(sid+'.json')
            saved_a = fingerprint(a_file)
            assert ok(request(port,'POST',hold+'?phase='+phase))['held']
            cancelled_while_held = None
            with ThreadPoolExecutor(3) as pool:
                held = pool.submit(advance,port,a,0,a_digest)
                try:
                    wait_for(lambda:ok(request(port,'GET',hold))['reached'],seconds=12)
                    assert not held.done() and a_file.with_suffix('.fixed.tmp').is_file()
                    assert fingerprint(a_file)==saved_a
                    same = advance(port,a,0,a_digest)
                    assert same[0]==409
                    idle = pool.submit(advance,port,b,0,b_digest)
                    finish_before_release = False
                    started = time.perf_counter()
                    try:
                        result = idle.result(timeout=1.5)
                        assert result[0]==200 and not held.done()
                        assert fingerprint(a_file)==saved_a
                        finish_before_release = True
                    except TimeoutError:
                        pass
                    observation_ms = round((time.perf_counter()-started)*1000,1)
                    if phase=='replace' and finish_before_release:
                        b_id = b.rsplit('/',1)[1]
                        b_hold = '/__qa/archive-hold/'+b_id
                        b_file = files/(b_id+'.json')
                        saved_b = fingerprint(b_file)
                        assert ok(request(port,'POST',b_hold))['held']
                        moving = pool.submit(advance,port,b,1,b_digest)
                        try:
                            wait_for(lambda:ok(request(port,'GET',b_hold))['reached'],seconds=8)
                            cancelled = pool.submit(request,port,'POST',b+'/cancel')
                            assert ok(cancelled.result(timeout=5))['accepted'] is True and not held.done()
                        finally:
                            assert ok(request(port,'DELETE',b_hold))['released']
                        assert moving.result(timeout=8)[0]==409 and fingerprint(b_file)==saved_b
                        assert ok(request(port,'GET',b))['turn_count']==1
                        cancelled_while_held = True
                finally:
                    assert ok(request(port,'DELETE',hold))['released']
                assert held.result(timeout=12)[0]==200 and idle.result(timeout=12)[0]==200
            assert not a_file.with_suffix('.fixed.tmp').exists()
            for path in (a,b):
                state = ok(request(port,'GET',path))
                assert state['turn_count']==1
                checkpoint = files/(state['session_id']+'.json')
                expected[path] = fingerprint(checkpoint)
            cases.append({'held_phase':phase,'other_committed_while_held':finish_before_release,
                          'observed_ms':observation_ms,'same_archive_rejected':True,
                          **({'other_cancelled_while_held':True} if cancelled_while_held else {})})
        browser_result = None
        if browser:
            (a,_,_),(b,_,_) = (create(port,_SHORT) for _ in range(2))
            browser_result = browser_commit(port,work,a,b,peer_port)
            for path in (a,b):
                expected[path] = fingerprint(files/(path.rsplit('/',1)[1]+'.json'))
        process.terminate()
        process.wait(timeout=12)
        boot('restarted.log')
        assert process.pid != first_pid
        for path, previous in expected.items():
            restored = ok(request(port,'GET',path))
            assert restored['turn_count']==1 and fingerprint(files/(restored['session_id']+'.json'))==previous
        result = {'cases':cases,'cold_restored':len(expected),'checkpoints_unchanged':True,'evidence':work.name,
                  **({'browser':browser_result} if browser_result is not None else {})}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        if expect_independent:
            assert all(case['other_committed_while_held'] for case in cases), result
        if expect_peer_busy:
            assert browser_result['peerWhileHeld']=={'status':409,'code':'archive_writer_busy','advanceBlocked':True},result
            assert browser_result['peerRecoveredAfterCommit'],result
        return result
    finally:
        if peer is not None and peer.poll() is None:
            peer.terminate()
            peer.wait(timeout=15)
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=15)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--expect-independent',action='store_true')
    parser.add_argument('--browser',action='store_true',help='Also test two independent Chromium windows')
    parser.add_argument('--peer-receipt',action='store_true',help='Route receipt checks to a second backend')
    parser.add_argument('--expect-peer-busy',action='store_true',help='Require the second backend to keep the receipt unresolved')
    args = parser.parse_args()
    if (args.peer_receipt and not args.browser) or (args.expect_peer_busy and not args.peer_receipt):
        parser.error('--peer-receipt requires --browser; --expect-peer-busy requires --peer-receipt')
    print(json.dumps(run(args.out,args.expect_independent,browser=args.browser,
                         peer_receipt=args.peer_receipt,expect_peer_busy=args.expect_peer_busy)))
