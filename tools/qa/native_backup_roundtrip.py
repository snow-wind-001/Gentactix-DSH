"""Move the exact backup written by the native desktop save-dialog probe."""

import argparse
from functools import partial
from hashlib import sha256
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from threading import Thread

from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read


def digest(path):
    # Python 3.10 is still supported by the QA environment.
    value = sha256()
    with path.open('rb') as stream:
        while block := stream.read(1024 * 1024):
            value.update(block)
    return value.hexdigest()


def verify(out, frontend, native_proof, engines, cache):
    proof = json.loads(native_proof.read_text(encoding='utf-8'))
    assert proof['nativeRuntimeEnabled'] is False and proof['manualRetry']['originalFilesUnchanged']
    assert [row['interruptedAt'] for row in proof['crashes']] == ['chooser','overwrite']
    assert all(row['originalAndExistingBackupUnchanged'] for row in proof['crashes'])
    profile = Path(proof['profile']).resolve(strict=True)
    if not profile.is_relative_to(native_proof.parent.resolve()):
        raise ValueError('Use the save-dialog receipt alongside its isolated profile')
    source = profile/'home'/'retry backup.json'
    original_digest = digest(source)
    size = source.stat().st_size
    assert original_digest == proof['manualRetry']['digest'] and size == proof['manualRetry']['bytes']
    document = json.loads(source.read_text(encoding='utf-8'))
    session = document['session']
    frame = session['war_state']['history_replay']
    initial, = (row['digest'] for row in document['definition_refs'] if row['path']==['war_state','historical_initial'])
    version = document['definitions'][initial]['version']
    identity = dict(id=session['id'], version=version, datasetHash=frame['dataset_hash'], entry=67)
    assert document['format']=='gentactix-session-v2' and session['history_source_only'] is True
    assert re.fullmatch('[a-f0-9]{12}',identity['id']) and session['turn_count']==frame['cursor']==66 and frame['total']==67
    del document, session, frame
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    browser_module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    script = Path(__file__).with_suffix('.mjs')
    out.mkdir(parents=True,exist_ok=False)
    records = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker = Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder = out/engine

                def browser(phase, api):
                    data = dict(front=f'http://127.0.0.1:{web.server_port}', api=api, engine=engine,
                                source=str(source), phase=phase, **identity)
                    result = subprocess.run(['node',str(script),str(browser_module),json.dumps(data)],
                                            cwd=ROOT,env=env,capture_output=True,text=True,timeout=125)
                    log = folder/(phase+'-browser.log')
                    log.write_text(result.stdout+result.stderr,encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} native backup {phase} failed, see {log}')
                    return json.loads(result.stdout)

                with archive_api(folder,'receive') as (api,first):
                    warm = browser('receive',api)
                    archive = folder/'session_dir'/(identity['id']+'.json')
                    first_checkpoint = digest(archive)
                    assert sorted(folder.joinpath('session_dir').glob('*.json'))==[archive]
                with archive_api(folder,'cold') as (api,second):
                    cold = browser('cold',api)
                    assert read(api,'/api/health')['session_count']==1
                    assert first!=second and digest(archive)==first_checkpoint and cold['instance']==warm['instance']
                records.append(dict(engine=engine, received=warm, reopened=cold, checkpointUnchangedOnColdOpen=True))
                print(engine,'restored the same native backup after a backend restart',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    assert digest(source)==original_digest
    evidence = dict(backupBytes=size, backupDigest=original_digest, originalBackupUnchanged=True, browsers=records)
    (out/'result.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--native-proof',type=Path,required=True,help='JSON stdout from --verify-export-dialog-crash')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',choices=ENGINES,nargs='+',default=ENGINES)
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.native_proof.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None)
