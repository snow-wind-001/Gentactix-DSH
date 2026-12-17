"""Read-only campaign catalogue audit; no sessions, keys, model or engine calls.

Counts are structural evidence, not certification of historical accuracy.
Default and latest source versions are reported separately; no migration occurs.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gentactix import campaign_scope, historical_initial as hi, historical_operations as ho
from gentactix.historical_version_review import archive_version_difference


def children_coverage_counts(units):
    """Count explicit parent-child coverage declarations without filling gaps.

    Missing metadata is intentionally not treated as complete.  The audit is
    a source review, so an absent declaration remains outside the declared
    counts and is reported separately as ``undeclared``.
    """
    counts = Counter(complete=0, partial=0, unknown=0, undeclared=0)
    for unit in units:
        counts[hi.children_coverage_status(unit)] += 1
    return dict(counts)


def registered_parent_coverage(units):
    """Describe direct archival links and the scope declared for each listed parent."""
    return [row for row in hi.direct_children_coverage(units).values()
            if hi.has_parent_coverage(row)]


def parent_selection_review(units, selected):
    """Distinguish a registered child from any selected descendant in its branch."""
    index = {unit['id']: unit for unit in units}
    coverage = hi.direct_children_coverage(units)
    chosen = set(selected)
    represented = {}
    for leaf in chosen:
        branch = leaf
        while (parent := index[branch]['parent_id']) is not None:
            represented.setdefault(parent, set()).add(branch)
            branch = parent
    rows = []
    for unit in units:
        identity = unit['id']
        if identity not in represented or identity in chosen or unit['role'] not in ('formation', 'support'):
            continue
        record = coverage[identity]
        direct = [row['id'] for row in record['registered_direct_children']]
        branches = represented[identity]
        rows.append({
            'parent_id': identity,
            'coverage_status': record['coverage_status'],
            'direct_children_selected': [child for child in direct if child in chosen],
            'branches_with_deeper_selections_only': [child for child in direct if child in branches and child not in chosen],
            'unrepresented_direct_branches': [child for child in direct if child not in branches],
            'declared_direct_list_selected': (record['coverage_status'] == 'complete'
                and set(record['covered_child_ids']) == set(direct) and set(direct) <= chosen),
        })
    return rows


def parent_selection_totals(rows):
    return {
        'parents_reviewed': len(rows),
        'parents_without_complete_direct_list_declaration': sum(row['coverage_status'] != 'complete' for row in rows),
        'parents_with_unrepresented_direct_branches': sum(bool(row['unrepresented_direct_branches']) for row in rows),
        'parents_with_deeper_selections_only_in_a_branch': sum(bool(row['branches_with_deeper_selections_only'])
                                                              for row in rows),
        'parents_with_declared_direct_list_selected': sum(row['declared_direct_list_selected'] for row in rows),
    }


def inspect(battle, version, legacy_objectives=None):
    definition = hi.definition(battle, version)
    units = definition['units']
    index = {u['id']: u for u in units}
    phases = []
    campaign_snapshot = None
    for phase in definition['phases']:
        world = hi.initial(battle, phase['id'], version=version)
        snapshot = world['historical_initial']
        if not phase.get('archive_only'):
            campaign_snapshot = snapshot
        factual_readiness = hi.readiness(world)
        guidance_error = None
        integrity_error = None
        try:
            guidance = ho.objective_guidance(snapshot)
        except ValueError as exc:
            guidance, guidance_error = None, str(exc)
            if isinstance(exc, ho.GuidanceEvidenceError):
                integrity_error = exc
        row = {'id': phase['id'], 'label': phase['label'],
               **({'archive_only': True} if phase.get('archive_only') else {}),
               'execution_window': phase.get('execution_window'),
               'geographic_scope': phase.get('geographic_scope'),
               'process_requirements': [r['kind'] for r in phase.get('process_requirements', [])],
               'interaction':phase.get('interaction'),
               'objective_guidance': guidance,
               'objective_guidance_error': guidance_error,
               'process_ready': bool(factual_readiness['ready_for_process_simulation']),
               'process_readiness_missing': list(factual_readiness['missing']),
               'template_ready': False, 'actors': [], 'error': None}
        try:
            if integrity_error is not None:
                raise integrity_error
            row['actors'] = list(ho.configuration_template(snapshot)['actors'])
            row['template_ready'] = True
            row['sides'] = dict(Counter(index[i]['team'] for i in row['actors']))
        except (ValueError, KeyError, TypeError) as exc:
            row['error'] = str(exc)
            row['error_type'] = 'ValueError' if isinstance(exc, ho.GuidanceUnavailable) else type(exc).__name__
        phases.append(row)
    try:
        if campaign_snapshot is None:
            raise ValueError('本档案仅有史料附录阶段')
        selected = campaign_scope.select(campaign_snapshot)
        campaign = {'selection_ready': True, 'actors': selected,
                    'sides': dict(Counter(index[i]['team'] for i in selected)), 'error': None}
    except ValueError as exc:
        campaign = {'selection_ready': False, 'actors': [], 'sides': {}, 'error': str(exc)}
    parents = parent_selection_review(units, campaign['actors'])
    campaign['excluded_formation_ancestors'] = [row['parent_id'] for row in parents]
    campaign['parent_scope_review'] = parents
    campaign['parent_scope_summary'] = parent_selection_totals(parents)
    campaign['caveat'] = '累计地面候选去重，不证明同日到场、下级完整或会战配置可执行。'
    fact_counts = {field: sum(u['facts'][field]['value'] is not None for u in units)
                   for field in ('personnel', 'equipment', 'position')}
    positions = Counter((u['facts']['position']['value'] or {}).get('kind', 'unknown') for u in units)
    measurements=[r for p in definition['phases'] for r in p.get('measurements',[])]
    path = ROOT / 'data/historical_initial' / definition['id'] / (version + '.json')
    return {'id': definition['id'], 'version': version, 'battle': battle,
            'file': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'nodes': len(units), 'roles': dict(Counter(u['role'] for u in units)),
            'parent_links': sum(u['parent_id'] is not None for u in units),
            'children_coverage': children_coverage_counts(units),
            'registered_parent_coverage': registered_parent_coverage(units),
            'source_records': len(definition['sources']),
            'coverage': definition['coverage'], 'non_null_facts': fact_counts,
            'position_kinds': dict(positions), 'phases': phases, 'campaign_selection': campaign,
            'scoped_measurements':{'count':len(measurements),
                'by_metric':dict(Counter(r['metric'] for r in measurements)),
                'by_statistic':dict(Counter(r['statistic'] for r in measurements)),
                'scope':'阶段数值资料；不计入开局non_null_facts，不证明全建制兵额、当前库存或历史标定。'}}


def totals(rows):
    return {'profiles': len(rows), 'nodes': sum(r['nodes'] for r in rows),
            'phases': sum(len(r['phases']) for r in rows),
            'archive_only_phases': sum(p.get('archive_only', False) for r in rows for p in r['phases']),
            'template_ready_phases': sum(p['template_ready'] for r in rows for p in r['phases']),
            'process_ready_phases': sum(p['process_ready'] for r in rows for p in r['phases']),
            'profiles_with_local_template': sum(any(p['template_ready'] for p in r['phases']) for r in rows),
            'noncontact_ready_phases':sum(p['template_ready'] and bool(p['interaction']) for r in rows for p in r['phases']),
            'campaign_selection_ready': sum(r['campaign_selection']['selection_ready'] for r in rows),
            'coverage_all_true': sum(all(r['coverage'][k] for k in
                ('order_of_battle_complete', 'opening_deployment_complete', 'strength_complete')) for r in rows),
            'non_null_facts': {k: sum(r['non_null_facts'][k] for r in rows)
                               for k in ('personnel', 'equipment', 'position')},
            'position_kinds': dict(sum((Counter(r.get('position_kinds', {})) for r in rows), Counter())),
            'children_coverage': dict(sum((Counter(r['children_coverage']) for r in rows), Counter())),
            'registered_parent_coverage': dict(Counter(
                parent['coverage_status'] for row in rows for parent in row['registered_parent_coverage'])),
            'campaign_parent_scope_summary': parent_selection_totals([
                parent for row in rows for parent in row['campaign_selection']['parent_scope_review']]),
            'roles': dict(sum((Counter(r['roles']) for r in rows), Counter())),
            'scoped_measurements':sum(r['scoped_measurements']['count'] for r in rows),
            'local_actor_distribution': dict(sorted(Counter(len(p['actors']) for r in rows
                for p in r['phases'] if p['template_ready']).items()))}


def audit():
    rows = []
    for record in sorted(hi.catalog(), key=lambda r: r['profile_id']):
        folder = ROOT / 'data/historical_initial' / record['profile_id']
        versions = sorted((p.stem for p in folder.glob('*.json')), key=hi.version_sort_key)
        # Inspect ALL stored versions, including superseded ones: malformed data must fail loudly.
        for version in versions:
            row = inspect(record['battle'], version)
            row.update(is_default=version == record['version'], is_latest=version == versions[-1])
            rows.append(row)
    editorial = {}
    for series in ('anti_japanese_war', 'long_march'):
        root = ROOT / 'data' / series
        counts={}
        for name in ('forces.csv', 'timeline.csv', 'figures.csv', 'verification_gaps.csv'):
            with (root / name).open(encoding='utf-8', newline='') as handle:
                counts[name]=len(list(csv.DictReader(handle)))
        editorial[series] = counts
        editorial[series]['sources'] = len(json.loads((root / 'sources.json').read_text())['sources'])
    paths = [ROOT / r['file'] for r in rows]
    paths += [ROOT / p for p in ('data/historical_initial/index.json', 'data/historical_objectives.json',
        'data/historical_objective_bindings.json',
        'gentactix/historical_initial.py', 'gentactix/historical_operations.py', 'gentactix/campaign_scope.py',
        'gentactix/force_organization.py', 'gentactix/phase_continuity.py', 'backend/phase_routes.py',
        'backend/afsim_state.py', 'backend/scenario_builder.py', 'backend/scenario_assembly.py',
        'tools/qa/campaign_readiness_audit.py')]
    for series in ('anti_japanese_war', 'long_march'):
        paths.extend(ROOT / 'data' / series / name for name in
            ('sources.json', 'scenarios.json', 'forces.csv', 'timeline.csv', 'figures.csv', 'verification_gaps.csv'))
    # A cumulative two-sided selection failure is not a failed local transfer.
    # Report registered windows independently; none of these are execution tests.
    from gentactix import campaign_windows as cw
    windows=[]
    for path in sorted(cw.DATA_ROOT.glob('*/*.json')):
        value=json.loads(path.read_text());pin=cw.pin(value['id'],value['version'])
        snapshot=hi.initial(value['battle'],value['start_phase_id'],version=value['historical_initial']['version'])['historical_initial']
        template=ho.configuration_template(snapshot,'campaign',window=pin,termination_mode='objectives')
        parent_summary = parent_selection_totals(parent_selection_review(snapshot['definition']['units'], template['actors']))
        windows.append(dict(id=value['id'],version=value['version'],battle=value['battle'],actors=len(template['actors']),
            source_version=snapshot['version'],interaction=ho.interaction_scope(snapshot),
            template_ready=True,execution_verified=False,parent_scope_summary=parent_summary))
        paths.append(path)
    latest_window_versions = {}
    for row in windows:
        previous = latest_window_versions.get(row['id'])
        if previous is None or hi.version_sort_key(row['version']) > hi.version_sort_key(previous['version']):
            latest_window_versions[row['id']] = row
    window_binding_lag = []
    latest_initial_versions = {row['battle']: row for row in rows if row['is_latest']}
    objective_profiles = json.loads(ho.OBJECTIVE_BINDINGS_PATH.read_bytes())['profiles']
    for row in latest_window_versions.values():
        battle = row['battle']
        latest_row = latest_initial_versions[battle]
        latest_initial = latest_row['version']
        if row['source_version'] != latest_initial:
            objectives = objective_profiles[latest_row['id']]
            difference = archive_version_difference(
                hi.definition(battle, row['source_version']), hi.definition(battle, latest_initial),
                objectives.get(row['source_version']), objectives.get(latest_initial),
            )
            window_binding_lag.append({
                'id': row['id'],
                'version': row['version'],
                'bound_initial_version': row['source_version'],
                'latest_initial_version': latest_initial,
                **difference,
                'scope': '只读比较档案定义与目标登记；窗口继续使用绑定版本。',
            })
    failures = [{'profile': r['id'], 'version': r['version'], 'phase': p['id'],
                 'type': p['error_type'], 'error': p['error']} for r in rows for p in r['phases']
                if p.get('error_type') not in (None, 'ValueError')]
    window_counts = Counter(row['battle'] for row in windows)
    window_ids = Counter(row['battle'] for row in latest_window_versions.values())
    coverage_by_profile = [{
        'id': row['id'], 'latest_initial_version': row['version'],
        'local_template_phases': sum(phase['template_ready'] for phase in row['phases']),
        'campaign_selection_ready': row['campaign_selection']['selection_ready'],
        'registered_window_ids': window_ids[battle],
        'registered_window_versions': window_counts[battle],
        **row['campaign_selection']['parent_scope_summary'],
    } for battle, row in sorted(latest_initial_versions.items(), key=lambda pair: pair[1]['id'])]
    return {'format': 'campaign-structural-audit-1', 'created_at': datetime.now(timezone.utc).isoformat(),
            'scope': '只检查本地来源结构与模板入口；未联网复核原件，未运行真实模型或完整历史会战；不读取存档和配置。',
            'readiness_warning': 'hi.readiness固定返回过程未认证，不能把该字段当全场景实测成绩；累计序列、局部非接敌模板、注册窗口分别统计，未运行真实模型或物理过程。',
            'all_version_count': len(rows), 'defaults': totals([r for r in rows if r['is_default']]),
            'latest': totals([r for r in rows if r['is_latest']]), 'editorial': editorial,
            'window_binding_lag': sorted(window_binding_lag, key=lambda row: row['id']),
            'unexpected_template_errors': failures,
            'registered_windows':windows,
            'coverage_by_profile': coverage_by_profile,
            'input_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            'versions': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / '.cache/qa/campaign-architecture-2026-10-31')
    parser.add_argument('--require-template-health', action='store_true',
                        help='Exit 1 after writing report if a template raises an unexpected exception')
    args = parser.parse_args()
    report = audit()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'catalogue.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    fields = ['id', 'battle', 'default_version', 'latest_version', 'default_nodes', 'latest_nodes',
              'local_phases', 'local_leaf_counts', 'campaign_selection_ready', 'campaign_error',
              'registered_window_ids', 'registered_window_versions',
              'campaign_red', 'campaign_blue', 'known_personnel',
              'known_equipment', 'known_position', 'position_area_reference_count', 'coverage_complete', 'coverage_partial',
              'coverage_unknown', 'coverage_undeclared', 'formation_ancestors_excluded', 'source_notes',
              'parents_without_complete_direct_list_declaration', 'parents_with_unrepresented_direct_branches',
              'parents_with_deeper_selections_only_in_a_branch', 'parents_with_declared_direct_list_selected',
              'scoped_measurements','measurement_statistics']
    profile_coverage = {row['id']: row for row in report['coverage_by_profile']}
    with (args.output / 'catalogue.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in (r for r in report['versions'] if r['is_latest']):
            default = next(r for r in report['versions'] if r['id'] == row['id'] and r['is_default'])
            ready = [p for p in row['phases'] if p['template_ready']]
            campaign = row['campaign_selection']
            reviewed = profile_coverage[row['id']]
            extra = {key: reviewed[key] for key in ('registered_window_ids', 'registered_window_versions',
                'parents_without_complete_direct_list_declaration', 'parents_with_unrepresented_direct_branches',
                'parents_with_deeper_selections_only_in_a_branch', 'parents_with_declared_direct_list_selected')}
            writer.writerow(dict(id=row['id'], battle=row['battle'], default_version=default['version'],
                latest_version=row['version'], default_nodes=default['nodes'], latest_nodes=row['nodes'],
                local_phases=';'.join(p['id'] for p in ready), local_leaf_counts='/'.join(str(len(p['actors'])) for p in ready),
                campaign_selection_ready=campaign['selection_ready'], campaign_error=campaign['error'],
                campaign_red=campaign['sides'].get('red', '') if campaign['selection_ready'] else '',
                campaign_blue=campaign['sides'].get('blue', '') if campaign['selection_ready'] else '',
                known_personnel=row['non_null_facts']['personnel'], known_equipment=row['non_null_facts']['equipment'],
                known_position=row['position_kinds'].get('unit_position', 0),
                position_area_reference_count=row['position_kinds'].get('deployment_area_reference', 0),
                coverage_complete=row['children_coverage']['complete'],
                coverage_partial=row['children_coverage']['partial'],
                coverage_unknown=row['children_coverage']['unknown'],
                coverage_undeclared=row['children_coverage']['undeclared'],
                formation_ancestors_excluded=len(campaign['excluded_formation_ancestors']),
                source_notes='；'.join(row['coverage']['notes']),scoped_measurements=row['scoped_measurements']['count'],
                measurement_statistics=json.dumps(row['scoped_measurements']['by_statistic'],ensure_ascii=False), **extra))
    print(json.dumps({k: v for k, v in report.items() if k not in ('versions', 'input_sha256', 'coverage_by_profile')},
                     ensure_ascii=False, indent=2))
    if args.require_template_health and report['unexpected_template_errors']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
