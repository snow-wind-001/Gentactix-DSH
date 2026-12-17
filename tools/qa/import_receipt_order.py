"""Reopen a fixed archive when two local import receipt copies disagree."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api


def seed(api, folder):
    result = []
    for index in (0, 1):
        state = submit(api, '/api/sessions/fixed-launch', {
            'launch_id': uuid4().hex, 'battle': BATTLE, 'source_version': VERSION})
        sid = state['session_id']
        path = api+'/api/sessions/'+sid
        if index:
            assert submit(api, f'/api/sessions/{sid}/next', {'expected_turn': 0})['turn_count']==1
        with urlopen(path+'/export?compact=true',timeout=15) as reply:
            data = reply.read()
        with urlopen(Request(path,method='DELETE'),timeout=15) as reply:
            assert reply.status==200
        if index:
            archive = folder/'current-backup.json'
            archive.write_bytes(data)
            result.extend([str(archive), sid, data])
        else:
            token = uuid4().hex
            response = submit(api, '/api/sessions/import', {'document_json':data.decode(), 'import_request_id':token})
            result.append(dict(session_id=sid, request_id=token,
                               dataset_hash=response['archive_identity']['dataset_hash']))
    return result


def verify(out, frontend, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    playwright = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    runs = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as preview:
        thread = Thread(target=preview.serve_forever,daemon=True)
        thread.start()
        try:
            for engine in engines:
                channels = ('native','fallback','tab') if baseline else ('native','fallback','tab','native-retained')
                for channel in channels:
                    folder = out/(engine+'-'+channel)
                    with archive_api(folder,'isolated') as (api, _):
                        old, archive, sid, source = seed(api,folder)
                        if not baseline and channel != 'fallback':
                            # Simulate a clock correction since the earlier request was recorded.
                            old['revision'] = dict(sequence=int(time.time()*1000)+3600000,tie='f'*16)
                        store = folder/'session_dir'
                        original = (store/(old['session_id']+'.json')).read_bytes()
                        scope = dict(front=f'http://127.0.0.1:{preview.server_port}',api=api,engine=engine,
                                     channel=channel,archive=archive,sid=sid,old=old,baseline=baseline)
                        log = folder/'browser.log'
                        try:
                            run = subprocess.run(['node',str(ROOT/'tools/qa/import_receipt_order.mjs'),str(playwright),
                                                  json.dumps(scope)],env=env,capture_output=True,text=True,timeout=100)
                        except subprocess.TimeoutExpired as error:
                            log.write_bytes((error.stdout or b'')+(error.stderr or b''))
                            raise RuntimeError(f'{engine}/{channel} timed out, see {log}') from error
                        log.write_text(run.stdout+run.stderr,encoding='utf-8')
                        if run.returncode:
                            raise RuntimeError(f'{engine}/{channel} failed, see {log}')
                        assert sorted(p.stem for p in store.glob('*.json')) == sorted([old['session_id'],sid])
                        assert (store/(old['session_id']+'.json')).read_bytes()==original and Path(archive).read_bytes()==source
                        state = json.loads((store/(sid+'.json')).read_bytes())['session']
                        assert state['turn_count']==1 and state['history_source_only'] is True
                        runs.append(dict(json.loads(run.stdout), twoCheckpoints=True, oldCheckpointUnchanged=True,
                                         sourceUnchanged=True))
                        print(engine,channel,'checked',flush=True)
        finally:
            preview.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline,runs=runs),indent=2,ensure_ascii=False)+'\n',
                                   encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--baseline',action='store_true')
    args = parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,args.browser_cache,args.baseline)
