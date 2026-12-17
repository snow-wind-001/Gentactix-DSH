"""Frozen phase handoffs: carry committed ledgers, never reset surviving units."""
import copy
from datetime import datetime

from . import missions, historical_operations, sim_clock

LEGACY_VERSION = 'historical-phase-continuity-1'
VERSION = 'historical-phase-continuity-2'

# C2 decision (2026-12-17): runtime formation reorganization needs a separate
# explicit regrouping handoff contract. Until that exists, any source carrying
# a formation_registry ledger (including a complete merge back to the original
# identity) is rejected fail-closed, and API/UI declare the limitation before
# preview/submit. See docs/C2-重编续接决策-2026-12-17.md.
REGROUP_CONTINUATION_REASON = (
    '当前战局含运行时编组拆合/重编记录（含完整合回）；阶段续接暂不支持完整继承重编分配账'
    '（完整合回也暂不支持）；请使用开放分支或新建阶段，等待后续显式重编交接合同'
)
REGROUP_FUTURE_CONTRACT = (
    '后续显式重编交接合同须：按源 origin 根/叶子映射执行身份（保留 merged reorg ID 与 runtime_allocation），'
    '逐字段继承人员、装备、库存、疲劳、归属与重编分配账；交接 formation_registry、formation_handoffs、'
    'formation_commits、命令/组织/任务及原生绑定；校验同 tick 回执摘要与目标窗口时钟；'
    '不得按新叶子补满或丢弃根份额。详见 docs/C2-重编续接决策-2026-12-17.md'
)
REGROUP_FORMATION_GROUPS_MESSAGE = (
    '阶段续接不得改变计算分队/编组拆合配置：编组拆合须登记显式重编分配账，暂不支持按父番号复制资源'
)
REGROUP_IDENTITY_MESSAGE = (
    '上下级编制替换/完整合回须登记重编分配账：阶段续接暂不支持完整继承（完整合回也暂不支持），'
    '不能作为全新单位补员'
)


def _key(team, unit):
    return team, unit.get('calculation_unit_id') or unit['historical_unit_id']


def regroup_continuation_status(world):
    """Read-only declaration for API/UI; never mutates the world or relaxes guards.

    A non-empty ``formation_registry`` (any runtime split/merge transaction,
    including a complete merge back to the original identity) makes the legacy
    phase handoff unsupported. The policy mirrors the fail-closed guard inside
    :func:`definition`; callers use this to declare the limitation before
    preview/submit instead of only returning a late 422.
    """
    state = world.get('formation_registry') if isinstance(world, dict) else None
    present = bool(state)
    transactions = state.get('transactions') if isinstance(state, dict) else None
    count = len(transactions) if isinstance(transactions, list) else 0
    return {
        'supported': not present,
        'regroup_present': present,
        'regroup_transaction_count': count,
        'reason': REGROUP_CONTINUATION_REASON if present else '',
        'future_contract': REGROUP_FUTURE_CONTRACT,
    }


def definition(binding):
    if (not isinstance(binding, dict) or set(binding) != {'version', 'source', 'source_hash', 'target'}
            or binding['version'] not in (LEGACY_VERSION, VERSION)):
        raise ValueError('阶段续接缺少冻结前态与目标参数')
    source = binding['source']
    if missions.digest(source) != binding['source_hash']:
        raise ValueError('阶段前态摘要不一致')
    depth = 0
    cursor = source
    archived = set()
    past_historical = {(t,u['historical_unit_id']) for t,u in missions.units(source)}
    while cursor['mission']['definition'].get('phase_continuation'):
        depth += 1
        if depth >= 8:
            raise ValueError('单条阶段链最多8次续接，请先导出复核')
        cursor = cursor['mission']['definition']['phase_continuation']['source']
        archived.update(_key(t,u) for t,u in missions.units(cursor))
        past_historical.update((t,u['historical_unit_id']) for t,u in missions.units(cursor))
    source_for_validation = source
    # A completed phase may hand off while the global campaign DAG is still
    # active.  Validate this explicit boundary on a detached copy; the source
    # checkpoint remains immutable and its target graph is never silently
    # marked as completed.
    if (source.get('mission', {}).get('status') == 'completed'
            and (source.get('campaign_plan') or {}).get('resolution') == 'active'):
        source_for_validation = copy.deepcopy(source)
        source_for_validation['mission']['_phase_handoff_validation'] = True
    missions.validate(source_for_validation)
    prior = source['mission']['definition']
    if source['mission']['status'] != 'completed' or not prior.get('historical_calculation'):
        raise ValueError('只可续接已结算的历史参数化阶段')
    target = historical_operations.from_binding(binding['target'])
    if prior.get('fire_dynamics')!=target.get('fire_dynamics'):
        raise ValueError('阶段续接不得改变动态密度火力过程；新规则须显式新建配置，不能重解释旧战局')
    if prior.get('campaign_plan') or target.get('campaign_plan'):
        if not (prior.get('campaign_plan') and target.get('campaign_plan')):
            raise ValueError('阶段续接不能新增或删除会战目标图')
        if prior['campaign_plan'] != target['campaign_plan']:
            raise ValueError('阶段续接必须沿用同一冻结会战目标图；目标变更须另建会战分支')
        source_plan = source.get('campaign_plan')
        if not isinstance(source_plan, dict) or source_plan.get('resolution') != 'active':
            raise ValueError('已结算的目标图不能重新开启阶段续接')
        target['initial_state']['campaign_plan_handoff'] = {
            'version': 'campaign-objectives-handoff-1',
            'state': copy.deepcopy(source_plan),
            'source_turn': source['mission']['turn'],
            'source_hash': source_plan.get('state_hash'),
        }
    old_fact = prior['historical_calculation']['initial']
    new_fact = binding['target']['initial']
    if any(old_fact[k] != new_fact[k] for k in ('profile_id', 'version', 'definition_hash')):
        raise ValueError('阶段续接必须来自同一冻结历史档案版本')
    start = binding['target']['parameters']['clock']['start']
    try:
        adjacent = datetime.fromisoformat(start) == datetime.fromisoformat(source['current_time'])
    except ValueError:
        adjacent = False
    if not adjacent:
        raise ValueError('阶段时钟必须相接；间隙须先计算消耗与转移，不能跳时或倒退')
    if binding['version'] == VERSION:
        # Existing v1 checkpoints retain their exact frozen interpretation.
        # New host-created continuations may replace goals, but changing a
        # physical rate would silently revalue the equipment and stocks below.
        old_rules, new_rules = prior['combined_rules'], target['combined_rules']
        changed = sorted(key for key in old_rules.keys() | new_rules.keys()
                         if key not in ('goal_profile', 'required_survivors')
                         and old_rules.get(key) != new_rules.get(key))
        # Legacy physical coefficients include per-turn rates. The same number
        # with a different physical period is not the same resource contract.
        if sim_clock.duration_seconds(prior['time_step']) != sim_clock.duration_seconds(target['time_step']):
            changed.append('time_step')
        if prior.get('fire_accounting')!=target.get('fire_accounting'):
            changed.append('fire_accounting（弹药计量）')
        if changed:
            raise ValueError('阶段续接不得改变物理／保障规则：' + '、'.join(changed)
                             + '；换装、重新标定或计算粒度换算须登记明确的变更与资源账')
    # Normalized food/ammo and sustainment debt cannot change units mid-chain.
    for key in ('support_dynamics', 'supply_distribution', 'supply_schedule', 'air_definition', 'movement_feedback'):
        if prior.get(key) != target.get(key):
            raise ValueError('阶段续接不得重置或换算未登记的模型：' + key)
    if source.get('formation_groups') != target['initial_state'].get('formation_groups'):
        raise ValueError(REGROUP_FORMATION_GROUPS_MESSAGE)
    if source.get('formation_registry'):
        # Fail closed: the source contains a runtime split/merge ledger (even
        # when every part was merged back). Its allocation ledger and identity
        # mapping cannot be inherited by the legacy parent-key handoff.
        raise ValueError(REGROUP_CONTINUATION_REASON)
    old = {_key(t, u): u for t, u in missions.units(source)}
    new = {_key(t, u): u for t, u in missions.units(target['initial_state'])}
    if len(old) != len(list(missions.units(source))) or len(new) != len(list(missions.units(target['initial_state']))):
        raise ValueError('阶段单位身份重复')
    carried, entered, exited = [], [], []
    dynamic = ('personnel', 'equipment', 'logistics', 'formation', 'sustainment',
               'lat', 'lng', 'hp', 'supply', 'morale', 'crossing')
    for key, unit in new.items():
        if key not in old:
            if key in archived:
                raise ValueError('曾退出范围的单位重新入场须从归档前态补算，不能使用新初态补满')
            hierarchy={u['id']:u['parent_id'] for u in new_fact['definition']['units']}
            def ancestors(identity):
                result=set()
                while hierarchy.get(identity):
                    identity=hierarchy[identity];result.add(identity)
                return result
            past_ids={identity for team,identity in past_historical if team==key[0]}
            identity=unit['historical_unit_id']
            if identity in past_ids or ancestors(identity)&past_ids or any(identity in ancestors(i) for i in past_ids):
                raise ValueError(REGROUP_IDENTITY_MESSAGE)
            entered.append({'team': key[0], 'id': key[1], 'name': unit['name'],
                            'basis': '目标阶段已核在场身份；数值沿用其显式估计输入'})
            continue
        previous = old[key]
        if previous.get('crossing',{}).get('status') in ('queued','transit'):
            raise ValueError('未完成渡运须先完成原任务或登记完整舟艇交接，不能重置渡运进度')
        if previous.get('crossing') and any(source['combined_arms']['bridge'].get(k)!=target['initial_state']['combined_arms']['bridge'].get(k)
                for k in ('id','crossing_model','crossing_network')):
            raise ValueError('渡运设施变更须登记任务交接，不能遗失已有渡运账')
        if any(unit.get(k) != previous.get(k) for k in ('type','speed','attack_range','ground_control_radius_km')):
            raise ValueError('同一单位的性能变化须登记换装或重编，不能随阶段隐式升级')
        for field in dynamic:
            if field in previous:
                unit[field] = copy.deepcopy(previous[field])
            else:
                unit.pop(field, None)
        unit['formation'].pop('last_execution', None)
        for field in ('personnel','equipment','position','logistics'):
            unit['parameter_sources'][field] = {'kind':'carried_computed', 'source_hash':binding['source_hash'],
                'source_unit_id':key[1], 'target_reference':copy.deepcopy(unit['parameter_sources'].get(field))}
        if 'last_receipt' in unit.get('sustainment', {}):
            unit['sustainment'].pop('last_receipt')
        if source.get('campaign') and target['initial_state'].get('campaign'):
            from . import campaign
            old_schedule = campaign.scheduled_time(prior['campaign_definition'], previous)
            new_schedule = campaign.scheduled_time(target['campaign_definition'], unit)
            active = campaign.release_seconds(source, previous) == 0
            if ((active and datetime.fromisoformat(new_schedule) > datetime.fromisoformat(start))
                    or (not active and datetime.fromisoformat(new_schedule) != datetime.fromisoformat(old_schedule))):
                raise ValueError('已入场单位不能重新等待，未入场单位须保留实际等待时点')
            actor = copy.deepcopy(source['campaign']['actors'][previous['name']])
            actor.update(active=active, captured_this_turn=0)
            target['initial_state']['campaign']['actors'][unit['name']] = actor
        carried.append({'team': key[0], 'id': key[1], 'name': unit['name'],
                        'current': unit['personnel']['current'], 'casualties': unit['personnel']['casualties']})
    for key, unit in old.items():
        if key not in new:
            exited.append({'team': key[0], 'id': key[1], 'name': unit['name'],
                           'personnel': copy.deepcopy(unit['personnel']),
                           'equipment': copy.deepcopy(unit['equipment']),
                           'logistics': copy.deepcopy(unit['logistics']),
                           'basis': '退出当前计算范围，完整前态冻结保留；不等于阵亡或资源消失'})
    old_nodes = {n['id']: n for n in source['supply_nodes']}
    if set(old_nodes) != {n['id'] for n in target['initial_state']['supply_nodes']}:
        raise ValueError('补给节点改变须登记仓库转移，不能自动新建满库')
    if any(old_nodes[n['id']]['team'] != n['team'] or missions.distance(old_nodes[n['id']], n) > .001
           for n in target['initial_state']['supply_nodes']):
        raise ValueError('仓库位置或阵营变化须登记转移，不能在阶段切换中瞬移')
    target['initial_state']['supply_nodes'] = copy.deepcopy(source['supply_nodes'])
    target['initial_state']['combined_arms']['depots'] = copy.deepcopy(source['combined_arms']['depots'])
    if 'aa_loss_remainder' in source['combined_arms']:
        target['initial_state']['combined_arms']['aa_loss_remainder'] = copy.deepcopy(source['combined_arms']['aa_loss_remainder'])
    for field in ('air_operations', 'combat_reference'):
        if field in source:
            target['initial_state'][field] = copy.deepcopy(source[field])
    bridge = source['combined_arms']['bridge']
    next_bridge = target['initial_state']['combined_arms']['bridge']
    if bridge.get('id') == next_bridge.get('id'):
        target['initial_state']['combined_arms']['bridge'] = copy.deepcopy(bridge)
    target['phase_continuation'] = copy.deepcopy(binding)
    target['initial_state']['phase_handoff'] = {'version': binding['version'],
        'from_phase': old_fact['phase_id'], 'to_phase': new_fact['phase_id'],
        'source_hash': binding['source_hash'], 'carried': carried, 'entered': entered, 'exited': exited,
        'scope': '连续计算分支；继承实际结果，阶段目标重置；不强制历史结果，不自动补员、恢复装备或填满库存'}
    target['id'] = 'HP-' + missions.digest(binding)[:20]
    target['title'] = '连续阶段 · ' + target['title']
    return target


def bind(source, target):
    return {'version': VERSION, 'source': copy.deepcopy(source),
            'source_hash': missions.digest(source), 'target': copy.deepcopy(target)}
