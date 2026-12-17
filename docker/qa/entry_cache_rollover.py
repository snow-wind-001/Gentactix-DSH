"""Exercise a real local Core gateway and an already-open browser across replacement."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from docker.qa.fixed_reader_web import docker
from tools.qa.document_commentary_receipt import BATTLE, VERSION, submit
from tools.qa.fixed_reader_process_lifecycle import wait_for


ROOT = Path(__file__).resolve().parents[2]
ROUTES = ('/', '/index.html', '/reader')
BUILD_TIMESTAMP = 1735689600


def request(origin, route, headers=None):
    try:
        response = urlopen(Request(origin+route, headers=headers or {}),timeout=6)
    except HTTPError as error:
        response = error
    with response:
        body = response.read()
        return response.status, dict(response.headers.items()), body


def staged_frontend(source, target):
    shutil.copytree(source,target)
    shell = target/'index.html'
    subprocess.run(['node',str(ROOT/'docker/inject_web_bootstrap.mjs'),str(shell)],check=True,timeout=10)
    shutil.copy2(ROOT/'docker/container-config.js',target/'container-config.js')
    os.utime(shell,(BUILD_TIMESTAMP,BUILD_TIMESTAMP))
    asset = re.search(rb'<script type="module"[^>]+src="\.?(/assets/[^"\s]+\.js)"',shell.read_bytes())
    if not asset or not (target/asset[1].decode().lstrip('/')).is_file():
        raise RuntimeError('Expected the immutable JS entry in the Vite build')
    return asset[1].decode(),shell.read_bytes()


def verify(out, image, old_frontend, new_frontend, cache, engines, baseline, replacement_image, from_fixed_entry):
    if any(not re.fullmatch('sha256:[a-f0-9]{64}',value) for value in (image,replacement_image)):
        raise ValueError('Use exact local Core image IDs')
    docker('image','inspect',image)
    docker('image','inspect',replacement_image)
    cli = shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('Make playwright-cli and its browsers available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    old_asset,old_html = staged_frontend(old_frontend,out/'old')
    new_asset,new_html = staged_frontend(new_frontend,out/'new')
    assert len(old_html)==len(new_html) and old_html!=new_html and old_asset!=new_asset
    results = []
    previous_policy = 'no-store' if from_fixed_entry else 'legacy'

    for engine in engines:
        folder = out/engine
        folder.mkdir()
        prefix = 'gtx-qa-entry-rollover-'+uuid4().hex[:12]
        volume = prefix+'-data'
        docker('volume','create',volume)

        @contextmanager
        def start(phase, port=None):
            name = prefix+'-'+phase
            frontend = out/phase
            publish = '127.0.0.1:'+(str(port) if port else '')+':8080'
            cid = docker('run','--pull','never','-d','--name',name,'-p',publish,'--read-only',
                         '--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=256m','--security-opt','no-new-privileges:true',
                         '--mount',f'type=volume,source={volume},target=/data',
                         '--mount',f'type=bind,source={frontend},target=/app/frontend-dist,readonly',
                         '-e','GENTACTIX_NATIVE_RUNTIME=0','-e','GENTACTIX_LLM_BASE_URL=http://127.0.0.1:9/v1',
                         '-e','GENTACTIX_LLM_MODEL=offline-web-fixture',image if phase=='old' else replacement_image).stdout.strip()
            try:
                bound = docker('port',name,'8080/tcp').stdout.strip()
                assert re.fullmatch('127\\.0\\.0\\.1:[0-9]+',bound)
                origin = 'http://'+bound

                def ready():
                    try:
                        status,_,body = request(origin,'/api/health')
                        if status==200:
                            value = json.loads(body)
                            assert not value['runtime']['enabled'] and not value['harness_started']
                            return value
                    except OSError:
                        pass
                    return None

                wait_for(ready,seconds=40)
                yield origin,name,cid,int(bound.rsplit(':',1)[1])
            finally:
                docker('stop','--time','25',name,check=False)
                log = docker('logs',name,check=False)
                (folder/(phase+'-container.log')).write_text(log.stdout+log.stderr,encoding='utf-8')
                docker('rm','-f',name,check=False)

        def digest(name,sid):
            assert re.fullmatch('[a-f0-9]{12}',sid)
            return docker('exec',name,'sha256sum',f'/data/sessions/{sid}.json').stdout.strip().split()[0]

        browser = None
        try:
            with start('old') as (origin,name,old_cid,port):
                item = submit(origin,'/api/sessions/fixed-launch',dict(launch_id=uuid4().hex,battle=BATTLE,source_version=VERSION))
                sid = item['session_id']
                saved = submit(origin,f'/api/sessions/{sid}/next',dict(expected_turn=0))
                assert saved['settings']['history_source_only'] and saved['turn_count']==1
                committed = digest(name,sid)
                validators = {}
                for route in ROUTES:
                    status,headers,body = request(origin,route)
                    assert status==200 and body==old_html and headers.get('Last-Modified')
                    if from_fixed_entry:
                        assert 'no-store' in headers.get('Cache-Control','') and 'ETag' not in headers
                    else:
                        assert headers.get('ETag') and 'no-store' not in headers.get('Cache-Control','')
                    validators[route] = headers
                scope = dict(origin=origin,engine=engine,sid=sid,oldAsset=old_asset,newAsset=new_asset,
                             folder=str(folder),baseline=baseline,previousPolicy=previous_policy)
                with (folder/'browser.log').open('wb') as log:
                    browser = subprocess.Popen(['node',str(Path(__file__).with_suffix('.mjs')),str(module),json.dumps(scope)],
                                               env=env,stdout=log,stderr=subprocess.STDOUT)

                def open_browser():
                    if browser.poll() is not None:
                        raise RuntimeError(f'{engine} could not open the original archive, see {folder}/browser.log')
                    return (folder/'browser-ready').is_file()

                wait_for(open_browser,seconds=40)
            with start('new',port) as (origin,name,new_cid,new_port):
                assert new_cid!=old_cid and new_port==port and digest(name,sid)==committed
                observations = []
                for route,headers in validators.items():
                    direct,policy,body = request(origin,route)
                    assert direct==200 and body==new_html
                    cached = []
                    previous = [('If-Modified-Since',headers['Last-Modified'])]
                    if 'ETag' in headers:
                        previous.insert(0,('If-None-Match',headers['ETag']))
                    for request_header,value in previous:
                        status,_,reply = request(origin,route,{request_header:value})
                        assert (status==304 and not reply) if baseline else (status==200 and reply==new_html)
                        cached.append(status)
                    assert baseline or ('no-store' in policy.get('Cache-Control','') and 'ETag' not in policy)
                    observations.append(dict(route=route,oldValidatorsStatus=cached,cacheControl=policy.get('Cache-Control')))
                status,asset_headers,_ = request(origin,new_asset)
                assert status==200 and 'immutable' in asset_headers.get('Cache-Control','')
                assert request(origin,old_asset)[0]==404
                (folder/'gateway-replaced').touch()
                if browser.wait(timeout=65):
                    raise RuntimeError(f'{engine} could not recover after gateway replacement, see {folder}/browser.log')
                browser_result = json.loads((folder/'browser-result.json').read_text())
                assert digest(name,sid)==committed
                health = json.loads(request(origin,'/api/health')[2])
                assert health['session_count']==1 and not health['harness_started']
                results.append(dict(engine=engine,gatewaysDistinct=True,checkpointUnchanged=True,
                                    oldHtmlDigest=sha256(old_html).hexdigest(),newHtmlDigest=sha256(new_html).hexdigest(),
                                    conditionalResponses=observations,immutableAssetsKept=True,browser=browser_result))
                print(engine,'gateway replacement verified',flush=True)
        finally:
            if browser is not None and browser.poll() is None:
                browser.terminate()
                try:
                    browser.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    browser.kill()
                    browser.wait()
            docker('volume','rm',volume)
    (out/'result.json').write_text(json.dumps(dict(baseline=baseline,previousPolicy=previous_policy,
                                               sameSizeAndTimestampShells=True,runs=results),
                                               indent=2,ensure_ascii=False)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-id-file',type=Path,required=True)
    parser.add_argument('--replacement-image-id-file',type=Path)
    parser.add_argument('--old-frontend',type=Path,required=True)
    parser.add_argument('--new-frontend',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=('chromium','firefox','webkit'),default=('chromium','firefox','webkit'))
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--from-fixed-entry',action='store_true',help='Model a later upgrade from a shell served with no-store')
    args = parser.parse_args()
    if not args.baseline and args.replacement_image_id_file is None:
        parser.error('Provide the updated local Core image with --replacement-image-id-file')
    first = args.image_id_file.read_text().strip()
    second = (args.replacement_image_id_file or args.image_id_file).read_text().strip()
    if args.from_fixed_entry and (args.baseline or first!=second):
        parser.error('--from-fixed-entry requires the fixed image for both containers')
    verify(args.out.resolve(),first,args.old_frontend.resolve(),args.new_frontend.resolve(),
           args.browser_cache.resolve() if args.browser_cache else None,args.engines,args.baseline,second,args.from_fixed_entry)
