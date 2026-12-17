"""Measure desktop-facing startup with several independent long fixed readers."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
import uuid
import zlib

from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for

ROOT = Path(__file__).resolve().parents[2]


def seed(source, out, count):
    """Rewrite only the registration metadata of a private completed QA checkpoint."""
    document = json.loads(source.read_bytes())
    assert document['format'] == 'gentactix-session-v3'
    wire = zlib.decompress(base64.b64decode(document['session_zlib'], validate=True))
    assert hashlib.sha256(wire).hexdigest() == document['session_digest']
    original = json.loads(wire)
    assert original['history_source_only'] is True and original['turn_count'] == 66
    assert original['war_state']['history_replay']['status'] == 'completed'
    security_fields = {'id':original['id'], '_local_archive_instance':original['_local_archive_instance'],
                       '_local_fixed_launch':original['_local_fixed_launch']}
    del original
    out.mkdir(parents=True, exist_ok=True)
    fixtures = []
    for _ in range(count):
        launch = uuid.uuid4().hex
        sid, instance = launch[:12], uuid.uuid4().hex
        new = wire
        for key, value in {'id':sid,'_local_archive_instance':instance,'_local_fixed_launch':launch}.items():
            old = f'"{key}":"{security_fields[key]}"'.encode()
            assert new.count(old) == 1
            new = new.replace(old, f'"{key}":"{value}"'.encode(),1)
        path = out / (sid + '.json')
        path.write_bytes(json.dumps({'format':document['format'],
                                    'session_zlib':base64.b64encode(zlib.compress(new,1)).decode(),
                                    'session_digest':hashlib.sha256(new).hexdigest(),
                                    'expanded_bytes':len(new)},separators=(',',':')).encode())
        fixtures.append({'id':sid,'instance':instance,'digest':fingerprint(path),'bytes':path.stat().st_size})
    return fixtures


def run(source, out, count, *, visit_all=False):
    out.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='fixed-library-',dir=out)).resolve()
    directory = root/'sessions'
    fixtures = seed(source,directory,count)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        port = listener.getsockname()[1]
    env = {'PATH':os.defpath,'HOME':str(root),'GENTACTIX_NATIVE_RUNTIME':'0',
           'GENTACTIX_SESSION_DIR':str(directory),'GENTACTIX_TRACE_DIR':str(root/'traces'),
           'GENTACTIX_ROLE_INDEX':str(root/'roles.json'),'GENTACTIX_LLM_CONFIG':str(root/'llm.enc'),
           'GENTACTIX_VAULT_KEY_FILE':str(root/'vault.key'),'GENTACTIX_BACKEND_LAUNCH_ID':uuid.uuid4().hex}
    intended = fixtures[-1]

    def read(path, timeout=30, headers=None):
        with urlopen(Request(f'http://127.0.0.1:{port}/api'+path,headers=headers or {}),timeout=timeout) as response:
            return json.load(response)

    start = time.perf_counter()
    with (root/'backend.log').open('wb') as log:
        process = subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app',
                                    '--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=env,stdout=log,stderr=log)
    try:
        def ready():
            if process.poll() is not None:
                raise AssertionError(f'Backend exited during cold load: {process.returncode}')
            try:
                return read('/health',1)
            except OSError:
                return None

        health = wait_for(ready,seconds=90)
        ready_ms = round((time.perf_counter()-start)*1000)
        assert health['build']['pid'] == process.pid and health['build']['launch_id'] == env['GENTACTIX_BACKEND_LAUNCH_ID']
        assert health['runtime']['enabled'] is False and not health['harness_started']
        started = time.perf_counter()
        archive = read('/sessions/'+intended['id'])
        recent_ms = round((time.perf_counter()-started)*1000)
        assert archive['turn_count'] == 66 and archive['archive_identity']['instance'] == intended['instance']
        started = time.perf_counter()
        headers = {'X-GenTactix-Session-List':'incremental'}
        listing = read('/sessions', headers=headers)
        first_list_ms = round((time.perf_counter()-started)*1000)
        first_list_count = len(listing['sessions'])
        remaining_first = listing.get('remaining_restore_count',0)
        counts = [first_list_count]
        while listing.get('remaining_restore_count',0):
            assert len(counts) <= count
            listing = read('/sessions', headers=headers)
            counts.append(len(listing['sessions']))
        list_ms = round((time.perf_counter()-started)*1000)
        assert counts == sorted(counts)
        assert {item['session_id'] for item in listing['sessions']} == {item['id'] for item in fixtures}
        assert not listing['startup_restore_errors'] and not listing.get('checkpoint_issues')
        def memory_kib():
            return int(next(line.split()[1] for line in Path(f'/proc/{process.pid}/status').read_text().splitlines()
                            if line.startswith('VmRSS:')))
        rss = memory_kib()
        visits = []
        if visit_all:
            for item in [*fixtures[:-1], intended]:
                started = time.perf_counter()
                with urlopen(f'http://127.0.0.1:{port}/api/sessions/{item["id"]}',timeout=30) as response:
                    data = response.read()
                visit_ms = round((time.perf_counter()-started)*1000)
                snapshot = json.loads(data)
                assert snapshot['session_id'] == item['id'] and snapshot['archive_identity']['instance'] == item['instance']
                assert snapshot['turn_count'] == 66 and snapshot['archive_progress']['entry'] == 67
                assert snapshot['war_state']['history_replay']['status'] == 'completed'
                if item == intended:
                    assert snapshot['war_state']['history_replay'] == archive['war_state']['history_replay']
                visits.append({'ms':visit_ms,'rss_kib':memory_kib(),'entry':snapshot['archive_progress']['entry']})
                del snapshot,data
        assert all(fingerprint(directory/(item['id']+'.json')) == item['digest'] for item in fixtures)
        result = {'archives':count,'health_ms':ready_ms,'recent_ms':recent_ms,'total_to_recent_ms':ready_ms+recent_ms,
                  'first_list_ms':first_list_ms,'first_list_count':first_list_count,'first_list_remaining':remaining_first,
                  'list_ms_after_recent':list_ms,'list_counts':counts,'rss_kib':rss,'entry':67,'checkpoint_unchanged':True,
                  **({'visits':visits,'after_visits_rss_kib':memory_kib()} if visit_all else {}),
                  'evidence':str(root.relative_to(out.resolve()))}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        return result
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True,type=Path,help='Private 67-entry fixed reader QA fixture')
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--count',type=int,default=8)
    parser.add_argument('--visit-all',action='store_true',help='Open every archive after listing, then revisit the first')
    args = parser.parse_args()
    if not 1 <= args.count <= 12:
        parser.error('--count must be between 1 and 12')
    print(json.dumps(run(args.source,args.out,args.count,visit_all=args.visit_all)))
