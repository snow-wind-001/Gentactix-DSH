"""Exercise the Linux launcher with real Compose and a harmless browser substitute."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
from urllib.request import urlopen
from uuid import uuid4

from tools.qa.fixed_reader_process_lifecycle import wait_for


ROOT = Path(__file__).resolve().parents[2]


def unused_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]


def verify(out, image_file, launcher, baseline=False, browser_cache=None, nested=False, frontend=None, nginx_config=None):
    image = image_file.read_text(encoding='utf-8').strip()
    if not re.fullmatch('sha256:[a-f0-9]{64}',image):
        raise ValueError('Provide the ID from the private local Core build')
    out.mkdir(parents=True,exist_ok=False)
    # Use the existing image directly. Removing an otherwise untagged image's
    # only tag after the test can remove the caller's entire local candidate.
    subprocess.run(['docker','image','inspect','--format','{{.Id}}',image],check=True,capture_output=True,timeout=12)
    results = []

    def exercise(case, engine=None):
        profile = out/(case+' 课堂')
        profile.mkdir()
        (profile/'docker').mkdir()
        shutil.copy2(ROOT/'docker-compose.yml',profile/'docker-compose.yml')
        shutil.copy2(launcher,profile/'docker/start.sh')
        override = {'environment': {'GENTACTIX_NATIVE_RUNTIME': '0'}}
        mounts = []
        if frontend:
            mounts.append({'type':'bind','source':str(frontend),'target':'/app/frontend-dist','read_only':True})
        if nginx_config:
            mounts.append({'type':'bind','source':str(nginx_config),'target':'/app/docker/nginx.conf','read_only':True})
        gate = profile/'readiness'
        if engine:
            gate.mkdir()
            # Run the stock entrypoint and nginx, holding only the real API process.
            gate_program = r'''
import runpy, subprocess, sys
popen = subprocess.Popen
def delay_api(args, *more, **kwargs):
    if args[:3] == [sys.executable, '-m', 'uvicorn']:
        wait = 'import os, sys, time\nwhile not os.path.exists("/qa-readiness/open"): time.sleep(.1)\nos.execv(sys.argv[1], sys.argv[1:])'
        args = [sys.executable, '-c', wait, *args]
    return popen(args, *more, **kwargs)
subprocess.Popen = delay_api
runpy.run_path('/app/docker/entrypoint.py', run_name='__main__')
'''
            override['entrypoint'] = ['tini','-g','--','python','-c',gate_program]
            mounts.append({'type':'bind','source':str(gate),'target':'/qa-readiness','read_only':True})
        if mounts:
            override['volumes'] = mounts
        (profile/'docker-compose.override.yml').write_text(
            json.dumps({'services': {'gentactix': override}}),encoding='utf-8')
        shim = profile/'test-bin'
        shim.mkdir()
        opener = shim/'xdg-open'
        opener.write_text('#!/bin/sh\nprintf "%s\\n" "$1" >> "$QA_BROWSER_URL_LOG"\n',encoding='utf-8')
        opener.chmod(0o700)
        url_log = profile/'opened-url.log'
        home = profile/'home'
        home.mkdir()
        port = unused_port()
        while port==8080:
            port = unused_port()
        dotenv_port = unused_port() if case=='environment' else 0 if case=='automatic' else port
        while case=='environment' and port==dotenv_port:
            dotenv_port = unused_port()
        name = 'gtx-fixed-launch-qa-'+uuid4().hex[:12]
        (profile/'.env').write_text(
            f'GENTACTIX_IMAGE={image}\nGENTACTIX_COMPOSE_PROJECT_NAME={name}\nGENTACTIX_HTTP_PORT={dotenv_port}\n'
            'GENTACTIX_LLM_BASE_URL=http://127.0.0.1:9/v1\nGENTACTIX_LLM_MODEL=offline-launcher-qa\n',encoding='utf-8')
        env = {'PATH':str(shim)+os.pathsep+os.environ.get('PATH',os.defpath),'HOME':str(home),
               'LANG':'C.UTF-8','QA_BROWSER_URL_LOG':str(url_log)}
        if case=='environment':
            env['GENTACTIX_HTTP_PORT']=str(port)

        def compose(*args, check=True):
            return subprocess.run(['docker','compose',*args],cwd=profile,env=env,capture_output=True,
                                  text=True,check=check,timeout=45)

        assert compose('config','--images').stdout.strip()==image, 'Refusing any image other than the private Core image'
        with socket.socket() as occupied:
            if case=='occupied':
                occupied.bind(('127.0.0.1',port))
                occupied.listen(1)
            try:
                if engine:
                    compose('up','-d','--pull','never')
                    origin=f'http://localhost:{port}'

                    def frontend_ready():
                        try:
                            with urlopen(origin,timeout=2) as reply:
                                return reply.status==200
                        except OSError:
                            return False

                    wait_for(frontend_ready,seconds=30)
                    executable = shutil.which('playwright-cli')
                    if not executable:
                        raise RuntimeError('Install playwright-cli and its browser builds for the delayed API walkthrough')
                    module = Path(executable).resolve().parent/'node_modules/playwright-core'

                    def browse(phase):
                        browser = subprocess.run(['node',str(Path(__file__).with_name('launcher_delayed_api.mjs')),
                                                  str(module),engine,origin,str(gate/'open'),phase],
                                                 env={**env,'PLAYWRIGHT_BROWSERS_PATH':str(browser_cache)},
                                                 capture_output=True,text=True,timeout=100)
                        receipt = profile/(phase+'-browser.log')
                        receipt.write_text(browser.stdout+browser.stderr,encoding='utf-8')
                        assert browser.returncode==0, f'See {receipt}'
                        return json.loads(browser.stdout)

                    result = browse('nested' if nested else 'root')
                    if not nested:
                        return result
                    session = result['archive']['id']
                    assert re.fullmatch('[a-f0-9]{12}',session)

                    def checkpoint():
                        digest = compose('exec','-T','gentactix','sha256sum',f'/data/sessions/{session}.json').stdout.split()[0]
                        assert re.fullmatch('[a-f0-9]{64}',digest)
                        return digest

                    def api_ready():
                        try:
                            with urlopen(origin+'/api/health',timeout=2) as reply:
                                return json.load(reply)['status']=='ok'
                        except OSError:
                            return False

                    committed = checkpoint()
                    compose('restart','gentactix')
                    wait_for(api_ready,seconds=35)
                    assert checkpoint()==committed
                    result['cold'] = browse('cold')
                    assert checkpoint()==committed
                    result['cold']['checkpointUnchanged'] = True
                    return result
                # Start outside the package directory, as a launcher shortcut would.
                launch = subprocess.run(['bash',str(profile/'docker/start.sh')],cwd=out,env=env,
                                        capture_output=True,text=True,timeout=120)
                (profile/'launcher.log').write_text(launch.stdout+launch.stderr,encoding='utf-8')
                if case=='occupied':
                    assert launch.returncode!=0 and not url_log.exists() and 'GenTactix: http' not in launch.stdout
                    return dict(portSource=case,exitCode=launch.returncode,incorrectBrowserOpenPrevented=True)
                assert launch.returncode==0, launch.stdout+launch.stderr
                address=compose('port','gentactix','8080').stdout.strip()
                match=re.fullmatch(r'127\.0\.0\.1:([1-9]\d{0,4})',address)
                assert match, address
                actual=int(match[1]); assert actual==port or case=='automatic'
                opened=wait_for(lambda:url_log.read_text().splitlines() if url_log.exists() and url_log.stat().st_size else None,seconds=6)
                expected=f'http://localhost:{actual}'
                wanted='http://localhost:8080' if baseline else expected
                assert opened==[wanted] and f'GenTactix: {wanted}\n' in launch.stdout
                with urlopen(f'http://{address}/api/health',timeout=3) as reply:
                    health=json.load(reply)
                assert health['status']=='ok' and not health['runtime']['enabled'] and not health['harness_started']
                return dict(portSource=case,selectedPort=actual,configuredDotenvPort=dotenv_port,openedUrl=opened[0],
                            actualReadyUrl=expected,addressMatches=opened[0]==expected,coreReady=True)
            finally:
                if engine:
                    log=compose('logs','--no-color','gentactix',check=False)
                    (profile/'container.log').write_text(log.stdout+log.stderr,encoding='utf-8')
                compose('down','--volumes','--remove-orphans')

    cases = ('dotenv',) if baseline else ('dotenv','environment','automatic','occupied')
    for case in cases:
        results.append(exercise(case))
        print(case,'launcher case checked',flush=True)
    if browser_cache:
        for engine in ('chromium','firefox','webkit'):
            results.append(exercise('delayed-'+engine,engine=engine))
            print(engine,'delayed API walkthrough checked',flush=True)
    after = subprocess.run(['docker','image','inspect','--format','{{.Id}}',image],check=True,capture_output=True,
                           text=True,timeout=12)
    assert after.stdout.strip()==image, 'The launcher QA must keep the tested image available'
    (out/'result.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-id-file',type=Path,required=True)
    parser.add_argument('--launcher',type=Path,default=ROOT/'docker/start.sh')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--browser-cache',type=Path,help='Also walk through real API startup delay on all three browsers')
    parser.add_argument('--nested-bookmarks',action='store_true',help='Start on a nested URL and verify a cold reopen')
    parser.add_argument('--frontend',type=Path,help='Mount a staged container web build without replacing the Core backend')
    parser.add_argument('--nginx-config',type=Path,help='Mount an isolated candidate gateway configuration')
    args=parser.parse_args()
    if args.baseline and args.browser_cache:
        parser.error('--baseline is only for reproducing the old port mismatch')
    if args.nested_bookmarks and not args.browser_cache:
        parser.error('--nested-bookmarks requires --browser-cache')
    verify(args.out.resolve(),args.image_id_file.resolve(),args.launcher.resolve(),args.baseline,
           args.browser_cache.resolve(strict=True) if args.browser_cache else None,args.nested_bookmarks,
           args.frontend.resolve(strict=True) if args.frontend else None,
           args.nginx_config.resolve(strict=True) if args.nginx_config else None)
