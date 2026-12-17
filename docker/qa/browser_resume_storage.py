"""Run the fixed-reader browser storage checks through a local Core image."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.request import urlopen
from uuid import uuid4

from docker.qa.fixed_reader_web import docker
from tools.qa.document_commentary_receipt import BATTLE, VERSION, submit
from tools.qa.documentary_backup_transfer import ENGINES
from tools.qa.fixed_reader_process_lifecycle import wait_for


def verify(out, image_id, frontend, engines, cache=None):
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', image_id) or not (frontend / 'container-config.js').is_file():
        raise ValueError('Use a pinned local Core image and the staged web build')
    docker('run', '--rm', '--pull', 'never', '--network', 'none', '--read-only', '--entrypoint', 'sh', image_id, '-c',
           'test ! -e /app/vendor/afsim/local/afsim/runtime/afsim-2.9.0-win64/bin/mission.exe')
    executable = shutil.which('playwright-cli')
    if not executable:
        raise RuntimeError('Make playwright-cli available')
    module = Path(executable).resolve().parent / 'node_modules/playwright-core'
    env = {**os.environ, 'PLAYWRIGHT_BROWSERS_PATH': str(cache)} if cache else os.environ.copy()
    out.mkdir(parents=True, exist_ok=False)
    name = 'gtx-qa-web-resume-' + uuid4().hex[:12]
    volume = name + '-data'
    docker('volume', 'create', volume)
    try:
        docker('run', '-d', '--pull', 'never', '--name', name, '--publish', '127.0.0.1::8080',
               '--mount', f'type=volume,source={volume},target=/data',
               '--mount', f'type=bind,source={frontend},target=/app/frontend-dist,readonly',
               '--read-only', '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=256m',
               '--security-opt', 'no-new-privileges:true', '-e', 'GENTACTIX_NATIVE_RUNTIME=0',
               '-e', 'GENTACTIX_LLM_BASE_URL=http://127.0.0.1:9/v1', '-e', 'GENTACTIX_LLM_API_KEY=', image_id)
        bound = docker('port', name, '8080/tcp').stdout.strip()
        assert re.fullmatch(r'127\.0\.0\.1:[0-9]+', bound)
        origin = 'http://' + bound

        def health():
            try:
                with urlopen(origin + '/api/health', timeout=2) as reply:
                    return json.load(reply)
            except OSError:
                return None

        status = wait_for(health, seconds=40)
        assert status['status'] == 'ok' and not status['runtime']['enabled'] and not status['harness_started']
        assert docker('exec', name, 'id', '-u').stdout.strip() == '10001'
        assert docker('inspect', '--format', '{{.HostConfig.ReadonlyRootfs}}', name).stdout.strip() == 'true'
        ids = [submit(origin, '/api/sessions/fixed-launch',
                      dict(launch_id=uuid4().hex, battle=BATTLE, source_version=VERSION))['session_id'] for _ in range(2)]
        assert len(set(ids)) == 2 and all(re.fullmatch(r'[a-f0-9]{12}', sid) for sid in ids)
        paths = [f'/data/sessions/{sid}.json' for sid in ids]
        before = docker('exec', name, 'sha256sum', *paths).stdout
        results = []
        for engine in engines:
            scope = dict(engine=engine, origin=origin, archives=ids)
            run = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs')), str(module), json.dumps(scope)],
                                 env=env, capture_output=True, text=True, timeout=110)
            log = out / (engine + '.log')
            log.write_text(run.stdout + run.stderr, encoding='utf-8')
            if run.returncode:
                raise RuntimeError(f'{engine} two-tab resume failed, see {log}')
            results.append(json.loads(run.stdout))
        assert before == docker('exec', name, 'sha256sum', *paths).stdout and not health()['harness_started']
    finally:
        docker('stop', '--time', '20', name, check=False)
        state = docker('inspect', '--format', '{{.State.ExitCode}}', name, check=False).stdout.strip()
        log = docker('logs', name, check=False)
        (out / 'container.log').write_text(log.stdout + log.stderr, encoding='utf-8')
        docker('rm', '-f', name, check=False)
        docker('volume', 'rm', volume)
    assert state == '0'
    receipt = dict(imageId=image_id, realGateway=True, readOnlyRoot=True, uid=10001, checksumUnchanged=True,
                   containerExitCode=0, runs=results)
    (out / 'result.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--image-id-file', type=Path, required=True)
    parser.add_argument('--frontend', type=Path, required=True)
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--browser-cache', type=Path)
    args = parser.parse_args()
    verify(args.out.resolve(), args.image_id_file.read_text(encoding='utf-8').strip(), args.frontend.resolve(),
           args.engines, args.browser_cache.resolve() if args.browser_cache else None)
