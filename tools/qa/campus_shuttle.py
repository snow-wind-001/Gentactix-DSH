"""Linux-only DSH/MCP acceptance probe for a fixed civilian campus shuttle.

Requires a private QA runtime directory. Native Linux (default when available)
and explicit Wine fallback are both supported; the selected engine is asserted
from ``tools.afsim.launch.layout()``. No application sessions or user routes are
read. Process suspension is an OS test, not an application pause.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import time

from tools.afsim import launch


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def expected_runtime(paths=None):
    """Describe the runtime selected by launch.layout() for positive assertions."""
    paths = paths or launch.layout()
    kind, mode = paths.get('runtime_kind'), paths.get('mode')
    if (kind, mode) == ('linux', 'native-linux'):
        return {'kind': kind, 'mode': mode, 'binary': str(paths['mission']),
                'compiler': 'lnx_', 'wine': False,
                'exe': str(Path(paths['mission']).resolve())}
    if (kind, mode) == ('windows', 'wine-cli'):
        return {'kind': kind, 'mode': mode, 'binary': 'mission.exe',
                'compiler': 'win_', 'wine': True,
                # Wine rewrites the child argv to mission.exe and /proc/pid/exe
                # points at the project-local wine64 loader.
                'exe': str((paths['compat'] / 'usr/lib/wine/wine64').resolve())}
    raise RuntimeError(f'不支持的AFSIM运行模式：{kind} / {mode}')


def verify_process(runtime, proc, job, source):
    """Refuse to signal any process that is not this job's selected AFSIM engine."""
    require((proc / 'cwd').resolve() == job.resolve(), 'refusing to interrupt unrelated process')
    cmdline = (proc / 'cmdline').read_bytes()
    if runtime['wine']:
        require(runtime['binary'].encode() in cmdline, 'refusing to interrupt unrelated process')
        exe = proc / 'exe'
        require(exe.exists() and exe.resolve() == Path(runtime['exe']),
                'child is not the selected Wine compatibility loader')
    else:
        # Native Linux: the direct child is the ELF mission binary, never wine.
        require(runtime['binary'].encode() in cmdline and b'mission.exe' not in cmdline
                and b'wine' not in cmdline.lower(), 'refusing to interrupt unrelated process')
        exe = proc / 'exe'
        require(exe.exists() and exe.resolve() == Path(runtime['exe']),
                'child is not the selected native mission binary')
    require((job / 'scene.afsim').read_text() == source, 'refusing to interrupt unrelated process')


def verify_output(runtime, text, complete, evidence=None):
    """Assert native/Wine startup markers and the evidence fields of a completed run."""
    require('WSF Version: 2.9' in text, 'missing WSF Version 2.9 marker')
    require(f"Compiler: {runtime['compiler']}" in text,
            'unexpected AFSIM compiler marker: expected ' + runtime['compiler'])
    if complete:
        require('Simulation complete' in text, 'missing simulation completion marker')
    if evidence is not None:
        require(evidence.get('engine') == runtime['mode'] and evidence.get('runtime_mode') == runtime['mode']
                and evidence.get('runtime_kind') == runtime['kind'], 'engine evidence mismatch')
        require(evidence.get('version', '').startswith('2.9.0'), 'unexpected WSF version evidence')
        require(evidence.get('compiler', '').startswith(runtime['compiler']),
                'unexpected compiler evidence')


def scene():
    script = """end_time 30.01 sec
log_file mission.log
platform_type bus_type WSF_PLATFORM
 mover WSF_GROUND_MOVER
  update_interval 0.000004 sec
  at_end_of_path stop
 end_mover
end_platform_type
platform bus bus_type
 route
  position 0n 0e
  speed 1 m/s
  position 0n 0.001e
  time_to_point 10 sec
  position 0n 0.002e
  time_to_point 10 sec
  position 0n 0.003e
  time_to_point 10 sec
 end_route
"""
    for second in range(5,31,5):
        script += f""" execute at_time {second} sec absolute
  writeln("CAMPUS|", TIME_NOW, "|", PLATFORM.Latitude(), "|", PLATFORM.Longitude());
 end_execute
"""
    script += """ execute at_time 30 sec absolute
  writeln("GTXPOS|bus|0|", (int)(PLATFORM.Latitude()*100000000), "|0|", (int)(PLATFORM.Longitude()*100000000));
 end_execute
end_platform
execute at_time 30 sec absolute
 writeln("GTXCLOCK|", TIME_NOW);
end_execute
"""
    return dict(script=script, scope='campus_bus_only', seconds=30, excluded=[],
                entities={'bus':{'target':{'lat':0,'lng':0.003}}})


def samples(text, complete):
    points = []
    for line in text.splitlines():
        if line.startswith('CAMPUS|'):
            _, t, lat, lng = line.split('|')
            point = [float(t),float(lat),float(lng)]
            step = 5*(1+len(points))
            require(point[0] == step and abs(point[1]) < .000001 and abs(point[2]-step/10000) < .00001,
                    'invalid shuttle sample')
            points.append(point)
    require(len(points) == 6 if complete else 2 <= len(points) < 6, 'unexpected sample count')
    for tag in ('Simulation complete','GTXPOS|bus|','GTXCLOCK|30'):
        require(text.count(tag) == int(complete), 'wrong completion markers')
    return points


def run_case(out, mode, seconds=1):
    from backend import afsim_world, harness_engine as h
    paths = launch.layout()
    runtime = expected_runtime(paths)
    records = paths['state']/'mcp/processes'
    prior = set(records.glob('*.json'))
    jobs = paths['workspace']/'jobs'
    before = set(jobs.iterdir()) if jobs.exists() else set()
    result = {'name':mode, 'engine':runtime['mode'], 'runtime_kind':runtime['kind']}
    start = time.monotonic()
    observed = False

    def control():
        nonlocal observed
        if observed or mode not in ('pause','stop','crash'):
            return False
        pending = list(set(records.glob('*.json'))-prior)
        if not pending:
            return False
        require(len(pending) == 1, 'expected private DSH process')
        try:
            record = json.loads(pending[0].read_text())
        except ValueError:
            return False
        log = Path(record['stdout_path'])
        require(log.resolve().parent == records.resolve(), 'not an isolated log')
        data = log.read_bytes()
        if b'CAMPUS|10|' not in data:
            return False
        require(b'GTXCLOCK' not in data, 'no window for interruption')
        observed = True
        proxy = record['pid']
        children = Path(f'/proc/{proxy}/task/{proxy}/children')
        child, = map(int, children.read_text().split())
        proc = Path(f'/proc/{child}')
        job, = set(jobs.iterdir())-before
        verify_process(runtime, proc, job, scene()['script'])
        result['child_pid'] = child
        result['child_cmdline'] = (proc/'cmdline').read_bytes().decode('utf-8', 'replace').split('\0')[:-1]
        if mode == 'stop':
            return True
        if mode == 'crash':
            os.kill(child,signal.SIGKILL)
            return False
        at = time.monotonic()
        os.kill(child,signal.SIGSTOP)
        try:
            time.sleep(.1)
            require((proc/'stat').read_text().split(') ')[1][0] == 'T','pause not observed')
            paused = log.read_bytes()
            time.sleep(seconds)
            require(log.read_bytes()==paused and (proc/'stat').read_text().split(') ')[1][0]=='T',
                    'progress while suspended')
        finally:
            if proc.exists() and str(child) in children.read_text().split():
                os.kill(child,signal.SIGCONT)
        result['paused_seconds'] = round(time.monotonic()-at,3)
        return False

    complete = mode not in ('stop','crash')
    evidence = None
    try:
        positions, evidence = afsim_world.run_scene({},scene(),cancel_check=control)
    except RuntimeError as exc:
        if complete or not observed or ('取消' if mode=='stop' else '运行失败') not in str(exc):
            raise
    else:
        require(complete and evidence['transport']=='dsh-native-mcp' and evidence['returncode']==0
                and len(set(evidence['dispatch_ids']))==2, 'unexpected DSH outcome')
        result.update(positions=positions,dispatch_ids=evidence['dispatch_ids'],version=evidence['version'],
                      timeout=evidence['timeout_seconds'],engine=runtime['mode'],
                      runtime_kind=runtime['kind'],compiler=evidence.get('compiler'),
                      built=evidence.get('built'),version_evidence=evidence.get('version'))
    require(observed == (mode in ('pause','stop','crash')), 'missing interruption')
    path, = set(records.glob('*.json'))-prior
    record = json.loads(path.read_text())
    job, = set(jobs.iterdir())-before
    text = Path(record['stdout_path']).read_text()
    verify_output(runtime, text, complete, evidence)
    if not result.get('compiler'):
        marker = text.partition('Compiler:')[2].splitlines()
        if marker:
            result['compiler'] = marker[0].strip()
    require(record['status']=={'stop':'stopped','crash':'failed'}.get(mode,'completed')
            and (job/'result.json').is_file() == complete and not (job/'events.evt').exists(),
            'incorrect terminal state or artifact')
    if observed:
        require(not Path(f"/proc/{result['child_pid']}").exists(),'leaked mission process')
    result.update(process_id=path.stem,job=job.name,terminal=record['status'],
                  observed_returncode=record.get('returncode'),samples=samples(text,complete),
                  stdout_path=str(Path(record['stdout_path']).resolve()),
                  elapsed=round(time.monotonic()-start,3),passed=True)
    (out/(mode+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    print(mode,record['status'],result['elapsed'],flush=True)
    return result


def check(out, long_pause=False):
    out = out.resolve()
    paths = launch.layout()
    runtime = expected_runtime(paths)
    require(paths['local']==out/'afsim' and out.is_relative_to(launch.PROJECT/'.cache/qa')
            and os.environ.get('GENTACTIX_DSH_HOME')==str(out/'dsh-home')
            and os.environ.get('GENTACTIX_DSH_WORKSPACE')==str(out/'dsh-workspace'),
            'requires private QA runtime and DSH directories')
    if runtime['wine']:
        require(paths['prefix'].is_dir() and Path(paths['wine']).is_file(),
                'Wine fallback requires a private prepared prefix')
    else:
        require(Path(paths['mission']).is_file() and os.access(paths['mission'], os.X_OK),
                'native AFSIM mission binary is not executable')
    dest = out/('long' if long_pause else 'lifecycle')
    dest.mkdir()
    os.environ['GENTACTIX_AFSIM_TIMEOUT_SECONDS'] = '180'
    from backend import harness_engine as h
    try:
        h.enable_afsim_runtime()
        h.get_harness()
        if long_pause:
            cases = [run_case(dest,'pause',122)]
        else:
            cases = [run_case(dest,mode) for mode in ('normal','pause','stop','crash')]
            h.close_harness()
            h.get_harness()
            cases.append(run_case(dest,'fresh_start'))
            require(cases[0]['samples']==cases[-1]['samples']==cases[1]['samples'],'changed observations')
            require(len(set(r['process_id'] for r in cases))==len(cases),'process identifier reused')
        report = dict(passed=True,transport='dsh-native-mcp',engine=runtime['mode'],
                      runtime_kind=runtime['kind'],runtime=str(paths['runtime']),
                      requested_engine=paths.get('engine'),cases=cases)
        (dest/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    finally:
        h.close_harness()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--long-pause',action='store_true')
    args = parser.parse_args()
    check(args.out,args.long_pause)
