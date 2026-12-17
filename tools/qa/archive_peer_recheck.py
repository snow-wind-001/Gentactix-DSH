"""Exercise a rejected fixed-reader advance and its read-only recovery across two actual backends."""

import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from threading import Thread
from urllib.request import Request, urlopen
from uuid import uuid4

from tools.qa.document_commentary_receipt import BATTLE, VERSION, StaticPreview, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, archive_api, read


def read_large_archive(api, sid):
    # A newly started backend must decode the large copied checkpoint before
    # its first reply. The short health-check timeout is not a load budget.
    with urlopen(api+'/api/sessions/'+sid,timeout=25) as reply:
        return json.load(reply)


def prepare_terminal(folder):
    from tools.qa.reader_load_smoke import _LONG

    battle, version = _LONG
    with archive_api(folder,'prepare') as (api,_):
        initial = submit(api,'/api/sessions/fixed-launch',{
            'launch_id':uuid4().hex,'battle':battle,'source_version':version})
        sid = initial['session_id']
        total = initial['archive_progress']['total']
        assert total == 67 and initial['turn_count'] == 0
        identity = initial['archive_identity']
        for cursor in range(total-2):
            payload = dict(expected_turn=cursor,expected_archive_instance=identity['instance'],
                           expected_dataset_hash=identity['dataset_hash'])
            request = Request(api+'/api/sessions/'+sid+'/next',json.dumps(payload).encode(),method='POST',
                              headers={'Content-Type':'application/json'})
            with urlopen(request, timeout=25) as reply:
                while reply.read(1024*1024):
                    pass
        before = read_large_archive(api,sid)
        assert before['turn_count'] == total-2 and before['archive_identity'] == identity
    return folder/'session_dir'/(sid+'.json'), total


def verify(out, frontend, engines, cache, baseline, candidate_partial, terminal=False, terminal_seed=None,
           terminal_transport_failure=False):
    cli = shutil.which('playwright-cli')
    if not cli or not (frontend/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    if terminal_seed is not None and (not terminal_seed.is_file() or not re.fullmatch(r'[a-f0-9]{12}\.json',terminal_seed.name)):
        raise ValueError('Expected the saved checkpoint from a previous terminal fixture')
    seed, terminal_total = ((terminal_seed,67) if terminal_seed is not None else
                            prepare_terminal(out/'seed') if terminal else (None,None))
    runs = []
    with ThreadingHTTPServer(('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as preview:
        thread = Thread(target=preview.serve_forever,daemon=True)
        thread.start()
        try:
            for engine in engines:
                folder = out/engine
                if seed:
                    (folder/'session_dir').mkdir(parents=True)
                    shutil.copyfile(seed,folder/'session_dir'/seed.name)
                reader = 'tools.qa.archive_peer_terminal_fixture:app' if seed else 'backend.main:app'
                with (archive_api(folder,'writing',asgi_app='tools.qa.archive_cancel_fixture:app') as (first,pid),
                      archive_api(folder,'reading',asgi_app=reader) as (second,other)):
                    assert pid!=other
                    if seed:
                        for origin in (first,second):
                            opened = read_large_archive(origin,seed.stem)
                            assert opened['settings']['history_source_only'] and opened['turn_count'] == terminal_total-2
                            assert opened['archive_progress']['total'] == terminal_total
                    archives = [seed.stem] if seed else [submit(first,'/api/sessions/fixed-launch',{
                        'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION})['session_id'] for _ in range(2)]
                    scope = dict(front=f'http://127.0.0.1:{preview.server_port}', first=first, second=second,
                                 engine=engine, folder=str(folder), archives=archives, baseline=baseline,
                                 candidatePartial=candidate_partial,terminalTotal=terminal_total,
                                 terminalTransportFailure=terminal_transport_failure)
                    log = folder/'browser.log'
                    try:
                        result = subprocess.run(['node',str(ROOT/'tools/qa/archive_peer_recheck.mjs'),
                                                 str(module),json.dumps(scope)],env=env,capture_output=True,text=True,timeout=130)
                    except subprocess.TimeoutExpired as err:
                        log.write_bytes((err.stdout or b'')+(err.stderr or b''))
                        raise RuntimeError(f'{engine} peer recheck timed out, see {log}') from err
                    log.write_text(result.stdout+result.stderr,encoding='utf-8')
                    if result.returncode:
                        raise RuntimeError(f'{engine} peer recheck failed, see {log}')
                    rows = json.loads(result.stdout)
                    assert len(rows)==len(archives)
                    for sid,row in zip(archives,rows):
                        expected = (terminal_total-1 if seed else
                                    1 if baseline or (candidate_partial and row['kind']=='cursor') else 2)
                        for origin in (first,second):
                            saved = read_large_archive(origin,sid) if seed else read(origin,'/api/sessions/'+sid)
                            assert saved['turn_count'] == expected
                        runs.append(dict(row,realSeparateBackends=True))
                    print(engine, 'terminal archive recheck verified' if seed else 'two archived reader conflicts checked',flush=True)
        finally:
            preview.shutdown()
            thread.join(timeout=3)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline,candidatePartial=candidate_partial,runs=runs),indent=2,ensure_ascii=False)+'\n',
                                   encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--browser-cache',type=Path)
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument('--baseline',action='store_true')
    probes.add_argument('--candidate-partial',action='store_true',help='Prove the prior candidate accepted an incomplete archive')
    probes.add_argument('--terminal',action='store_true',help='Verify a peer finishes the 67-entry archive, then recover and export it')
    parser.add_argument('--terminal-seed',type=Path,help='Reuse the isolated penultimate checkpoint from a previous --terminal run')
    parser.add_argument('--terminal-transport-failure',action='store_true',
                        help='In terminal mode, simulate missing the stale POST response instead of receiving a typed refusal')
    args = parser.parse_args()
    if (args.terminal_seed or args.terminal_transport_failure) and not args.terminal:
        parser.error('Terminal fixture options require --terminal')
    verify(args.out.resolve(),args.frontend.resolve(),args.engines,args.browser_cache,args.baseline,args.candidate_partial,
           args.terminal,args.terminal_seed.resolve() if args.terminal_seed else None,args.terminal_transport_failure)
