"""Measure optional log creation with an empty one-second timer and no entities.

Defaults to the launcher ``auto`` selection (native Linux when installed); pass
``--engine wine`` to keep exercising the Wine fallback path.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend import afsim_world
from tools.afsim import launch


def check(out, engine='auto'):
    if sys.platform != 'linux':
        raise RuntimeError('This offline smoke test needs Linux')
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    paths = launch.layout(engine=engine)
    mode = paths['mode']
    runtime_kind = paths['runtime_kind']
    with TemporaryDirectory(prefix='empty-clock-') as folder:
        # The executable/runtime and libraries are shared with the installation.
        # Wine settings (when used) and all command output belong to this test.
        root = Path(folder)
        paths.update(local=root, prefix=root/'prefix', state=root/'state', workspace=root/'workspace')
        launch.prepare_runtime(paths)
        if runtime_kind == 'linux' and paths['prefix'].exists():
            raise RuntimeError('Native preparation must not create a Wine prefix')
        if not launch.status(paths)['available']:
            raise RuntimeError('Local runtime is unavailable')
        for tag, setting in [('default',None), ('diagnostic','1'), ('off','0')]:
            work = out/tag
            work.mkdir()
            with patch.dict(os.environ, {}):
                os.environ.pop('GENTACTIX_AFSIM_EVENT_LOG',None)
                if setting is not None:
                    os.environ['GENTACTIX_AFSIM_EVENT_LOG'] = setting
                scene = afsim_world.compile_scene({}, [], 1)
            if scene['entities'] or scene['excluded'] or 'platform' in scene['script'].lower():
                raise RuntimeError('The fixture must be an empty clock')
            source = work/'clock.afsim'
            source.write_text(scene['script'],encoding='ascii')
            proc = subprocess.run(launch.mission_command(paths,['-es','-sm',source.name]),cwd=work,
                                  env=launch.execution_env(paths),capture_output=True,timeout=45)
            (work/'stdout.txt').write_bytes(proc.stdout)
            (work/'stderr.txt').write_bytes(proc.stderr)
            events = work/'events.evt'
            summary = {'mode':tag,'engine':mode,'runtime_kind':runtime_kind,
                       'exit_code':proc.returncode,'entities':len(scene['entities']),
                       'clock':proc.stdout.count(b'GTXCLOCK|1')==1,
                       'complete':b'Simulation complete' in proc.stdout,
                       'version29':b'WSF Version: 2.9.' in proc.stdout,
                       'compiler_native':b'Compiler: lnx_' in proc.stdout,
                       'normal_log':(work/'mission.log').is_file(),'extra_log':events.is_file(),
                       'extra_bytes':events.stat().st_size if events.is_file() else 0}
            summary['passed'] = (not proc.returncode and summary['clock'] and summary['complete']
                and summary['version29'] and summary['normal_log'] and summary['extra_log']==(setting=='1'))
            print(summary,flush=True)
            results.append(summary)
        # Let the private Wine prefix finish flushing before its temporary directory disappears.
        if runtime_kind != 'linux':
            subprocess.run([str(paths['wine'].with_name('wineserver')), '-w'], env=launch.execution_env(paths),
                           timeout=35, check=True)
    status = dict(passed=all(r['passed'] for r in results), engine=mode,
                  runtime_kind=runtime_kind, results=results)
    (out/'result.json').write_text(json.dumps(status,indent=2)+'\n')
    return status['passed']


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--engine',choices=('auto','native','linux','windows','wine'),default='auto')
    args = parser.parse_args()
    raise SystemExit(0 if check(args.out, args.engine) else 1)
