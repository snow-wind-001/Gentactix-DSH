"""Check that checkpointing or stopping a stale backend cannot roll back fixed archives."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import uuid

from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for
from tools.qa.reader_load_smoke import ok, request


ROOT = Path(__file__).resolve().parents[2]
BATTLE = '抗日战争-第二次长沙会战-1941.09.07至1941.10.09'


def probe(root, trigger):
    folder = Path(tempfile.mkdtemp(prefix=trigger + '-', dir=root)).resolve()
    (folder / 'home').mkdir()
    env = {
        'PATH': os.defpath, 'HOME': str(folder / 'home'), 'LANG': 'C.UTF-8',
        'GENTACTIX_NATIVE_RUNTIME':'0', 'GENTACTIX_SESSION_DIR':str(folder / 'sessions'),
        'GENTACTIX_LLM_CONFIG':str(folder / 'model.enc'), 'GENTACTIX_VAULT_KEY_FILE':str(folder / 'vault'),
        'GENTACTIX_LLM_BASE_URL':'http://127.0.0.1:18998/v1', 'GENTACTIX_LLM_MODEL':'offline-qa',
        'GENTACTIX_TRACE_DIR':str(folder / 'trace'), 'GENTACTIX_ROLE_INDEX':str(folder / 'roles.json'),
    }
    owned = []

    def boot(label):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        marker = uuid.uuid4().hex
        with (folder / (label + '.log')).open('wb') as log:
            child = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app',
                '--host','127.0.0.1','--port',str(port)], cwd=ROOT,
                env={**env, 'GENTACTIX_BACKEND_LAUNCH_ID':marker}, stdout=log, stderr=log)
        owned.append(child)

        def ready():
            if child.poll() is not None:
                raise AssertionError(f'backend exited before startup: {label}')
            try:
                status = ok(request(port, 'GET', '/api/health'))
            except OSError:
                return False
            assert status['build']['launch_id'] == marker
            assert status['runtime']['enabled'] is False and not status['harness_started']
            return True

        wait_for(ready)
        return child, port

    def stop(child):
        child.terminate()
        assert child.wait(timeout=15) in (0, -15)

    def seed(port, edition='1.2.4'):
        state = ok(request(port,'POST','/api/sessions/fixed-launch', {
            'launch_id':uuid.uuid4().hex, 'battle':BATTLE, 'source_version':edition,
        }))
        assert state['turn_count'] == 0 and state['settings']['history_source_only'] is True
        return state

    def archive_path(snapshot):
        return '/api/sessions/' + snapshot['session_id']

    def saved_file(snapshot):
        return folder / 'sessions' / (snapshot['session_id'] + '.json')

    try:
        stale, old_port = boot('stale')
        next_archive, deleted_archive, replaced_archive = [seed(old_port) for _ in range(3)]
        _, port = boot('writer')
        advanced = ok(request(port, 'POST', archive_path(next_archive) + '/next', {'expected_turn':0}))
        assert advanced['turn_count'] == 1
        assert ok(request(port, 'DELETE', archive_path(deleted_archive)))['ok']
        other = seed(port, '1.2.0')
        portable = ok(request(port,'GET',archive_path(other) + '/export'))
        assert ok(request(port, 'DELETE', archive_path(other)))['ok']
        assert ok(request(port, 'DELETE', archive_path(replaced_archive)))['ok']
        portable['session']['id'] = replaced_archive['session_id']
        replacement = ok(request(port, 'POST', '/api/sessions/import', {'export':portable}))
        assert replacement['archive_identity'] != replaced_archive['archive_identity']
        assert not saved_file(deleted_archive).exists()
        before = [fingerprint(saved_file(item)) for item in (next_archive,replaced_archive)]

        if trigger == 'checkpoint':
            assert ok(request(old_port,'POST','/api/sessions/checkpoint',{}))['ok']
        else:
            stop(stale)
        after = [fingerprint(saved_file(item)) for item in (next_archive,replaced_archive)]
        _, reader = boot('verification')
        read = ok(request(reader,'GET',archive_path(next_archive)))
        imported = ok(request(reader,'GET',archive_path(replaced_archive)))
        listed = ok(request(reader,'GET','/api/sessions'))
        status, missing, _, _ = request(reader,'GET',archive_path(deleted_archive))
        return {'trigger':trigger, 'entryAfterStaleWriter': read['turn_count'] + 1,
                'deletedStayedAbsent': (not saved_file(deleted_archive).exists()
                    and status == 404 and missing.get('detail', {}).get('code') == 'saved_session_missing'
                    and deleted_archive['session_id'] not in {row['session_id'] for row in listed['sessions']}),
                'replacementKept': imported['archive_identity'] == replacement['archive_identity'],
                'replacementEdition': imported['war_state']['historical_initial']['version'],
                'checkpointBytesUnchanged': before == after,
                'evidence': folder.name}
    finally:
        for child in reversed(owned):
            if child.poll() is None:
                stop(child)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true', help='Record the original regressions without requiring a pass')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    outcomes = [probe(args.out, trigger) for trigger in ('checkpoint','shutdown')]
    (args.out / 'result.json').write_text(json.dumps(outcomes, indent=2) + '\n')
    if not args.baseline:
        for outcome in outcomes:
            assert outcome['entryAfterStaleWriter'] == 2 and outcome['replacementEdition'] == '1.2.0', outcome
            assert all(outcome[k] for k in ('deletedStayedAbsent','replacementKept','checkpointBytesUnchanged')), outcome


if __name__ == '__main__':
    main()
