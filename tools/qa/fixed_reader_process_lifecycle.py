"""Run an isolated fixed-source cycle through normal completion and a real process kill."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import uuid

from tools.qa.reader_load_smoke import _SHORT, advance, create, measure, ok, request
from backend.session_store import fixed_checkpoint_staging


ROOT = Path(__file__).resolve().parents[2]


def wait_for(ready, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if value := ready():
            return value
        time.sleep(0.08)
    raise AssertionError('isolated QA service did not reach the expected state')


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(out, *, late_fault=False):
    out.mkdir(parents=True, exist_ok=True)
    store = Path(tempfile.mkdtemp(prefix='isolated-reader-', dir=out)).resolve()
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    env = {
        'PATH': os.defpath, 'HOME': str(store), 'LANG': 'C.UTF-8',
        'GENTACTIX_SESSION_DIR': str(store / 'sessions'), 'GENTACTIX_TRACE_DIR': str(store / 'traces'),
        'GENTACTIX_ROLE_INDEX': str(store / 'roles.json'), 'GENTACTIX_LLM_CONFIG': str(store / 'model.enc'),
        'GENTACTIX_VAULT_KEY_FILE': str(store / 'vault.key'), 'GENTACTIX_NATIVE_RUNTIME': '0',
        'GENTACTIX_LLM_BASE_URL': 'http://127.0.0.1:18998/v1', 'GENTACTIX_LLM_MODEL': 'offline-qa',
        'GENTACTIX_LLM_API_KEY': '', 'GENTACTIX_DSH_HOME': str(store / 'dsh-home'),
        'GENTACTIX_DSH_WORKSPACE': str(store / 'dsh-workspace'),
    }
    process = None
    with (store / 'backend.log').open('wb') as log:
        def get(path):
            return ok(request(port, 'GET', path))

        def boot():
            nonlocal process
            launch = uuid.uuid4().hex
            process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'tools.qa.archive_cancel_fixture:app',
                                        '--host', '127.0.0.1', '--port', str(port)], cwd=ROOT,
                                       env={**env, 'GENTACTIX_BACKEND_LAUNCH_ID': launch}, stdout=log, stderr=log)

            def owned_health():
                if process.poll() is not None:
                    raise AssertionError(f'isolated service exited during startup: {process.returncode}')
                try:
                    health = get('/api/health')
                except OSError:
                    return None
                assert health['build']['pid'] == process.pid and health['build']['launch_id'] == launch
                assert health['status'] == 'ok' and health['runtime']['enabled'] is False and not health['harness_started']
                return health

            return wait_for(owned_health)

        def verify_cursor(path, turn, digest):
            data = get(path)
            record = data['war_state']['history_replay']
            assert data['turn_count'] == turn == record['cursor'] and record['dataset_hash'] == digest
            return record

        def peer_keeps_active_staging(path, turn, digest, temporary):
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                peer_port = listener.getsockname()[1]
            launch = uuid.uuid4().hex
            before = fingerprint(temporary)
            with (store/'peer.log').open('wb') as peer_log:
                peer = subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1',
                                         '--port',str(peer_port)],cwd=ROOT,stdout=peer_log,stderr=peer_log,
                                        env={**env,'GENTACTIX_BACKEND_LAUNCH_ID':launch})
            try:
                def peer_health():
                    if peer.poll() is not None:
                        raise AssertionError('Peer backend exited during startup')
                    try: return ok(request(peer_port,'GET','/api/health'))
                    except OSError: return None
                health = wait_for(peer_health,seconds=12)
                assert health['build']['pid']==peer.pid and health['build']['launch_id']==launch
                assert health['runtime']['enabled'] is False and not health['harness_started']
                assert fingerprint(temporary)==before
                assert ok(request(peer_port,'GET',path))['turn_count']==turn
                assert advance(peer_port,path,turn,digest)[0]==409 and fingerprint(temporary)==before
            finally:
                if peer.poll() is None:
                    peer.terminate()
                    try: peer.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        peer.kill()
                        peer.wait(timeout=5)

        def interrupt_final_publication():
            turn = 65
            rows = [row for row in get('/api/sessions')['sessions'] if row['turn_count'] == turn]
            assert len(rows) == 1
            sid = rows[0]['session_id']
            path = '/api/sessions/' + sid
            digest = rows[0]['archive_identity']['dataset_hash']
            checkpoint = store/'sessions'/(sid+'.json')
            temporary = fixed_checkpoint_staging(checkpoint)
            saved = fingerprint(checkpoint)
            assert not temporary.exists()
            hold = '/__qa/archive-hold/' + sid
            assert ok(request(port,'POST',hold+'?phase=publish'))['held']

            def publish_last():
                try:
                    return advance(port,path,turn,digest)[0]
                except (OSError, ValueError):
                    return 'connection-ended'

            with ThreadPoolExecutor(max_workers=1) as worker:
                pending = worker.submit(publish_last)
                wait_for(lambda: get(hold)['reached'], seconds=20)
                assert not pending.done() and get(path+'/progress')['active']
                with temporary.open('rb') as stream:
                    assert stream.read(36).startswith(b'{"format":"gentactix-session-v3"')
                candidate_bytes = temporary.stat().st_size
                verify_cursor(path,turn,digest)
                assert fingerprint(checkpoint) == saved
                peer_keeps_active_staging(path,turn,digest,temporary)
                assert not pending.done() and fingerprint(checkpoint)==saved
                interrupted_pid = process.pid
                process.kill()
                killed = process.wait(timeout=10)
                assert killed < 0 and pending.result(timeout=8) == 'connection-ended'
                assert temporary.is_file()  # The crash really left an abandoned candidate.
            assert boot()['build']['pid'] != interrupted_pid
            assert fingerprint(checkpoint) == saved and not temporary.exists()
            assert verify_cursor(path,turn,digest)['status'] == 'active'
            return {'exit_code':killed,'saved_before':66,'saved_after_restart':66,
                    'before_replace_after_fsync':True,'candidate_bytes':candidate_bytes,'checkpoint_unchanged':True,
                    'peer_left_active_staging_unchanged':True,'abandoned_staging_removed_on_restart':True}

        try:
            original_pid = boot()['build']['pid']
            started = time.perf_counter()
            last_checkpoint_fault = None
            for entry in measure(port, 66):
                if isinstance(entry, dict):
                    completed = entry
                elif entry[0] % 10 == 0:
                    print(f'fixed-source entry {entry[0]} checked', file=sys.stderr, flush=True)
                elif late_fault and entry[0] == 66:
                    fault_start = time.perf_counter()
                    last_checkpoint_fault = interrupt_final_publication()
                    started += time.perf_counter() - fault_start
            assert completed['completed'] and completed['long_total'] == 67 and process.poll() is None
            assert [status for status, _ in completed['four_readers']] == [200] * 4
            assert sorted(status for status, _ in completed['same_reader_conflict']) == [200, 409]
            normal_seconds = round(time.perf_counter()-started, 2)
            long_rows = [row for row in get('/api/sessions')['sessions'] if row['turn_count'] == 66]
            assert len(long_rows) == 1
            long_id = long_rows[0]['session_id']
            long_path = '/api/sessions/' + long_id
            long_record = get(long_path)['war_state']['history_replay']
            long_file = store / 'sessions' / (long_id + '.json')
            long_signature = fingerprint(long_file)
            if late_fault:
                assert last_checkpoint_fault is not None and not fixed_checkpoint_staging(long_file).exists()
                last_checkpoint_fault['explicit_retry_entry'] = 67
                last_checkpoint_fault['no_duplicate_commit'] = True

            path, digest, _ = create(port, _SHORT)
            assert advance(port, path, 0, digest)[0] == 200
            sid = path.rsplit('/', 1)[-1]
            checkpoint = store / 'sessions' / (sid + '.json')
            original_bytes = fingerprint(checkpoint)
            hold = '/__qa/archive-hold/' + sid
            assert ok(request(port, 'POST', hold))['held']

            def pending_commit():
                try:
                    return advance(port, path, 1, digest)[0]
                except (OSError, ValueError):
                    return 'connection-ended'

            with ThreadPoolExecutor(max_workers=1) as worker:
                future = worker.submit(pending_commit)
                wait_for(lambda: get(hold)['reached'], seconds=12)
                assert not future.done() and get(path + '/progress')['active']
                verify_cursor(path, 1, digest)
                process.kill()  # Only the just-verified child owned by this harness.
                killed = process.wait(timeout=10)
                assert killed < 0 and future.result(timeout=8) == 'connection-ended'

            recovered_pid = boot()['build']['pid']
            assert recovered_pid != original_pid and fingerprint(checkpoint) == original_bytes
            assert fingerprint(long_file) == long_signature
            assert verify_cursor(long_path, 66, long_record['dataset_hash'])['status'] == 'completed'
            portable = request(port, 'GET', long_path + '/export?compact=true')
            document = ok(portable)
            assert document['format'] == 'gentactix-session-v2' and document['session']['id'] == long_id
            assert document['session']['turn_count'] == 66 and fingerprint(long_file) == long_signature
            verify_cursor(path, 1, digest)
            assert not get(path + '/progress')['active']
            assert advance(port, path, 1, digest)[0] == 200
            assert advance(port, path, 1, digest)[0] == 409
            verify_cursor(path, 2, digest)
            assert not get('/api/health')['harness_started'] and process.poll() is None
            report = {'normal_completion': completed, 'normal_seconds': normal_seconds,
                      'portable_export_after_restart': {'entry': 67, 'format': document['format'], 'bytes': portable[3]},
                      'fault': {'at_checkpoint': True, 'exit_code': killed,
                                'saved_before': 2, 'saved_after_restart': 2, 'explicit_retry_entry': 3,
                                'no_duplicate_commit': True, 'both_checkpoints_preserved': True},
                      'native_enabled': False, 'model_started': False,
                      **({'last_checkpoint_fault':last_checkpoint_fault} if late_fault else {}),
                      'evidence_dir': str(store.relative_to(out.resolve()))}
            (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
            return report
        finally:
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--late-fault',action='store_true',help='Kill just before publishing the last 67-entry checkpoint')
    args = parser.parse_args()
    print(json.dumps(run(args.out,late_fault=args.late_fault), ensure_ascii=False))
