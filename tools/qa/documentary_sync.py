"""Verify staged-write failure and post-publish uncertainty without a model provider."""

import argparse
from functools import partial
from hashlib import sha256
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read


def verify(out, frontend, engines, cache, baseline):
    cli=shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module=Path(cli).resolve().parent/'node_modules/playwright-core'
    env={**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker=Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder=out/('documentary-sync-'+engine)
                with archive_api(folder,'reading',asgi_app='tools.qa.documentary_sync_fixture:app') as (api,pid):
                    initial=submit(api,'/api/sessions/documentary-launch',dict(launch_id=uuid4().hex,battle=BATTLE,
                        scenario='公开文书存档同步课堂测试',historical_source_version=VERSION,product_mode='analysis',
                        simulation_mode='replay',persist_roles=not baseline))
                    sid=initial['session_id']
                    state=folder/'session_dir'/(sid+'.json')
                    before=sha256(state.read_bytes()).hexdigest()
                    scope=dict(front=f'http://127.0.0.1:{web.server_port}',api=api,engine=engine,sid=sid,
                               output=str(folder),baseline=baseline,initialDigest=before)
                    browser=subprocess.run(['node',str(ROOT/'tools/qa/documentary_sync.mjs'),str(module),json.dumps(scope)],
                                           env=env,capture_output=True,text=True,timeout=95)
                    log=folder/'browser.log'
                    log.write_text(browser.stdout+browser.stderr,encoding='utf-8')
                    if browser.returncode:
                        raise RuntimeError(f'{engine} documentary sync failed, see {log}')
                    row=json.loads(browser.stdout)
                    final=state.read_bytes()
                    assert sha256(final).hexdigest()==row['finalDigest']
                    assert b'_local_archive_directory_unconfirmed' not in final
                    observed=read(api,'/api/sessions/'+sid)
                with archive_api(folder,'cold') as (api,restarted):
                    cold=read(api,'/api/sessions/'+sid)
                    assert pid!=restarted and cold['turn_count']==observed['turn_count']==1
                    assert cold['history_commentary']==observed['history_commentary']
                    assert cold['chat_messages']==observed['chat_messages'] and state.read_bytes()==final
                rows.append(dict(row,coldCheckpointUnchanged=True))
                print(engine,'documentary file and directory sync checked',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline,runs=rows),ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,args.browser_cache,args.baseline)
