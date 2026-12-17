"""Exercise overlapping expanded exports and an unrelated fixed-reader turn on Linux."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlencode
import uuid

from tools.qa.fixed_reader_process_lifecycle import ROOT, fingerprint, wait_for
from tools.qa.reader_load_smoke import _SHORT, advance, create, ok, request


def fixture_app():
    from fastapi import Request
    from backend import checkpoint_codec, main

    if not os.environ.get('GENTACTIX_SESSION_DIR') or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
        raise RuntimeError('Use a private reader store without the native runtime')
    app = main.app
    release, lock = threading.Event(), threading.Lock()
    state = {'requests': 0, 'encodes': 0}
    export = checkpoint_codec.encode_expanded_archive_download

    def watched(document, snapshot):
        with lock:
            state['encodes'] += 1
        if not release.wait(timeout=30):
            raise TimeoutError('QA encoder was not released')
        return export(document, snapshot)

    checkpoint_codec.encode_expanded_archive_download = watched

    @app.middleware('http')
    async def count(request: Request, call_next):
        if request.method == 'GET' and request.url.path.endswith('/export'):
            with lock:
                state['requests'] += 1
        return await call_next(request)

    @app.get('/__qa/expanded-activity')
    def activity():
        with lock:
            return {**state, 'released': release.is_set()}

    @app.post('/__qa/expanded-release')
    def resume():
        release.set()
        return {'released': True}

    return app


def download(port, path):
    started = time.monotonic()
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=50)
    try:
        conn.request('GET', path)
        response = conn.getresponse()
        assert response.status == 200
        size = int(response.getheader('Content-Length'))
        digest = hashlib.sha256()
        prefix = response.read(32)
        digest.update(prefix)
        received = len(prefix)
        assert prefix.startswith(b'{\n    "format": "gentactix-sessi')
        while block := response.read(1024 * 1024):
            digest.update(block)
            received += len(block)
        assert received == size and size > 64 * 1024 * 1024 and digest.hexdigest() == response.getheader('X-GenTactix-Archive-Sha256')
        return {'bytes':size, 'sha256':digest.hexdigest(), 'archive':response.getheader('X-GenTactix-Archive-Identity'),
                'seconds':round(time.monotonic()-started, 3)}
    finally:
        conn.close()


def run(source, out):
    from backend import checkpoint_codec

    out.mkdir(parents=True)
    sessions = out/'sessions'
    sessions.mkdir()
    saved = checkpoint_codec.decode_checkpoint_text(source.read_bytes())
    archive = {'id':saved['id'],'instance':saved.get('_local_archive_instance'),'digest':fingerprint(source)}
    assert saved['history_source_only'] is True and saved['turn_count']==66
    assert re.fullmatch(r'[a-f0-9]{12}',archive['id']) and re.fullmatch(r'[a-f0-9]{32}',archive['instance'])
    del saved
    file = sessions/(archive['id']+'.json')
    shutil.copyfile(source,file)
    assert fingerprint(file)==archive['digest']
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    env = {'PATH':os.defpath,'HOME':str(out.resolve()),'LANG':'C.UTF-8','GENTACTIX_NATIVE_RUNTIME':'0',
           'GENTACTIX_SESSION_DIR':str(sessions.resolve()),'GENTACTIX_TRACE_DIR':str(out.resolve()/'traces'),
           'GENTACTIX_ROLE_INDEX':str(out.resolve()/'roles.json'),'GENTACTIX_LLM_CONFIG':str(out.resolve()/'model.enc'),
           'GENTACTIX_VAULT_KEY_FILE':str(out.resolve()/'vault.key'),'GENTACTIX_BACKEND_LAUNCH_ID':uuid.uuid4().hex}
    boot = [sys.executable,'-m','uvicorn','tools.qa.fixed_reader_export_overlap:fixture_app','--factory',
            '--host','127.0.0.1','--port',str(port)]
    with (out/'backend.log').open('wb') as log:
        server = subprocess.Popen(boot, cwd=ROOT, env=env, stdout=log, stderr=log)
    target = '/api/sessions/'+archive['id']
    def get(path): return ok(request(port,'GET',path))
    def ready():
        if server.poll() is not None:
            raise AssertionError(f'Test server exited with {server.returncode}')
        try: return get('/api/health')
        except OSError: return None
    try:
        health = wait_for(ready, seconds=45)
        assert health['build']['pid']==server.pid and health['build']['launch_id']==env['GENTACTIX_BACKEND_LAUNCH_ID']
        assert health['runtime']['enabled'] is False and not health['harness_started']
        long = get(target)
        identity = long['archive_identity']
        assert long['archive_progress']['entry']==67 and identity['instance']==archive['instance']
        export_path = target+'/export?'+urlencode({'expected_archive_instance':identity['instance'],
                                                    'expected_dataset_hash':identity['dataset_hash']})
        short, short_digest, _ = create(port,_SHORT)
        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = [pool.submit(download,port,export_path) for _ in range(2)]
            try:
                def overlap():
                    state = get('/__qa/expanded-activity')
                    return state if state['requests']==2 and state['encodes']>=1 else None
                wait_for(overlap,seconds=10)
                status, duration = advance(port,short,0,short_digest)
                held = get('/__qa/expanded-activity')
                assert status==200 and get(short)['archive_progress']['entry']==2
                assert not held['released'] and all(not task.done() for task in pending)
            finally:
                released = ok(request(port,'POST','/__qa/expanded-release'))
                assert released['released']
            downloads = [task.result(timeout=40) for task in pending]
        overlapping = get('/__qa/expanded-activity')
        third = download(port,export_path)
        final = get('/__qa/expanded-activity')
        expected_identity = ':'.join([archive['id'],identity['instance'],identity['dataset_hash']])
        assert all(d['archive']==expected_identity and d['sha256']==third['sha256'] for d in downloads+[third])
        assert overlapping['requests']==2 and final['requests']==3 and final['encodes']==overlapping['encodes']+1
        assert fingerprint(file)==archive['digest'] and get(target)['archive_progress']['entry']==67
        assert not get('/api/health')['harness_started']
        result = {'overlapping_exports':downloads,'encoder_calls_for_overlap':overlapping['encodes'],
                  'later_request_reencoded':True,'separate_reader_advanced_while_held':True,'separate_reader_ms':duration,
                  'original_unchanged':True,'native_enabled':False}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        return result
    finally:
        if server.poll() is None:
            server.terminate()
            try: server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(run(args.source,args.out)))
