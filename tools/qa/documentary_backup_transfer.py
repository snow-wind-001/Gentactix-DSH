"""Export and reopen one annotated public document in isolated browser profiles."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from threading import Thread
from urllib.request import urlopen

from tools.qa.document_commentary_receipt import StaticPreview
from tools.qa.fixed_reader_process_lifecycle import wait_for

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ('chromium','firefox','webkit')


def read(api,path):
    with urlopen(api+path,timeout=4) as response:
        return json.load(response)


@contextmanager
def archive_api(directory,label, *, config_directory=None, frozen=None, asgi_app='backend.main:app', native_runtime=False):
    if frozen is not None and asgi_app != 'backend.main:app':
        raise ValueError('An ASGI fixture requires the source backend')
    directory.mkdir(parents=True,exist_ok=True)
    settings={**os.environ,'GENTACTIX_NATIVE_RUNTIME':'1' if native_runtime else '0','GENTACTIX_LLM_API_KEY':'',
              'GENTACTIX_LLM_BASE_URL':'http://127.0.0.1:9/v1','GENTACTIX_LLM_MODEL':'offline-backup-qa'}
    if native_runtime:
        settings.update(GENTACTIX_DSH_PATCHES='[]', GENTACTIX_PROJECT_ROOT=str(directory))
    for key in ('SESSION_DIR','TRACE_DIR','ROLE_INDEX','LLM_CONFIG','VAULT_KEY_FILE','DSH_HOME','DSH_WORKSPACE'):
        settings['GENTACTIX_'+key]=str(directory/key.lower())
    if config_directory is not None:
        for key in ('LLM_CONFIG', 'VAULT_KEY_FILE'):
            settings['GENTACTIX_'+key] = str(config_directory/key.lower())
    with socket.socket() as listener, (directory/(label+'.log')).open('wb') as log:
        listener.bind(('127.0.0.1',0))
        port=listener.getsockname()[1]
        api=f'http://127.0.0.1:{port}'
        if frozen is None:
            fd=listener.fileno()
            command=[sys.executable,'-m','uvicorn',asgi_app,'--fd',str(fd)]
            pass_fds=(fd,)
        else:
            command=[str(frozen)]
            pass_fds=()
            settings.update(GENTACTIX_PORT=str(port), GENTACTIX_PROJECT_ROOT=str(directory))
            listener.close()
        process=subprocess.Popen(command,cwd=ROOT,pass_fds=pass_fds,env=settings,stdout=log,stderr=log)
        listener.close()
        try:
            def health():
                if process.poll() is not None:
                    raise RuntimeError(f'{label} exited during startup')
                try:
                    return read(api,'/api/health')
                except OSError:
                    return None
            status=wait_for(health,seconds=20)
            assert status['build']['pid']==process.pid and status['runtime']['enabled'] is native_runtime and not status['harness_started']
            if frozen is not None:
                assert Path(f'/proc/{process.pid}/exe').resolve(strict=True) == frozen.resolve(strict=True)
            yield api,process.pid
            if not native_runtime:
                assert not read(api,'/api/health')['harness_started']
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
                raise


def verify(out,frontend,source,engines,cache):
    out.mkdir(parents=True,exist_ok=False)
    sid=source.stem
    original=source.read_bytes()
    seed=out/'source'/'session_dir'/source.name
    seed.parent.mkdir(parents=True)
    seed.write_bytes(original)
    cli=shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('Make playwright-cli available before running this test')
    pw=Path(cli).resolve().parent/'node_modules/playwright-core'
    env={**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    reports=[]
    with (archive_api(out/'source','source') as (api,_),
          ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web):
        ui=f'http://127.0.0.1:{web.server_port}'
        thread=Thread(target=web.serve_forever,daemon=True)
        thread.start()
        path='/api/sessions/'+sid
        subject=read(api,path)
        assert subject['turn_count']==2 and subject.get('history_commentary',{}).get('cursor')==2
        assert '终战诏书' in subject['war_state']['history_replay']['event']['event']
        assert len(subject['chat_messages'])==2 and subject['chat_messages'][1]['archive_context']['cursor']==2
        assert subject['review']['archive_context']['cursor']==2
        fields=('history_commentary','history','chat_messages','review')
        try:
            for engine in engines:
                target=out/engine
                with (archive_api(target/'compact','import') as (compact,pid_a),
                      archive_api(target/'expanded','import') as (expanded,pid_b)):
                    scope=dict(engine=engine,front=ui,source=api,compact=compact,expanded=expanded,sid=sid,out=str(target))
                    browser=subprocess.run(['node',str(ROOT/'tools/qa/documentary_backup_transfer.mjs'),str(pw),
                                            json.dumps(scope)],env=env,capture_output=True,text=True,timeout=100)
                    (target/'browser.log').write_text(browser.stdout+browser.stderr,encoding='utf-8')
                    if browser.returncode:
                        raise RuntimeError(f'{engine} backup transfer failed, see browser.log')
                    row=json.loads(browser.stdout)
                for name,pid in (('compact',pid_a),('expanded',pid_b)):
                    checkpoint=target/name/'session_dir'/source.name
                    once=checkpoint.read_bytes()
                    with archive_api(target/name,'cold') as (cold,cold_pid):
                        restored=read(cold,path)
                        assert cold_pid!=pid and all(restored[key]==subject[key] for key in fields)
                        assert restored['war_state']['history_replay']==subject['war_state']['history_replay']
                    assert checkpoint.read_bytes()==once
                assert seed.read_bytes()==original and source.read_bytes()==original
                reports.append({**row,'twoBackendsColdReadOnly':True,'originalCheckpointUnchanged':True})
                print(engine+' backup and cold reopen passed',flush=True)
        finally:
            web.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    args=parser.parse_args()
    verify(args.out.resolve(),args.frontend.resolve(),args.archive.resolve(),args.engines,
           args.browser_cache.resolve() if args.browser_cache else None)
