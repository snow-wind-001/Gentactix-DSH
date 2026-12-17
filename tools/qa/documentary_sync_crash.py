"""Kill only the owned QA backend after a public archive rename but before confirmation."""

import argparse
import json
import os
from pathlib import Path
import signal
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, submit
from tools.qa.documentary_backup_transfer import archive_api, read


class StoppedQAProcess(Exception):
    pass


def verify(out):
    out.mkdir(parents=True,exist_ok=False)
    folder = out/'documentary-sync-crash'
    target = 'tools.qa.documentary_sync_fixture:app'
    try:
        with archive_api(folder,'warm',asgi_app=target) as (api,first):
            opened = submit(api,'/api/sessions/documentary-launch',dict(launch_id=uuid4().hex,battle=BATTLE,
                scenario='公开文书发布后冷恢复',historical_source_version=VERSION,product_mode='analysis',
                simulation_mode='replay',persist_roles=True))
            sid = opened['session_id']
            archive = '/api/sessions/'+sid
            stage = api+'/__qa/documentary-sync/'+sid
            with urlopen(Request(stage+'?phase=directory',data=b'',method='POST'),timeout=6) as response:
                assert response.status==200 and json.load(response)['armed']=='directory'
            saved = submit(api,archive+'/next',{'expected_turn':0})
            assert saved['turn_count']==1 and saved['archive_progress']['directory_sync_unconfirmed']
            path = folder/'session_dir'/(sid+'.json')
            checkpoint = path.read_bytes()
            journals = list((folder/'dsh_home'/'gentactix-documentary-role-state').glob('*.json'))
            assert len(journals)==1
            journal = journals[0].read_bytes()
            assert json.loads(journal)['committed'] is False
            health = read(api,'/api/health')
            assert health['build']['pid']==first and not health['runtime']['enabled'] and not health['harness_started']
            os.kill(first,signal.SIGKILL)
            # The helper reaps this owned child in its finally block.
            raise StoppedQAProcess
    except StoppedQAProcess:
        if Path(f'/proc/{first}/cmdline').exists():
            raise AssertionError('The owned process did not exit after SIGKILL')

    with archive_api(folder,'cold',asgi_app=target) as (api,restarted):
        assert restarted!=first
        restore = read(api,archive)
        assert restore['turn_count']==1 and restore['history_commentary']==saved['history_commentary']
        assert path.read_bytes()==checkpoint and journals[0].read_bytes()==journal
        assert not read(api,'/api/health')['harness_started']
        answer = submit(api,archive+'/chat',dict(message='请核对这份公开文书的出处。',
            expected_turn=1,question_request_id=uuid4().hex))
        assert answer['turn_count']==1 and answer['chat_messages'][-1]['role']=='assistant'
        replacement = json.loads(journals[0].read_bytes())
        assert replacement['committed'] and replacement['generation']!=json.loads(journal)['generation']

    receipt = dict(ownedProcessSignal='SIGKILL',checkpointWasPublished=True,directorySyncUnconfirmed=True,
                   restoredEntry=2,coldCheckpointUnchanged=True,pendingMemoryStayedPending=True,
                   nextQuestionStartedNewMemory=True,nativeModelStarted=False)
    (out/'result.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    verify(parser.parse_args().out.resolve())
