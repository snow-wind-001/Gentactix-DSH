"""Reopen previously terminated campus shuttle jobs through a fresh DSH process.

Works for both native-linux and explicit Wine fallback records; every source
case and the reopened run must use the engine selected by launch.layout().
"""
import argparse
import ipaddress
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from tools.afsim import launch
from tools.qa.campus_shuttle import expected_runtime, require, run_case


def check(out, *, local_model=False):
    from backend import harness_engine as h
    paths = launch.layout()
    runtime = expected_runtime(paths)
    require(out.is_relative_to(launch.PROJECT/'.cache/qa') and paths['local']==out/'afsim'
            and Path(h.DSH_HOME)==out/'dsh-home' and Path(h.DSH_WORKSPACE)==out/'dsh-workspace',
            'requires private QA environment')
    cases = json.loads((out/'lifecycle/result.json').read_text())['cases']
    cases += json.loads((out/'long/result.json').read_text())['cases']
    states = paths['state']/'mcp/processes'
    jobs = paths['workspace']/'jobs'
    listing = set(jobs.iterdir()), set(states.glob('*.json'))
    require(len(cases)==6 and len({case['process_id'] for case in cases})==6,'invalid source records')
    require(all(case.get('engine')==runtime['mode'] and case.get('runtime_kind')==runtime['kind']
                for case in cases), 'source records were produced by a different AFSIM engine')
    results = []
    dest = out/'readback'
    dest.mkdir()
    try:
        h.enable_afsim_runtime()
        h.get_harness()
        for case in cases:
            process_id = case['process_id']
            require((states/(process_id+'.json')).resolve().parent == states.resolve(), 'unexpected record')
            require((jobs/case['job']).resolve().parent == jobs.resolve(),'unexpected job')
            final = jobs/case['job']/'result.json'
            before = final.read_bytes() if final.exists() else None
            dispatches = []
            for _ in range(2):
                response = h.afsim_call('run_mission',{'action':'status','process_id':process_id})
                row = response['payload']
                require(row['process_id']==process_id and row['status']==case['terminal']
                        and row.get('returncode')==case['observed_returncode'],'stale receipt')
                dispatches.append(response['dispatch_id'])
            require((final.read_bytes() if final.exists() else None)==before and
                    bool(before)==(case['terminal']=='completed'),'result changed on reopen')
            require(len(set(dispatches))==2,'request replayed')
            results.append(dict(name=case['name'], process_id=process_id, terminal=case['terminal'],
                                dispatch_ids=dispatches, engine=runtime['mode'],
                                runtime_kind=runtime['kind'], passed=True))
        require(listing==(set(jobs.iterdir()),set(states.glob('*.json'))),'read created an extra job')
        (dest/'result.json').write_text(json.dumps(dict(passed=True,engine=runtime['mode'],
            runtime_kind=runtime['kind'],cases=results),indent=2)+'\n')
        print('Rechecked six job records twice each',flush=True)
        if local_model:
            host = urlsplit(h.LLM_BASE_URL).hostname
            require(ipaddress.ip_address(host).is_private and h.LLM_MODEL.startswith('qwen3.8-flash-next'),
                    'only the designated private Qwen service is allowed for this QA check')
            prompt = '连接测试。不要调用工具，只回复JSON {"status":"ok"}。'
            started = time.monotonic()
            reply = h._run_brain(prompt,None,role='connection-test')
            preflight_ms = round((time.monotonic()-started)*1000, 1)
            require(h.parse_json_object(reply.final_response)=={'status':'ok'},'model preflight failed')
            def summary(result):
                events = [e for e in (getattr(result, 'events', None) or []) if isinstance(e, dict)]
                usages = [e['data']['usage'] for e in events
                          if e.get('type') == 'assistant/message' and isinstance(e.get('data'), dict)
                          and isinstance(e['data'].get('usage'), dict)]
                tools = [e.get('type') for e in events if isinstance(e.get('type'), str)
                         and 'tool' in e['type']]
                return {'finish_reason': getattr(result, 'finish_reason', None),
                        'usage': usages, 'tool_event_types': tools,
                        'event_count': len(events),
                        'session_id': getattr(result, 'session_id', None)}
            case = run_case(dest,'model_check')
            prompt = ('校车采样数据每一行是[时刻秒,纬度,经度]。提取所有记录的时刻秒和总条数。'
                      '只返回JSON对象，键 times 为时间列表，count 为条数。数据如下。')
            started = time.monotonic()
            readback_result = h._run_brain(prompt+json.dumps(case['samples']), None, role='connection-test')
            readback_ms = round((time.monotonic()-started)*1000, 1)
            value = h.parse_json_object(readback_result.final_response)
            require(value=={'times':[5,10,15,20,25,30],'count':6},'missing model readback')
            from backend import runtime_bridge
            bridge = runtime_bridge.control('/afsim/status')
            require(bridge.get('connected') and bridge.get('transport') == 'dsh-native-mcp',
                    'DSH AFSIM MCP tools are not connected')
            report = dict(passed=True,model=h.LLM_MODEL,preflight=True,
                          engine=runtime['mode'],runtime_kind=runtime['kind'],
                          compiler=case.get('compiler'),built=case.get('built'),
                          preflight_ms=preflight_ms,readback_ms=readback_ms,
                          preflight_result=summary(reply),
                          readback_result=summary(readback_result),
                          dsh_afsim_tools=bridge['tools'],
                          cases=[case],readback=value)
            (dest/'model.json').write_text(json.dumps(report,indent=2)+'\n')
            print('Model readback matched six samples')
    finally:
        h.close_harness()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--local-model',action='store_true')
    args = parser.parse_args()
    check(args.out.resolve(),local_model=args.local_model)
