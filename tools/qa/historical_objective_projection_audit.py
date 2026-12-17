"""Compare the read-only objective API against every sealed archive and registered window."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from unittest.mock import patch

from gentactix import campaign_windows, historical_initial as hi, historical_operations as ho, history_replay
from tools.pin_historical_objectives import check_registry


ROUTE = '/api/history-archives/comparison'


def check_projection(result, battle, bound, latest, pins, *, window=None):
    """Build expected public rows from each definition and its own validated registry entry."""
    before = {row['id']: row for row in bound['phases']}
    after = {row['id']: row for row in latest['phases']}
    prefix = f"{battle}/{bound['version']}" + (f"/{window['id']}/{window['version']}" if window else '')
    if (not isinstance(result, dict) or result.get('battle') != battle or result.get('bound_version') != bound['version']
            or result.get('latest_readable_version') != latest['version']
            or result.get('unreadable_newer_versions') != [] or result.get('readonly') is not True
            or result.get('objective_binding_validation') != {'bound': 'valid', 'latest': 'valid'}):
        raise ValueError(f'{prefix} 版本、只读状态或目标登记校验不符')
    if {'objective_guidance', 'guidance', 'objectives'} & result.keys():
        raise ValueError(f'{prefix} 只读对照不应返回目标正文')

    if window is None:
        if 'window_scope' in result:
            raise ValueError(f'{prefix} 纯档案对照不应绑定窗口')
        actual = result.get('archive_objective_records')
        ids = [key for key in dict.fromkeys([*before, *after])
               if any(key in phase_map and not phase_map[key].get('archive_only')
                      for phase_map in (before, after))]
    else:
        scope = result.get('window_scope', {})
        if (not isinstance(scope, dict) or scope.get('window_id') != window['id']
                or scope.get('window_version') != window['version']
                or 'archive_objective_records' in result or {'objective_guidance', 'guidance', 'objectives'} & scope.keys()):
            raise ValueError(f'{prefix} 窗口版本或返回范围不符')
        actual, ids = scope.get('objective_records'), window['phase_ids']

    expected = []
    for key in ids:
        old_phase, new_phase = before.get(key), after.get(key)
        row = {'phase_id': key}
        if window is None:
            row['label'] = (old_phase or new_phase)['label']
            if old_phase and new_phase and old_phase['label'] != new_phase['label']:
                row.update(bound_label=old_phase['label'], latest_label=new_phase['label'])
        for side, phase, version in (('bound', old_phase, bound['version']),
                                     ('latest', new_phase, latest['version'])):
            record = pins[version]['phases'].get(key)
            if phase is None:
                row[side] = 'phase_missing'
            elif record is None:
                row[side] = 'not_registered'
            elif 'unavailable_reason' in record:
                row[side] = 'explicit_unavailable'
                row[f'{side}_reason'] = record['unavailable_reason']
            else:
                row[side] = 'registered'
        expected.append(row)
    if not isinstance(actual, list):
        raise ValueError(f'{prefix} 缺少目标登记公开列表')
    if actual != expected:
        mismatch = next((row['phase_id'] for row, match in zip(expected, actual) if row != match), '')
        raise ValueError(f'{prefix} 目标公开状态、顺序、出处缺载说明或返回字段不符 {mismatch}'.rstrip())
    return expected


def run():
    from backend import afsim_history, main, session_store
    from fastapi.testclient import TestClient

    raw = json.loads(ho.OBJECTIVE_BINDINGS_PATH.read_bytes())
    edition_count = check_registry(raw)
    bindings = ho.objective_profiles(raw)
    seals = history_replay._read_frozen_registry()['profiles']
    catalog = {row['profile_id']: row['battle'] for row in hi.catalog() if row['status'] == 'profiled'}
    if set(seals) != set(catalog) or any(set(versions) != set(bindings[profile])
                                        for profile, versions in seals.items()):
        raise ValueError('封存档案版本与目标登记不一致')
    archive_cases, window_cases, wrong_binding = [], [], 0
    before_sessions = dict(main._SESSIONS)
    with (closing(TestClient(main.app)) as client,
          patch.object(session_store, 'load_all', side_effect=AssertionError('读取了已有对局')) as load,
          patch.object(session_store, 'save', side_effect=AssertionError('写入了已有对局')) as save,
          patch.object(main.harness_engine, 'ask_xuanji', side_effect=AssertionError('调用了模型')) as dsh,
          patch.object(afsim_history, 'execute', side_effect=AssertionError('调用了仿真器')) as afsim):
        for profile, battle in catalog.items():
            versions = sorted(seals[profile], key=hi.version_sort_key)
            latest = hi.definition(battle, versions[-1])
            for version in versions:
                bound = latest if version == versions[-1] else hi.definition(battle, version)
                args = {'battle': battle, 'bound_version': version}
                response = client.get(ROUTE, params=args)
                if response.status_code != 200:
                    raise ValueError(f'{profile}/{version} 档案对照返回 {response.status_code}')
                rows = check_projection(response.json(), battle, bound, latest, bindings[profile])
                archive_cases.append({'profile_id': profile, 'bound_version': version,
                                      'latest_version': latest['version'], 'records': rows})
            for item in campaign_windows.catalog(battle):
                window = campaign_windows.pin(item['id'], item['version'])['definition']
                version = window['historical_initial']['version']
                bound = hi.definition(battle, version)
                args = {'battle': battle, 'bound_version': version,
                        'window_id': window['id'], 'window_version': window['version']}
                response = client.get(ROUTE, params=args)
                if response.status_code != 200:
                    raise ValueError(f"{window['id']}/{window['version']} 窗口对照返回 {response.status_code}")
                rows = check_projection(response.json(), battle, bound, latest, bindings[profile], window=window)
                window_cases.append({**args, 'latest_version': latest['version'], 'records': rows})
                other = next((v for v in reversed(versions) if v != version), None)
                if other is not None:
                    rejected = client.get(ROUTE, params={**args, 'bound_version': other})
                    if rejected.status_code != 409 or set(rejected.json()) != {'detail'}:
                        raise ValueError(f"{window['id']}/{window['version']} 未拒绝错绑档案 {other}")
                    wrong_binding += 1
        for guard in (load, save, dsh, afsim):
            guard.assert_not_called()
    window_addresses = {(path.parent.name, path.stem) for path in campaign_windows.DATA_ROOT.glob('*/*.json')}
    checked = {(row['window_id'], row['window_version']) for row in window_cases}
    if checked != window_addresses or len(checked) != len(window_cases):
        raise ValueError('未逐一覆盖登记目录中的窗口版本')
    if main._SESSIONS != before_sessions or len(archive_cases) != edition_count:
        raise ValueError('审计改变了会话内容或未覆盖全部档案版本')
    totals = Counter(row[side] for case in [*archive_cases, *window_cases]
                     for row in case['records'] for side in ('bound', 'latest'))
    return {'summary': {'profiles': len(catalog), 'editions': edition_count, 'windows': len(window_cases),
                        'wrong_bindings_rejected': wrong_binding, 'projected_phase_statuses': sum(totals.values()),
                        'by_status': dict(totals), 'saved_session_reads': 0, 'saved_session_writes': 0,
                        'dsh_calls': 0, 'afsim_calls': 0}, 'archives': archive_cases, 'windows': window_cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run()
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result['summary'], ensure_ascii=False))


if __name__ == '__main__':
    main()
