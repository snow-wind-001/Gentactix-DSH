"""Exercise the Vue cancel button against a real API with a held metadata lookup."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def serve(fd):
    import uvicorn
    from backend import main, scenario_builder as builder

    def hold_metadata(identity):
        if identity != 'QA':
            raise AssertionError('Expected fixture')
        until = time.monotonic()+8
        while time.monotonic()<until:
            with builder._active_lock:
                if any(item.cancel_requested for item in builder._active.values()):
                    break
            time.sleep(.01)
        time.sleep(.75)
        raise ValueError('metadata fixture finished')

    with patch.object(builder.scenario_basis,'exercise_seed',side_effect=hold_metadata), \
         patch.object(builder.h,'_run_brain',side_effect=AssertionError('unexpected model')) as llm, \
         patch.object(builder.afsim_world,'run_scene',side_effect=AssertionError('unexpected runtime')) as engine:
        uvicorn.run(main.app,fd=fd,log_level='warning',access_log=False)
        llm.assert_not_called()
        engine.assert_not_called()


def run(args):
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    code = Path(__file__).with_suffix('.js').read_text()
    with TemporaryDirectory() as tmp, socket.socket() as sock, (out/'backend.log').open('w') as log:
        sock.bind(('127.0.0.1',0))
        backend = f'http://127.0.0.1:{sock.getsockname()[1]}'
        env = dict(PATH=os.defpath,HOME=tmp,LANG='C.UTF-8',GENTACTIX_NATIVE_RUNTIME='0')
        for key in ('SESSION_DIR','TRACE_DIR','ROLE_INDEX','LLM_CONFIG','VAULT_KEY_FILE','DSH_HOME','DSH_WORKSPACE'):
            env['GENTACTIX_'+key]=str(Path(tmp)/key.lower())
        fd=sock.fileno()
        api=subprocess.Popen([sys.executable,'-m','tools.qa.draft_cancel_browser','--serve',str(fd)],
                             cwd=ROOT,env=env,pass_fds=(fd,),stdout=log,stderr=log)
        try:
            for _ in range(120):
                if api.poll() is not None:
                    raise RuntimeError('Backend unavailable')
                try:
                    with urlopen(backend+'/api/health',timeout=.5):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise TimeoutError('Reader startup timeout')
            for engine in args.browsers:
                folder=out/engine
                folder.mkdir()
                runner=['playwright-cli','-s=draft'+str(os.getpid())+engine,'--raw']
                try:
                    subprocess.run([*runner,'open','about:blank','--browser='+engine],capture_output=True,check=True,timeout=25)
                    opts=dict(backend=backend,front=args.front,image=str(folder/'waiting.png'))
                    call=subprocess.run([*runner,'run-code',f'async page => ({code})(page,{json.dumps(opts)})'],
                                        capture_output=True,text=True,timeout=45)
                    (folder/'browser.log').write_text(call.stdout+call.stderr)
                    result=json.loads(call.stdout)
                    (folder/'result.json').write_text(json.dumps(result,indent=2)+'\n')
                    print(engine,result,flush=True)
                    if not result['passed']:
                        raise RuntimeError(engine+' cancel check failed')
                finally:
                    subprocess.run([*runner,'close'],timeout=12,capture_output=True)
        finally:
            api.terminate()
            try:
                api.wait(timeout=12)
            except subprocess.TimeoutExpired:
                api.kill()
                api.wait()
                raise
        if api.returncode not in (0,-15):
            raise RuntimeError('Unexpected backend exit')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--front')
    p.add_argument('--out',type=Path)
    p.add_argument('--browsers',nargs='+',default=['chrome','firefox','webkit'])
    p.add_argument('--serve',type=int,help=argparse.SUPPRESS)
    args=p.parse_args()
    if args.serve is not None:
        serve(args.serve)
    else:
        run(args)
