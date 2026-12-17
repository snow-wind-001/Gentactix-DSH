"""Compare concurrent cold reads of fixed archives using a private loopback backend."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen

from tools.qa.fixed_reader_library_cold import seed
from tools.qa.fixed_reader_process_lifecycle import fingerprint, wait_for


def serve(port, output):
    """Record calls without replacing checkpoint parsing or its validation."""
    import uvicorn
    from backend import main, session_store

    original = session_store.load_checkpoint
    lock = threading.Lock()
    events = output / 'decode.jsonl'

    def load(sid, **kwargs):
        with lock, events.open('a', encoding='utf-8') as stream:
            print(json.dumps({'id':sid,'start_ns':time.monotonic_ns()}), file=stream)
        return original(sid, **kwargs)

    session_store.load_checkpoint = load
    uvicorn.run(main.app, host='127.0.0.1', port=port)


def browser_reads(api, root, target, other, workers):
    cli = shutil.which('playwright-cli')
    dist = Path(__file__).resolve().parents[2]/'frontend'/'dist'
    if cli is None or not (dist/'index.html').is_file():
        raise RuntimeError('Build the frontend and make playwright-cli available first')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    ui = f'http://127.0.0.1:{port}'
    name = f'parallel-reader-{os.getpid()}'
    with (root/'preview.log').open('wb') as log:
        preview = subprocess.Popen([sys.executable,'-m','http.server',str(port),'--bind','127.0.0.1',
                                    '--directory',str(dist)],stdout=log,stderr=log)

    def ready():
        if preview.poll() is not None:
            raise AssertionError(f'Isolated preview exited: {preview.returncode}')
        try:
            with urlopen(ui,timeout=1) as response:
                return response.read()
        except OSError:
            return None

    def browser(*args):
        result = subprocess.run([cli,f'-s={name}','--raw',*args],capture_output=True,text=True,timeout=90)
        with (root/'browser.log').open('a',encoding='utf-8') as log:
            print(result.stdout,result.stderr,file=log)
        if result.returncode or '### Error' in result.stdout:
            raise AssertionError(f'Browser failed, see {root/"browser.log"}')
        return result.stdout.strip()

    try:
        wait_for(ready,seconds=15)
        browser('open','about:blank')
        script = Path(__file__).with_name('archive_parallel_reads_browser.js').read_text(encoding='utf-8')
        fixture = {'api':api,'ui':ui,'target':target['id'],'other':other['id'],'workers':workers}
        return json.loads(browser('run-code',f'async page => await ({script})(page,{json.dumps(fixture)})'))
    finally:
        try:
            browser('close')
        finally:
            if preview.poll() is None:
                preview.terminate()
                preview.wait(timeout=10)


def run(source, out, workers, *, browser=False, expect_one=False):
    out.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='parallel-reader-',dir=out)).resolve()
    files = root/'sessions'
    target, other = seed(source, files, 2)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    env = {'PATH':os.defpath,'HOME':str(root),'GENTACTIX_NATIVE_RUNTIME':'0',
           'GENTACTIX_SESSION_DIR':str(files),'GENTACTIX_TRACE_DIR':str(root/'traces'),
           'GENTACTIX_LLM_CONFIG':str(root/'model.enc'),'GENTACTIX_VAULT_KEY_FILE':str(root/'vault.key')}
    with (root/'backend.log').open('wb') as log:
        child = subprocess.Popen([sys.executable,'-m','tools.qa.archive_parallel_reads',
                                  '--serve',str(port),'--out',str(root)],env=env,stdout=log,stderr=log)
    api = f'http://127.0.0.1:{port}/api'

    def read(path, timeout=50):
        with urlopen(api+path, timeout=timeout) as response:
            return json.load(response)

    def ready():
        if child.poll() is not None:
            raise AssertionError(f'Backend exited: {child.returncode}')
        try:
            return read('/health',1)
        except OSError:
            return None

    try:
        health = wait_for(ready,seconds=30)
        assert health['build']['pid'] == child.pid and health['runtime']['enabled'] is False
        gate = threading.Barrier(workers+1, timeout=10)

        def open_archive(fixture):
            gate.wait()
            start = time.perf_counter()
            row = read('/sessions/'+fixture['id'])
            assert row['session_id'] == fixture['id'] and row['turn_count'] == 66
            assert row['archive_identity']['instance'] == fixture['instance'] and row['archive_progress']['entry'] == 67
            return round((time.perf_counter()-start)*1000)

        if browser:
            windows = browser_reads(api.removesuffix('/api'), root, target, other, workers)
            ms = [item['ms'] for item in windows if item['archive']=='same']
            other_ms = next(item['ms'] for item in windows if item['archive']=='other')
        else:
            windows = None
            with ThreadPoolExecutor(max_workers=workers+1) as pool:
                same = [pool.submit(open_archive,target) for _ in range(workers)]
                separate = pool.submit(open_archive,other)
                wait([*same,separate],timeout=55)
                ms = [item.result() for item in same]
                other_ms = separate.result()
        parsed = [json.loads(line) for line in (root/'decode.jsonl').read_text().splitlines()]
        peak = next(int(line.split()[1]) for line in Path(f'/proc/{child.pid}/status').read_text().splitlines()
                    if line.startswith('VmHWM:'))
        assert all(fingerprint(files/(item['id']+'.json')) == item['digest'] for item in (target,other))
        result = {'same_requests':workers,'same_decodes':sum(item['id']==target['id'] for item in parsed),
                  'other_decodes':sum(item['id']==other['id'] for item in parsed),'same_ms':ms,'other_ms':other_ms,
                  'peak_kib':peak,'entry':67,'checkpoints_unchanged':True,'evidence':root.name,
                  **({'windows':windows} if windows is not None else {})}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        if expect_one:
            assert result['same_decodes'] == result['other_decodes'] == 1, result
        return result
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=15)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve',type=int,help=argparse.SUPPRESS)
    parser.add_argument('--source',type=Path,help='Private completed 67-entry checkpoint')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--workers',type=int,choices=range(2,7),default=4)
    parser.add_argument('--browser',action='store_true',help='Use independent Chromium windows instead of HTTP clients')
    parser.add_argument('--expect-one',action='store_true',help='Fail if either checkpoint was decoded more than once')
    args = parser.parse_args()
    if args.serve:
        serve(args.serve,args.out)
    elif args.source is None:
        parser.error('a --source checkpoint is required')
    else:
        print(json.dumps(run(args.source,args.out,args.workers,browser=args.browser,expect_one=args.expect_one)))
