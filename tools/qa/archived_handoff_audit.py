"""Compare literal stage-handoff evidence without opening or simulating a session."""
from collections import Counter
from datetime import datetime
import math
import re

from gentactix.missions import digest


_ACCOUNTS = {'personnel': dict, 'equipment': list, 'logistics': dict}
_TEAMS = ('red', 'blue')


def _dict(row, field):
    value = row.get(field)
    if not isinstance(value, dict):
        raise ValueError(f'交接档案缺少对象字段 {field}')
    return value


def _index(rows, key, field):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f'交接记录 {field} 须为对象列表')
    result = {}
    for row in rows:
        ident = key(row)
        parts = ident if isinstance(ident, tuple) else (ident,)
        if any(not isinstance(part, str) or not part.strip() for part in parts):
            raise ValueError(f'交接记录 {field} 缺少有效身份')
        if ident in result:
            raise ValueError(f'交接记录 {field} 存在重复身份')
        result[ident] = row
    return result


def _units(world):
    return {key: row for team in _TEAMS for key, row in _index(
        world.get(team + '_units'), lambda u: (team, u.get('calculation_unit_id', u.get('historical_unit_id'))),
        team + '_units').items()}


def _usable_account(value, key, kind):
    if not isinstance(value, kind):
        return False
    if key == 'personnel':
        return all(type(value.get(field)) is int and value[field] >= 0 for field in ('current', 'casualties'))
    if key == 'equipment':
        # An explicitly empty list is valid, but a blank row is not a record.
        return all(isinstance(item, dict) and bool(item) for item in value)
    if key == 'logistics':
        return any(type(amount) is int or (type(amount) is float and math.isfinite(amount))
                   for amount in value.values())
    return True


def _compare_account(a, b, key, kind, *, label, verified, differences, unverified):
    if not all(_usable_account(row.get(key), key, kind) for row in (a, b)):
        unverified[label] += 1
    elif digest(a[key]) != digest(b[key]):
        differences[label] += 1
    else:
        verified[key] += 1


def _archive_binding(facts):
    """Read the address embedded in the checkpoint, never from the live catalogue."""
    profile, version, checksum = (facts.get(key) for key in ('profile_id', 'version', 'definition_hash'))
    definition = facts.get('definition')
    if not all(isinstance(value, str) and value.strip() for value in (profile, version, checksum)) or definition is None:
        return None
    if (not isinstance(definition, dict) or digest(definition) != checksum
            or definition.get('id') != profile or definition.get('version') != version):
        raise ValueError('交接档案定义摘要或版本与检查点登记不一致')
    phases = definition.get('phases')
    if not isinstance(phases, list) or sum(isinstance(phase, dict) and phase.get('id') == facts['phase_id']
                                           for phase in phases) != 1:
        raise ValueError('交接档案定义内缺少唯一的已登记阶段')
    return profile, version, checksum, facts['phase_id']


def _archive_relation(before, after):
    left, right = (_archive_binding(_dict(world, 'historical_initial')) for world in (before, after))
    if left is None or right is None:
        return 'unverified_archive_binding'
    if left[0] != right[0]:
        return 'different_archive_profile'
    if left[1] != right[1]:
        return 'different_archive_edition'
    if left[2] != right[2]:
        raise ValueError('同一档案编号和版本的两份档案定义摘要不一致')
    return 'same_archive_phase' if left[3] == right[3] else 'different_phases_same_edition'


def _clock(world):
    date = world.get('current_time')
    if not isinstance(date, str) or not re.match(r'^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}', date):
        raise ValueError('交接档案的时钟未登记或格式无效')
    return datetime.fromisoformat(date.removesuffix('Z') + '+00:00' if date.endswith('Z') else date)


def compare_handoff(source, target):
    """Verify recorded lineage and compare stored accounts by side and identity.

    A match does not validate historical data, commands, tasks, or whether the
    checkpoints can be imported. Nothing from the report is applied to a save.
    """
    old, new = _dict(source, 'war_state'), _dict(target, 'war_state')
    origin = _dict(target, 'branch_origin')
    report = _dict(new, 'phase_handoff')
    binding = _dict(_dict(target, 'historical_definition'), 'phase_continuation')
    basis, source_hash = binding.get('version'), digest(old)
    if (not isinstance(basis, str) or not re.fullmatch(r'historical-phase-continuity-[1-9]\d*', basis)
            or basis != origin.get('basis') or basis != report.get('version')
            or any(container.get(key) != source_hash for container, key in (
                (origin, 'world_version'), (binding, 'source_hash'), (report, 'source_hash')))
            or digest(_dict(binding, 'source')) != source_hash
            or not isinstance(source.get('id'), str) or not source['id']
            or not isinstance(target.get('id'), str) or not target['id'] or source['id'] == target['id']
            or origin.get('session_id') != source['id']
            or type(source.get('turn_count')) is not int or type(origin.get('turn')) is not int
            or source['turn_count'] != origin['turn'] or source['turn_count'] < 0):
        raise ValueError('父局身份、回合或冻结前态摘要与交接登记不一致')
    mission = _dict(old, 'mission')
    if (mission.get('status') != 'completed' or type(mission.get('turn')) is not int
            or mission['turn'] != source['turn_count']):
        raise ValueError('父局不是同回合的已结算检查点')
    target_turn = _dict(new, 'mission').get('turn')
    if (type(target.get('turn_count')) is not int or type(target_turn) is not int
            or target['turn_count'] != 0 or target_turn != 0 or target.get('trajectory') != []):
        raise ValueError('子局不是尚未推进的起始检查点')
    if _clock(old) != _clock(new):
        raise ValueError('父局结算与子局开局的已存时间不相接')
    for world, field in ((old, 'from_phase'), (new, 'to_phase')):
        phase = _dict(world, 'historical_initial').get('phase_id')
        if not isinstance(phase, str) or not phase or report.get(field) != phase:
            raise ValueError('交接登记的阶段不匹配对应检查点')
    archive_relation = _archive_relation(old, new)

    left, right = _units(old), _units(new)
    by_type = {key: _index(report.get(key), lambda u: (u.get('team'), u.get('id')), key)
               for key in ('carried', 'entered', 'exited')}
    expected = {'carried': left.keys() & right.keys(), 'exited': left.keys() - right.keys(),
                'entered': right.keys() - left.keys()}
    for key, known in expected.items():
        if by_type[key].keys() != known:
            raise ValueError(f'交接登记 {key} 与两份检查点的单位范围不一致')
    if not expected['carried']:
        raise ValueError('两个检查点未保存共同身份，没有可核对的续接单位账目')

    differences, unverified, carried_totals, exited_totals = Counter(), Counter(), Counter(), Counter()
    for ident, row in by_type['carried'].items():
        archive_id = left[ident].get('historical_unit_id')
        if not isinstance(archive_id, str) or not archive_id.strip() or right[ident].get('historical_unit_id') != archive_id:
            raise ValueError('续接双方的计算身份相同，但档案身份缺载或不一致')
        for field, kind in _ACCOUNTS.items():
            _compare_account(left[ident], right[ident], field, kind, label=field, verified=carried_totals,
                             differences=differences, unverified=unverified)
        personnel = right[ident].get('personnel')
        if not all(_usable_account(value, 'personnel', dict) for value in (personnel, row)):
            unverified['personnel_summary'] += 1
        elif any(row[k] != personnel[k] for k in ('current', 'casualties')):
            differences['personnel_summary'] += 1
    for ident, row in by_type['exited'].items():
        for field, kind in _ACCOUNTS.items():
            _compare_account(left[ident], row, field, kind, label='exited_' + field, verified=exited_totals,
                             differences=differences, unverified=unverified)

    before, after = [_index(w.get('supply_nodes'), lambda n: n.get('id'), 'supply_nodes') for w in (old, new)]
    supply_nodes = sum(ident in before and ident in after and digest(before[ident]) == digest(after[ident])
                       for ident in before.keys() | after.keys())
    unequal_nodes = len(before.keys() | after.keys()) - supply_nodes
    if unequal_nodes:
        differences['supply_nodes'] = unequal_nodes
    depot_totals = Counter()
    _compare_account(_dict(old, 'combined_arms'), _dict(new, 'combined_arms'), 'depots', dict,
                     label='depots', verified=depot_totals, differences=differences, unverified=unverified)
    return {'scope': 'archived_handoff_accounts_only',
            'status': 'differences_found' if differences else 'unverified_records' if unverified else 'records_match',
            'source_turn': source['turn_count'], 'target_turn': target['turn_count'],
            'distinct_archive_phase_ids': report['from_phase'] != report['to_phase'],
            'archive_relation': archive_relation,
            'carried_units': len(expected['carried']), 'entered_units_not_compared': len(expected['entered']),
            'exited_units': len(expected['exited']),
            'carried_accounts': {field: carried_totals[field] for field in _ACCOUNTS},
            'exited_archive_accounts': {field: exited_totals[field] for field in _ACCOUNTS},
            'supply_nodes': supply_nodes, 'depots_match': bool(depot_totals['depots']),
            'differences': dict(sorted(differences.items())), 'unverified_accounts': dict(sorted(unverified.items())),
            'tasks': 'not_checked',
            'historical_state_verified': False, 'resume_compatibility_checked': False}
