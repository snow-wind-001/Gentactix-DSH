"""Presentation of archived checkpoint metadata without opening a live session."""
from datetime import datetime
import re


UNKNOWN = '未登记'


def _number(value):
    return str(value) if type(value) is int and value >= 0 else UNKNOWN


def _clock(world):
    value = world.get('current_time')
    if not isinstance(value, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}'
            r'(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?', value):
        return UNKNOWN
    try:
        datetime.fromisoformat(value.removesuffix('Z') + '+00:00' if value.endswith('Z') else value)
    except ValueError:
        return UNKNOWN
    return value


def _world(record, key):
    value = record.get(key)
    return value if isinstance(value, dict) else {}


def _accounts(world):
    teams = [world.get(side) for side in ('red_units', 'blue_units')]
    nodes = world.get('supply_nodes')
    node_count = str(len(nodes)) if isinstance(nodes, list) else UNKNOWN
    if not all(isinstance(team, list) and all(isinstance(row, dict) for row in team) for team in teams):
        return [UNKNOWN] * 4 + [node_count]
    units = teams[0] + teams[1]
    return [str(len(units)), *(f'{sum(isinstance(unit.get(field), kind) for unit in units)}/{len(units)}'
              for field, kind in (('personnel', dict), ('equipment', list), ('logistics', dict))), node_count]


def _row(values):
    return '| ' + ' | '.join(values) + ' |'


def _identifier(value):
    return value if isinstance(value, str) and re.fullmatch('[A-Za-z0-9._-]{1,128}', value) else UNKNOWN


def capture(session):
    """Keep only safe, verbatim time fields and aggregate field presence."""
    current = _world(session, 'war_state')
    frames = []
    census = []
    for i, record in enumerate(session['trajectory'], 1):
        before, after = _world(record, 'before'), _world(record, 'after')
        frames.append(_row([str(i), _number(record.get('epoch')), _number(record.get('turn')),
                            _clock(before), _clock(after)]))
        census.append(_row([str(i), *_accounts(after)]))
    historical = _world(session, 'historical_definition')
    calculation = _world(historical, 'historical_calculation')
    initial = _world(calculation, 'initial')
    summary = [
        f'- 存档标记回合：{_number(session.get("turn_count"))}',
        f'- 最后保存时点：{_clock(current)}',
        f'- 原文件中的回合轨迹：{len(frames)} 条',
    ]
    if initial:
        summary.append(f'- 此文件登记的历史档案：{_identifier(initial.get("profile_id"))} / '
                       f'{_identifier(initial.get("version"))} · 阶段 {_identifier(initial.get("phase_id"))}')
    if origin := _world(session, 'branch_origin'):
        summary.append(f'- 分支来源回合：{_number(origin.get("turn"))}（未加载来源存档）')
    if not frames:
        return summary + ['', '未登记回合轨迹。此文件仍可用于核对保存时点。']
    return summary + [
        '', '## 保留原文件次序的回合记录', '',
        '| 原序号 | 纪元 | 回合 | 前态时点 | 后态时点 |', '| ---: | ---: | ---: | --- | --- |', *frames,
        '', '## 回合后态的账目字段登记', '',
        '“已登记/名册数量”仅统计字段是否存在，不是实际损耗、可用库存或历史效能核验。缺载保持未登记。', '',
        '| 原序号 | 单位记录 | 人员账 | 装备账 | 单位库存账 | 补给节点 |',
        '| ---: | ---: | ---: | ---: | ---: | ---: |', *census,
    ]


def render(summary, compatible):
    status = ('当前结构校验通过。本页仍不是可导入存档。' if compatible
              else '当前业务结构校验未通过，不能导入续跑。')
    return '\n'.join([
        '# 旧对局只读回看', '',
        '这是旧推演记录，不是历史原始文献。本页只显示保存的时点和账目登记，不重算结果。', '',
        status, '', *summary, '',
    ])
