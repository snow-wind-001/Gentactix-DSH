"""Verify source-only unit lineage across the sealed historical editions."""

import argparse
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def registered_operations(definition):
    return {
        (phase['id'], operation['id']): operation
        for phase in definition['phases']
        for operation in phase.get('operations', ())
        if operation.get('transitions')
    }


def inventory():
    from gentactix import historical_initial, history_replay

    registry = history_replay._read_frozen_registry()['profiles']
    profiles = {row['profile_id']: row['battle'] for row in historical_initial.catalog() if row['profile_id']}
    assert registry.keys() == profiles.keys(), '封存档案与目录范围不同'
    for profile, battle in sorted(profiles.items()):
        versions = sorted(registry[profile], key=historical_initial.version_sort_key)
        assert versions, (profile, '缺少封存版本')
        previous = None
        for version in versions:
            definition = historical_initial.definition(battle, version)
            assert historical_initial.digest(definition) == registry[profile][version]['definition_hash'], (
                profile, version, '档案定义摘要变化')
            yield battle, profile, version, previous, version == versions[-1], definition
            previous = version


def citation_keys(sources):
    return [(source['id'], source['locator'], source['title'], source['url']) for source in sources]


def check_transitions(row, expected, sources, unit=None):
    assert len(row.get('transitions', ())) == len(expected), (unit, '整条事件的沿革数量不一致')
    expected_unit_rows = []
    for actual, original in zip(row.get('transitions', ()), expected):
        assert {key: value for key, value in actual.items() if key != 'sources'} == original, (
            unit, original['id'], '沿革字段不一致')
        assert citation_keys(actual['sources']) == [
            (ref['source_id'], ref['locator'], sources[ref['source_id']]['title'], sources[ref['source_id']]['url'])
            for ref in original['evidence']
        ], (original['id'], '沿革出处与同版登记不一致')
        sides = (unit in original['from_unit_ids'], unit in original['to_unit_ids'])
        if any(sides):
            side = {(True, True): 'both', (True, False): 'from', (False, True): 'to'}[sides]
            expected_unit_rows.append({**actual, 'unit_side': side})
    if unit is None:
        assert 'unit_transitions' not in row, '未选单位的事件声称限定了单位沿革'
    else:
        assert row['unit_transitions'] == expected_unit_rows, (unit, '单位沿革误归或缺失')
    return len(expected_unit_rows)


def verify_edition(client, battle, version, previous, definition, *, guards):
    from backend import main, session_store
    from gentactix import history_replay

    created = client.post('/api/sessions', json={
        'scenario': battle, 'battle': battle, 'product_mode': 'analysis',
        'simulation_mode': 'replay', 'history_source_only': True,
        'historical_source_version': version, 'persist_roles': False,
    })
    assert created.is_success, (version, created.status_code, created.text[:400])
    identity = created.json()['session_id']
    address = '/api/sessions/' + identity
    try:
        first = client.post(address + '/init')
        assert first.is_success, (version, first.status_code, first.text[:400])
        session = main._SESSIONS[identity]
        archive = session['war_state']['history_replay']
        assert session['war_state']['historical_initial']['version'] == version
        assert archive['cursor'] == 0
        source_hash = archive['dataset_hash']
        checkpoint = session_store.directory() / (identity + '.json')
        checkpoint_hash = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
        world = copy.deepcopy(session['war_state'])
        unit_ids = {item['id'] for item in definition['units']}
        frames = {(binding['phase_id'], binding['operation_id']): cursor
                  for cursor, frame in enumerate(archive['source_snapshot']['events'])
                  if (binding := frame.get('historical_binding'))}

        def invoke(operation_id, **filters):
            result = main._native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'events', 'query': operation_id, 'limit': 8, **filters},
            })
            assert result['ok'] and result['readonly'] and result['dataset_hash'] == source_hash, (
                operation_id, filters, result.get('error'))
            return [row for row in result['events'] if row.get('source_operation_id') == operation_id]

        records, guard_records = [], []
        for key, operation in registered_operations(definition).items():
            phase_id, op = key
            assert key in frames, (phase_id, op, '已登记沿革但缺少同版回放帧')
            cursor = frames[key]
            preview = client.get(address + f'/history-events/{cursor}', params={'dataset_hash': source_hash})
            assert preview.is_success, (op, preview.status_code)
            detail = preview.json()
            assert detail['readonly'] and detail['committed_cursor'] == 0
            assert detail['replay']['cursor'] == cursor and detail['replay']['dataset_hash'] == source_hash
            assert detail['replay']['event']['historical_binding'] == {'phase_id': phase_id, 'operation_id': op}
            original = operation['transitions']
            preview_operation = detail['replay']['source_operation']
            assert preview_operation['transitions'] == original, op
            catalog_sources = definition['sources']
            whole_event, = invoke(op)
            assert whole_event['entry_number'] == cursor + 1
            assert whole_event['event'] == detail['replay']['event']['event']
            check_transitions(whole_event, original, catalog_sources)
            query_cases = []
            for unit in sorted(operation['unit_ids']):
                row, = invoke(op, unit_id=unit)
                assert row['entry_number'] == cursor + 1
                count = check_transitions(row, original, catalog_sources, unit)
                query_cases.append({'unit_id': unit, 'direct_relations': count})
            outsiders = sorted(unit_ids - set(operation['unit_ids']))
            outsider = outsiders[0] if outsiders else None
            if outsider is not None:
                assert not invoke(op, unit_id=outsider), (op, outsider, '未关联单位误返回事件')
            records.append({'phase_id': phase_id, 'operation_id': op, 'entry_number': cursor + 1,
                            'transitions': whole_event['transitions'], 'unit_queries': query_cases,
                            'outside_unit_checked': outsider})
        for operation_id, newer_ids in sorted(guards.items()):
            old_ids = {record['id'] for row in invoke(operation_id) for record in row.get('transitions', ())}
            assert not (old_ids & newer_ids), (version, operation_id, '后续沿革出现在更早档案版本中')
            guard_records.append({'operation_id': operation_id, 'not_registered': sorted(newer_ids)})
        if previous:
            peer = history_replay.pin(battle, version=previous)
            peer_hash = history_replay._pinned_dataset_hash(peer['pack'], peer['initial'])
            assert peer_hash != source_hash
            rejected = client.get(address + '/history-events/0', params={'dataset_hash': peer_hash})
            assert rejected.status_code == 409, (version, previous, rejected.status_code)
        assert session['war_state'] == world, '只读请求改动内存战局'
        assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == checkpoint_hash, '只读请求改写检查点'
        return {'version': version, 'digest': source_hash, 'records': records,
                'earlier_preview_rejected': bool(previous), 'earlier_edition_absence_checked': guard_records}
    finally:
        main._SESSIONS.pop(identity, None)


def run(output):
    from backend import afsim_history, main
    from fastapi.testclient import TestClient
    from gentactix import history_replay

    editions, guards = {}, {}
    for battle, profile, version, previous, latest, definition in inventory():
        editions[(profile, version)] = (battle, previous, latest, definition)
        prior = editions.get((profile, previous))
        prior_ops = registered_operations(prior[3]) if prior else {}
        for key, operation in registered_operations(definition).items():
            before = {row['id'] for row in prior_ops.get(key, {}).get('transitions', ())}
            if prior and (newer_ids := {row['id'] for row in operation['transitions']} - before):
                guards.setdefault((profile, previous), {}).setdefault(key[1], set()).update(newer_ids)

    results = []
    with (TestClient(main.app) as client,
          patch.object(main.harness_engine, 'ask_xuanji', side_effect=AssertionError('DSH called')) as dsh,
          patch.object(afsim_history, 'execute', side_effect=AssertionError('AFSIM called')) as afsim,
          patch.object(history_replay, 'dataset', side_effect=AssertionError('editable corpus read')) as corpus):
        for (profile, version), (battle, previous, latest, definition) in editions.items():
            operations = registered_operations(definition)
            if not operations and (profile, version) not in guards:
                continue
            case = verify_edition(client, battle, version, previous, definition,
                                  guards=guards.get((profile, version), {}))
            results.append({'profile_id': profile, 'battle': battle, 'latest': latest, **case})
        dsh.assert_not_called()
        afsim.assert_not_called()
        corpus.assert_not_called()
    records = [row for edition in results for row in edition['records']]
    latest_records = [row for edition in results if edition['latest'] for row in edition['records']]
    queries = [query for row in records for query in row['unit_queries']]
    report = {
        'profiles_scanned': len({profile for profile, _ in editions}),
        'sealed_editions_scanned': len(editions),
        'editions_exercised': len(results),
        'latest_profiles_with_registered_lineage': sum(bool(case['records']) for case in results if case['latest']),
        'latest_records_by_kind': dict(Counter(
            item['kind'] for row in latest_records for item in row['transitions'])),
        'versioned_transitions_verified': sum(len(row['transitions']) for row in records),
        'unit_queries_verified': len(queries),
        'unit_queries_without_direct_relation': sum(not query['direct_relations'] for query in queries),
        'unrelated_unit_queries_rejected': sum(row['outside_unit_checked'] is not None for row in records),
        'cross_version_previews_rejected': sum(case['earlier_preview_rejected'] for case in results),
        'prior_versions_checked_for_future_transitions': sum(bool(case['earlier_edition_absence_checked']) for case in results),
        'readonly_model_calls': 0, 'afsim_calls': 0, 'editable_corpus_reads': 0,
        'cases': results,
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'cases'}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='lineage-audit-') as path:
        runtime = Path(path)
        names = ('SESSION_DIR', 'TRACE_DIR', 'ROLE_INDEX', 'LLM_CONFIG', 'VAULT_KEY_FILE', 'DSH_HOME', 'DSH_WORKSPACE')
        with patch.dict(os.environ, {'GENTACTIX_' + name: str(runtime / name.lower()) for name in names}):
            run(args.output)


if __name__ == '__main__':
    main()
