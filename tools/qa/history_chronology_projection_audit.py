"""Verify read-only chronology links in every sealed historical edition."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from gentactix import historical_initial, history_replay
from tools.qa.history_archive_lineage_audit import inventory


def expected_projection(definition, events):
    """Build the reader contract from authored IDs, without the runtime link index."""
    bound = {frame['historical_binding']['operation_id']: (number, frame)
             for number, frame in enumerate(events) if 'historical_binding' in frame}
    phases = {phase['id']: phase['label'] for phase in definition['phases']}
    at_frame = defaultdict(list)
    for link in definition.get('archive_phase_links', ()):
        earlier, later = link['earlier_event_id'], link['later_event_id']
        sources = [{**definition['sources'][ref['source_id']], 'id': ref['source_id'], 'locator': ref['locator']}
                   for ref in link['evidence']]
        for origin, other, relation in ((earlier, later, 'later'), (later, earlier, 'earlier')):
            target, frame = bound[other]
            phase = frame['historical_binding']['phase_id']
            at_frame[bound[origin][0]].append({
                'id': other, 'cursor': target, 'date_label': frame['date_label'],
                'phase': {'id': phase, 'label': phases[phase], 'relation': relation},
                'note': link['note'], 'sources': sources,
            })
    return bound, dict(at_frame)


def check_links(surface, cursor, actual, expected):
    if actual != expected:
        raise ValueError(f'{surface} 第 {cursor + 1} 条的先后关系、条号或出处与本版登记不一致')


def verify_archive(archive, all_endpoint_ids):
    pack, initial = archive['pack'], archive['initial']
    original = historical_initial.digest(archive)
    bound, expected = expected_projection(initial['definition'], pack['events'])
    references = history_replay._validate_pinned_references(pack, initial)
    # Scan non-endpoint frames as well to catch misplaced or invented edges.
    actual = {cursor: item['related_phase_events'] for cursor, item in references.items()
              if item.get('related_phase_events')}
    for cursor in sorted(actual.keys() | expected.keys()):
        check_links('封存索引', cursor, actual.get(cursor, []), expected.get(cursor, []))
    digest = history_replay._pinned_dataset_hash(pack, initial)
    world = {'historical_initial': initial, 'history_replay': {
        'version': history_replay.PINNED_VERSION, 'cursor': 0, 'source_snapshot': pack, 'dataset_hash': digest,
    }}
    positive_count = absence_count = 0
    selected = {bound[identity][0]: identity for identity in bound.keys() & all_endpoint_ids}
    selected.update({cursor: pack['events'][cursor]['historical_binding']['operation_id'] for cursor in expected})
    for cursor, identity in sorted(selected.items()):
        expected_links = expected.get(cursor, [])
        preview = history_replay.preview_pinned(archive, cursor)['replay']
        if preview['cursor'] != cursor or preview['dataset_hash'] != digest:
            raise ValueError(f'预览第 {cursor + 1} 条返回了不同版本或条号')
        check_links('史料预览', cursor, preview.get('related_phase_events', []), expected_links)
        observation = history_replay.event_observation(world, {'kind': 'events', 'query': identity, 'limit': 8})
        if (not observation.get('readonly') or observation['dataset_hash'] != digest
                or observation.get('profile_version') != initial['version']):
            raise ValueError(f'事件检索第 {cursor + 1} 条返回了不同版本或非只读标识')
        matching = [event for event in observation['events'] if event.get('source_operation_id') == identity]
        if len(matching) != 1 or matching[0]['entry_number'] != cursor + 1:
            raise ValueError(f'事件检索第 {cursor + 1} 条未唯一返回本版事件 {identity}')
        check_links('事件检索', cursor, matching[0].get('related_phase_events', []), expected_links)
        positive_count += bool(expected_links)
        absence_count += not expected_links
    if historical_initial.digest(archive) != original or world['history_replay']['cursor'] != 0:
        raise ValueError('只读核对改动了封存快照或浏览位置')
    return {
        'frames_checked_for_unregistered_links': len(pack['events']),
        'authored_links': len(initial['definition'].get('archive_phase_links', ())),
        'directed_links': sum(map(len, expected.values())),
        'endpoints_checked': positive_count, 'absence_checks': absence_count,
        'dataset_hash': digest, 'source_pack_hash': pack['dataset_hash'],
    }


def audit_inventory(editions=None):
    rows = list(inventory() if editions is None else editions)
    all_endpoints = defaultdict(set)
    for _, profile, _, _, _, definition in rows:
        for link in definition.get('archive_phase_links', ()):
            all_endpoints[profile].update((link['earlier_event_id'], link['later_event_id']))
    reports, errors = [], []
    for battle, profile, version, _, latest, definition in rows:
        identity = {'profile_id': profile, 'version': version, 'latest': latest}
        try:
            archive = history_replay.pin(battle, version=version)
            if archive['initial']['definition'] != definition:
                raise ValueError('目录清点后已封存版本的定义变化')
            result = verify_archive(archive, all_endpoints[profile])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            errors.append({**identity, 'error': str(exc)})
        else:
            reports.append({**identity, **result})
    fields = ('frames_checked_for_unregistered_links', 'authored_links', 'directed_links',
              'endpoints_checked', 'absence_checks')
    return {
        'scope': '仅核对同一封存版内史料先后引用、预览与只读事件检索。不证明实际状态接续。',
        'summary': {'profiles': len({profile for _, profile, *_ in rows}), 'editions': len(rows),
                    'passed_editions': len(reports), 'failed_editions': len(errors),
                    **{field: sum(row[field] for row in reports) for field in fields}},
        'editions': reports, 'errors': errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = audit_inventory()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False))
    return int(bool(report['errors']))


if __name__ == '__main__':
    raise SystemExit(main())
