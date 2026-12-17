"""Exercise the three Linux launcher entry points through the Wine fallback.

The probe creates an isolated project containing only the legacy win64 runtime
placeholders, so ``auto`` must fall back to the project-local Wine wrapper.
The wrapper itself is replaced by a harmless Python sleep process.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from tools.afsim import launch

ROOT = Path(__file__).resolve().parents[2]


def run_probe(directory, tag, timeout, delay, expected, explicit=None):
    with TemporaryDirectory(dir=directory) as tmp:
        project = Path(tmp).resolve()
        env = {**os.environ, 'GENTACTIX_PROJECT_ROOT':str(project), 'QA_SLEEP':str(delay),
               'GENTACTIX_AFSIM_TIMEOUT_SECONDS':timeout}
        for name in ('GENTACTIX_AFSIM_ROOT','GENTACTIX_AFSIM_ENGINE','GENTACTIX_AFSIM_RUNTIME_ROOT'):
            env.pop(name,None)
        # Ignore any engine/runtime selection inherited by this QA process.
        paths = launch.layout(project, source={})
        if paths['mode']!='wine-cli' or paths['runtime_kind']!='windows':
            raise RuntimeError('Fixture must exercise the Wine fallback path')
        # No infrastructure, scene data or private runtime is used.  Code assets
        # (the upstream MCP transport) may live outside the temporary data root.
        if any(not paths[name].is_relative_to(project) for name in ('wine','prefix','mission')):
            raise RuntimeError('Fixture must be isolated')
        placeholders = [paths['mission'], paths['prefix']/'drive_c/windows/system32/zlib1.dll']
        if paths['mcp'].is_relative_to(project):
            placeholders.append(paths['mcp'])
        for placeholder in placeholders:
            placeholder.parent.mkdir(parents=True,exist_ok=True)
            placeholder.touch()
        paths['wine'].parent.mkdir(parents=True,exist_ok=True)
        paths['wine'].write_text('#!'+sys.executable+'\n'+
            'import os,time\nprint("SLEEP_START",flush=True)\ntime.sleep(float(os.environ["QA_SLEEP"]))\nprint("SLEEP_END")\n')
        paths['wine'].chmod(0o700)
        stub = project/'empty.txt'
        stub.touch()
        entries = {'linux':[str(ROOT/'tools/afsim/mission_proxy.py')],
                   'desktop':['-m','tools.desktop_backend','--afsim-mission-proxy'],
                   'cli':['-m','tools.afsim.launch','--run',str(stub)]}
        args = entries[tag] + (['--timeout',str(explicit)] if explicit is not None else [])
        start = time.monotonic()
        result = subprocess.run([sys.executable,*args],cwd=ROOT,env=env,capture_output=True,
                                timeout=delay+15,text=True)
        elapsed = round(time.monotonic()-start,3)
        started = 'SLEEP_START' in result.stdout
        ended = 'SLEEP_END' in result.stdout
        good = (result.returncode==expected and started==(expected!=2) and ended==(expected==0))
        if expected==124:
            good = good and '超时' in result.stderr
        if expected==2:
            good = good and 'GENTACTIX_AFSIM_TIMEOUT_SECONDS' in result.stderr and 'Traceback' not in result.stderr
        if expected==0:
            good = good and elapsed>=delay
        return dict(entry=tag, seconds=elapsed, configured=timeout, explicit=explicit, expected=expected,
                    observed=result.returncode, started=started, finished=ended, passed=good,
                    mode=paths['mode'], runtime_kind=paths['runtime_kind'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--long',action='store_true')
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    if sys.platform != 'linux':
        raise RuntimeError('This test expects Linux')
    with TemporaryDirectory() as directory, ThreadPoolExecutor(max_workers=3) as pool:
        cases = []
        for entry in ('linux','desktop','cli'):
            if args.long:
                cases.append((entry,'135',122,0))
            else:
                cases.extend([(entry,'0.4',1.5,124), (entry,'3',0.03,0), (entry,'NaN',0.01,2)])
        if not args.long:
            cases.extend([('cli','0.15',0.4,0,3),('cli','3',1.5,124,0.4)])
        jobs = [pool.submit(run_probe,directory,*case) for case in cases]
        rows = [job.result() for job in jobs]
    status = {'passed':all(row['passed'] for row in rows),'results':rows}
    (args.out/'result.json').write_text(json.dumps(status,indent=2)+'\n')
    for row in rows:
        print(row,flush=True)
    return 0 if status['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
