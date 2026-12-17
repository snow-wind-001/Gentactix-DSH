"""Walk through a missing import receipt while desktop storage cleanup is still pending."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api


def verify(out, frontend, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticPreview,directory=frontend)) as preview:
        thread = Thread(target=preview.serve_forever,daemon=True)
        thread.start()
        try:
            for engine in engines:
                folder = out/engine
                with archive_api(folder,'isolated') as (api, _):
                    saved = submit(api,'/api/sessions/fixed-launch',{
                        'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION})
                    sid = saved['session_id']
                    path = api+'/api/sessions/'+sid
                    assert submit(api,f'/api/sessions/{sid}/next',{'expected_turn':0})['turn_count']==1
                    with urlopen(path+'/export?compact=true',timeout=15) as reply:
                        original = reply.read()
                    archive = folder/'fixed-archive.json'
                    archive.write_bytes(original)
                    with urlopen(Request(path,method='DELETE'),timeout=10) as reply:
                        assert reply.status==200
                    assert not list((folder/'session_dir').glob('*.json'))
                    ticket = dict(session_id=uuid4().hex[:12],request_id=uuid4().hex,
                                  dataset_hash=saved['archive_identity']['dataset_hash'])
                    assert sid!=ticket['session_id']
                    scope = dict(front=f'http://127.0.0.1:{preview.server_port}',api=api,engine=engine,
                                 archive=str(archive),sid=sid,ticket=ticket,baseline=baseline)
                    log = folder/'browser.log'
                    try:
                        run = subprocess.run(['node',str(ROOT/'tools/qa/import_receipt_cleanup.mjs'),str(module),
                                              json.dumps(scope)],env=env,capture_output=True,text=True,timeout=90)
                    except subprocess.TimeoutExpired as err:
                        log.write_bytes((err.stdout or b'')+(err.stderr or b''))
                        raise RuntimeError(f'{engine} import receipt cleanup timed out, see {log}') from err
                    log.write_text(run.stdout+run.stderr,encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} import receipt cleanup failed, see {log}')
                    result = json.loads(run.stdout)
                    rows = list((folder/'session_dir').glob('*.json'))
                    if baseline:
                        assert rows==[]
                    else:
                        assert [p.name for p in rows]==[sid+'.json']
                        checkpoint = json.loads(rows[0].read_bytes())['session']
                        assert checkpoint['id']==sid and checkpoint['turn_count']==1 and checkpoint['history_source_only'] is True
                    assert archive.read_bytes()==original
                    results.append(dict(result,sourceUnchanged=True,savedCopies=len(rows)))
                    print(engine,'import receipt cleanup checked',flush=True)
        finally:
            preview.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline,runs=results),indent=2,ensure_ascii=False)+'\n',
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
