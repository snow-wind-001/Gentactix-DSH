"""Audit sealed document dates from the authored evidence rather than reader agreement."""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path

from gentactix import historical_initial, history_replay
from tools.qa.history_archive_lineage_audit import inventory


def probe_days(filing_dates, intervals):
    """Cover filing days, exact endpoints, neighboring days and range interiors."""
    probes = set()
    for filing in filing_dates:
        try:
            if date.fromisoformat(filing).isoformat() == filing:
                probes.add(filing)
        except ValueError:
            # A filing can be recorded only to month or year precision.
            continue
    for start, end in intervals:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        probes.update((start, end, (first + (last - first) // 2).isoformat()))
        if first > date.min:
            probes.add((first - timedelta(days=1)).isoformat())
        if last < date.max:
            probes.add((last + timedelta(days=1)).isoformat())
    return sorted(probes)


def _documents(definition, events):
    """Project the registered date records directly, preserving missing bounds."""
    dates = definition.get('archive_document_reported_dates', {})
    documents = []
    for cursor, event in enumerate(events):
        identity = event.get('archive_entry_id')
        if not identity:
            continue
        source_by_id = {source['id']: source for source in event['sources']}
        records = []
        for row in dates.get(identity, ()):
            citations = [{**source_by_id[ref['source_id']], 'locator': ref['locator']} for ref in row['evidence']]
            records.append({**{key: value for key, value in row.items() if key != 'evidence'}, 'sources': citations})
        documents.append({'id': identity, 'entry_number': cursor + 1, 'entry_date': event.get('date'), 'dates': records})
    identities = {doc['id'] for doc in documents}
    if len(identities) != len(documents) or not dates.keys() <= identities:
        raise ValueError('文书所述日期缺少本版唯一条号')
    return documents


def _expected_hits(documents, day, role):
    expected = []
    for doc in documents:
        filing_match = bool(day and day == doc['entry_date'])
        kinds = list(dict.fromkeys(row['kind'] for row in doc['dates']
                                  if day and row['bounds'] and row['bounds'][0] <= day <= row['bounds'][1]))
        if (role == 'entry' and not filing_match) or (role == 'reported' and not kinds):
            continue
        expected.append((doc, filing_match, kinds))
    return expected


def _check_search(world, initial, digest, documents, *, day='', role=None):
    label = f'文书检索 {day or "无日期过滤"} {role or "全部"}'
    expected = _expected_hits(documents, day, role)
    args = {'kind': 'documents', 'query': day, 'limit': 8}
    if role:
        args['date_role'] = role
    token, offset, pages = None, 0, 0
    while args is not None:
        response = history_replay.document_observation(world, args)
        batch = expected[offset:offset + 8]
        rows = response['documents']
        if (not response['ok'] or not response['readonly'] or response['dataset_hash'] != digest
                or response['profile_version'] != initial['version']
                or response.get('date_role') != role or response['query'] != day or response['offset'] != offset
                or response['unfiltered_total'] != len(documents) or response['total'] != len(expected)
                or len(rows) != len(batch)):
            raise ValueError(f'{label} 的版次、范围或分页结果不符')
        for row, (doc, filing, kinds) in zip(rows, batch):
            flags = ({'entry_date_match': True} if filing else {})
            if kinds:
                flags.update(reported_date_match=True, reported_date_match_kinds=kinds)
            actual_flags = {key: row[key] for key in ('entry_date_match', 'reported_date_match',
                                                     'reported_date_match_kinds') if key in row}
            if (row['id'] != doc['id'] or row['entry_number'] != doc['entry_number']
                    or row.get('document_reported_dates', []) != doc['dates'] or actual_flags != flags):
                raise ValueError(f"{label} 的条号、命中口径或所述日期错误：{doc['id']}")
        pages += 1
        offset += len(rows)
        token = token or response['view_version']
        if token != response['view_version']:
            raise ValueError(f'{label} 的分页版本改变')
        continuation = ({**args, 'offset': offset, 'view_version': token} if offset < len(expected) else None)
        if continuation != response['next_args']:
            raise ValueError(f'{label} 的续页参数不符')
        args = continuation
    return pages


def verify_archive(archive):
    pack, initial = archive['pack'], archive['initial']
    before = historical_initial.digest(archive)
    docs = _documents(initial['definition'], pack['events'])
    digest = history_replay._pinned_dataset_hash(pack, initial)
    for doc in docs:
        cursor = doc['entry_number'] - 1
        preview = history_replay.preview_pinned(archive, cursor)['replay']
        if (preview['dataset_hash'] != digest or preview['cursor'] != cursor
                or preview['event'].get('archive_entry_id') != doc['id']
                or preview['event'].get('date') != doc['entry_date']
                or preview.get('document_reported_dates', []) != doc['dates']):
            raise ValueError(f"文书预览 {doc['id']} 的版次、条号、刊载日期或所述日期错误")
    dates = [row for doc in docs for row in doc['dates']]
    probes = probe_days({doc['entry_date'] for doc in docs if doc['entry_date']},
                        [row['bounds'] for row in dates if row['bounds'] is not None])
    world = {'historical_initial': initial, 'history_replay': {
        'version': history_replay.PINNED_VERSION, 'cursor': 0, 'source_snapshot': pack, 'dataset_hash': digest,
    }}
    pages = _check_search(world, initial, digest, docs)
    for day in probes:
        for role in ('entry', 'reported'):
            pages += _check_search(world, initial, digest, docs, day=day, role=role)
    if historical_initial.digest(archive) != before or world['history_replay']['cursor'] != 0:
        raise ValueError('只读文书查阅改动了来源或阅读位置')
    return {'dataset_hash': digest, 'documents_checked': len(docs), 'date_records_checked': len(dates),
            'unknown_date_records': sum(row['bounds'] is None for row in dates),
            'date_queries': 2 * len(probes), 'search_pages_checked': pages}


def audit_inventory(editions=None, *, all_editions=False):
    rows = [row for row in (inventory() if editions is None else editions)
            if editions is not None or all_editions or row[4]]
    reports, errors = [], []
    for battle, profile, version, _, latest, definition in rows:
        label = {'profile_id': profile, 'version': version, 'latest': latest}
        try:
            archive = history_replay.pin(battle, version=version)
            if archive['initial']['definition'] != definition:
                raise ValueError('目录清点后已封存版本的定义变化')
            checked = verify_archive(archive)
        except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
            errors.append({**label, 'error': str(exc)})
        else:
            reports.append({**label, **checked})
    fields = ('documents_checked', 'date_records_checked', 'unknown_date_records', 'date_queries', 'search_pages_checked')
    return {
        'scope': '核对本版文书登记与预览、日历检索结果。不裁决文献真实性或证明阶段交接。',
        'summary': {'profiles': len({row[1] for row in rows}), 'editions': len(rows), 'passed_editions': len(reports),
                    'failed_editions': len(errors), **{field: sum(row[field] for row in reports) for field in fields}},
        'editions': reports, 'errors': errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all-editions', action='store_true', help='include earlier sealed editions')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = audit_inventory(all_editions=args.all_editions)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False))
    return int(bool(report['errors']))


if __name__ == '__main__':
    raise SystemExit(main())
