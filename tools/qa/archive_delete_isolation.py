"""Exercise a held or failed fixed-reader deletion on a private loopback backend."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
from threading import Event, Lock
from urllib.request import urlopen

from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for
from tools.qa.reader_load_smoke import _SHORT, advance, create, ok, request


def serve(port):
    import uvicorn
    from fastapi import HTTPException
    from backend import main, session_store

    gates = {}
    guard = Lock()
    remove = session_store.remove

    @main.app.post('/__qa/delete-hold/{sid}')
    def arm(sid: str, fail: bool = False, after_unlink: bool = False):
        if fail and after_unlink:
            raise HTTPException(422,'Failure is injected before unlink')
        with guard:
            gates[sid] = (Event(),Event(),fail,after_unlink)
        return {'armed':True}

    @main.app.get('/__qa/delete-hold/{sid}')
    def status(sid: str):
        with guard:
            gate = gates.get(sid)
        return {'reached':bool(gate and gate[0].is_set())}

    @main.app.delete('/__qa/delete-hold/{sid}')
    def release(sid: str):
        with guard:
            gate = gates.pop(sid,None)
        if gate:
            gate[1].set()
        return {'released':gate is not None}

    def gated_remove(sid):
        with guard:
            gate = gates.get(sid)
        if gate is not None:
            if gate[3]:
                remove(sid)
            gate[0].set()
            if not gate[1].wait(30) or gate[2]:
                raise OSError('isolated QA deletion failure')
            if gate[3]:
                return
        return remove(sid)

    session_store.remove = gated_remove
    uvicorn.run(main.app,host='127.0.0.1',port=port)


def browser_delete(port, root, a, b, peer_port=None):
    cli = shutil.which('playwright-cli')
    dist = Path(__file__).resolve().parents[2]/'frontend'/'dist'
    if cli is None or not (dist/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available first')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        ui_port = sock.getsockname()[1]
    ui = f'http://127.0.0.1:{ui_port}'
    name = f'delete-isolation-{os.getpid()}'
    with (root/'preview.log').open('wb') as log:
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
        log_path = root/'browser.log'
        with log_path.open('a',encoding='utf-8') as log:
            print(result.stdout,result.stderr,file=log)
        if result.returncode or '### Error' in result.stdout:
            raise AssertionError(f'Browser failed, see {log_path}')
        return result.stdout.strip()

    try:
        wait_for(ready,seconds=15)
        playwright('open','about:blank')
        script = Path(__file__).with_name('archive_delete_isolation_browser.js').read_text(encoding='utf-8')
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


def run(out, expect_independent, *, abrupt_exit=False, browser=False, peer_receipt=False, expect_peer_busy=False):
    out.mkdir(parents=True,exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='delete-isolation-',dir=out)).resolve()
    files = root/'sessions'
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    env = {'PATH':os.defpath,'HOME':str(root),'GENTACTIX_NATIVE_RUNTIME':'0',
           'GENTACTIX_SESSION_DIR':str(files),'GENTACTIX_TRACE_DIR':str(root/'traces'),
           'GENTACTIX_LLM_CONFIG':str(root/'model.enc'),'GENTACTIX_VAULT_KEY_FILE':str(root/'vault.key')}
    child = peer = None
    peer_port = None

    def boot(log_name):
        nonlocal child
        with (root/log_name).open('wb') as log:
            child = subprocess.Popen([sys.executable,'-m','tools.qa.archive_delete_isolation','--serve',str(port)],
                                     env=env,stdout=log,stderr=log)

        def healthy():
            if child.poll() is not None:
                raise AssertionError(f'Backend exited: {child.returncode}')
            try:
                return ok(request(port,'GET','/api/health'))
            except OSError:
                return None

        health = wait_for(healthy,seconds=25)
        assert health['build']['pid']==child.pid and not health['runtime']['enabled']

    try:
        boot('initial.log')
        if peer_receipt:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0))
                peer_port = sock.getsockname()[1]
            with (root/'peer.log').open('wb') as log:
                peer = subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1',
                                         '--port',str(peer_port)],env=env,stdout=log,stderr=log)

            def peer_health():
                if peer.poll() is not None:
                    raise AssertionError('Peer backend exited, see peer.log')
                try: return ok(request(peer_port,'GET','/api/health'))
                except OSError: return None

            ready = wait_for(peer_health,seconds=25)
            assert ready['build']['pid']==peer.pid and not ready['runtime']['enabled'] and not ready['harness_started']
        a,digest,_ = create(port,_SHORT)
        b,b_digest,_ = create(port,_SHORT)
        sid = a.rsplit('/',1)[1]
        hold = '/__qa/delete-hold/'+sid
        a_file = files/(sid+'.json')
        before = fingerprint(a_file)
        cases = []
        for fail in (True, False):
            assert ok(request(port,'POST',hold+'?fail='+str(fail).lower()))['armed']
            with ThreadPoolExecutor(3) as pool:
                target = pool.submit(request,port,'DELETE',a)
                try:
                    wait_for(lambda:ok(request(port,'GET',hold))['reached'],seconds=12)
                    assert not target.done() and fingerprint(a_file)==before
                    peers = {
                        'library':pool.submit(request,port,'GET','/api/sessions'),
                        'other_page':pool.submit(advance,port,b,len(cases),b_digest),
                    }
                    ready, _ = wait(peers.values(),timeout=1.5)
                    during_hold = {key:item in ready for key,item in peers.items()}
                    if during_hold['library']:
                        rows = ok(peers['library'].result())['sessions']
                        assert sid in {row['session_id'] for row in rows}
                    assert not target.done()
                    if expect_independent:
                        status = ok(request(port,'GET',a+'/progress?check=deletion'))
                        assert status['archive_delete_pending'] is True
                finally:
                    assert ok(request(port,'DELETE',hold))['released']
                deleted = target.result(timeout=8)
                assert peers['other_page'].result(timeout=8)[0]==200
            if fail:
                assert deleted[0]==500 and deleted[1]['detail']['code']=='saved_session_delete_failed'
                assert a_file.is_file() and fingerprint(a_file)==before
                assert ok(request(port,'GET',a))['war_state']['history_replay']['dataset_hash']==digest
                assert 'archive_delete_pending' not in ok(request(port,'GET',a+'/progress?check=deletion'))
            else:
                assert deleted[0]==200 and not a_file.exists()
                assert request(port,'GET',a)[0]==404
            cases.append({'failure_injected':fail,'during_hold':during_hold,'delete_status':deleted[0]})
        b_file = files/(b.rsplit('/',1)[1]+'.json')
        saved = fingerprint(b_file)
        checked_browser = None
        if browser:
            ui_a, _, _ = create(port,_SHORT)
            ui_b, _, _ = create(port,_SHORT)
            checked_browser = browser_delete(port,root,ui_a,ui_b,peer_port)
            ui_b_file = files/(ui_b.rsplit('/',1)[1]+'.json')
            ui_saved = fingerprint(ui_b_file)
        prior = child.pid
        child.terminate(); child.wait(timeout=12)
        boot('restarted.log')
        assert child.pid!=prior and not a_file.exists() and request(port,'GET',a)[0]==404
        assert ok(request(port,'GET',b))['turn_count']==2 and fingerprint(b_file)==saved
        if browser:
            assert request(port,'GET',ui_a)[0]==404
            assert ok(request(port,'GET',ui_b))['turn_count']==1 and fingerprint(ui_b_file)==ui_saved
        fault = None
        if abrupt_exit:
            doomed, _, _ = create(port,_SHORT)
            target_id = doomed.rsplit('/',1)[1]
            before_release = '/__qa/delete-hold/'+target_id
            status_path = doomed+'/progress?check=deletion'
            assert ok(request(port,'POST',before_release+'?after_unlink=true'))['armed']

            def interrupted_delete():
                try:
                    return request(port,'DELETE',doomed)[0]
                except (OSError, ValueError):
                    return 'disconnected'

            with ThreadPoolExecutor(1) as pool:
                pending = pool.submit(interrupted_delete)
                wait_for(lambda:ok(request(port,'GET',before_release))['reached'],seconds=12)
                assert not pending.done() and not (files/(target_id+'.json')).exists()
                assert ok(request(port,'GET',status_path))['archive_delete_pending']
                peer_while_held = None
                if peer_port:
                    reply = request(peer_port,'GET',status_path)
                    peer_while_held = {'status':reply[0],'code':reply[1].get('detail',{}).get('code')}
                prior = child.pid
                child.kill()
                killed = child.wait(timeout=10)
                assert killed==-9 and pending.result(timeout=8)=='disconnected'
            boot('after-sigkill.log')
            assert child.pid!=prior
            status = request(port,'GET',status_path)
            assert status[0]==404 and status[1]['detail']['code']=='saved_session_missing'
            assert ok(request(port,'GET',b))['turn_count']==2 and fingerprint(b_file)==saved
            fault = {'exit_code':killed,'after_unlink_before_receipt':True,
                     'confirmed_missing_after_restart':True,'no_resubmission':True}
            if peer_port:
                peer_afterwards = request(peer_port,'GET',status_path)
                assert peer_afterwards[0]==404 and peer_afterwards[1]['detail']['code']=='saved_session_missing'
                fault['peerWhileHeld'] = peer_while_held
                fault['peerConfirmedAfterRestart'] = True
        result = {'cases':cases,'untouched_on_failure':True,'deleted_not_resurrected':True,
                  'other_after_restart':3,'evidence':root.name,
                  **({'abrupt_exit':fault} if fault is not None else {}),
                  **({'browser':checked_browser} if checked_browser is not None else {})}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        if expect_independent:
            assert all(all(stage['during_hold'].values()) for stage in cases),result
        if expect_peer_busy:
            assert checked_browser['peerWhileHeld']=={'status':409,'code':'archive_writer_busy','retryBlocked':True},result
            if fault:
                assert fault['peerWhileHeld']=={'status':409,'code':'archive_writer_busy'},result
        return result
    finally:
        if peer is not None and peer.poll() is None:
            peer.terminate(); peer.wait(timeout=15)
        if child is not None and child.poll() is None:
            child.terminate(); child.wait(timeout=15)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve',type=int,help=argparse.SUPPRESS)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--expect-independent',action='store_true')
    parser.add_argument('--abrupt-exit',action='store_true',help='Kill the backend after unlink, before the receipt')
    parser.add_argument('--browser',action='store_true',help='Check the pending and retry states in Chromium')
    parser.add_argument('--peer-receipt',action='store_true',help='Use a second process for the deletion lookup')
    parser.add_argument('--expect-peer-busy',action='store_true',help='Require the peer to defer while a writer owns the archive')
    args = parser.parse_args()
    if args.serve:
        serve(args.serve)
    elif args.out is None:
        parser.error('--out is required')
    elif (args.peer_receipt and not args.browser) or (args.expect_peer_busy and not args.peer_receipt):
        parser.error('--peer-receipt requires --browser; --expect-peer-busy requires --peer-receipt')
    else:
        print(json.dumps(run(args.out,args.expect_independent,abrupt_exit=args.abrupt_exit,browser=args.browser,
                             peer_receipt=args.peer_receipt,expect_peer_busy=args.expect_peer_busy)))
