"""Versioned phase evidence links; neither commands nor synthesized deployments."""
import copy
import math
import re

KINDS={'concentration','attack','defense','relief','withdrawal','interception','counterattack','movement','combat','command','organizational_record'}
RELATIONS={'administrative','operational_command','support'}
TRANSITION_LABELS = {
    'relief': '接替',
    'task_assignment': '任务分派',
    'withdrawal': '撤收',
    'reorganization': '编制改编',
}
SCOPE='固定版本的史料任务/配属与地名关联；不是本局已执行命令、实时情报或推算战果。缺载坐标和兵额保持未知。'
MEASUREMENT_SCOPE='固定版本的阶段数值资料，不是本局当前人员、装备、库存或损失。须按统计对象与数量关系解读；缺载不等于零，不自动用于初态或裁决。'
ARCHIVE_MEASUREMENT_SCOPE = ('按关联单位筛选本版各阶段的数值。统计对象以 population 为准，'
                             '关联单位可能是报告方或对方。' + MEASUREMENT_SCOPE)
ARCHIVE_RELATION_SCOPE = ('按同版单位筛选各阶段的隶属、临时指挥和支援资料。'
                          '名册上级对应关系中的下级单位，适用范围以各条出处为准。')
MEASUREMENT_UNITS={'personnel':'persons','horses':'horses','artillery':'guns','small_arms':'weapons','tanks':'vehicles',
                   'ammunition':'rounds','food':'kg','fuel':'liters','distance':'km','duration':'hours'}
MEASUREMENT_STATISTICS={'replacement_basis','ordered_detachment','reported_enemy_group','reported_retreat_group',
                        'reported_strength','reported_equipment','reported_stock','reported_casualties',
                        'reported_existing_strength','planned_replacement','reported_strength_including_plan',
                        'documented_partial_reduction','reported_reduction','reported_enemy_casualties',
                        'reported_participants','reported_group_size','reported_fatalities','reported_wounded'}
MEASUREMENT_STATISTIC_NOTES={
    'reported_existing_strength':'来源在该统计日和范围报列的现有人数；不是本局当前人员或后续日期的开局人数。',
    'planned_replacement':'来源拟补充人数；不证明已经补入，不能自行转成人员增补事件或库存。',
    'reported_strength_including_plan':'含拟补充的小计或合计；与现有和计划分项重叠，不能再次相加。',
    'documented_partial_reduction':'来源能明确的部分减员；不是全部损失、精确阵亡或完整总数的上限，不用作扣兵配额。',
    'reported_reduction':'来源在所列期间与总体的减员；分类和范围以来源为准，不等于阵亡或本局战斗伤亡，不与重叠分项再相加。',
    'reported_enemy_casualties':'来源对当面敌方造成的毙伤或伤亡概数；不是关联单位自身减员，不写入本局人员账或裁决结果。',
    'reported_participants':'来源在所列范围内报告的累计参与或完成人数；以统计对象注明的动作和范围为准。',
    'reported_group_size':'来源描述的特定群体人数。群体范围以统计对象为准，未提供同一时点的全单位现员。',
    'reported_fatalities':'来源所报死亡人数。范围与原文用语见统计对象，与同范围伤亡合计可能重叠。',
    'reported_wounded':'来源所报负伤人数。范围与原文用语见统计对象，与同范围伤亡合计可能重叠。',
}


def _measurements(rows,sources,units,identities,*,archive_only=False):
    """Preserve the denominator and report precision; never materialize a count."""
    from .historical_initial import _fields,_text,_identity,_evidence
    if not isinstance(rows,list) or len(rows)>128:raise ValueError('阶段数值资料须为有界列表')
    for row in rows:
        _fields(row,{'id','date','unit_ids','metric','quantity','statistic','population','evidence','limitations'},'阶段数值资料字段非法')
        if not _identity(row['id']) or row['id'] in identities:raise ValueError('数值资料ID须全档唯一')
        identities.add(row['id'])
        if (not isinstance(row['unit_ids'],list) or len(row['unit_ids'])>32
                or (not row['unit_ids'] and not archive_only)
                or any(not isinstance(i,str) or i not in units for i in row['unit_ids'])
                or len(set(row['unit_ids']))!=len(row['unit_ids'])):
            raise ValueError('数值资料须关联不重复的已登记单位')
        _fields(row['date'],{'label','precision'},'数值资料日期非法')
        if not _text(row['date']['label']) or row['date']['precision'] not in ('hour','day','period','range'):
            raise ValueError('数值资料须保留原有日期精度')
        metric=row['metric'];statistic=row['statistic']
        if not isinstance(metric,str) or metric not in MEASUREMENT_UNITS or not isinstance(statistic,str) or statistic not in MEASUREMENT_STATISTICS:
            raise ValueError('数值资料指标或统计口径未登记')
        if statistic in ('replacement_basis','ordered_detachment','reported_enemy_group','reported_strength','reported_casualties',
                         *MEASUREMENT_STATISTIC_NOTES) and metric!='personnel':
            raise ValueError('人员统计口径不能换算为装备或库存')
        if ((statistic=='reported_equipment' and metric not in ('horses','artillery','small_arms','tanks'))
                or (statistic=='reported_stock' and metric not in ('ammunition','food','fuel'))
                or (statistic=='reported_retreat_group' and metric not in ('personnel','horses'))):
            raise ValueError('装备、库存和退却群体须保留相符的指标类别')
        for field in ('population','limitations'):
            if not _text(row[field]) or len(row[field])>2000:raise ValueError('数值资料统计对象及限制须明确、有界')
        _evidence(row['evidence'],sources)
        q=row['quantity'];_fields(q,{'relation','lower','upper','unit'},'数值资料数量关系非法')
        if q['relation'] not in ('eq','approx','gt','range') or q['unit']!=MEASUREMENT_UNITS[metric]:
            raise ValueError('数值资料须区分明确数、约数、超过与区间，并保留指标单位')
        for value in (q['lower'],*([q['upper']] if q['upper'] is not None else [])):
            if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=1e12:
                raise ValueError('数值资料数量须为有限非负数')
            if metric in ('personnel','horses','artillery','small_arms','tanks','ammunition') and type(value) is not int:
                raise ValueError('人员与分类装备计数须为整数')
        if ((q['relation']=='gt' and q['upper'] is not None)
                or (q['relation'] in ('eq','approx') and q['upper']!=q['lower'])
                or (q['relation']=='range' and (q['upper'] is None or q['upper']<q['lower']))):
            raise ValueError('数值资料上下界与数量关系不一致；约数不伪造误差范围')


def _ordered_routes(operation, sources):
    """Preserve alternatives in reported orders without claiming movement."""
    from .historical_initial import _fields, _text, _identity, _evidence
    options = operation['ordered_route_options']
    if operation['kind'] != 'command' or not isinstance(options, list) or not 1 <= len(options) <= 8:
        raise ValueError('备选行军路线仅用于有出处的命令，须为1至8项')
    known = {place['name'] for place in operation['places']}
    if len(known) != len(operation['places']):
        raise ValueError('备选路线引用的事件地名须唯一，不能按同名记录猜测地点')
    identities, signatures = set(), set()
    for option in options:
        _fields(option, {'id', 'place_names', 'scope', 'evidence'}, '史料备选路线字段非法')
        identity, names = option['id'], option['place_names']
        if not _identity(identity) or identity in identities:
            raise ValueError('同一命令的备选路线身份须唯一')
        if (not isinstance(names, list) or not 2 <= len(names) <= 16
                or any(not isinstance(name, str) or name not in known for name in names)):
            raise ValueError('史料路线须有序引用本事件已登记地名，不能补造坐标或未载地点')
        if tuple(names) in signatures or not _text(option['scope']) or len(option['scope']) > 2000:
            raise ValueError('备选路线不得重复，须说明命令与实际执行的证据边界')
        _evidence(option['evidence'], sources)
        identities.add(identity)
        signatures.add(tuple(names))


def validate(definition):
    from .historical_initial import _fields,_text,_identity,_evidence
    sources=definition['sources'];units={u['id']:u for u in definition['units']};events=set()
    source_event_digests = set()
    for phase in definition['phases']:
        operations=phase.get('operations',[]);relations=phase.get('relations',[])
        if not isinstance(operations,list) or len(operations)>128 or not isinstance(relations,list) or len(relations)>256:
            raise ValueError('阶段史料事件/关系须为有界列表')
        for op in operations:
            fields={'id','kind','date','unit_ids','places','description','evidence','limitations'}
            if isinstance(op,dict) and 'unit_scopes' in op:fields.add('unit_scopes')
            if isinstance(op, dict) and 'ordered_route_options' in op:
                fields.add('ordered_route_options')
            if isinstance(op,dict) and 'transitions' in op:fields.add('transitions')
            if isinstance(op,dict) and 'date_variants' in op:fields.add('date_variants')
            if isinstance(op, dict) and 'replay_event_digest' in op:
                fields.add('replay_event_digest')
            _fields(op,fields,'阶段史料事件字段非法')
            if not _identity(op['id']) or op['id'] in events or not isinstance(op['kind'],str) or op['kind'] not in KINDS:
                raise ValueError('史料事件ID须全档唯一，类型须已登记')
            events.add(op['id'])
            if 'replay_event_digest' in op:
                digest = op['replay_event_digest']
                if (not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)
                        or digest in source_event_digests):
                    raise ValueError('阶段史料事件的原回放条目摘要非法或重复')
                source_event_digests.add(digest)
            _fields(op['date'],{'label','precision'},'史料事件日期非法')
            if not _text(op['date']['label']) or not isinstance(op['date']['precision'],str) or op['date']['precision'] not in ('hour','day','period','range'):
                raise ValueError('史料事件须保留钟点、日、时段或范围精度')
            if (not isinstance(op['unit_ids'],list) or not op['unit_ids'] or len(op['unit_ids'])>32
                    or any(not isinstance(i,str) or i not in units for i in op['unit_ids'])
                    or len(set(op['unit_ids']))!=len(op['unit_ids'])):
                raise ValueError('史料事件须关联不重复的已登记单位')
            for key in ('description','limitations'):
                if not _text(op[key]):raise ValueError('史料事件描述及核验限制不可为空')
            _evidence(op['evidence'],sources)
            if op['kind'] == 'organizational_record' and 'unit_scopes' not in op:
                raise ValueError('编制文书须逐项登记参考身份及出处')
            if 'unit_scopes' in op:
                scopes=op['unit_scopes']
                if not isinstance(scopes,dict) or set(scopes)!=set(op['unit_ids']):
                    raise ValueError('事件投入范围须逐项覆盖且仅覆盖关联单位')
                for scope in scopes.values():
                    _fields(scope,{'extent','scope','evidence'},'事件单位投入范围字段非法')
                    if (not isinstance(scope['extent'],str) or scope['extent'] not in ('whole','elements','reference')
                            or (op['kind'] == 'organizational_record' and scope['extent'] != 'reference')
                            or not _text(scope['scope']) or len(scope['scope'])>2000):
                        raise ValueError('事件须区分全建制、部分投入及仅关联参考并说明范围')
                    _evidence(scope['evidence'],sources)
            if 'transitions' in op:
                transitions=op['transitions']
                if not isinstance(transitions,list) or len(transitions)>8:
                    raise ValueError('事件接替关系须为有界列表')
                transition_ids=set()
                for transition in transitions:
                    _fields(transition,{'id','kind','from_unit_ids','to_unit_ids','scope','evidence'},
                            '事件接替关系字段非法')
                    participants = (transition['from_unit_ids'], transition['to_unit_ids'])
                    valid_participants = all(
                        isinstance(group, list) and 1 <= len(group) <= 16
                        and all(isinstance(identity, str) and identity in op['unit_ids'] for identity in group)
                        and len(set(group)) == len(group)
                        for group in participants)
                    if (not _identity(transition['id']) or transition['id'] in transition_ids
                            or not isinstance(transition['kind'], str) or transition['kind'] not in TRANSITION_LABELS
                            or not valid_participants
                            or not _text(transition['scope']) or len(transition['scope'])>2000):
                        raise ValueError('事件接替关系身份、范围或单位覆盖非法')
                    all_ids=transition['from_unit_ids'] + transition['to_unit_ids']
                    if any(units[identity]['team'] != units[all_ids[0]]['team'] for identity in all_ids):
                        raise ValueError('事件接替关系不能跨对战阵营')
                    transition_ids.add(transition['id'])
                    _evidence(transition['evidence'],sources)
            if 'date_variants' in op:
                variants=op['date_variants']
                if not isinstance(variants,list) or len(variants)>4:
                    raise ValueError('事件日期并列说法须为有界列表')
                for variant in variants:
                    _fields(variant,{'label','precision','scope','evidence'},'事件日期并列说法字段非法')
                    if (not _text(variant['label']) or variant['precision'] not in ('hour','day','period','range')
                            or not _text(variant['scope']) or len(variant['scope'])>1000):
                        raise ValueError('事件日期并列说法须保留日期精度和范围限制')
                    _evidence(variant['evidence'],sources)
            if not isinstance(op['places'],list) or len(op['places'])>16:raise ValueError('史料事件地名须为有界列表')
            for place in op['places']:
                _fields(place,{'name','position','evidence'},'史料事件地名字段非法')
                if not _text(place['name']):raise ValueError('史料地名不可为空')
                _evidence(place['evidence'],sources);p=place['position']
                if p is not None:
                    _fields(p,{'kind','lat','lng','uncertainty_km','note'},'地名位置须声明坐标性质与误差')
                    if (p['kind'] not in ('place_reference','deployment_area_reference') or not _text(p['note'])
                            or any(type(p[k]) not in (int,float) or not math.isfinite(p[k]) for k in ('lat','lng','uncertainty_km'))
                            or not -90<=p['lat']<=90 or not -180<=p['lng']<=180 or not 0<=p['uncertainty_km']<=2000):
                        raise ValueError('史料地名坐标或精度非法')
            if 'ordered_route_options' in op:
                _ordered_routes(op, sources)
        ids=set();parents={kind:{} for kind in RELATIONS}
        for rel in relations:
            _fields(rel,{'id','kind','parent_id','child_id','scope','evidence'},'阶段史料关系字段非法')
            if (not _identity(rel['id']) or rel['id'] in ids or not isinstance(rel['kind'],str) or rel['kind'] not in RELATIONS
                    or any(not isinstance(rel[k],str) or rel[k] not in units for k in ('parent_id','child_id'))
                    or rel['parent_id']==rel['child_id'] or not _text(rel['scope'])):
                raise ValueError('阶段史料关系身份或范围非法')
            if units[rel['parent_id']]['team']!=units[rel['child_id']]['team']:raise ValueError('史料指挥/支援关系不能跨对战阵营')
            ids.add(rel['id']);_evidence(rel['evidence'],sources)
            if rel['kind']!='support' and rel['child_id'] in parents[rel['kind']]:
                raise ValueError('同阶段同类主指挥关系不能重复；争议须在范围中说明')
            parents[rel['kind']].setdefault(rel['child_id'],[]).append(rel['parent_id'])
        for tree in parents.values():
            def visit(node,path):
                if node in path:raise ValueError('阶段史料关系成环')
                for parent in tree.get(node,[]):visit(parent,path|{node})
            for node in tree:visit(node,set())
        _measurements(phase.get('measurements',[]),sources,units,events,archive_only=phase.get('archive_only', False))


def _roster_parent_context(units, relation):
    parent_id = units[relation['child_id']].get('parent_id')
    if parent_id is None:
        return {'roster_parent': None, 'roster_parent_comparison': 'unrecorded'}
    return {'roster_parent': {'id': parent_id, 'name': units[parent_id]['name']},
            'roster_parent_comparison': 'same_id' if parent_id == relation['parent_id'] else 'different_id'}


def phase_relationships(definition, *, phase_id=None):
    """Group dated source relations by parent for archival inspection."""
    sources = definition['sources']
    units = {unit['id']: unit for unit in definition['units']}
    rows = {}
    for phase in definition.get('phases', []):
        if phase_id is not None and phase['id'] != phase_id:
            continue
        for relation in phase.get('relations', []):
            child = units[relation['child_id']]
            evidence = [
                {**ref, 'title': sources[ref['source_id']]['title'], 'url': sources[ref['source_id']]['url']}
                for ref in relation['evidence']
            ]
            rows.setdefault(relation['parent_id'], []).append({
                'id': relation['id'], 'kind': relation['kind'],
                'phase_id': phase['id'], 'phase_label': phase['label'], 'phase_date': phase['date']['label'],
                'child_id': child['id'], 'child_name': child['name'], 'child_echelon': child['echelon'],
                'scope': relation['scope'], 'evidence': evidence,
                **_roster_parent_context(units, relation),
            })
    return rows


def find(snapshot,operation_id):
    for phase in snapshot['definition']['phases']:
        for op in phase.get('operations',[]):
            if op['id']==operation_id:return phase,op
    raise ValueError('固定历史版本没有此事件关联：'+str(operation_id))


def bind_events(pack,initial):
    if initial is None:return
    known={op['id']:p['id'] for p in initial['definition']['phases'] for op in p.get('operations',[])}
    seen=set()
    for event in pack['events']:
        key=event.get('event_key')
        if key in known:
            if key in seen:raise ValueError('同一史料事件不能绑定多个回放帧')
            seen.add(key);event['historical_binding']={'operation_id':key,'phase_id':known[key]}


def frame_binding(initial,event):
    binding=event.get('historical_binding')
    if binding is None:return None
    if (not initial or not isinstance(binding,dict) or set(binding)!={'operation_id','phase_id'}
            or event.get('event_key')!=binding['operation_id']):raise ValueError('回放事件历史关联非法')
    phase,op=find(initial,binding['operation_id'])
    if phase['id']!=binding['phase_id']:raise ValueError('回放事件阶段关联不一致')
    ids=set(op['unit_ids']);units=initial['definition']['units']
    return {'phase_id':phase['id'],**copy.deepcopy(op),
        'units':[{k:u[k] for k in ('id','name','team')} for u in units if u['id'] in ids],
        'relations':[copy.deepcopy(r) for r in phase.get('relations',[]) if r['parent_id'] in ids or r['child_id'] in ids]}


def observation(session,args):
    from . import historical_initial as hi
    fields={'kind','query','phase_id','unit_id','offset','limit','definition_hash','view_version','across_phases'}
    if not isinstance(args,dict) or set(args)-fields:raise ValueError('史料事件检索字段非法')
    kind=args.get('kind','operations')
    if kind not in ('operations','relations','measurements'):raise ValueError('史料关联检索类型非法')
    offset = args.get('offset', 0)
    limit = args.get('limit', 4)
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 8:
        raise ValueError('史料关联每页1至8项，偏移须为非负整数')
    definition_hash = args.get('definition_hash')
    phase_id = args.get('phase_id')
    across_phases = args.get('across_phases', False)
    unit_id = args.get('unit_id')
    if type(across_phases) is not bool:
        raise ValueError('跨阶段参数须为布尔值')
    if across_phases and (kind not in ('measurements', 'relations') or 'phase_id' in args or not unit_id):
        raise ValueError('跨阶段检索支持数值和关系，须指定单位并省略阶段编号')
    if 'definition_hash' in args and (not isinstance(definition_hash, str) or not definition_hash.strip()):
        raise ValueError('史料版本摘要须为非空文本')
    if offset and ('definition_hash' not in args or not (across_phases or isinstance(phase_id, str) and phase_id.strip())):
        raise ValueError('史料续页须完整传入上一页的 next_args（含 definition_hash 和检索范围）')

    world = session.get('war_state') or {}
    snapshot = world.get('historical_initial')
    if snapshot is None:return {'ok':False,'error':'当前战局未冻结逐阶段历史编制，无法读取事件关联'}
    hi.validate_snapshot(snapshot)
    if definition_hash is not None and definition_hash != snapshot['definition_hash']:
        raise ValueError('史料版本已变化，请重新读取第一页')
    replay = world.get('history_replay') or {}
    frame_phase_id = (replay.get('source_operation') or {}).get('phase_id')
    definition = snapshot['definition']
    phases = definition['phases']
    phase_origin = 'archive_all' if across_phases else 'requested'
    if not across_phases:
        if 'phase_id' not in args:
            phase_id = frame_phase_id or snapshot['phase_id']
            phase_origin = 'frame_binding' if frame_phase_id else 'archive_default' if replay else 'scenario_snapshot'
        phases = [phase for phase in phases if phase['id'] == phase_id]
        if not phases:
            raise ValueError('固定历史版本没有所选阶段')
    units={u['id']:u for u in definition['units']}
    if unit_id is not None and (not isinstance(unit_id,str) or unit_id not in units):raise ValueError('史料关联单位不存在')
    query=args.get('query','')
    if not isinstance(query,str):raise ValueError('史料检索关键词须为文本')
    scope_args = {'across_phases': True} if across_phases else {'phase_id': phase_id}
    request = {'kind': kind, 'query': query, **scope_args, 'limit': limit,
               'definition_hash': snapshot['definition_hash'], **({'unit_id': unit_id} if unit_id else {})}
    view_version = hi.digest(request)
    if offset and 'view_version' not in args:
        raise ValueError('史料续页须完整传入上一页的 next_args（含 view_version）')
    if 'view_version' in args and args['view_version'] != view_version:
        raise ValueError('史料检索条件已变化，请重新读取第一页')
    unfiltered = {**request, 'query': ''}
    rows=[];unfiltered_total=0
    for phase, row in ((phase, row) for phase in phases for row in phase.get(kind, [])):
        identities=[row['parent_id'],row['child_id']] if kind=='relations' else row['unit_ids']
        if unit_id and unit_id not in identities:continue
        unfiltered_total+=1
        text=' '.join([str(row),*[units[i]['name'] for i in identities]])
        if across_phases and kind == 'relations':
            text += f" {phase['id']} {phase['label']} {phase['date']['label']}"
        if query and query.lower() not in text.lower():continue
        rows.append((phase, row))
    page = []
    document_links = definition.get('archive_measurement_figures', {})
    for phase, row in rows[offset:offset+limit]:
        item = copy.deepcopy(row)
        if across_phases:
            item['archive_phase'] = {'id': phase['id'], 'label': phase['label'], 'date_label': phase['date']['label']}
            if kind == 'relations':
                item['archive_phase']['date_precision'] = phase['date']['precision']
                item['queried_unit_role'] = 'parent' if unit_id == row['parent_id'] else 'child'
                item.update(_roster_parent_context(units, row))
            elif link := document_links.get(row['id']):
                item['archive_document_id'] = link['document_id']
        page.append(item)
    used=set();people=set()
    for row in page:
        people.update([row['parent_id'],row['child_id']] if kind=='relations' else row['unit_ids'])
        evidence_records = (
            row,
            *row.get('places', ()),
            *row.get('unit_scopes', {}).values(),
            *row.get('transitions', ()),
            *row.get('date_variants', ()),
        )
        used.update(evidence['source_id'] for record in evidence_records for evidence in record['evidence'])
    scope = (ARCHIVE_RELATION_SCOPE if kind == 'relations' and across_phases else
             ARCHIVE_MEASUREMENT_SCOPE if across_phases else
             MEASUREMENT_SCOPE if kind == 'measurements' else SCOPE)
    return {'ok':True,'readonly':True,'scope':scope,'phase_id':phase_id,
        'phase_origin': phase_origin, 'frame_phase_id': frame_phase_id, 'view_version': view_version,
        **({'statistic_notes':{row['statistic']:MEASUREMENT_STATISTIC_NOTES[row['statistic']]for row in page
                              if row['statistic']in MEASUREMENT_STATISTIC_NOTES}}if kind=='measurements'else {}),
        'definition_hash':snapshot['definition_hash'],'total':len(rows),'offset':offset,kind:page,
        'query':query,'query_semantics':'literal_substring','unfiltered_total':unfiltered_total,
        'query_note':('query按文字子串筛选。沿next_args读完本单位的关联资料。' if across_phases else
                      'query按文字子串筛选。浏览完整阶段时省略query和unit_id，沿next_args读完。') +
                    '空筛选可用unfiltered_args清除关键词并保留单位筛选。',
        'unfiltered_args': {**unfiltered, 'offset': 0, 'view_version': hi.digest(unfiltered)} if query else None,
        'units':[{k:units[i][k] for k in ('id','name','team')} for i in sorted(people)],
        'sources':{i:copy.deepcopy(snapshot['definition']['sources'][i]) for i in sorted(used)},
        'next_args': {**request, 'offset': offset + limit, 'view_version': view_version}
            if offset + limit < len(rows) else None}
