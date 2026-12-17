"""Verify that a definitive fixed-archive import rejection retires its receipt."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from urllib.error import HTTPError

from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read
from tools.qa.document_commentary_receipt import StaticPreview, submit


def verify(out,frontend,engines,cache,baseline,encoding=False):
    out.mkdir(parents=True,exist_ok=False)
    cli=shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('Make playwright-cli available before running this test')
    pw=Path(cli).resolve().parent/'node_modules/playwright-core'
    env={**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    rows=[]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        worker=Thread(target=web.serve_forever,daemon=True)
        worker.start()
        try:
            for engine in engines:
                folder=out/engine
                with archive_api(folder,'backend') as (api,pid):
                    scope={'engine':engine,'front':f'http://127.0.0.1:{web.server_port}',
                           'api':api,'folder':str(folder),'baseline':baseline}
                    script = 'fixed_import_encoding.mjs' if encoding else 'fixed_import_rejection.mjs'
                    result=subprocess.run(['node',str(ROOT/'tools/qa'/script),str(pw),json.dumps(scope)],
                                          env=env,capture_output=True,text=True,timeout=75)
                    (folder/'browser.log').write_text(result.stdout+result.stderr,encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} browser did not complete, see browser.log')
                    row = json.loads(result.stdout)
                if encoding and not baseline:
                    sid = row['importedId']
                    saved = folder/'session_dir'/(sid+'.json')
                    original = saved.read_bytes()
                    with archive_api(folder,'cold') as (cold,cold_pid):
                        archive_path = '/api/sessions/'+sid
                        restored = read(cold,archive_path)
                        assert cold_pid != pid and restored['turn_count'] == 1 and restored['scenario'] == row['scenario']
                        assert saved.read_bytes() == original
                        total = restored['war_state']['history_replay']['total']
                        for cursor in range(2,total):
                            result = submit(cold,archive_path+'/next',{'expected_turn':cursor-1})
                            assert result['turn_count'] == result['war_state']['history_replay']['cursor'] == cursor
                        completed = saved.read_bytes()
                        try:
                            submit(cold,archive_path+'/next',{'expected_turn':total-1})
                        except HTTPError as error:
                            assert error.code == 409 and saved.read_bytes() == completed
                        else:
                            raise AssertionError('Reader unexpectedly accepted an advance after the last entry')
                    row.update(coldRecoveryUnchanged=True,finishedAfterImport=True,totalEntries=total,terminalConflict=409)
                rows.append(row)
                print(engine+' import rejection checked',flush=True)
        finally:
            web.shutdown()
            worker.join(timeout=3)
    (out/'result.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--encoding',action='store_true',help='Reject an invalid UTF-8 file without repairing or uploading it')
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None,args.baseline,args.encoding)
