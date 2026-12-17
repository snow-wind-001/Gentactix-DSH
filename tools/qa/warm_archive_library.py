"""Verify late-arriving large fixed archives in an isolated running library."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from urllib.request import urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.fixed_reader_library_cold import seed
from tools.qa.fixed_reader_process_lifecycle import fingerprint


# The application gives this read 15 seconds even when the checkpoint is
# only registered at startup. The generic four-second health/read helper
# is still used for small responses, not for decoding the selected archive.
COLD_OPEN_SECONDS = 15


def verify(out, frontend, source, engines, cache, baseline):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    results = []
    with (TemporaryDirectory(prefix='isolated-library-',dir=out) as scratch,
          ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web):
        root = Path(scratch)
        live, incoming = root/'backend', root/'peer-checkpoints'
        store = live/'session_dir'
        peer_rows = sorted(seed(source,incoming,3),key=lambda item:item['id'])
        with archive_api(live,'seed') as (api,_):
            existing = [submit(api,'/api/sessions/fixed-launch',{
                'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION,
            })['session_id'] for _ in range(2)]
        original = {item.stem:fingerprint(item) for item in store.glob('*.json')}
        original.update({item['id']:item['digest'] for item in peer_rows})
        worker = Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                evidence = out/engine
                evidence.mkdir()
                start_path = incoming if engine==engines[0] else store
                for item in peer_rows:
                    file = start_path/(item['id']+'.json')
                    assert fingerprint(file)==item['digest']
                    if start_path!=incoming:
                        file.rename(incoming/file.name)
                with archive_api(live,engine) as (api,pid):
                    scope = dict(engine=engine,front=f'http://127.0.0.1:{web.server_port}',api=api,
                                 original=existing,peer=peer_rows,incoming=str(incoming),library=str(store),
                                 evidence=str(evidence),baseline=baseline)
                    command = ['node',str(Path(__file__).with_suffix('.mjs')),str(module),json.dumps(scope)]
                    run = subprocess.run(command,env=env,capture_output=True,text=True,timeout=90)
                    (evidence/'browser.log').write_text(run.stdout+run.stderr,encoding='utf-8')
                    if run.returncode:
                        raise RuntimeError(f'{engine} late arrivals failed, see {evidence / "browser.log"}')
                    result = json.loads(run.stdout)
                    assert read(api,'/api/health')['build']['pid']==pid
                assert {file.stem:fingerprint(file) for file in store.glob('*.json')}==original
                with archive_api(live,engine+'-cold') as (api,new_pid):
                    started = monotonic()
                    with urlopen(api+'/api/sessions/'+peer_rows[-1]['id'], timeout=COLD_OPEN_SECONDS) as reply:
                        target = json.load(reply)
                    elapsed = monotonic()-started
                    assert elapsed <= COLD_OPEN_SECONDS, f'{engine} cold archive read exceeded the UI deadline'
                    assert new_pid!=pid and read(api,'/api/health')['build']['pid']==new_pid
                    assert target['turn_count']==66 and target['archive_identity']['instance']==peer_rows[-1]['instance']
                assert {file.stem:fingerprint(file) for file in store.glob('*.json')}==original
                results.append(dict(result,coldReopenEntry=67,coldReadMs=round(elapsed*1000),checkpointsUnchanged=True))
                print(engine+' late arrivals checked',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--source',type=Path,required=True,help='Private completed archive from fixed-reader QA')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.source.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None,args.baseline)
