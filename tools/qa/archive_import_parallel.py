"""Check that a held fixed-archive import does not stall unrelated use."""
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
from typing import Literal
from urllib.request import urlopen

from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for
from tools.qa.reader_load_smoke import _SHORT, create, ok, request


def serve(port):
    """Pause the selected import after its temporary checkpoint has been synced."""
    import uvicorn
    from backend import main, session_store

    gates = {}
    guard = Lock()
    save = session_store.save

    @main.app.post('/__qa/import-hold/{sid}')
    def arm(sid: str, phase: Literal['before_replace','after_replace'] = 'before_replace'):
        with guard:
            gates[sid] = (Event(),Event(),phase)
        return {'armed':True}

    @main.app.get('/__qa/import-hold/{sid}')
    def status(sid: str):
        with guard:
            gate = gates.get(sid)
        return {'reached':bool(gate and gate[0].is_set())}

    @main.app.delete('/__qa/import-hold/{sid}')
    def release(sid: str):
        with guard:
            gate = gates.pop(sid,None)
        if gate:
            gate[1].set()
        return {'released':gate is not None}

    def gated_save(session, *, publish=None):
        with guard:
            gate = gates.get(session['id'])
        if gate is None:
            return save(session,publish=publish)

        def replace(action):
            if publish is None:
                action()
            else:
                publish(action)

        def gated_publish(action):
            if gate[2]=='after_replace':
                replace(action)
            gate[0].set()
            if not gate[1].wait(30):
                raise OSError('QA import was never released')
            if gate[2]=='before_replace':
                replace(action)

        return save(session,publish=gated_publish)

    session_store.save = gated_save
    uvicorn.run(main.app,host='127.0.0.1',port=port)


def browser_import(port, root, image, sid, other, peer_port=None):
    cli = shutil.which('playwright-cli')
    dist = Path(__file__).resolve().parents[2]/'frontend'/'dist'
    if cli is None or not (dist/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available first')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        ui_port = sock.getsockname()[1]
    ui = f'http://127.0.0.1:{ui_port}'
    name = f'parallel-import-{os.getpid()}'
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
        result = subprocess.run([cli,f'-s={name}','--raw',*args],capture_output=True,text=True,timeout=115)
        log_path = root/'browser.log'
        with log_path.open('a',encoding='utf-8') as log:
            print(result.stdout,result.stderr,file=log)
        if result.returncode or '### Error' in result.stdout:
            raise AssertionError(f'Browser failed, see {log_path}')
        return result.stdout.strip()

    try:
        wait_for(ready,seconds=15)
        playwright('open','about:blank')
        script = Path(__file__).with_name('archive_import_parallel_browser.js').read_text(encoding='utf-8')
        fixture = {'api':f'http://127.0.0.1:{port}','ui':ui,'source':str(image),'target':sid,'other':other,
                   'peer':f'http://127.0.0.1:{peer_port}' if peer_port else None}
        return json.loads(playwright('run-code',f'async page => await ({script})(page,{json.dumps(fixture)})'))
    finally:
        try:
            playwright('close')
        finally:
            if preview.poll() is None:
                preview.terminate()
                preview.wait(timeout=10)


def run(source, out, expect_independent, *, browser=False, abrupt_exit=False, peer_receipt=False, expect_peer_busy=False):
    from backend import checkpoint_codec, session_store

    out.mkdir(parents=True,exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='import-isolation-',dir=out)).resolve()
    files = root/'sessions'
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    env = {'PATH':os.defpath,'HOME':str(root),'GENTACTIX_NATIVE_RUNTIME':'0',
           'GENTACTIX_SESSION_DIR':str(files),'GENTACTIX_TRACE_DIR':str(root/'traces'),
           'GENTACTIX_LLM_CONFIG':str(root/'model.enc'),'GENTACTIX_VAULT_KEY_FILE':str(root/'vault.key')}
    process = peer = None
    peer_port = None

    def boot(log_name):
        nonlocal process
        with (root/log_name).open('wb') as log:
            process = subprocess.Popen([sys.executable,'-m','tools.qa.archive_import_parallel','--serve',str(port)],
                                       env=env,stdout=log,stderr=log)
        def health():
            if process.poll() is not None:
                raise AssertionError(f'Backend exited: {process.returncode}')
            try:
                return ok(request(port,'GET','/api/health'))
            except OSError:
                return None
        ready = wait_for(health,seconds=30)
        assert ready['build']['pid']==process.pid and not ready['runtime']['enabled'] and not ready['harness_started']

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
                    raise AssertionError('Peer exited, see peer.log')
                try: return ok(request(peer_port,'GET','/api/health'))
                except OSError: return None

            ready = wait_for(peer_health,seconds=30)
            assert ready['build']['pid']==peer.pid and not ready['runtime']['enabled'] and not ready['harness_started']
        other_path, _, _ = create(port,_SHORT)
        other_id = other_path.rsplit('/',1)[1]
        donor, _, _ = create(port,_SHORT)
        short = ok(request(port,'GET',donor+'/export?compact=true'))
        assert ok(request(port,'DELETE',donor))['ok']
        target, nonce = '7ca100000001', '1' * 32
        session = checkpoint_codec.decode_checkpoint_text(source.read_text(encoding='utf-8'))
        assert session['history_source_only'] is True and session['turn_count']==66
        session['id'] = target
        for key in ('_local_archive_instance','_local_import_receipt','_local_fixed_launch'):
            session.pop(key,None)
        raw = session_store.archive_download(session).decode('utf-8')
        browser_input = root/'browser-portable.json'
        browser_target = '7ca100000002'
        if browser:
            session['id'] = browser_target
            browser_input.write_bytes(session_store.archive_download(session))
        fault_target, fault_nonce = '7ca100000003', '3' * 32
        if abrupt_exit:
            session['id'] = fault_target
            fault_raw = session_store.archive_download(session).decode('utf-8')
        del session
        body = {'document_json':raw,'import_request_id':nonce}
        short_body = {'document_json':json.dumps(short,ensure_ascii=False),'import_request_id':'2'*32}
        gate = '/__qa/import-hold/'+target
        status_path = '/api/sessions/import/receipts/'+target+'/'+nonce
        assert ok(request(port,'POST',gate))['armed']
        with ThreadPoolExecutor(4) as pool:
            primary = pool.submit(request,port,'POST','/api/sessions/import',body)
            try:
                wait_for(lambda:ok(request(port,'GET',gate))['reached'],seconds=24)
                assert not primary.done() and not (files/(target+'.json')).exists()
                peers = {
                    'library':pool.submit(request,port,'GET','/api/sessions'),
                    'receipt':pool.submit(request,port,'GET',status_path),
                    'second_import':pool.submit(request,port,'POST','/api/sessions/import',short_body),
                }
                ready, _ = wait(peers.values(),timeout=1.7)
                while_held = {key:item in ready for key,item in peers.items()}
                if while_held['library']:
                    rows = ok(peers['library'].result())['sessions']
                    assert other_id in {row['session_id'] for row in rows} and target not in {row['session_id'] for row in rows}
                if while_held['receipt']:
                    assert ok(peers['receipt'].result())['state']=='pending'
                assert not primary.done()
            finally:
                assert ok(request(port,'DELETE',gate))['released']
            committed = ok(primary.result(timeout=20))
            assert committed['turn_count']==66
            second = ok(peers['second_import'].result(timeout=12))
            assert second['turn_count']==0
        primary_file = files/(target+'.json')
        files_before = {item.name:fingerprint(item) for item in files.glob('*.json')}
        assert ok(request(port,'GET',status_path))['receipt']==committed
        assert ok(request(port,'POST','/api/sessions/import',body))==committed
        assert primary_file.is_file() and len(files_before)==3
        browser_result = None
        if browser:
            browser_result = browser_import(port,root,browser_input,browser_target,other_id,peer_port)
            assert all(fingerprint(files/name)==digest for name,digest in files_before.items())
            new_file = files/(browser_target+'.json')
            files_before[new_file.name] = fingerprint(new_file)
        process.terminate()
        process.wait(timeout=12)
        boot('restarted.log')
        assert ok(request(port,'GET',status_path))['receipt']==committed
        assert ok(request(port,'GET','/api/sessions/'+target))['archive_progress']['entry']==67
        if browser:
            assert ok(request(port,'GET','/api/sessions/'+browser_target))['archive_progress']['entry']==67
        assert files_before=={item.name:fingerprint(item) for item in files.glob('*.json')}
        fault = None
        if abrupt_exit:
            fault_gate = '/__qa/import-hold/'+fault_target
            fault_path = '/api/sessions/import/receipts/'+fault_target+'/'+fault_nonce
            assert ok(request(port,'POST',fault_gate+'?phase=after_replace'))['armed']

            def importing():
                try:
                    return request(port,'POST','/api/sessions/import',
                                   {'document_json':fault_raw,'import_request_id':fault_nonce})[0]
                except (OSError, ValueError):
                    return 'disconnected'

            with ThreadPoolExecutor(1) as pool:
                unfinished = pool.submit(importing)
                wait_for(lambda:ok(request(port,'GET',fault_gate))['reached'],seconds=24)
                new_file = files/(fault_target+'.json')
                files_before[new_file.name] = fingerprint(new_file)
                assert not unfinished.done() and ok(request(port,'GET',fault_path))['state']=='pending'
                assert fault_target not in {row['session_id'] for row in ok(request(port,'GET','/api/sessions'))['sessions']}
                prior_pid = process.pid
                process.kill()
                killed = process.wait(timeout=10)
                assert killed==-9 and unfinished.result(timeout=8)=='disconnected'
            boot('after-sigkill.log')
            assert process.pid!=prior_pid
            status = ok(request(port,'GET',fault_path))
            assert status['state']=='ready' and status['receipt']['turn_count']==66
            assert files_before=={item.name:fingerprint(item) for item in files.glob('*.json')}
            fault = {'exit_code':killed,'after_replace_before_registration':True,
                     'cold_receipt_recovered':True,'entry':67,'no_resubmission':True}
        report = {'while_held':while_held,'same_receipt_replayed':True,'cold_entry':67,
                  'portable_bytes':len(raw.encode('utf-8')),'checkpoints_unchanged':True,'evidence':root.name,
                  **({'browser':browser_result} if browser_result is not None else {}),
                  **({'abrupt_exit':fault} if fault is not None else {})}
        (out/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        if expect_independent:
            assert all(while_held.values()),report
        if expect_peer_busy:
            assert browser_result['peerReceipt']=={'status':409,'code':'archive_writer_busy','ticketRetained':True},report
        return report
    finally:
        if peer is not None and peer.poll() is None:
            peer.terminate()
            peer.wait(timeout=15)
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=15)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve',type=int,help=argparse.SUPPRESS)
    parser.add_argument('--source',type=Path,help='Private completed V3 fixture')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--expect-independent',action='store_true')
    parser.add_argument('--browser',action='store_true',help='Test stopping, checking and reopening in Chromium')
    parser.add_argument('--abrupt-exit',action='store_true',help='Recover a receipt after force-stopping the backend')
    parser.add_argument('--peer-receipt',action='store_true',help='Check the pending receipt in a second real backend')
    parser.add_argument('--expect-peer-busy',action='store_true',help='Require the second backend to report in-flight writes')
    args = parser.parse_args()
    if args.serve:
        serve(args.serve)
    elif not (args.source and args.out):
        parser.error('--source and --out are required')
    elif (args.peer_receipt and not args.browser) or (args.expect_peer_busy and not args.peer_receipt):
        parser.error('--peer-receipt requires --browser; --expect-peer-busy requires --peer-receipt')
    else:
        print(json.dumps(run(args.source,args.out,args.expect_independent,
                             browser=args.browser,abrupt_exit=args.abrupt_exit,peer_receipt=args.peer_receipt,
                             expect_peer_busy=args.expect_peer_busy)))
