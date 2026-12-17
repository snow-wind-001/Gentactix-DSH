"""Verify the real local core web container without running a model or AFSIM."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.request import urlopen
from uuid import uuid4

from tools.qa.fixed_reader_process_lifecycle import wait_for


HERE = Path(__file__).resolve().parent


def docker(*arguments, check=True):
    return subprocess.run(['docker', *arguments], capture_output=True, text=True, timeout=70, check=check)


def verify(out, image_file, native_receipt, cache):
    image = image_file.read_text(encoding='utf-8').strip()
    if not re.fullmatch('sha256:[a-f0-9]{64}',image):
        raise ValueError('Use the image ID from this private core build')
    record = json.loads(native_receipt.read_text(encoding='utf-8'))
    profile = Path(record['profile']).resolve(strict=True)
    if not profile.is_relative_to(native_receipt.parent.resolve()):
        raise ValueError('Use the native save receipt next to its isolated profile')
    backup = profile/'home'/'retry backup.json'
    raw = backup.read_bytes()
    assert sha256(raw).hexdigest()==record['manualRetry']['digest']
    document = json.loads(raw)
    saved = document['session']
    imported_id = saved['id']
    assert document['format']=='gentactix-session-v2' and saved['history_source_only'] is True and saved['turn_count']==66
    assert re.fullmatch('[a-f0-9]{12}',imported_id) and backup.stat().st_size==record['manualRetry']['bytes']
    del raw, document, saved
    executable = shutil.which('playwright-cli')
    if not executable:
        raise RuntimeError('Make playwright-cli and its browser builds available')
    module = Path(executable).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)
    browser_profile = out/'browser-state.json'
    prefix = 'gtx-fixed-reader-qa-'+uuid4().hex[:12]
    volume = prefix+'-data'
    docker('volume','create',volume)

    def health(origin):
        try:
            with urlopen(origin+'/api/health',timeout=1) as response:
                value = json.load(response)
                return value if response.status==200 and value.get('status')=='ok' else None
        except OSError:
            return None

    @contextmanager
    def start(label, previous_port=None):
        name = prefix+'-'+label
        publish = '127.0.0.1:'+(str(previous_port) if previous_port else '')+':8080'
        container = docker('run','-d','--name',name,'--publish',publish,
                           '--mount',f'type=volume,source={volume},target=/data',
                           '--read-only','--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=256m',
                           '--security-opt','no-new-privileges:true',
                           '-e','GENTACTIX_NATIVE_RUNTIME=0',
                           '-e','GENTACTIX_LLM_BASE_URL=http://127.0.0.1:9/v1',
                           '-e','GENTACTIX_LLM_MODEL=offline-web-fixture',image).stdout.strip()
        try:
            bound = docker('port',name,'8080/tcp').stdout.strip()
            assert re.fullmatch('127\\.0\\.0\\.1:[0-9]+',bound)
            address = 'http://'+bound
            data = wait_for(lambda:health(address),seconds=40)
            assert not data['runtime']['enabled'] and not data['harness_started']
            assert docker('exec',name,'id','-u').stdout.strip()=='10001'
            assert docker('inspect','--format','{{.HostConfig.ReadonlyRootfs}}',name).stdout.strip()=='true'
            yield name,container,address,int(bound.rsplit(':',1)[1])
            assert not health(address)['harness_started']
        finally:
            stopped = docker('stop','--time','25',name,check=False)
            status = docker('inspect','--format','{{.State.ExitCode}}',name,check=False)
            log = docker('logs',name,check=False)
            (out/(label+'-container.log')).write_text(log.stdout+log.stderr,encoding='utf-8')
            docker('rm','-f',name,check=False)
            assert stopped.returncode==status.returncode==0 and status.stdout.strip()=='0', 'Container did not stop cleanly'

    def run_browser(phase, engine, origin):
        scope = dict(phase=phase,engine=engine,origin=origin,backup=str(backup),importedId=imported_id,
                     browserState=str(browser_profile))
        result = subprocess.run(['node',str(HERE/'fixed_reader_web.mjs'),str(module),json.dumps(scope)],
                                env=env,capture_output=True,text=True,timeout=170)
        destination = out/(phase+'-'+engine+'.log')
        destination.write_text(result.stdout+result.stderr,encoding='utf-8')
        if result.returncode:
            raise RuntimeError(f'{phase}/{engine} failed, see {destination}')
        return json.loads(result.stdout)

    def hashes(name, sid):
        assert re.fullmatch('[a-f0-9]{12}',sid)
        return docker('exec',name,'sha256sum',f'/data/sessions/{sid}.json',f'/data/sessions/{imported_id}.json',
                      '/data/config/llm.enc').stdout.splitlines()

    try:
        with start('warm') as (name,first_container,origin,port):
            warm = run_browser('warm','chromium',origin)
            before = hashes(name,warm['firstId'])
        with start('cold',port) as (name,second_container,origin,port):
            assert first_container!=second_container and hashes(name,warm['firstId'])==before
            cold = [run_browser('resume',engine,origin) for engine in ('chromium','firefox','webkit')]
            assert hashes(name,warm['firstId'])==before
    finally:
        docker('volume','rm',volume)
    result = dict(imageId=image, realHttpGateway=True, uid=10001, readOnlyRoot=True,twoDistinctContainers=True,
                  savedBytesUnchangedOnColdReopen=True, warm=warm, cold=cold)
    (out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-id-file',type=Path,required=True)
    parser.add_argument('--native-proof',type=Path,required=True,help='Receipt from the isolated native save-dialog crash test')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    verify(args.out.resolve(),args.image_id_file.resolve(),args.native_proof.resolve(),args.browser_cache)
