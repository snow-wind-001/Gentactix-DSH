"""Exercise fixed archive writes in two real backends sharing a disposable directory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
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


def run(out, baseline, discovery=False):
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix='independent-readers-', dir=out)).resolve()
    (scratch / 'home').mkdir()
    env = {
        'PATH': os.defpath, 'HOME': str(scratch/'home'), 'LANG':'C.UTF-8',
        'GENTACTIX_SESSION_DIR':str(scratch/'sessions'), 'GENTACTIX_TRACE_DIR':str(scratch/'trace'),
        'GENTACTIX_NATIVE_RUNTIME':'0', 'GENTACTIX_LLM_CONFIG':str(scratch/'model.enc'),
        'GENTACTIX_VAULT_KEY_FILE':str(scratch/'vault'), 'GENTACTIX_ROLE_INDEX':str(scratch/'roles.json'),
        'GENTACTIX_LLM_BASE_URL':'http://127.0.0.1:18998/v1', 'GENTACTIX_LLM_MODEL':'offline-qa',
    }
    owned = []

    def boot(name):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        launch = uuid.uuid4().hex
        with (scratch/(name+'.log')).open('wb') as log:
            process = subprocess.Popen([sys.executable,'-m','uvicorn','tools.qa.archive_cancel_fixture:app',
                '--host','127.0.0.1','--port',str(port)], cwd=ROOT,
                env={**env,'GENTACTIX_BACKEND_LAUNCH_ID':launch},stdout=log,stderr=log)
        owned.append(process)

        def ready():
            if process.poll() is not None:
                raise AssertionError(f'{name} exited before readiness')
            try:
                value = ok(request(port,'GET','/api/health'))
                return (value['build']['launch_id'] == launch and value['runtime']['enabled'] is False
                        and not value['harness_started'])
            except OSError:
                return False
        wait_for(ready)
        return port

    def seed(port, edition='1.2.4'):
        value = ok(request(port,'POST','/api/sessions/fixed-launch', {
            'launch_id':uuid.uuid4().hex, 'battle':BATTLE, 'source_version':edition,
        }))
        assert value['settings']['history_source_only'] is True
        return value['session_id'], value['archive_identity']

    def path(item):
        return '/api/sessions/' + item[0]

    def advance(port, item, expected):
        return request(port,'POST',path(item)+'/next',{
            'expected_turn':expected,'expected_archive_instance':item[1]['instance'],
            'expected_dataset_hash':item[1]['dataset_hash'],
        })

    def digest(item):
        return fingerprint(scratch/'sessions'/(item[0]+'.json'))

    def check(result, status, code):
        assert result[0] == status, (result[0], result[1].get('detail'))
        assert result[1]['detail']['code'] == code, result[1]['detail']

    try:
        first = boot('reader-a')
        if discovery:
            second = boot('reader-b')
            assert not ok(request(second,'GET','/api/sessions'))['sessions']
            launch = uuid.uuid4().hex
            created = ok(request(first,'POST','/api/sessions/fixed-launch',{
                'launch_id':launch,'battle':BATTLE,'source_version':'1.2.4',
            }))
            created_id = created['session_id']
            created_path = '/api/sessions/'+created_id
            ready = request(second,'GET','/api/sessions/fixed-launch/'+launch)
            if baseline:
                return {'launchLookupStatus':ready[0],
                        'remoteListCount':len(ok(request(second,'GET','/api/sessions'))['sessions']),
                        'remoteOpenStatus':request(second,'GET',created_path)[0]}
            assert ok(ready)['snapshot']['archive_identity'] == created['archive_identity']
            replay = ok(request(second,'POST','/api/sessions/fixed-launch',{
                'launch_id':launch,'battle':BATTLE,'source_version':'1.2.4',
            }))
            assert replay['archive_identity'] == created['archive_identity']
            assert ok(request(second,'GET',created_path))['turn_count'] == 0

            donor = seed(first,'1.2.0')
            ok(advance(first,donor,0))
            raw = json.dumps(ok(request(first,'GET',path(donor)+'/export')),ensure_ascii=False)
            ok(request(first,'DELETE',path(donor)))
            ticket = uuid.uuid4().hex
            request_body = {'document_json':raw,'import_request_id':ticket}
            imported = ok(request(first,'POST','/api/sessions/import',request_body))
            receipt_path = '/api/sessions/import/receipts/' + donor[0] + '/' + ticket
            before = digest(donor)
            assert ok(request(second,'GET',receipt_path))['receipt'] == imported
            assert ok(request(second,'POST','/api/sessions/import',request_body)) == imported
            assert digest(donor) == before
            listed = ok(request(second,'GET','/api/sessions'))['sessions']
            assert {item['session_id'] for item in listed} == {created_id,donor[0]}
            assert ok(request(second,'GET',path(donor)))['turn_count'] == 1

            third = seed(first)
            assert ok(request(second,'GET',path(third)))['turn_count'] == 0
            listed_only = seed(first)
            editable = ok(request(first,'POST','/api/sessions',{'scenario':'isolated checkpoint fixture'}))
            listed = ok(request(second,'GET','/api/sessions'))['sessions']
            expected = {created_id,donor[0],third[0],listed_only[0]}
            assert {item['session_id'] for item in listed} == expected
            assert request(second,'GET','/api/sessions/'+editable['session_id'])[0] == 409
            draft = ok(request(first,'POST','/api/sessions',{
                'scenario':'isolated fixed reader before initialization','battle':BATTLE,
                'product_mode':'analysis','simulation_mode':'replay','history_source_only':True,
                'historical_source_version':'1.2.4',
            }))
            draft_id = draft['session_id']
            assert {item['session_id'] for item in ok(request(second,'GET','/api/sessions'))['sessions']} == expected
            assert ok(request(first,'POST','/api/sessions/'+draft_id+'/init'))['turn_count'] == 0
            expected.add(draft_id)
            assert {item['session_id'] for item in ok(request(second,'GET','/api/sessions'))['sessions']} == expected
            return {'newFixedListed':True,'directOpen':True,'directLaunchReceipt':True,'importReceiptAcrossBackends':True,
                    'receiptReplayPreservedFile':True,'editableCheckpointNotAdopted':True,
                    'uninitializedNotListedUntilCommit':True,'evidence':scratch.name}

        advanced, held, independent, removed, replaced = [seed(first) for _ in range(5)]
        second = boot('reader-b')
        ok(advance(second, advanced, 0))
        ok(advance(second, advanced, 1))
        written = digest(advanced)
        stale = advance(first, advanced, 0)
        if baseline:
            return {'oldRequestStatus':stale[0],'beforeEntry':3,
                    'returnedEntry':stale[1].get('turn_count', -1)+1,'newerBytesOverwritten':digest(advanced)!=written}
        check(stale,409,'archive_cursor_changed')
        assert digest(advanced)==written
        assert ok(request(first,'GET',path(advanced)))['turn_count']==2
        assert ok(advance(first, advanced, 2))['turn_count']==3
        assert ok(request(second,'GET',path(advanced)))['turn_count']==3

        gate = '/__qa/archive-hold/' + held[0]
        ok(request(first,'POST',gate))
        with ThreadPoolExecutor(max_workers=1) as pool:
            running = pool.submit(advance,first,held,0)
            try:
                wait_for(lambda:ok(request(first,'GET',gate))['reached'])
                check(advance(second,held,0),409,'archive_writer_busy')
                assert ok(request(second,'GET',path(held)))['turn_count']==0
                assert ok(advance(second,independent,0))['turn_count']==1
            finally:
                ok(request(first,'DELETE',gate))
            assert ok(running.result(10))['turn_count']==1
        assert ok(request(second,'GET',path(held)))['turn_count']==1

        assert ok(request(second,'DELETE',path(removed)))['ok']
        check(advance(first,removed,0),404,'saved_session_missing')
        assert not (scratch/'sessions'/(removed[0]+'.json')).exists()

        donor = seed(second, '1.2.0')
        data = ok(request(second,'GET',path(donor)+'/export'))
        assert ok(request(second,'DELETE',path(replaced)))['ok']
        data['session']['id'] = replaced[0]
        fresh = ok(request(second,'POST','/api/sessions/import',{'export':data}))
        checkpoint = digest(replaced)
        check(advance(first,replaced,0),409,'archive_identity_changed')
        check(request(first,'DELETE',path(replaced)+'?expected_archive_instance='+replaced[1]['instance']),
              409,'archive_identity_changed')
        assert digest(replaced)==checkpoint
        assert ok(request(first,'GET',path(replaced)))['archive_identity']==fresh['archive_identity']
        return {'staleWriteRefused':True,'freshCursorRecoveredInBothProcesses':True,
                'concurrentWriterRefused':True,'independentArchiveNotBlocked':True,
                'deletedNotResurrected':True,'replacementUnchanged':True,'evidence':scratch.name}
    finally:
        for child in reversed(owned):
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=15)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--discover', action='store_true', help='Verify registration after both backends start')
    args = parser.parse_args()
    (args.out/'result.json').write_text(json.dumps(run(args.out, args.baseline, args.discover),indent=2)+'\n')
