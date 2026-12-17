"""Verify a bounded-store first launch through a real, same-origin Core container."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4

from docker.qa.fixed_reader_web import docker
from tools.qa.document_commentary_receipt import BATTLE, VERSION, submit
from tools.qa.documentary_backup_transfer import ENGINES, ROOT, read
from tools.qa.fixed_reader_process_lifecycle import wait_for


def verify(out, image_file, engines, cache, immediate_reload):
    image = image_file.read_text().strip()
    assert re.fullmatch(r'sha256:[0-9a-f]{64}',image)
    cli = shutil.which('playwright-cli')
    if not cli:
        raise RuntimeError('Make playwright-cli available before running this check')
    pw = Path(cli).resolve().parent/'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH':str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True)
    rows = []
    for engine in engines:
        prefix = 'gtx-launch-qa-'+uuid4().hex[:12]
        volume = prefix+'-store'
        anchor = prefix+'-anchor'
        folder = out/engine
        folder.mkdir()
        docker('volume','create','--driver','local','--opt','type=tmpfs','--opt','device=tmpfs',
               '--opt','o=size=8m,uid=10001,gid=10001,mode=0700',volume)
        storage = ('--mount',f'type=volume,source={volume},target=/data')

        def digest(sid):
            return docker('exec',anchor,'python','-c',
                          'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())',
                          f'/data/sessions/{sid}.json').stdout.strip()

        @contextmanager
        def start(label):
            name = prefix+'-'+label
            container = docker('run','-d','--name',name,'--publish','127.0.0.1::8080',*storage,
                               '--read-only','--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=32m',
                               '--security-opt','no-new-privileges:true','-e','GENTACTIX_NATIVE_RUNTIME=0',image).stdout.strip()
            try:
                bound = docker('port',name,'8080/tcp').stdout.strip()
                assert re.fullmatch(r'127\.0\.0\.1:[0-9]+',bound)
                api = 'http://'+bound

                def ready():
                    try:
                        health = read(api,'/api/health')
                    except OSError:
                        return False
                    return health.get('status') == 'ok' and not health['runtime']['enabled'] and not health['harness_started']

                wait_for(ready,seconds=40)
                assert docker('exec',name,'id','-u').stdout.strip() == '10001'
                yield api,name,container
                assert not read(api,'/api/health')['harness_started']
            finally:
                stopped = docker('stop','--time','15',name,check=False)
                exit_code = docker('inspect','--format','{{.State.ExitCode}}',name,check=False)
                log = docker('logs',name,check=False)
                (folder/(label+'.log')).write_text(log.stdout+log.stderr,encoding='utf-8')
                docker('rm','-f',name,check=False)
                assert stopped.returncode == exit_code.returncode == 0 and exit_code.stdout.strip() == '0'

        try:
            # Keep the bounded tmpfs attached while the actual Core container is
            # replaced. This process does not run the application or expose a port.
            docker('run','-d','--name',anchor,'--network','none','--no-healthcheck',*storage,
                   '--entrypoint','sleep',image,'900')
            with start('warm') as (api,name,warm):
                other = submit(api,'/api/sessions/fixed-launch',{
                    'launch_id':uuid4().hex,'battle':BATTLE,'source_version':VERSION,
                })['session_id']
                previous = digest(other)
                filler = '/data/sessions/qa-filler'
                docker('exec',anchor,'python','-c',
                       'import os,sys; stat=os.statvfs(os.path.dirname(sys.argv[1]));\n'
                       'with open(sys.argv[1],"xb") as f: os.posix_fallocate(f.fileno(),0,stat.f_bavail*stat.f_frsize)',
                       filler)
                scope = dict(front=api,api=api,container=name,root='/data/sessions',out=str(folder),
                             engine=engine,other=other,filler=filler,reader='source_only',version=VERSION,
                             baseline=False,crossedReceipt=False,immediateReload=immediate_reload)
                result = subprocess.run(['node',str(ROOT/'tools/qa/archive_launch_disk_full.mjs'),
                                         str(pw),json.dumps(scope)],env=env,capture_output=True,text=True,timeout=85)
                (folder/'browser.log').write_text(result.stdout+result.stderr,encoding='utf-8')
                if result.returncode:
                    raise RuntimeError(f'{engine} Core first-launch workflow failed, see {folder/"browser.log"}')
                receipt = json.loads(result.stdout)
                sid = receipt.pop('sid')
                address = '/api/sessions/'+sid
                saved = read(api,address)
                committed = digest(sid)
            with start('cold') as (api,_,cold):
                restored = read(api,address)
                assert warm != cold and saved['archive_identity'] == restored['archive_identity']
                assert restored['turn_count'] == 0 and digest(sid) == committed and digest(other) == previous
            rows.append(dict(receipt,coldEntry=1,checkpointUnchanged=True,existingArchiveUnchanged=True))
            print(engine,'Core same-origin first launch verified',flush=True)
        finally:
            docker('rm','-f',anchor,check=False)
            docker('volume','rm',volume,check=False)
    (out/'result.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-id-file',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--browser-cache',type=Path)
    parser.add_argument('--engines',nargs='+',choices=ENGINES,default=ENGINES)
    parser.add_argument('--immediate-reload',action='store_true',
                        help='Reload before the newly opened archive finishes checking progress')
    args = parser.parse_args()
    verify(args.out.resolve(),args.image_id_file.resolve(),args.engines,args.browser_cache,args.immediate_reload)
