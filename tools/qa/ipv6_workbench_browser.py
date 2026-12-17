"""Click the IPv6 recovery link and restore a public reader after a real restart."""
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
from tempfile import TemporaryDirectory
from threading import Thread
import time
from unittest.mock import patch
from urllib.request import urlopen

from tools.qa.document_commentary_receipt import ROOT, StaticPreview


def serve(root, fd):
    import uvicorn
    from backend import main
    if root == ROOT:
        uvicorn.run(main.app, fd=fd, log_level='warning', access_log=False)
    else:
        with patch.object(main, 'ROOT', root):
            uvicorn.run(main.app, fd=fd, log_level='warning', access_log=False)


@contextmanager
def backend(root, sock, api, log):
    env = dict(PATH=os.defpath, LANG='C.UTF-8', HOME=str(root), GENTACTIX_NATIVE_RUNTIME='0')
    for key in ('SESSION_DIR','TRACE_DIR','ROLE_INDEX','LLM_CONFIG','VAULT_KEY_FILE','DSH_HOME','DSH_WORKSPACE'):
        env['GENTACTIX_'+key] = str(root/key.lower())
    with log.open('w') as output:
        fd = sock.fileno()
        build_root = root if (root/'frontend/dist').exists() else ROOT
        proc = subprocess.Popen([sys.executable,'-m','tools.qa.ipv6_workbench_browser',
                                 '--serve',str(build_root),'--fd',str(fd)], cwd=ROOT, env=env, pass_fds=(fd,),
                                stdout=output, stderr=output)
        try:
            for _ in range(160):
                if proc.poll() is not None:
                    raise RuntimeError('Backend stopped, see '+str(log))
                try:
                    with urlopen(api+'/api/health',timeout=.4) as response:
                        if json.load(response)['harness_started']:
                            raise AssertionError('Unexpected model startup')
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise TimeoutError('Local backend not ready')
            yield proc.pid
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise


def check(frontend, out):
    from tools.qa.test_archive_import_peer import seed, read
    if not (frontend/'index.html').is_file():
        raise ValueError('Build the frontend first')
    out.mkdir(parents=True,exist_ok=False)
    code = Path(__file__).with_suffix('.js').read_text()
    with TemporaryDirectory(dir=out) as tmp, ThreadingHTTPServer(
            ('127.0.0.1',0),partial(StaticPreview,directory=frontend)) as web:
        root = Path(tmp).resolve()
        if frontend.resolve() != ROOT/'frontend/dist':
            shutil.copytree(frontend,root/'frontend/dist')
        front = f'http://127.0.0.1:{web.server_port}'
        server = Thread(target=web.serve_forever,daemon=True)
        server.start()
        try:
            for engine in ('chrome','firefox','webkit'):
                folder = out/engine
                folder.mkdir()
                runner = ['playwright-cli','-s=ipv6'+str(os.getpid())+engine,'--raw']
                with socket.socket(socket.AF_INET6) as sock:
                    sock.bind(('::1',0))
                    api = f'http://[::1]:{sock.getsockname()[1]}'
                    results = []
                    try:
                        subprocess.run([*runner,'open','about:blank','--browser='+engine],
                                       capture_output=True,timeout=25,check=True)
                        for stage in ('initial','restart'):
                            with backend(root,sock,api,folder/(stage+'-api.log')) as pid:
                                if stage == 'initial':
                                    sid,path = seed(api,True)
                                    before = read(api,path)
                                    initial_pid = pid
                                else:
                                    assert pid != initial_pid
                                args = dict(front=front,api=api,sid=sid,image=str((folder/'view').resolve()),
                                            restart=stage=='restart')
                                run = subprocess.run([*runner,'run-code',f'async page => ({code})(page,{json.dumps(args)})'],
                                                     capture_output=True,text=True,timeout=60)
                                (folder/(stage+'.log')).write_text(run.stdout+run.stderr)
                                if run.returncode or run.stdout.startswith('### Error'):
                                    raise RuntimeError(f'Browser failed. See {folder}/{stage}.log')
                                result = json.loads(run.stdout)
                                after = read(api,path)
                                result.update(restarted=pid!=initial_pid, sameArchive=
                                    before['archive_identity']==after['archive_identity'],turn=after['turn_count'])
                                result['passed'] &= result['sameArchive'] and after['turn_count']==(
                                    3 if stage=='restart' else 2)
                                print(engine,stage,result,flush=True)
                                results.append(result)
                                if not result['passed']:
                                    break
                        ok = len(results)==2 and all(r['passed'] for r in results)
                        (folder/'result.json').write_text(json.dumps(dict(passed=ok,results=results),indent=2)+'\n')
                        if not ok:
                            raise RuntimeError('Reader failed in '+engine)
                    finally:
                        subprocess.run([*runner,'close'],capture_output=True,timeout=12)
        finally:
            web.shutdown()
            server.join()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--serve',type=Path,help=argparse.SUPPRESS)
    parser.add_argument('--fd',type=int,help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        serve(args.serve,args.fd)
    else:
        check(args.frontend,args.out)
