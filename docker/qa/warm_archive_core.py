"""Check late fixed-reader checkpoints through an isolated local Core gateway."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from uuid import uuid4

from docker.qa.fixed_reader_web import docker
from tools.qa.document_commentary_receipt import BATTLE, VERSION, submit
from tools.qa.fixed_reader_library_cold import seed
from tools.qa.fixed_reader_process_lifecycle import wait_for

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def test_volume():
    volume = 'gtx-core-warm-qa-'+uuid4().hex[:10]
    docker('volume','create',volume)
    try:
        yield volume
    finally:
        docker('volume','rm',volume)


def verify(out, image, frontend, source, cache, scratch_parent):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',image) or not (frontend/'container-config.js').is_file():
        raise ValueError('Use a pinned local Core image and the staged web build')
    # Do not launch an image whose stock entrypoint would initialize AFSIM.
    docker('run','--rm','--pull','never','--read-only','--entrypoint','sh',image,'-c',
           'test ! -e /app/vendor/afsim/local/afsim/runtime/afsim-2.9.0-win64/bin/mission.exe')
    cli = shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('Make playwright-cli available')
    module = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True,exist_ok=False)

    def read(origin,path,timeout=10):
        with urlopen(origin+path,timeout=timeout) as reply:
            return json.load(reply)

    with (TemporaryDirectory(prefix='gtx-core-warm-',dir=scratch_parent) as scratch,
          test_volume() as volume):
        backstage = Path(scratch)
        incoming, library = backstage/'peer', backstage/'sessions'
        # A supplementary group grants only the isolated test directory to
        # the container. The host owns the directories for teardown; lock
        # files and any container-written checkpoints remain private to UID 10001.
        lock_dir = library/'.archive-locks'
        lock_dir.mkdir(parents=True)
        for directory in (library,lock_dir):
            directory.chmod(0o770)
        late = sorted(seed(source,incoming,3),key=lambda item:item['id'])
        for item in late:
            (incoming/(item['id']+'.json')).chmod(0o640)

        @contextmanager
        def service(label,port=''):
            name = 'gtx-core-warm-qa-'+uuid4().hex[:10]
            cid = docker('run','-d','--pull','never','--name',name,'--publish',f'127.0.0.1:{port}:8080',
                         '--group-add',str(os.getgid()),'--read-only',
                         '--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=256m','--security-opt','no-new-privileges:true',
                         '--mount',f'type=volume,source={volume},target=/data',
                         '--mount',f'type=bind,source={library},target=/data/sessions',
                         '--mount',f'type=bind,source={frontend},target=/app/frontend-dist,readonly',
                         '--mount',f'type=bind,source={ROOT}/backend/main.py,target=/app/backend/main.py,readonly',
                         '--mount',f'type=bind,source={ROOT}/backend/session_store.py,target=/app/backend/session_store.py,readonly',
                         '--mount',f'type=bind,source={ROOT}/backend/checkpoint_codec.py,target=/app/backend/checkpoint_codec.py,readonly',
                         '-e','GENTACTIX_NATIVE_RUNTIME=0','-e','GENTACTIX_LLM_BASE_URL=http://127.0.0.1:9/v1',
                         '-e','GENTACTIX_LLM_MODEL=offline-web-fixture','-e','GENTACTIX_LLM_API_KEY=',image).stdout.strip()
            failed = True
            try:
                bound = docker('port',name,'8080/tcp').stdout.strip()
                assert re.fullmatch(r'127\.0\.0\.1:[0-9]+',bound)
                origin = 'http://'+bound

                def ready():
                    try:
                        return read(origin,'/api/health',timeout=2)
                    except OSError:
                        return None

                health = wait_for(ready,seconds=35)
                assert health['status']=='ok' and not health['runtime']['enabled'] and not health['harness_started']
                assert docker('exec',name,'id','-u').stdout.strip()=='10001'
                assert docker('inspect','--format','{{.HostConfig.ReadonlyRootfs}}',name).stdout.strip()=='true'
                yield name,cid,origin,bound.rsplit(':',1)[1]
                failed = False
            finally:
                state = docker('inspect','--format','{{json .State}}',name,check=False)
                (out/(label+'-state.json')).write_text(state.stdout,encoding='utf-8')
                stopped = docker('stop','--time','20',name,check=False)
                status = docker('inspect','--format','{{.State.ExitCode}}',name,check=False)
                (out/(label+'-exit.txt')).write_text(status.stdout,encoding='utf-8')
                log = docker('logs',name,check=False)
                (out/(label+'-container.log')).write_text(log.stdout+log.stderr,encoding='utf-8')
                docker('rm','-f',name,check=False)
                if not failed:
                    assert stopped.returncode==status.returncode==0 and status.stdout.strip()=='0',(
                        f'{label} container did not stop cleanly: {status.stdout.strip()}')

        def hashes(name, ids):
            assert all(re.fullmatch(r'[a-f0-9]{12}',sid) for sid in ids)
            checks = docker('exec',name,'sha256sum',*(f'/data/sessions/{sid}.json' for sid in ids)).stdout.splitlines()
            return {Path(file).stem:digest for digest,file in (line.split(maxsplit=1) for line in checks)}

        with service('warm') as (name,first,origin,port):
            existing = [submit(origin,'/api/sessions/fixed-launch',dict(
                launch_id=uuid4().hex,battle=BATTLE,source_version=VERSION))['session_id'] for _ in range(2)]
            before = hashes(name,existing)
            before.update({item['id']:item['digest'] for item in late})
            scope = dict(engine='chromium',front=origin,api=origin,original=existing,peer=late,
                         incoming=str(incoming),library=str(library),evidence=str(out),baseline=False)
            result = subprocess.run(['node',str(ROOT/'tools/qa/warm_archive_library.mjs'),str(module),json.dumps(scope)],
                                    env=env,capture_output=True,text=True,timeout=90)
            (out/'browser.log').write_text(result.stdout+result.stderr,encoding='utf-8')
            if result.returncode:
                raise RuntimeError(f'Core browser probe failed, see {out / "browser.log"}')
            warm = json.loads(result.stdout)
            assert hashes(name,before)==before
        with service('cold',port) as (name,second,origin,_):
            assert first!=second and hashes(name,before)==before
            assert read(origin,'/api/health')['session_count']==len(existing)
            final = read(origin,'/api/sessions/'+late[-1]['id'])
            assert final['turn_count']==66 and final['archive_identity']['instance']==late[-1]['instance']
            health = read(origin,'/api/health')
            assert hashes(name,before)==before and not health['harness_started']
            assert health['session_count']==len(existing)+1
    payload = dict(imageId=image,uid=10001,readOnlyRoot=True,distinctContainers=True,realHttpGateway=True,
                   checkpointBytesUnchanged=True,coldEntry=67,coldIdentityMatched=True,warm=warm)
    (out/'result.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Core warm archive library checked',flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--image-id-file',type=Path,required=True)
    parser.add_argument('--frontend',type=Path,required=True)
    parser.add_argument('--source',type=Path,required=True,help='Private completed fixed-reader checkpoint')
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--scratch-dir',type=Path)
    args = parser.parse_args()
    verify(args.out.resolve(),args.image_id_file.read_text(encoding='utf-8').strip(),args.frontend.resolve(),
           args.source.resolve(),args.browser_cache.resolve() if args.browser_cache else None,args.scratch_dir)
