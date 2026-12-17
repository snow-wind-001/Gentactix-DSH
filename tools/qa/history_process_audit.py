"""Inventory implemented history/process contracts, not historical-effectiveness validation.

Uses installed source cards and executable definitions; performs no model calls
and does not modify saved campaigns. Required mechanisms below are a design
assessment, explicitly separate from measured implementation properties.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gentactix import anchors, combined_arms, historical_initial, historical_links, historical_reviews, history_replay, sim_clock
from gentactix.history_replay import archival_day_bounds


EVENT_REVIEW_STATUSES = ('unassessed', 'reviewed_separate', 'document_context', 'integrity_issue')
UNIT_FACT_FIELDS = ('personnel', 'equipment', 'position')
UNIT_FACT_EVIDENCE_PRIORITIES = {
    'participant': 'P1', 'needs_review': 'P2', 'reference_only': 'P2', 'no_event': 'P3',
}
PHASE_DATE_RELATIONS = ('within_phase', 'partial_overlap', 'disjoint', 'incomparable')
PHASE_DATE_REVIEW_FILE = historical_reviews.PHASE_DATE_REVIEW_PATH
INDEPENDENT_SOURCE_REVIEW_FILE = historical_reviews.REVIEW_PATH


def event_review_totals(rows):
    return {status: sum(row['event_association']['source_event_review_counts'][status] for row in rows)
            for status in EVENT_REVIEW_STATUSES}


def event_document_context_totals(rows):
    totals = {'bound': Counter(), 'unbound': Counter()}
    for row in rows:
        for binding, counts in row['event_association']['event_document_context_by_binding'].items():
            totals[binding].update(counts)
    return {binding: dict(counts) for binding, counts in totals.items()}


def _annotate_event_document_context(bound_frames, gaps, documents, references):
    """Report navigable document links independently of the event's phase binding."""
    documents_by_cursor = {doc['entry_number'] - 1: doc for doc in documents}
    verified_pairs = set()
    groups = {'bound': [frame for frames in bound_frames.values() for frame in frames], 'unbound': gaps}
    counts = {}
    for binding, frames in groups.items():
        covered = total_links = 0
        for frame in frames:
            if binding == 'unbound' and frame['status'] != 'missing_event_key':
                continue
            cursor = frame['entry_number'] - 1
            links = [link for link in references.get(cursor, {}).get('related_documents', [])
                     if link['cursor'] in documents_by_cursor]
            if links:
                frame['related_documents'] = links
                covered += 1
                total_links += len(links)
                verified_pairs.update((link['cursor'], cursor) for link in links)
        counts[binding] = {'with_document': covered, 'without_document': len(frames) - covered,
                           'links': total_links}
    for cursor, doc in documents_by_cursor.items():
        backlinks = [link for link in references.get(cursor, {}).get('related_context', [])
                     if (cursor, link['cursor']) in verified_pairs]
        if backlinks:
            doc['related_context'] = backlinks
    return counts


def event_document_review_rows(rows):
    """One review address per bound frame, including frames without linked documents."""
    result = []
    for row in rows:
        archive = row['event_association']
        for phase in archive['phase_event_coverage']:
            for frame in phase['frames']:
                comparisons = frame.get('document_comparisons', [])
                mentions = [mention for comparison in comparisons for mention in comparison['unit_place_mentions']]
                if any(mention['reported_date_overlap_in_same_source'] for mention in mentions):
                    status = 'unit_place_date_candidate'
                elif mentions:
                    status = 'unit_place_candidate'
                elif comparisons:
                    status = 'context_only'
                else:
                    status = 'no_linked_document'
                result.append({
                    'battle': row['battle'], 'version': archive['latest_source_version'],
                    'source_pack_hash': archive['event_dataset_hash'], 'phase_id': phase['phase_id'],
                    'operation_id': frame['operation_id'], 'entry_number': frame['entry_number'],
                    'frame_date_label': frame['date_label'], 'review_status': status, 'event_sources': frame['sources'],
                    'position_review_status': history_replay.document_position_review_status(mentions, comparisons),
                    'deployment_verified': False,
                    'document_comparisons': comparisons,
                })
    return result


def write_event_document_review_csv(path, rows):
    columns = ['battle', 'version', 'source_pack_hash', 'phase_id', 'operation_id', 'entry_number',
               'frame_date_label', 'review_status', 'position_review_status', 'deployment_verified',
               'event_sources', 'document_comparisons']
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                **row,
                **{field: json.dumps(row[field], ensure_ascii=False)
                   for field in ('event_sources', 'document_comparisons')},
            })


def _event_scope(references):
    if any(ref['replay_bound'] and ref['extent'] in ('whole', 'elements') for ref in references):
        return 'participant'
    if references and all(ref['replay_bound'] and ref['extent'] == 'reference' for ref in references):
        return 'reference_only'
    return 'needs_review' if references else 'no_event'


def unit_fact_review_rows(definition, bound_operation_ids):
    """Rank missing facts using the scope recorded in sealed archive events."""
    operations_by_unit = {}
    for phase in definition['phases']:
        for operation in phase.get('operations', []):
            scopes = operation.get('unit_scopes') or {}
            for identity in operation['unit_ids']:
                extent = scopes.get(identity, {}).get('extent')
                operations_by_unit.setdefault(identity, []).append({
                    'operation_id': operation['id'], 'phase_id': phase['id'],
                    'scoped': extent is not None, 'extent': extent,
                    'replay_bound': operation['id'] in bound_operation_ids,
                })
    rows = []
    for unit in definition['units']:
        position = unit['facts']['position']['value'] or {}
        position_kind = position.get('kind', 'unknown')
        missing = [field for field in UNIT_FACT_FIELDS if (
            position_kind != 'unit_position' if field == 'position' else unit['facts'][field]['value'] is None)]
        if not missing:
            continue
        references = operations_by_unit.get(unit['id'], [])
        scope = _event_scope(references)
        rows.append({
            **{key: unit[key] for key in ('id', 'name', 'team', 'echelon', 'parent_id')},
            'missing': missing,
            'position_evidence_kind': position_kind,
            'position_evidence_phase_id': position.get('phase_id'),
            'children_coverage': historical_initial.children_coverage_status(unit),
            'operation_refs': references,
            'evidence_scope': scope,
            'fact_priority': UNIT_FACT_EVIDENCE_PRIORITIES[scope],
        })
    return rows


def unit_fact_scope_counts(rows):
    counts = dict.fromkeys(UNIT_FACT_EVIDENCE_PRIORITIES, 0)
    for row in rows:
        counts[row['evidence_scope']] += 1
    return counts


def phase_unit_evidence(definition, bound_frames):
    """Inventory stated unit evidence by archival phase, with no inferred attendance."""
    presence_by_phase = {}
    for unit in definition['units']:
        for presence in unit.get('presence', []):
            presence_by_phase.setdefault(presence['phase_id'], {})[unit['id']] = presence
    result = {}
    for phase in definition['phases']:
        phase_id = phase['id']
        presence = presence_by_phase.get(phase_id, {})
        entries = {frame['operation_id']: frame['entry_number'] for frame in bound_frames.get(phase_id, [])}
        by_unit = {}
        for operation in phase.get('operations', []):
            identity = operation['id']
            for unit_id in operation['unit_ids']:
                scope = (operation.get('unit_scopes') or {}).get(unit_id, {})
                by_unit.setdefault(unit_id, []).append({
                    'operation_id': identity,
                    'entry_number': entries.get(identity),
                    'replay_bound': identity in entries,
                    'extent': scope.get('extent'),
                    'evidence': scope.get('evidence', []),
                })
        units = []
        counts = dict.fromkeys(UNIT_FACT_EVIDENCE_PRIORITIES, 0)
        for unit in definition['units']:
            identity = unit['id']
            if identity not in by_unit and identity not in presence:
                continue
            references = by_unit.get(identity, [])
            scope = _event_scope(references)
            counts[scope] += 1
            units.append({'unit_id': identity, 'name': unit['name'], 'team': unit['team'],
                          'presence': presence.get(identity), 'event_scope': scope,
                          'event_refs': references})
        result[phase_id] = {'counts': counts, 'units': units}
    return result


def operation_scope_audit(definition):
    unit_index = {unit['id']: unit for unit in definition['units']}
    scope_gaps, overlap_candidates = [], []
    for phase in definition['phases']:
        for operation in phase.get('operations', []):
            declared = operation.get('unit_scopes')
            missing = [identity for identity in operation['unit_ids'] if identity not in (declared or {})]
            if missing:
                scope_gaps.append({'operation_id': operation['id'], 'phase_id': phase['id'],
                                   'missing_unit_ids': missing,
                                   'scope_status': 'undeclared' if declared is None else 'partial'})
            identified = set(operation['unit_ids']) & unit_index.keys()
            for child_id in operation['unit_ids']:
                if child_id not in identified:
                    continue
                parent_id = unit_index[child_id].get('parent_id')
                while parent_id:
                    if parent_id in identified:
                        parent_scope = (declared or {}).get(parent_id)
                        child_scope = (declared or {}).get(child_id)
                        has_reference = any(scope and scope.get('extent') == 'reference'
                                            for scope in (parent_scope, child_scope))
                        overlap_candidates.append({
                            'operation_id': operation['id'], 'phase_id': phase['id'],
                            'parent_id': parent_id, 'child_id': child_id,
                            'kind': 'parent_child_same_operation',
                            'parent_scope': parent_scope, 'child_scope': child_scope,
                            'disposition': 'reference_declared' if has_reference else 'requires_scope_or_exclusion',
                        })
                    parent_id = unit_index[parent_id].get('parent_id')
    return scope_gaps, overlap_candidates


def _phase_role(phase):
    """Classify catalog rows for audit. These roles never grant execution access."""
    if phase.get('archive_only'):
        return 'archive_appendix'
    if 'execution_window' in phase:
        return 'declared_window'
    identity = phase['id']
    if identity in ('reference', 'campaign_reference'):
        return 'cumulative_reference'
    if identity.endswith('_reference') and phase.get('measurements'):
        return 'statistical_reference'
    return 'archival_stage'


def phase_event_coverage_by_role(rows):
    coverage = {}
    for row in rows:
        for stage in row['event_association']['phase_event_coverage']:
            coverage.setdefault(stage['phase_role'], Counter())[stage['status']] += 1
    return {role: dict(counts) for role, counts in coverage.items()}


def _phase_source_review_status(frames, gaps, resolved, unresolved, citations):
    if gaps or unresolved:
        return 'unresolved_reference'
    if frames:
        return 'bound_event'
    relations = {item['phase_relation'] for link in resolved for item in link['document_dates']
                 if item['kind'] == 'reported'}
    if relations & {'within_phase', 'partial_overlap'}:
        return 'reported_overlap'
    if 'disjoint' in relations:
        return 'reported_disjoint'
    if resolved:
        return 'document_context_only'
    return 'citation_only' if citations else 'source_missing'


def phase_evidence_review_rows(rows):
    """List what can be checked for each stage in its sealed source version."""
    result = []
    for row in rows:
        archive = row['event_association']
        document_index = {doc['archive_entry_id']: doc for doc in archive['archive_documents']}
        for stage in archive['phase_event_coverage']:
            citations = stage['phase_citations']
            frames = stage['frames']
            phase_date = stage['phase_date']
            bounds = archival_day_bounds(phase_date['label'] if isinstance(phase_date, dict) else phase_date)
            kinds = ['phase_citation'] if citations else []
            if frames:
                kinds.append('bound_event')
            resolved, unresolved = [], []
            for key, kind in (('archive_document_entries', 'direct_document'),
                              ('measurement_documents', 'measurement_document'),
                              ('reference_documents', 'reference_document')):
                for reference in stage.get(key, ()):
                    item = {**reference, 'kind': kind}
                    document = document_index.get(reference['document_id'])
                    if document is None or reference['entry_number'] != document['entry_number']:
                        unresolved.append(item)
                    else:
                        dates = [{**date, 'phase_relation': history_replay.date_scope_relation(bounds, date['bounds'])}
                                 for date in document.get('document_reported_dates', ())]
                        resolved.append({**item, 'sources': document['sources'],
                                         'archive_date_label': document.get('date_label'),
                                         'document_dates': dates})
                        if kind not in kinds:
                            kinds.append(kind)
            result.append({
                'battle': row['battle'], 'version': archive['latest_source_version'],
                'source_pack_hash': archive['event_dataset_hash'],
                **{key: stage[key] for key in ('phase_id', 'phase_label', 'phase_date', 'phase_role', 'phase_scope')},
                'event_status': stage['status'], 'evidence_kinds': kinds, 'phase_bounds': bounds,
                'source_review_status': _phase_source_review_status(
                    frames, stage['binding_gaps'], resolved, unresolved, citations),
                'phase_sources': citations,
                'bound_events': [
                    {key: frame[key] for key in ('entry_number', 'operation_id', 'date_label', 'related_documents')
                     if key in frame}
                    for frame in frames
                ],
                'binding_gaps': stage['binding_gaps'],
                'documents': resolved, 'unresolved_documents': unresolved,
            })
    return result


def write_phase_evidence_review_csv(path, rows):
    structured = ('phase_date', 'evidence_kinds', 'phase_sources', 'bound_events', 'binding_gaps',
                  'documents', 'unresolved_documents', 'phase_bounds')
    columns = ['battle', 'version', 'source_pack_hash', 'phase_id', 'phase_label', 'phase_date',
               'phase_role', 'phase_scope', 'event_status', 'source_review_status', *structured[1:]]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, **{key: json.dumps(row[key], ensure_ascii=False) for key in structured}})


def phase_event_date_totals(rows):
    counts = Counter(comparison['relation'] for row in rows
                     for stage in row['event_association']['phase_event_coverage']
                     for comparison in stage['event_date_comparisons'])
    return {relation: counts[relation] for relation in PHASE_DATE_RELATIONS}


def phase_document_date_totals(rows):
    counts = {kind: dict.fromkeys(PHASE_DATE_RELATIONS, 0)
              for kind in ('direct_document', 'measurement_period')}
    for row in rows:
        for stage in row['event_association']['phase_event_coverage']:
            for comparison in stage.get('document_date_comparisons', []):
                counts[comparison['kind']][comparison['relation']] += 1
    return counts


def document_date_review_rows(rows):
    """Inventory the annotation and filing context for each sealed document."""
    result = []
    for row in rows:
        archive = row['event_association']
        comparisons_by_document = {}
        for phase in archive['phase_event_coverage']:
            for comparison in phase.get('document_date_comparisons', ()):
                fields = ('kind', 'phase_date', 'comparison_date', 'relation', 'measurement_id')
                comparisons_by_document.setdefault(comparison['document_id'], []).append({
                    'phase_id': phase['phase_id'], 'phase_label': phase['phase_label'],
                    **{key: comparison[key] for key in fields if key in comparison},
                })
        for document in archive['archive_documents']:
            identity = document['archive_entry_id']
            dates = document.get('document_reported_dates', [])
            annotated = sum(item['bounds'] is not None for item in dates)
            literal = sum(item['bounds'] is None and bool(item.get('source_date_label')) for item in dates)
            if not dates:
                status = 'unannotated'
            elif not annotated and not literal:
                status = 'explicitly_undated'
            elif literal == len(dates):
                status = 'literal_only'
            elif annotated < len(dates):
                status = 'mixed'
            else:
                status = 'recorded'
            comparisons = comparisons_by_document.get(identity, [])
            candidate = status == 'unannotated' and any(
                comparison['kind'] == 'direct_document' and comparison['relation'] == 'disjoint'
                for comparison in comparisons
            )
            result.append({
                'battle': row['battle'], 'version': archive['latest_source_version'],
                'source_pack_hash': archive['event_dataset_hash'],
                'document_id': identity, 'entry_number': document['entry_number'], 'date_label': document['date_label'],
                'date_status': status, 'review_candidate': candidate,
                'sources': document['sources'], 'reported_dates': dates, 'phase_date_comparisons': comparisons,
            })
    return result


def write_document_date_review_csv(path, rows):
    columns = ['battle', 'version', 'source_pack_hash', 'document_id', 'entry_number', 'date_label',
               'date_status', 'review_candidate', 'sources', 'reported_dates', 'phase_date_comparisons']
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                **row,
                **{field: json.dumps(row[field], ensure_ascii=False)
                   for field in ('sources', 'reported_dates', 'phase_date_comparisons')},
            })


def phase_event_date_review_totals(rows):
    totals = dict(reviewed=0, pending=0, stale=0)
    for row in rows:
        association = row['event_association']
        totals['stale'] += len(association['phase_event_date_stale_reviews'])
        for stage in association['phase_event_coverage']:
            for item in stage['event_date_comparisons']:
                if item['relation'] in ('partial_overlap', 'disjoint'):
                    totals['reviewed' if item.get('review') else 'pending'] += 1
    return totals


def _phase_event_date_comparisons(phase, frames):
    entry_numbers = {row['operation_id']: row['entry_number'] for row in frames}
    return [
        {'operation_id': operation['id'], 'entry_number': entry_numbers.get(operation['id']),
         **history_replay.phase_event_date_comparison(phase, operation)}
        for operation in phase.get('operations', [])
    ]


def _phase_document_date_comparisons(phase, document_links, events):
    """Compare a document's recorded date or the period of its linked statistic."""
    measurements = {row['id']: row['date'] for row in phase.get('measurements', [])}
    comparisons = []
    for link in document_links:
        entry_number = link['entry_number']
        document = events[entry_number - 1] if entry_number is not None else {}
        comparisons.append({
            **link, **history_replay.phase_document_date_comparison(
                phase, document, measurements.get(link.get('measurement_id'))),
        })
    return comparisons


def _archival_event_transitions(definition, bound_frames):
    """Inventory sources whose scope is one event at a known archive address."""
    sources = definition.get('sources', {})
    records = []
    for phase in definition['phases']:
        phase_id = phase['id']
        entry_numbers = {row['operation_id']: row['entry_number'] for row in bound_frames.get(phase_id, [])}
        for operation in phase.get('operations', []):
            scopes = operation.get('unit_scopes', {})
            for transition in operation.get('transitions', []):
                units = transition['from_unit_ids'] + transition['to_unit_ids']
                records.append({
                    **transition, 'phase_id': phase_id, 'operation_id': operation['id'], 'record_scope': 'single_event',
                    'entry_number': entry_numbers.get(operation['id']), 'event_date': operation['date'],
                    'unit_extents': {identity: scopes.get(identity, {}).get('extent') for identity in units},
                    'evidence': [{**ref, 'title': sources[ref['source_id']]['title'], 'url': sources[ref['source_id']]['url']}
                                 for ref in transition['evidence']],
                })
    return records


def _annotate_phase_date_reviews(phases, initial, pack_hash):
    if initial is None:
        return []
    reviews = historical_reviews.read_phase_date_reviews(initial, PHASE_DATE_REVIEW_FILE)
    definition = initial['definition']
    sources = definition['sources']
    applied = set()
    for phase, report in zip(definition['phases'], phases, strict=True):
        operations = {op['id']: op for op in phase.get('operations', [])}
        for item in report['event_date_comparisons']:
            if item['relation'] not in ('partial_overlap', 'disjoint') or item['entry_number'] is None:
                continue
            operation = operations[item['operation_id']]
            basis = historical_reviews.phase_date_review_basis(initial, pack_hash, phase, operation)
            review = historical_reviews.match_phase_date_review(reviews.get(basis), phase, operation, sources)
            item.update(review_basis=basis, review=review)
            if review is not None:
                applied.add(basis)
    return sorted(reviews.keys() - applied)


def _annotate_independent_source_reviews(gaps, events, profile_id, *, bound_frames=None, operations=None):
    """Attach editorial decisions to exact archived narratives in the audit output."""
    if not profile_id:
        return []
    reviews = historical_reviews.read_profile(profile_id, INDEPENDENT_SOURCE_REVIEW_FILE)
    if not reviews:
        return []
    applied = set()
    candidates = [(gap, None) for gap in gaps if gap['status'] == 'missing_event_key']
    for phase_id, frames in (bound_frames or {}).items():
        for frame in frames:
            operation = operations[frame['operation_id']]
            if operation.get('replay_event_digest'):
                candidates.append((frame, {'phase_id': phase_id, **operation}))
    for row, operation in candidates:
        note = historical_reviews.match(events[row['entry_number'] - 1], row['sources'], reviews,
                                        operation=operation)
        if note is None:
            continue
        digest = note['event_digest']
        if digest in applied:
            raise ValueError('独立史料复核无法唯一定位原条目')
        row['independent_review'] = note
        applied.add(digest)
    return sorted(reviews.keys() - applied)


CAPABILITY_MODULES = {
    'multi_axis': ('gentactix/campaign_plan.py', 'gentactix/campaign_scope.py'),
    'logistics_network': ('gentactix/supply.py', 'gentactix/split_supply.py',
                          'gentactix/supply_schedule.py', 'backend/afsim_split_supply.py',
                          'backend/afsim_supply_schedule.py'),
    'command_chain': ('gentactix/initial_command.py', 'gentactix/force_organization.py'),
    'contact_and_bounds': ('gentactix/adjudicator.py', 'gentactix/battlefield.py',
                           'gentactix/operation_boundary.py'),
    'terrain_and_routes': ('gentactix/terrain_process.py', 'gentactix/battle_scope.py',
                           'backend/afsim_terrain.py'),
    'crossing_network': ('gentactix/crossings.py', 'gentactix/crossing_network.py',
                         'backend/afsim_crossing.py', 'backend/afsim_crossing_network.py'),
    'air_operations': ('gentactix/air_assets.py', 'gentactix/air_availability.py',
                       'backend/afsim_air.py'),
}


def code_capabilities():
    """Return code-level support separately from historical data binding."""
    return {name: all((ROOT / relative).is_file() for relative in paths)
            for name, paths in CAPABILITY_MODULES.items()}

# The first field describes the historical problem represented by the local
# source cards, not a claim that the executable model implements it.
REQUIREMENTS = {
    '淞沪会战': ('市区抵抗→沿江登陆→罗店/大场争夺→杭州湾侧背威胁→撤离', '登陆点与到达梯队、沿水网补给、侧翼预警和撤退通道', 'P1'),
    '太原会战': ('平型关/忻口正面牵制与敌后破袭并行→娘子关侧翼失守→撤离', '多轴线协同、交通延误、侧翼突破触发而非八回合存活', 'P1'),
    '平型关伏击战': ('运输纵队进入伏击区→封口分割→近战→脱离', '行军纵队、隐蔽/暴露、伏击区与敌增援；占领桥东不能代表伏击成功', 'P1'),
    '徐州会战总览': ('滕县/临沂/台儿庄并行→日军扩张包围→主力突围', '子战场时间同步、援军到达、合围缺口；总览须拆局部切片', 'P2'),
    '台儿庄战役': ('城内坚守↔临沂阻援→外围反击→敌军撤退', '街区控制、守城消耗与外围合围的时限耦合', 'P1'),
    '武汉会战': ('江上推进与南北岸作战→万家岭局部包围→主力撤离', '江运/要塞/侧翼多轴线、疏散完成度与非战斗减员', 'P2'),
    '万家岭战役': ('深入→局部包围→阻援与收缩→围歼程度判定', '包围封闭度、空投/增援、残部突围；占点不等于歼灭', 'P1'),
    '桂南会战与昆仑关攻坚': ('周边高地争夺→关隘攻坚→阻援→巩固', '山地道路、步炮装协同、增援计时；不得预设旅团全灭', 'P1'),
    '第一次长沙会战': ('多河线迟滞→纵深接近→侧翼反击→日军撤离', '河线分层、进攻补给距离、撤离触发；存活八轮不足以代表会战', 'P2'),
    '第二次长沙会战': ('前沿突破→长沙方向推进→调整与撤出', '与第一次、第三次分开配置部署、通信与撤退条件', 'P2'),
    '第三次长沙会战': ('前沿诱入→长沙守城→外翼向心反击→追击', '炉底/炉壁、多路合围到达同步和补给顶点', 'P1'),
    '百团大战': ('交通破袭→据点攻坚→反扫荡', '铁路网连通/修复、据点警戒、敌反应延迟和根据地损耗', 'P1'),
    '冀中五一反扫荡': ('合围与封锁→隐蔽分散/转移→持续反扫荡', '表面占领与地下组织独立、平民与补给网络、长期追捕成本', 'P2'),
    '豫湘桂战役总览': ('豫中→长衡→桂柳，跨战区铁路轴线推进', '战区交接、铁路/机场网络、有效兵力与指挥失效；拆分阶段', 'P2'),
    '衡阳保卫战': ('外围接敌→多次总攻→援军受阻→守军耗竭', '分次进攻与休整、围城库存、救援时限、撤离/停战选择', 'P1'),
    '敌后局部反攻总览': ('选择局部目标→集中攻坚/打援→巩固根据地', '目标群与区域控制、分散转集中成本；不能压成单桥争夺', 'P2'),
    '车桥战役': ('隐蔽接近→攻点→阻援→巩固/撤出', '攻点/打援两组命令、交通节点、日伪军分别记账', 'P1'),
    '湘西会战': ('山地阻击→航空遮断→局部反击→日军退却', '地面多轴线与航空架次、补给线、目标复核；现有航空仅局部抽象', 'P1'),
    '缅北滇西反攻总览': ('缅北/滇西并行攻坚→交通线贯通', '双战区、河谷道路/据点与航空运输；航空任务不等于战区复原', 'P2'),
    '全面反攻与受降总览': ('反攻命令→地方停火/继续抵抗→缴械登记→交通与城市接收', '地区命令服从、交涉/拒降/缴械状态、受降权限；不得第4轮全局停火', 'P0'),
    '湘江战役': ('渡口抢占→阻击掩护→中央纵队过江→后卫撤离', '分列战斗/非战斗纵队、渡场容量、道路排队与后卫接替', 'P1'),
    '强渡乌江': ('侦察与试渡→夺取桥头→架桥→主力通过', '船/浮桥工程并行、桥头掩护和通行吞吐；不以到出口代替渡江', 'P1'),
    '四渡赤水': ('土城接触与调整→多次渡河/转向→遵义反击→脱离合围', '渡口网络、敌我不完全情报、机动/追堵速度、四阶段可选转向', 'P1'),
    '中央红军巧渡金沙江': ('佯动→夺取渡口与船只→连续摆渡→脱离追击', '船只与班次、追兵时距、隐蔽渡场；非必须歼敌的渡河组织', 'P1'),
    '强渡大渡河与飞夺泸定桥': ('安顺场渡河→两岸分路→奔袭→夺桥→主力通过', '船容量与桥梁状态、两岸时钟、疲劳和敌援到达', 'P1'),
    '懋功会师与雪山草地转移': ('会师→补给/路线分歧→翻山与草地转移→分路', '多路指挥、非战斗损耗、粮食/宿营和战略路线；不能强制持续交战', 'P2'),
    '嘉陵江战役': ('多渡点突击→桥头扩张→纵深发展与分割', '渡点/桥梁网络、主攻与助攻、增援反应；当前突围目标失配', 'P1'),
    '包座战役': ('围点→援军进入→打援→围歼与通道开放', '围点/打援分兵、援军到达、退路控制；当前突围目标失配', 'P1'),
    '腊子口战斗': ('正面压制→攀崖迂回→侧后突击→通路开放', '隘口正面与攀崖可达性、分队同步；不是通用出口移动', 'P1'),
    '直罗镇战役': ('诱入→围点/阻援→突围与围歼', '诱敌判断、封闭退路、俘虏与伤亡分账；当前突围目标失配', 'P1'),
    '百丈关战役': ('初期推进→敌增兵反扑→消耗顶点→撤退重组', '兵力到达、续战阈值、撤退秩序；不能把南下失利简化为向出口移动', 'P1'),
    '红二十五军长征': ('独立转移→多次突围与建基→继续北上→会师', '跨月路线、追堵、补充/脱离与根据地；应拆局部节点', 'P2'),
    '乌蒙山回旋战': ('分路追堵→连续转向与迂回→摆脱包围', '道路图、情报时延、追踪与反追踪、疲劳；固定出口不足', 'P1'),
    '红二六军团抢渡金沙江': ('组织渡口→连续摆渡→转移主力', '渡船吞吐、纵队排队、追兵窗口；无接触不强造交战', 'P1'),
    '甘孜会师至三大主力会师': ('多路集结→北上→先头接应→总部与主力会师', '多军团身份、路线同步、补给与会师判定；会师不是歼灭战', 'P2'),
    '第一次战役': ('隐蔽开进→遭遇→分途反击→稳定战线', '通信管制、接触发现、前锋/后续梯队；通用占点失配', 'P1'),
    '第二次战役': ('诱敌→东西线反击→分割阻击→追击/撤离', '东西线独立、严寒冻伤、追击通道和海运撤离', 'P1'),
    '第三次战役': ('突破既设阵地→追击→城市占领→补给极限', '突破/追击速度、城市时间窗口与向第四次战役传递状态', 'P2'),
    '第四次战役': ('西线迟滞↔东线反击→逐次后撤→新兵团集结', '多线时间换空间、增援到达、攻击补给周期；当前为占点进攻目标', 'P1'),
    '第五次战役': ('第一阶段进攻→东线转兵→补给顶点→转移阻击', '阶段换向、空中遮断、摩托化追击与通信中断；不预设180师结局', 'P1'),
    '夏秋季防御战役': ('夏季进攻→秋季进攻→要点争夺/反坦克→稳定战线', '双时段/双线、洪水与遮断、工事火力及谈判压力', 'P2'),
    '秋季战术反击作战': ('多点有限攻击→反扑争夺→巩固或主动撤出', '目标群、炮兵火力分配、攻克/巩固分开、交替休整', 'P1'),
    '上甘岭战役': ('地表阵地争夺↔坑道存续→补给/换防→反击巩固', '地表/坑道双状态、水弹兵员补给与炮兵周期；存活八轮不等于守住两高地', 'P1'),
    '夏季反击战役含金城战役': ('多阶段反击→金城突破→纵深发展→巩固与停战', '火力准备、突破口/纵深道路、谈判截止及土地巩固', 'P2'),
    '长平之战': ('坚守→指挥调整/出击→佯退→分割断粮→突围或投降', '粮道网络、分割/封闭程度、四十六日围困与投降；保留史料数字口径', 'P2'),
}


def event_association_summary(battle):
    """Measure source associations without creating deployment facts."""
    latest_version = max((row['version'] for row in historical_initial.versions(battle)),
                         key=historical_initial.version_sort_key, default=None)
    # Strict replay merges the selected historical version's operations into
    # a frozen event pack.  Audit that same pack instead of only the base
    # corpus, otherwise a version with newly authored operations appears to
    # have zero event-key bindings even though replay pins them correctly.
    event_source = 'base_dataset'
    pin_error = None
    initial = None
    if latest_version:
        try:
            pinned = history_replay.pin(battle, version=latest_version)
        except (OSError, ValueError) as exc:
            pin_error = str(exc)
        else:
            initial = pinned['initial']
            pack = pinned['pack']
            event_source = 'pinned_version'
    if event_source == 'base_dataset':
        pack = history_replay.dataset(battle)
    if initial is not None:
        definition = initial['definition']
    elif latest_version:
        definition = historical_initial.definition(battle, latest_version)
    else:
        definition = {'phases': [], 'units': []}
    phases = definition['phases']
    operations = [op for phase in phases for op in phase.get('operations', [])]
    operations_by_id = {op['id']: op for op in operations}
    operation_ids = set(operations_by_id)
    events = pack['events']
    reference_points = pack['geo_references']
    references = history_replay._archive_reference_index(pack, initial)
    citations = [(number, event['date_label'], citation)
                 for number, event in enumerate(events, start=1)
                 for citation in history_replay.event_citations(event)]
    locator_gaps = [{'entry_number': number, 'date_label': label, 'source_id': citation.get('id'),
                     'title': citation['title'], 'url': citation.get('url')}
                    for number, label, citation in citations if not citation.get('locator')]

    bound_count = 0
    documents = []
    unresolved_keys = []
    gaps = []
    date_differences = []
    date_reversals = []
    bound_frames = {}
    latest_known_start = None
    latest_known_entry = None
    linked_by_day = {}
    for entry_number, event in enumerate(events, start=1):
        frame_range = history_replay.event_day_bounds(event['date_label'])
        if frame_range:
            if latest_known_start is None or frame_range[0] >= latest_known_start:
                latest_known_start = frame_range[0]
                latest_known_entry = entry_number
            elif frame_range[1] < latest_known_start:
                date_reversals.append({
                    'reference_entry_number': latest_known_entry,
                    'reference_date_label': events[latest_known_entry - 1]['date_label'],
                    'entry_number': entry_number,
                    'date_label': event['date_label'],
                })
        key = event.get('event_key')
        operation = None
        binding_error = None
        if event_source == 'pinned_version':
            try:
                operation = historical_links.frame_binding(initial, event)
            except ValueError as exc:
                binding_error = str(exc)
        if event_source == 'pinned_version' and event.get('archive_entry_id') and binding_error is None:
            # The reference index already validates the sealed document inventory and every entry's content.
            # A full preview would re-validate unrelated events for each document and misattribute their errors.
            document_reference = references.get(entry_number - 1, {})
            documents.append({
                'entry_number': entry_number,
                'archive_entry_id': event['archive_entry_id'],
                'date_label': event['date_label'],
                'sources': history_replay.event_citations(event),
                **{field: document_reference[field] for field in ('document_places', 'document_reported_dates')
                   if field in document_reference},
            })
            continue
        if operation is None:
            if key:
                unresolved_keys.append(key)
            if pin_error is not None:
                status = 'pin_failed'
            elif binding_error is not None:
                status = 'invalid_binding'
            else:
                status = 'unresolved_event_key' if key else 'missing_event_key'
            gaps.append({
                'entry_number': entry_number,
                'date_label': event['date_label'],
                'precision': event['precision'],
                'event_key': key,
                'status': status,
                'sources': [
                    {field: citation[field] for field in ('id', 'title', 'url', 'locator') if field in citation}
                    for citation in history_replay.event_citations(event)
                ],
                **({'binding_error': binding_error} if binding_error else {}),
            })
            continue
        bound_count += 1
        bound_frames.setdefault(operation['phase_id'], []).append({
            'entry_number': entry_number, 'operation_id': key, 'date_label': event['date_label'],
            'sources': history_replay.event_citations(event),
        })
        operation_range = history_replay.event_day_bounds(operation['date']['label'])
        if frame_range and frame_range[0] == frame_range[1]:
            linked_by_day.setdefault(frame_range[0], []).append({
                'entry_number': entry_number,
                'operation_id': key,
                'date_label': event['date_label'],
                'operation_date_label': operation['date']['label'],
                'operation_digest': historical_initial.digest(operation),
            })
        if frame_range and operation_range and frame_range != operation_range:
            date_differences.append({
                'operation_id': key,
                'phase_id': operation['phase_id'],
                'frame_day_range': frame_range,
                'operation_day_range': operation_range,
                'entry_number': entry_number,
                'source_ids': [citation['id'] for citation in history_replay.event_citations(event)
                               if citation.get('id')],
                'review_basis': historical_initial.digest({'event': event, 'operation': operation}),
            })
    document_context_counts = _annotate_event_document_context(bound_frames, gaps, documents, references)
    documents_by_cursor = {document['entry_number'] - 1: document for document in documents}
    for frame in (frame for frames in bound_frames.values() for frame in frames):
        if links := frame.get('related_documents'):
            operation = operations_by_id[frame['operation_id']]
            frame['document_comparisons'] = [
                history_replay.event_document_comparison(frame, operation, link, documents_by_cursor[link['cursor']])
                for link in links
            ]

    scope_review_path = ROOT / 'data/history_replay/date_scope_reviews.json'
    scope_registry = json.loads(scope_review_path.read_text(encoding='utf-8')) if scope_review_path.is_file() else {}
    scope_reviews = scope_registry.get(initial['profile_id'], {}) if initial else {}
    if not isinstance(scope_reviews, dict) or any(
            not isinstance(review, dict)
            or review.get('disposition') != 'editorial_window'
            or not isinstance(review.get('reason'), str) or not review['reason'].strip()
            or not isinstance(review.get('source_ids'), list) or not review['source_ids']
            or any(not isinstance(source_id, str) or not source_id for source_id in review['source_ids'])
            for review in scope_reviews.values()):
        raise ValueError('日期范围复核意见格式错误')
    for difference in date_differences:
        basis = difference['review_basis']
        review = scope_reviews.get(basis)
        if review and not set(review['source_ids']) <= set(difference['source_ids']):
            raise ValueError('日期范围复核引用了本帧未登记的出处')
        difference['review'] = review
    stale_scope_reviews = sorted(set(scope_reviews) - {row['review_basis'] for row in date_differences})

    same_day_binding_review = []
    review_path = ROOT / 'data/history_replay/same_day_reviews.json'
    review_registry = json.loads(review_path.read_text(encoding='utf-8')) if review_path.is_file() else {}
    saved_reviews = review_registry.get(initial['profile_id'], {}) if initial else {}
    if not isinstance(saved_reviews, dict) or any(
            not isinstance(review, dict)
            or review.get('disposition') not in ('keep_separate', 'scope_differs')
            or not isinstance(review.get('reason'), str) or not review['reason'].strip()
            for review in saved_reviews.values()):
        raise ValueError('同日史料复核意见格式错误')
    for gap in gaps:
        if gap['status'] != 'missing_event_key':
            continue
        bounds = history_replay.event_day_bounds(gap['date_label'])
        if bounds and bounds[0] == bounds[1] and bounds[0] in linked_by_day:
            event = events[gap['entry_number'] - 1]
            matches = linked_by_day[bounds[0]]
            comparison = [(events[match['entry_number'] - 1], match['operation_digest'])
                          for match in matches]
            basis = historical_initial.digest({'entry': event, 'matches': comparison})
            same_day_binding_review.append({
                'entry_number': gap['entry_number'],
                'day': bounds[0],
                'date_label': gap['date_label'],
                'event': event['event'],
                'sources': gap['sources'],
                'linked_frames': [
                    {**match, 'event': linked['event'], 'sources': history_replay.event_citations(linked)}
                    for match, (linked, _) in zip(matches, comparison)
                ],
                'review_basis': basis,
                'review': saved_reviews.get(basis),
            })
    stale_reviews = sorted(set(saved_reviews) - {row['review_basis'] for row in same_day_binding_review})
    reviewed_entries = {row['entry_number'] for row in same_day_binding_review if row['review'] is not None}
    independent_stale = _annotate_independent_source_reviews(
        gaps, events, initial['profile_id'] if initial else None, bound_frames=bound_frames, operations=operations_by_id)
    review_counts = dict.fromkeys(EVENT_REVIEW_STATUSES, 0)
    for gap in gaps:
        if gap['status'] != 'missing_event_key':
            review_status = 'integrity_issue'
        elif gap.get('related_documents'):
            review_status = 'document_context'
        elif gap['entry_number'] in reviewed_entries or gap.get('independent_review'):
            review_status = 'reviewed_separate'
        else:
            review_status = 'unassessed'
        gap['review_status'] = review_status
        review_counts[review_status] += 1
    bound_operations = {frame['operation_id'] for frames in bound_frames.values() for frame in frames}
    fact_reviews = unit_fact_review_rows(definition, bound_operations)
    evidence_scope_counts = unit_fact_scope_counts(fact_reviews)
    unit_fact_gap_counts = {
        field: sum(field in review['missing'] for review in fact_reviews) for field in UNIT_FACT_FIELDS
    }
    anchor_matches = []
    operation_scope_gaps, hierarchy_overlap_candidates = operation_scope_audit(definition)
    for op in operations:
        for place in op.get('places', []):
            reference = anchors.resolve_place_reference(place.get('name'), reference_points=reference_points)
            if reference:
                anchor_matches.append({'operation_id': op.get('id'),
                                       'place': place.get('name'),
                                       'anchor': reference['name'],
                                       'match': reference['match']})
    unit_fact_priority_counts = {'P1': 0, 'P2': 0, 'P3': 0}
    for scope, total in evidence_scope_counts.items():
        unit_fact_priority_counts[UNIT_FACT_EVIDENCE_PRIORITIES[scope]] += total
    phase_event_coverage = []
    phase_evidence = phase_unit_evidence(definition, bound_frames)
    measurement_references = definition.get('archive_measurement_figures', {}) if initial else {}
    reference_documents = definition.get('archive_reference_documents', {}) if initial else {}
    document_numbers = {event['archive_entry_id']: number for number, event in enumerate(events, start=1)
                        if 'archive_entry_id' in event}
    for phase in phases:
        phase_id = phase['id']
        registered = [op['id'] for op in phase.get('operations', [])]
        frames = bound_frames.get(phase_id, [])
        matched = {frame['operation_id'] for frame in frames}
        binding_gaps = [key for key in registered if key not in matched]
        if not registered:
            status = 'no_registered_events'
        elif binding_gaps:
            status = 'binding_gap'
        else:
            status = 'registered_events_bound'
        phase_citations = [{**ref, 'title': definition['sources'][ref['source_id']]['title'],
                            'url': definition['sources'][ref['source_id']]['url']} for ref in phase['evidence']]
        archive_document_entries = [{'document_id': identity, 'entry_number': document_numbers.get(identity)}
                                    for identity in phase.get('archive_document_ids', [])]
        measurement_documents = []
        for measurement in phase.get('measurements', []):
            if ref := measurement_references.get(measurement['id']):
                measurement_documents.append({'measurement_id': measurement['id'],
                    'document_id': ref['document_id'], 'entry_number': document_numbers[ref['document_id']]})
        document_comparisons = _phase_document_date_comparisons(
            phase, archive_document_entries + measurement_documents, events) if initial else []
        phase_event_coverage.append({
            'phase_id': phase_id, 'phase_label': phase['label'], 'phase_date': phase['date'],
            'phase_role': _phase_role(phase),
            'phase_scope': phase['scope'], 'has_declared_window': 'execution_window' in phase,
            **({'archive_only': True} if phase.get('archive_only') else {}),
            **({'archive_document_entries': archive_document_entries}
               if 'archive_document_ids' in phase else {}),
            **({'measurement_documents': measurement_documents} if measurement_documents else {}),
            **({'reference_documents': [dict(document_id=identity, entry_number=document_numbers.get(identity),
                                            document_scope=scope) for identity, scope in reference_docs.items()]}
               if (reference_docs := reference_documents.get(phase_id)) else {}),
            **({'document_date_comparisons': document_comparisons} if document_comparisons else {}),
            'phase_citations': phase_citations, 'status': status,
            'registered_event_ids': registered, 'frames': frames, 'binding_gaps': binding_gaps,
            'unit_evidence': phase_evidence[phase_id],
            'event_date_comparisons': _phase_event_date_comparisons(phase, frames),
        })
    phase_date_stale_reviews = _annotate_phase_date_reviews(phase_event_coverage, initial, pack['dataset_hash'])
    return {
        'latest_source_version': latest_version,
        'source_event_count': len(events),
        'citation_count': len(citations),
        'citations_missing_id': sum(not citation.get('id') for _, _, citation in citations),
        'citations_missing_locator': len(locator_gaps),
        'citation_locator_gaps': locator_gaps,
        'source_events_with_event_key': sum(bool(e.get('event_key')) for e in events),
        'source_events_bound': bound_count,
        'source_archive_documents': len(documents),
        'archive_documents_with_places': sum(bool(doc.get('document_places')) for doc in documents),
        'archive_document_place_references': sum(len(doc.get('document_places', [])) for doc in documents),
        'archive_documents_with_unit_mentions': sum(
            any(place.get('unit_mentions') for place in doc.get('document_places', [])) for doc in documents),
        'archive_document_place_unit_mentions': sum(
            len(place.get('unit_mentions', [])) for doc in documents for place in doc.get('document_places', [])),
        'archive_document_place_organization_mentions': sum(
            mention.get('kind') == 'organization'
            for doc in documents for place in doc.get('document_places', []) for mention in place.get('unit_mentions', [])),
        'archive_documents': documents,
        'source_events_unbound': len(gaps),
        'source_event_review_counts': review_counts,
        'source_events_with_document_context': document_context_counts['unbound']['with_document'],
        'event_document_context_by_binding': document_context_counts,
        'unbound_events_missing_source_locator': sum(
            not any(source.get('locator') for source in row['sources']) for row in gaps),
        'source_events_unresolved_keys': len(unresolved_keys),
        'source_events_invalid_bindings': sum(row['status'] == 'invalid_binding' for row in gaps),
        'unresolved_event_keys': unresolved_keys,
        'event_dataset_hash': pack['dataset_hash'],
        'event_binding_gaps': gaps,
        'same_day_binding_review': same_day_binding_review,
        'same_day_review_stale': stale_reviews,
        **({'independent_review_stale': independent_stale} if independent_stale else {}),
        'same_day_binding_review_scope': '已复核条目保留现有记录；按相同史料与关联操作保留复核结论。时间相同不自动关联。',
        'date_scope_differences': date_differences,
        'date_scope_review_stale': stale_scope_reviews,
        'date_reversals': date_reversals,
        'event_source': event_source,
        'pin_error': pin_error,
        'latest_operation_count': len(operations),
        'phase_event_coverage': phase_event_coverage,
        'archival_phase_link_count': sum(
            item['phase']['relation'] == 'later'
            for record in references.values() for item in record.get('related_phase_events', [])),
        'archival_event_transitions': _archival_event_transitions(definition, bound_frames),
        'archival_event_transition_scope': '事件中的接替与任务变化，跨阶段的人员、装备与库存继承仍待核。',
        'phase_event_date_stale_reviews': phase_date_stale_reviews,
        'phase_event_date_scope': '比较档案所载阶段日期与结构化事件日期。部分重叠须复核，缺载保持未知；声明窗口不参与。',
        'operation_scope_gap_count': len(operation_scope_gaps),
        'operation_scope_gaps': operation_scope_gaps,
        'hierarchy_overlap_candidate_count': len(hierarchy_overlap_candidates),
        'hierarchy_overlap_unresolved_count': sum(
            candidate['disposition'] != 'reference_declared'
            for candidate in hierarchy_overlap_candidates),
        'hierarchy_overlap_candidates': hierarchy_overlap_candidates,
        'unit_fact_gap_count': sum(unit_fact_gap_counts.values()),
        'units_with_fact_gaps': len(fact_reviews),
        'fact_gap_counts': unit_fact_gap_counts,
        'fact_gap_evidence_scope_counts': evidence_scope_counts,
        'source_bound_fact_gap_count': evidence_scope_counts['participant'],
        'unit_fact_priority_counts': unit_fact_priority_counts,
        'phases_with_geographic_scope': sum(bool(phase.get('geographic_scope')) for phase in phases),
        'phase_scopes_with_center': sum(
            isinstance(phase.get('geographic_scope'), dict)
            and isinstance(phase['geographic_scope'].get('center'), dict)
            and all(key in phase['geographic_scope']['center'] for key in ('lat', 'lng'))
            for phase in phases),
        'phase_scope_kinds': sorted({
            phase['geographic_scope'].get('kind')
            for phase in phases
            if isinstance(phase.get('geographic_scope'), dict)
            and phase['geographic_scope'].get('kind')
        }),
        'operations_with_unit_ids': sum(bool(op.get('unit_ids')) for op in operations),
        'operations_with_unit_scopes': sum(isinstance(op.get('unit_scopes'), dict) for op in operations),
        'operations_with_places': sum(bool(op.get('places')) for op in operations),
        'operations_with_position_references': sum(
            any(place.get('position') is not None for place in op.get('places', []))
            for op in operations),
        'operations_with_catalog_anchor_references': len({row['operation_id'] for row in anchor_matches}),
        'catalog_anchor_matches': anchor_matches,
        'source_keys_matching_latest_operations': sum(
            e.get('event_key') in operation_ids for e in events if e.get('event_key')),
        'scope': '事件绑定测量只统计来源身份、投入范围和地名参考；不生成本帧部署、人数或战损。',
    }


def capability_summary(event_association, *, open_unit_count, campaign_window_registered):
    """Report support/binding/template facts without certifying effectiveness."""
    return {
        'code_support': code_capabilities(),
        'historical_binding': {
            'unit_scope': event_association['operations_with_unit_scopes'] > 0,
            'named_place': event_association['operations_with_places'] > 0,
            'coordinate_reference': event_association['operations_with_position_references'] > 0,
            'catalog_anchor_reference': event_association['operations_with_catalog_anchor_references'] > 0,
            'phase_scope': event_association['phase_scopes_with_center'] > 0,
            'event_key_match': event_association['source_events_bound'] > 0,
        },
        'executable_template': {
            'campaign_window_registered': bool(campaign_window_registered),
            'open_execution_units': open_unit_count,
            'full_campaign_model': False,
        },
        'scope': '代码存在不等于本战役已绑定资料；模板可执行不等于历史部署、效能或战损已验收。',
    }


def audit():
    rows = []
    for spec in combined_arms.catalog():
        battle = spec['battle']; short = battle.split('-')[1] if '-' in battle else battle
        process, missing, priority = REQUIREMENTS[short]
        source = history_replay.dataset(battle)
        frames = [history_replay.frame(battle, i) for i in range(len(source['events']))]
        initial = spec['initial_state']
        labels = [u['name'] for team in ('red_units', 'blue_units') for u in initial[team]]
        association = event_association_summary(battle)
        from gentactix import campaign_windows
        campaign_window_registered = bool(campaign_windows.catalog(battle))
        rows.append({'battle': battle, 'card': 'corpus/' + battle + '.md',
            'source_event_count': len(frames), 'structured_force_records': len(source['forces']),
            'event_association': association,
            'replay_unit_counts': sorted({len(f['red_units']) + len(f['blue_units']) for f in frames}),
            'open_model': spec['combined_rules']['version'], 'open_goal_profile': spec['combined_rules']['goal_profile'],
            'open_unit_count': len(labels), 'open_units_all_synthetic_labels': all('教学' in x for x in labels),
            'open_seconds_per_turn': sim_clock.duration_seconds(spec['time_step']), 'open_deadline_turn': spec['deadline_turn'],
            'process_assessment': '尚不能重现完整历史作战过程',
            'required_process_design': process, 'missing_process_design': missing, 'priority': priority,
            'capabilities': capability_summary(association, open_unit_count=len(labels),
                                               campaign_window_registered=campaign_window_registered),
            'assessment_basis': '执行初态/目标/事件帧与本地史料卡的合同审计；非逐场真实模型或历史效能验收'})
    assert len(rows) == len(REQUIREMENTS) == 45
    assert all((ROOT / r['card']).is_file() for r in rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'docs/历史过程逐场审计.json')
    parser.add_argument('--document-date-csv', type=Path, help='Export the sealed document date review inventory')
    parser.add_argument('--phase-evidence-csv', type=Path, help='Export per-stage sources and sealed replay addresses')
    parser.add_argument('--event-document-csv', type=Path, help='Export event and document comparison candidates')
    args = parser.parse_args()
    target = args.output
    outputs = [path.resolve() for path in
               (target, args.document_date_csv, args.phase_evidence_csv, args.event_document_csv) if path]
    if len(set(outputs)) != len(outputs):
        parser.error('过程审计 JSON 与各 CSV 需写入不同文件')
    rows = audit()
    coverage_by_role = phase_event_coverage_by_role(rows)
    document_date_counts = phase_document_date_totals(rows)
    reported_dates = [record for row in rows for document in row['event_association']['archive_documents']
                      for record in document.get('document_reported_dates', ())]
    reported_date_counts = {
        'planned': sum(record['kind'] == 'planned' for record in reported_dates),
        'reported': sum(record['kind'] == 'reported' for record in reported_dates),
        'undated': sum(record['bounds'] is None and not record.get('source_date_label') for record in reported_dates),
        'literal_without_bounds': sum(record['bounds'] is None and bool(record.get('source_date_label'))
                                      for record in reported_dates),
    }
    review_rows = document_date_review_rows(rows)
    review_summary = {
        'total': len(review_rows),
        'status_counts': dict(Counter(row['date_status'] for row in review_rows)),
        'review_candidates': sum(row['review_candidate'] for row in review_rows),
    }
    if args.document_date_csv:
        write_document_date_review_csv(args.document_date_csv, review_rows)
    if args.phase_evidence_csv:
        write_phase_evidence_review_csv(args.phase_evidence_csv, phase_evidence_review_rows(rows))
    document_context = event_document_context_totals(rows)
    event_review_rows = event_document_review_rows(rows)
    event_document_review = dict(Counter(row['review_status'] for row in event_review_rows))
    event_position_review = dict(Counter(row['position_review_status'] for row in event_review_rows))
    if args.event_document_csv:
        write_event_document_review_csv(args.event_document_csv, event_review_rows)
    target.write_text(json.dumps({
        'scope': '原CA兼容模板与严格事件帧的合同审计；DSH派生配置另行验收，不代表史料全部重新核实',
        'phase_event_coverage_by_role': coverage_by_role,
        'phase_document_date_comparison_counts': document_date_counts,
        'document_reported_date_counts': reported_date_counts,
        'document_date_review': review_summary,
        'event_document_context_by_binding': document_context,
        'event_document_review_candidates': event_document_review,
        'event_position_review_status': event_position_review,
        'battles': rows,
    }, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'catalog': len(rows), 'with_structured_force_records': sum(r['structured_force_records'] > 0 for r in rows),
        'synthetic_open_initials': sum(r['open_units_all_synthetic_labels'] for r in rows),
        'replay_frames': sum(r['source_event_count'] for r in rows),
        'versioned_replay_frames': sum(r['event_association']['source_event_count'] for r in rows),
        'phase_event_coverage_counts': dict(Counter(stage['status'] for row in rows
             for stage in row['event_association']['phase_event_coverage'])),
        'phase_event_coverage_by_role': coverage_by_role,
        'archive_only_phases': sum(
            stage.get('archive_only', False) for row in rows
            for stage in row['event_association']['phase_event_coverage']),
        'phase_event_date_comparison_counts': phase_event_date_totals(rows),
        'phase_document_date_comparison_counts': document_date_counts,
        'document_reported_date_counts': reported_date_counts,
        'document_date_review': review_summary,
        'phase_event_date_review_counts': phase_event_date_review_totals(rows),
        'archival_event_transition_records': sum(len(row['event_association']['archival_event_transitions']) for row in rows),
        'archival_event_transitions_with_entries': sum(
            record['entry_number'] is not None for row in rows
            for record in row['event_association']['archival_event_transitions']),
        'window_phases_without_registered_events': sum(
            stage['has_declared_window'] and stage['status'] == 'no_registered_events'
            for row in rows for stage in row['event_association']['phase_event_coverage']),
        **{field: sum(row['event_association'][field] for row in rows)
           for field in ('citation_count', 'citations_missing_id', 'citations_missing_locator',
                         'archival_phase_link_count', 'archive_documents_with_unit_mentions',
                         'archive_document_place_unit_mentions', 'archive_document_place_organization_mentions')},
        'versioned_archive_documents': sum(r['event_association']['source_archive_documents'] for r in rows),
        'archive_documents_with_places': sum(r['event_association']['archive_documents_with_places'] for r in rows),
        'archive_document_place_references': sum(r['event_association']['archive_document_place_references'] for r in rows),
        'event_binding_gaps': sum(r['event_association']['source_events_unbound'] for r in rows),
        'source_event_review_counts': event_review_totals(rows),
        'source_events_with_document_context': sum(r['event_association']['source_events_with_document_context'] for r in rows),
        'event_document_context_by_binding': document_context,
        'event_document_review_candidates': event_document_review,
        'event_position_review_status': event_position_review,
        'date_reversals': sum(len(r['event_association']['date_reversals']) for r in rows),
        'date_scope_differences': sum(len(r['event_association']['date_scope_differences']) for r in rows),
        'date_scope_pending': sum(candidate['review'] is None for row in rows
                                  for candidate in row['event_association']['date_scope_differences']),
        'date_scope_stale_reviews': sum(len(r['event_association']['date_scope_review_stale']) for r in rows),
        'same_day_binding_review_entries': sum(len(r['event_association']['same_day_binding_review']) for r in rows),
        'same_day_reviewed_entries': sum(
            bool(candidate['review']) for row in rows for candidate in row['event_association']['same_day_binding_review']),
        'same_day_stale_review_entries': sum(len(r['event_association']['same_day_review_stale']) for r in rows),
        'independent_reviewed_entries': sum(
            sum(bool(gap.get('independent_review')) for gap in row['event_association']['event_binding_gaps'])
            + sum(bool(frame.get('independent_review')) for phase in row['event_association']['phase_event_coverage']
                  for frame in phase['frames'])
            for row in rows),
        'independent_stale_review_entries': sum(
            len(row['event_association'].get('independent_review_stale', [])) for row in rows),
        'unbound_events_missing_source_locator': sum(
            r['event_association']['unbound_events_missing_source_locator'] for r in rows),
        'battles_missing_source_locator': sum(
            r['event_association']['unbound_events_missing_source_locator'] > 0 for r in rows),
        'replay_frames_with_units': sum(any(r['replay_unit_counts']) for r in rows),
        'source_events_with_unit_keys': sum(r['event_association']['source_events_with_event_key'] for r in rows),
        'operations_with_scopes': sum(r['event_association']['operations_with_unit_scopes'] for r in rows),
        'operations_with_position_references': sum(r['event_association']['operations_with_position_references'] for r in rows),
        'output': str(target)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
