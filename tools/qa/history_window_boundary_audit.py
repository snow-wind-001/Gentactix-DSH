"""Report archived chronology and evidence at classroom-window boundaries.

Window audits always use the version the window pins. Catalog audits inspect
editorial neighbors and explicit chronology in each latest sealed archive. Neither a chronology link
nor an organizational record within one event proves state carryover.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gentactix import campaign_windows, historical_initial, history_replay
from gentactix.historical_boundaries import (
    _shared_context_documents, compare_latest_boundary, stage_boundaries,
)
from tools.qa.history_process_audit import _phase_role


def audit_window(battle, registry_entry):
    identity, edition = registry_entry['id'], registry_entry['version']
    bound = registry_entry['historical_initial']
    row = {'window_id': identity, 'window_version': edition, 'source_version': bound['version'],
           'source_definition_hash': bound['definition_hash'], 'source_pack_hash': None,
           'phase_ids': [], 'boundaries': []}
    try:
        window = campaign_windows.pin(identity, edition)['definition']
        if window['historical_initial'] != bound or window['battle'] != battle:
            raise ValueError('窗口登记与封存绑定不一致')
        row['phase_ids'] = window['phase_ids']
        archive = history_replay.pin(battle, version=bound['version'])
        initial, pack = archive['initial'], archive['pack']
        if initial['definition_hash'] != bound['definition_hash'] or initial['profile_id'] != bound['profile_id']:
            raise ValueError('历史初态摘要与窗口绑定不一致')
        references = history_replay._validate_pinned_references(pack, initial)
    except ValueError as exc:
        return {**row, 'status': 'source_unavailable', 'error': str(exc)}
    boundaries = stage_boundaries(window['phase_ids'], archive, references)
    return {**row, 'boundaries': boundaries, 'source_pack_hash': pack['dataset_hash'],
            'status': 'review_boundaries' if boundaries else 'single_phase'}


def audit_windows(*, all_versions=False):
    rows = {scenario['battle']: {'battle': scenario['battle'], 'profile_id': scenario['profile_id'], 'windows': []}
            for scenario in historical_initial.catalog()}
    addresses = sorted(((path.parent.name, path.stem) for path in campaign_windows.DATA_ROOT.glob('*/*.json')),
                       key=lambda row: (row[0], historical_initial.version_sort_key(row[1])))
    # Never substitute an older edition when the newest edition's archive fails validation.
    if not all_versions:
        addresses = list(dict(addresses).items())
    for identity, edition in addresses:
        entry = campaign_windows.load(identity, edition)
        battle = entry.get('battle')
        if battle not in rows:
            raise ValueError(f'窗口 {identity}/{edition} 未关联有效战役')
        rows[battle]['windows'].append(audit_window(battle, entry))
    return list(rows.values())


def _archival_date_relation(left_label, right_label):
    left, right = (history_replay.archival_day_bounds(label) for label in (left_label, right_label))
    if left is None or right is None:
        return 'incomparable'
    if left[1] < right[0]:
        return 'later'
    if right[1] < left[0]:
        return 'earlier'
    return 'overlap'


def _document_resource_url(url):
    """Treat recognized PDF page fragments as locators, not new resources."""
    parts = urlsplit(url)
    if parts.path.lower().endswith('.pdf') and re.fullmatch(r'page=[1-9][0-9]*', parts.fragment):
        return parts._replace(fragment='').geturl()
    return url


def _located_citation_resource(citation):
    url, locator = citation.get('url'), citation.get('locator')
    if not isinstance(url, str) or not url.startswith(('http://', 'https://')):
        return None
    if not isinstance(locator, str) or not locator.strip():
        return None
    try:
        return _document_resource_url(url)
    except ValueError:
        return None


def _context_link_details(entries, references):
    """Keep each attached document's relation and scoped source addresses per frame."""
    documents = {}
    for entry in entries:
        number = entry['entry_number']
        for link in references.get(number - 1, {}).get('related_documents', ()):
            address = (link['id'], link['cursor'] + 1)
            relations, resources = documents.setdefault(address, {}).setdefault(number, (set(), {}))
            relation = link.get('relation', 'shared_source')
            relations.add(relation)
            if relation == 'shared_source':
                for citation in link.get('sources', ()):
                    resource = _located_citation_resource(citation)
                    if resource is not None:
                        sources = resources.setdefault(resource, [])
                        if citation not in sources:
                            sources.append(citation)
    return {address: [{'entry_number': number, 'relations': sorted(relations),
                       'shared_source_resources': sorted(resources),
                       **({'shared_source_citations': dict(sorted(resources.items()))} if resources else {})}
                      for number, (relations, resources) in sorted(frames.items())]
            for address, frames in documents.items()}


def _same_resource_document_leads(left_entries, right_entries, pack, references):
    """Index distinct attached documents on the same published resource, not independent witnesses."""
    def documents(entries):
        by_resource = {}
        for entry in entries:
            number = entry['entry_number']
            for link in references.get(number - 1, {}).get('related_documents', ()):
                cursor, identity = link['cursor'], link['id']
                if not (0 <= cursor < len(pack['events'])):
                    continue
                document = pack['events'][cursor]
                if document.get('archive_entry_id') != identity or not document.get('sources'):
                    continue
                for source in history_replay.event_citations(document):
                    resource = _located_citation_resource(source)
                    if resource is None:
                        continue
                    url, locator = source['url'], source['locator']
                    grouped = by_resource.setdefault(resource, {})
                    addresses, citations = grouped.setdefault((cursor + 1, identity), (set(), {}))
                    addresses.add(number)
                    citations[(url, locator, source.get('id', ''))] = {
                        key: source[key] for key in ('id', 'url', 'locator', 'title') if key in source}
        return by_resource

    left, right = documents(left_entries), documents(right_entries)
    result = []
    for resource in sorted(left.keys() & right.keys()):
        first, second = left[resource], right[resource]
        matches = [(a, b) for a in first for b in second if a[1] != b[1]]
        if not matches:
            continue

        def locations(keys, grouped):
            return [{'document_id': identity, 'entry_number': number,
                     'linked_from_entries': sorted(grouped[(number, identity)][0]),
                     'sources': [grouped[(number, identity)][1][key]
                                 for key in sorted(grouped[(number, identity)][1])]}
                    for number, identity in sorted(keys)]

        match_types = {'exact_url' if l[0] == r[0] else 'pdf_page_locator'
                       for a, b in matches for l in first[a][1] for r in second[b][1]}
        result.append({'resource_url': resource, 'match_types': sorted(match_types),
                       'from': locations({a for a, _ in matches}, first),
                       'to': locations({b for _, b in matches}, second)})
    return result


def _reciprocal_date_alternatives(row, operations, sources, references):
    """Distinguish explicitly cross-cited date accounts from a missing sequence."""
    left_entries, right_entries = (row[side]['bound_entries'] for side in ('from', 'to'))
    if (row['archival_date_relation'] != 'overlap' or row['chronology_links']
            or len(left_entries) != 1 or len(right_entries) != 1):
        return None
    left_entry, right_entry = left_entries[0], right_entries[0]
    if any(link['cursor'] == left_entry['entry_number'] - 1 and link['phase']['relation'] == 'later'
           for link in references.get(right_entry['entry_number'] - 1, {}).get('related_phase_events', ())):
        return None
    left, right = (operations.get(entry['operation_id']) for entry in (left_entry, right_entry))
    if left is None or right is None:
        return None

    def subject(op):
        return op['kind'], sorted(op['unit_ids']), sorted(x['name'] for x in op['places'])

    if (not left['unit_ids'] or not left['places'] or subject(left) != subject(right)
            or left.get('date') == right.get('date') or not all(op.get('date') for op in (left, right))):
        return None

    def account(entry, op, other):
        matches = [alt for alt in op.get('date_variants', ())
                   if all(alt[key] == other['date'][key] for key in ('label', 'precision'))]
        if len(matches) != 1:
            return None
        alt = matches[0]
        citations = [{**ref, 'title': sources[ref['source_id']]['title'],
                      'url': sources[ref['source_id']]['url']} for ref in alt['evidence']]
        return {'entry_number': entry['entry_number'], 'operation_id': op['id'], 'date': op['date'],
                'cites_alternative': {**alt, 'evidence': citations}}

    a, b = account(left_entry, left, right), account(right_entry, right, left)
    return {'from': a, 'to': b} if a and b else None


def catalog_stage_boundary_rows(archive, references):
    """Inspect neighboring non-appendix entries; adjacency is editorial, not a handover."""
    definition = archive['initial']['definition']
    phases = {phase['id']: _phase_role(phase) for phase in definition['phases']
              if not phase.get('archive_only')}
    operations = {op['id']: op for phase in definition['phases'] for op in phase.get('operations', ())}
    result = stage_boundaries(list(phases), archive, references)
    reference = {'cumulative_reference', 'statistical_reference'}
    for row in result:
        left, right = row['from'], row['to']
        left['role'], right['role'] = phases[left['phase_id']], phases[right['phase_id']]
        row['archival_date_relation'] = _archival_date_relation(left['date']['label'], right['date']['label'])
        # Shared documents are contextual only, even when explicitly linked to both original frames.
        row['shared_context_documents'] = _shared_context_documents(left, right, references)
        row['same_resource_document_leads'] = _same_resource_document_leads(
            left['bound_entries'], right['bound_entries'], archive['pack'], references)
        for side in ('from', 'to'):
            details = _context_link_details(row[side]['bound_entries'], references)
            for doc in row['shared_context_documents']:
                doc[side + '_links'] = details[(doc['document_id'], doc['entry_number'])]
            for lead in row['same_resource_document_leads']:
                for doc in lead[side]:
                    doc['links'] = details[(doc['document_id'], doc['entry_number'])]
        count = int(bool(left['bound_entries'])) + int(bool(right['bound_entries']))
        row['evidence_scope'] = ('contextual_reference' if {left['role'], right['role']} & reference else
                                 'direct_archive_reference' if row['chronology_links'] else
                                 ('neither_has_frames', 'one_has_frames', 'both_have_frames')[count])
        if row['evidence_scope'] == 'both_have_frames':
            alternatives = _reciprocal_date_alternatives(row, operations, definition.get('sources', {}), references)
            if alternatives:
                row['reciprocal_date_alternatives'] = alternatives
    return result


def catalog_chronology_rows(archive, references):
    """List each explicit, validated chronology edge once, regardless of editorial order."""
    phases = {p['id']: p for p in archive['initial']['definition']['phases']}
    editorial = [p['id'] for p in phases.values() if not p.get('archive_only')]
    neighbors = set(zip(editorial, editorial[1:]))
    addresses = {cursor: {**event['historical_binding'], 'entry_number': cursor + 1,
                          'date_label': event['date_label']}
                 for cursor, event in enumerate(archive['pack']['events']) if 'historical_binding' in event}
    result = []
    for cursor, reference in sorted(references.items()):
        for link in reference.get('related_phase_events', ()):
            if link['phase']['relation'] != 'later':
                continue
            left, right = addresses.get(cursor), addresses.get(link['cursor'])
            if (left is None or right is None or right['operation_id'] != link['id']
                    or right['phase_id'] != link['phase']['id'] or left['phase_id'] == right['phase_id']):
                raise ValueError('阶段史料先后引用与固定回放地址不一致')
            pair = (left['phase_id'], right['phase_id'])
            if any(phases[identity].get('archive_only') for identity in pair):
                relation = 'appendix'
            elif pair in neighbors:
                relation = 'neighbor_forward'
            elif pair[::-1] in neighbors:
                relation = 'neighbor_reverse'
            else:
                relation = 'non_neighbor'
            result.append({'from': left, 'to': right, 'catalog_relation': relation,
                           'note': link['note'], 'sources': link['sources'],
                           'carryover_status': 'not_established_by_archive'})
    return result


def catalog_chronology_conflicts(records):
    """Group explicit order claims that place a fixed entry before itself."""
    outgoing, incoming = {}, {}
    for record in records:
        start, end = (record[side]['entry_number'] for side in ('from', 'to'))
        outgoing.setdefault(start, set()).add(end)
        incoming.setdefault(end, set()).add(start)

    def reachable(graph, start):
        frontier, seen = [start], {start}
        while frontier:
            for entry in graph.get(frontier.pop(), ()):
                if entry not in seen:
                    seen.add(entry)
                    frontier.append(entry)
        return seen

    conflicts, classified = [], set()
    for start in sorted(outgoing.keys() & incoming.keys()):
        if start in classified:
            continue
        entries = reachable(outgoing, start) & reachable(incoming, start)
        classified.update(entries)
        if len(entries) > 1 or start in outgoing[start]:
            conflicts.append({'entries': sorted(entries), 'records': [record for record in records
                              if all(record[side]['entry_number'] in entries for side in ('from', 'to'))]})
    return conflicts


def _shared_frame_resources(left, right):
    """Find located citations on both sides without treating URL matches as evidence of order."""
    def index(entries):
        grouped = {}
        for entry in entries:
            per_entry = {}
            for citation in entry['sources']:
                resource = _located_citation_resource(citation)
                if resource is None:
                    continue
                hits = per_entry.setdefault(resource, [])
                if citation not in hits:
                    hits.append(citation)
            for resource, citations in per_entry.items():
                grouped.setdefault(resource, []).append({
                    'entry_number': entry['entry_number'], 'operation_id': entry['operation_id'],
                    'sources': citations,
                })
        return grouped

    a, b = index(left['bound_entries']), index(right['bound_entries'])
    return [{'resource_url': url, 'from': a[url], 'to': b[url]} for url in sorted(a.keys() & b.keys())]


_REVIEW_ACTIONS = ('compare_shared_sources', 'seek_direct_source', 'confirm_date_and_scope')
_REVIEW_IDENTITY = ('profile_id', 'battle', 'source_version', 'source_definition_hash', 'source_pack_hash')
_REVIEW_DETAILS = ('from_entries', 'to_entries', 'shared_frame_resources',
                   'shared_context_documents', 'same_resource_document_leads',
                   'frame_date_pair_counts', 'forward_frame_candidates', 'forward_source_leads')


def _frame_date_combinations(left, right):
    """Check frame labels by the same day-level rule used for an archival link."""
    def indexed(stage):
        return [(entry['entry_number'], history_replay._phase_link_day_bounds(entry['date_label']))
                for entry in stage['bound_entries']]

    counts = dict.fromkeys(('forward', 'reverse', 'overlap', 'incomparable'), 0)
    forward = []
    right_dates = indexed(right)
    for before, a in indexed(left):
        for after, b in right_dates:
            if a is None or b is None:
                relation = 'incomparable'
            elif a[1] < b[0]:
                relation = 'forward'
                forward.append({'from_entry_number': before, 'to_entry_number': after})
            elif b[1] < a[0]:
                relation = 'reverse'
            else:
                relation = 'overlap'
            counts[relation] += 1
    return counts, forward


def _forward_source_leads(forward, frames, documents, resources):
    """Explain each scoped match using only the citations of that exact forward pair."""
    def match(entries, number):
        return next((entry for entry in entries if entry['entry_number'] == number), {})

    def attached(document, links, number):
        citations = match(links, number).get('shared_source_citations', {})
        return {url: {'entry_number': number, 'document_id': document['document_id'],
                      'document_entry_number': document['entry_number'], 'sources': items}
                for url, items in citations.items()}

    result = []

    def record(kind, resource, left, right):
        result.append({'kind': kind, 'resource_url': resource, 'from': left, 'to': right})

    for candidate in forward:
        a, b = candidate['from_entry_number'], candidate['to_entry_number']
        for item in frames:
            left, right = match(item['from'], a), match(item['to'], b)
            if left and right:
                record('frame_citations', item['resource_url'],
                       {'entry_number': a, 'sources': left['sources']},
                       {'entry_number': b, 'sources': right['sources']})
        for doc in documents:
            left = attached(doc, doc['from_links'], a)
            right = attached(doc, doc['to_links'], b)
            for resource in sorted(left.keys() & right.keys()):
                record('shared_document', resource, left[resource], right[resource])
        for item in resources:
            resource = item['resource_url']
            left = [side for doc in item['from'] if (side := attached(doc, doc['links'], a).get(resource))]
            right = [side for doc in item['to'] if (side := attached(doc, doc['links'], b).get(resource))]
            for first in left:
                for second in right:
                    if first['document_id'] != second['document_id']:
                        record('distinct_documents_same_resource', resource, first, second)
    return result


def catalog_chronology_review_queue(rows):
    """List two-frame gaps, excluding explicit chronology and reciprocal date accounts."""
    result = []
    for archive in rows:
        if archive['status'] == 'source_unavailable':
            continue  # The main audit still exposes this and returns non-zero.
        addressed_pairs = {frozenset((link['from']['phase_id'], link['to']['phase_id']))
                           for link in archive['chronology_records']}
        for row in archive['boundaries']:
            left, right = row['from'], row['to']
            if (row['evidence_scope'] != 'both_have_frames' or row['chronology_links']
                    or row.get('reciprocal_date_alternatives')
                    or frozenset((left['phase_id'], right['phase_id'])) in addressed_pairs):
                continue
            shared_frames = _shared_frame_resources(left, right)
            shared_documents = row['shared_context_documents']
            related_resources = row['same_resource_document_leads']
            counts, forward = _frame_date_combinations(left, right)
            leads = _forward_source_leads(forward, shared_frames, shared_documents, related_resources)
            if row['archival_date_relation'] != 'later' or not forward:
                action = 'confirm_date_and_scope'
            elif leads:
                action = 'compare_shared_sources'
            else:
                action = 'seek_direct_source'
            result.append({
                **{key: archive[key] for key in _REVIEW_IDENTITY},
                'review_action': action, 'archival_date_relation': row['archival_date_relation'],
                'carryover_status': row['carryover_status'],
                **{f'{side}_{key}': value for side, stage in (('from', left), ('to', right))
                   for key, value in (('phase', stage['phase_id']), ('label', stage['label']),
                                      ('date', stage['date']['label']), ('entries', stage['bound_entries']))},
                'shared_frame_resources': shared_frames,
                'shared_context_documents': shared_documents,
                'same_resource_document_leads': related_resources,
                'frame_date_pair_counts': counts,
                'forward_frame_candidates': forward,
                'forward_source_leads': leads,
            })
    return sorted(result, key=lambda row: _REVIEW_ACTIONS.index(row['review_action']))


def write_review_csv(path, rows):
    fields = (*_REVIEW_IDENTITY, 'review_action', 'archival_date_relation', 'carryover_status',
              'from_phase', 'from_label', 'from_date', 'to_phase', 'to_label', 'to_date', *_REVIEW_DETAILS)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in catalog_chronology_review_queue(rows):
            writer.writerow({**row, **{key: json.dumps(row[key], ensure_ascii=False)
                                     for key in _REVIEW_DETAILS}})


def compare_window_archives(rows):
    """Make an independent report without replacing the window-bound evidence."""
    registry = history_replay._read_frozen_registry()['profiles']
    windows, boundaries, errors = [], [], []
    for row in rows:
        if not row['windows']:
            continue
        battle, identity = row['battle'], row['profile_id']
        versions = registry.get(identity, {})
        edition = max(versions, key=historical_initial.version_sort_key) if versions else None
        latest = None
        try:
            if edition is None:
                raise ValueError('无登记的封存版本')
            archive = history_replay.pin(battle, version=edition)
            initial, pack = archive['initial'], archive['pack']
            if initial['profile_id'] != identity:
                raise ValueError('最新封存档案与窗口战役不一致')
            references = history_replay._validate_pinned_references(pack, initial)
            latest = {'latest_definition_hash': initial['definition_hash'],
                      'latest_source_pack_hash': pack['dataset_hash']}
        except (ValueError, KeyError, TypeError) as exc:
            errors.append({'battle': battle, 'latest_source_version': edition, 'error': str(exc)})
        # Several window editions can refer to the same exact pair.
        projections = {}
        for window in row['windows']:
            same = latest is not None and window['source_version'] == edition
            base = {'battle': battle, 'profile_id': identity,
                    'window_id': window['window_id'], 'window_version': window['window_version'],
                    'bound_source_version': window['source_version'],
                    'bound_definition_hash': window['source_definition_hash'],
                    'bound_source_pack_hash': window['source_pack_hash'], 'latest_source_version': edition,
                    **(latest or {'latest_definition_hash': None, 'latest_source_pack_hash': None})}
            status = ('bound_source_unavailable' if window['status'] == 'source_unavailable' else
                      'latest_source_unavailable' if latest is None else
                      'same_source_version' if same else 'different_source_version')
            windows.append({**base, 'status': status})
            for boundary in window['boundaries']:
                pair = tuple(boundary[side]['phase_id'] for side in ('from', 'to'))
                if latest is not None and not same and pair not in projections:
                    projections[pair] = compare_latest_boundary(boundary, archive, references)
                detail = projections[pair] if latest is not None and not same else {
                    'status': status, 'carryover_status': 'not_established_by_archive'}
                boundaries.append({**base, 'from_phase': pair[0], 'to_phase': pair[1],
                                   'bound_chronology_links': len(boundary['chronology_links']), **detail})
    return {'scope': '独立对照窗口原绑定版和档案最新封存版，查阅线索不替代窗口绑定，也不证明状态交接。',
            'summary': {'window_count': len(windows), 'boundary_count': len(boundaries),
                        'window_statuses': dict(Counter(row['status'] for row in windows)),
                        'boundary_statuses': dict(Counter(row['status'] for row in boundaries)),
                        'distinct_profile_pairs': len({(r['profile_id'], r['from_phase'], r['to_phase'])
                                                      for r in boundaries}),
                        'latest_source_errors': len(errors)},
            'windows': windows, 'boundaries': boundaries, 'errors': errors}


def audit_archive_catalog():
    registry = history_replay._read_frozen_registry()['profiles']
    rows = []
    for item in historical_initial.catalog():
        battle, identity = item['battle'], item['profile_id']
        versions = registry.get(identity, {})
        edition = max(versions, key=historical_initial.version_sort_key) if isinstance(versions, dict) and versions else None
        base = {'battle': battle, 'profile_id': identity, 'source_version': edition,
                'source_pack_hash': None, 'source_definition_hash': None, 'phases': [], 'appendix_count': None,
                'boundaries': [], 'chronology_records': [], 'chronology_conflicts': []}
        try:
            if edition is None:
                raise ValueError('无登记的封存版本')
            archive = history_replay.pin(battle, version=edition)
            pack, initial = archive['pack'], archive['initial']
            references = history_replay._validate_pinned_references(pack, initial)
            boundaries = catalog_stage_boundary_rows(archive, references)
            chronology_records = catalog_chronology_rows(archive, references)
        except (ValueError, KeyError, TypeError) as exc:
            rows.append({**base, 'status': 'source_unavailable', 'error': str(exc)})
            continue
        phases = initial['definition']['phases']
        rows.append({**base, 'status': 'review_boundaries' if boundaries else 'single_phase',
                     'source_definition_hash': initial['definition_hash'], 'source_pack_hash': pack['dataset_hash'],
                     'phases': [phase['id'] for phase in phases if not phase.get('archive_only')],
                     'appendix_count': sum(bool(phase.get('archive_only')) for phase in phases),
                     'boundaries': boundaries, 'chronology_records': chronology_records,
                     'chronology_conflicts': catalog_chronology_conflicts(chronology_records)})
    return rows


def summarize_catalog(rows):
    pairs = [boundary for item in rows for boundary in item['boundaries']]
    links = [link for item in rows for link in item['chronology_records']]
    return {'battles': len(rows), 'unavailable_archives': sum(row['status']=='source_unavailable' for row in rows),
            'non_appendix_stages': sum(len(row['phases']) for row in rows),
            'excluded_appendices': sum(row['appendix_count'] or 0 for row in rows), 'editorial_pairs': len(pairs),
            'by_evidence_scope': dict(Counter(row['evidence_scope'] for row in pairs)),
            'by_date_relation': dict(Counter(row['archival_date_relation'] for row in pairs)),
            'direct_chronology_pairs': sum(bool(row['chronology_links']) for row in pairs),
            'chronology_record_count': len(links),
            'chronology_conflict_groups': sum(len(item['chronology_conflicts']) for item in rows),
            'chronology_records_by_catalog_relation': dict(Counter(row['catalog_relation'] for row in links)),
            'pairs_with_shared_context_documents': sum(bool(row['shared_context_documents']) for row in pairs),
            'pairs_with_same_resource_document_leads': sum(bool(row['same_resource_document_leads']) for row in pairs),
            'pairs_with_reciprocal_date_alternatives': sum(bool(row.get('reciprocal_date_alternatives')) for row in pairs),
            'carryover_not_established_by_archive': sum(
                row['carryover_status']=='not_established_by_archive' for row in pairs)}


def summarize(rows):
    windows = [window for row in rows for window in row['windows']]
    checks = [boundary for window in windows for boundary in window['boundaries']]
    source_pairs = {(row['profile_id'], window['source_definition_hash'], boundary['from']['phase_id'],
                     boundary['to']['phase_id'])
                    for row in rows for window in row['windows'] for boundary in window['boundaries']}
    return {'battles': len(rows), 'battles_without_window': sum(not row['windows'] for row in rows),
            'registered_windows': len(windows), 'single_phase_window_count': sum(
                window['status'] == 'single_phase' for window in windows),
            'source_unavailable_windows': sum(window['status'] == 'source_unavailable' for window in windows),
            'declared_boundary_count': sum(max(len(window['phase_ids']) - 1, 0) for window in windows),
            'reviewed_boundary_count': len(checks),
            'distinct_bound_source_pairs': len(source_pairs),
            'boundaries_with_chronology_links': sum(bool(row['chronology_links']) for row in checks),
            'boundaries_with_registered_order_only': sum(not row['chronology_links'] for row in checks),
            'carryover_not_established_by_archive': sum(
                row['carryover_status'] == 'not_established_by_archive' for row in checks)}


def write_csv(path, rows):
    fields = ('battle', 'window_id', 'window_version', 'source_version', 'source_pack_hash', 'from_phase',
              'to_phase', 'status', 'carryover_status', 'from_entries', 'to_entries', 'links', 'local_changes')
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            for window in row['windows']:
                for item in window['boundaries']:
                    left, right = item['from'], item['to']
                    writer.writerow({
                        'battle': row['battle'], **{key: window[key] for key in fields[1:5]},
                        'from_phase': left['phase_id'], 'to_phase': right['phase_id'],
                        **{key: item[key] for key in ('status', 'carryover_status')},
                        'from_entries': ' '.join(str(entry['entry_number']) for entry in left['bound_entries']),
                        'to_entries': ' '.join(str(entry['entry_number']) for entry in right['bound_entries']),
                        'links': json.dumps(item['chronology_links'], ensure_ascii=False),
                        'local_changes': json.dumps({s['phase_id']: s['single_event_changes'] for s in (left, right)},
                                                    ensure_ascii=False),
                    })


def write_catalog_csv(path, rows):
    fields = ('battle', 'source_version', 'source_pack_hash', 'from_phase', 'from_role', 'from_date',
              'to_phase', 'to_role', 'to_date', 'archival_date_relation', 'evidence_scope', 'carryover_status',
              'from_entries', 'to_entries', 'chronology_link_count', 'shared_context_documents',
              'same_resource_document_leads', 'reciprocal_date_alternatives')
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            for item in row['boundaries']:
                left, right = item['from'], item['to']
                writer.writerow({**{key: row[key] for key in fields[:3]},
                    **{key: item[key] for key in ('archival_date_relation', 'evidence_scope', 'carryover_status')},
                    'from_phase': left['phase_id'], 'from_role': left['role'], 'from_date': left['date']['label'],
                    'to_phase': right['phase_id'], 'to_role': right['role'], 'to_date': right['date']['label'],
                    'from_entries': ' '.join(str(entry['entry_number']) for entry in left['bound_entries']),
                    'to_entries': ' '.join(str(entry['entry_number']) for entry in right['bound_entries']),
                    'chronology_link_count': len(item['chronology_links']),
                    **{key: json.dumps(item.get(key), ensure_ascii=False)
                       for key in ('shared_context_documents', 'same_resource_document_leads',
                                   'reciprocal_date_alternatives')}})


def write_chronology_csv(path, rows):
    fields = ('battle', 'source_version', 'source_definition_hash', 'source_pack_hash', 'catalog_relation',
              'from_phase', 'from_event', 'from_entry', 'from_date',
              'to_phase', 'to_event', 'to_entry', 'to_date', 'note', 'sources', 'carryover_status')
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            for link in row['chronology_records']:
                writer.writerow({**{key: row[key] for key in fields[:4]},
                                 **{key: link[key] for key in ('catalog_relation', 'note', 'carryover_status')},
                                 **{f'{side}_{field}': link[side][key] for side in ('from', 'to')
                                    for field, key in (('phase', 'phase_id'), ('event', 'operation_id'),
                                                       ('entry', 'entry_number'), ('date', 'date_label'))},
                                 'sources': json.dumps(link['sources'], ensure_ascii=False)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--csv', type=Path)
    parser.add_argument('--chronology-csv', type=Path, help='Export explicit chronology in catalog mode')
    parser.add_argument('--review-csv', type=Path, help='Export pairs awaiting chronology review in catalog mode')
    parser.add_argument('--latest-comparison', type=Path, help='Write a separate window/latest archive comparison')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--all-window-versions', action='store_true', help='Check every registered window edition')
    mode.add_argument('--catalog-stages', action='store_true', help='Check editorial neighbors in all latest archives')
    args = parser.parse_args()
    if args.chronology_csv and not args.catalog_stages:
        parser.error('--chronology-csv 需要 --catalog-stages')
    if args.review_csv and not args.catalog_stages:
        parser.error('--review-csv 需要 --catalog-stages')
    if args.latest_comparison and args.catalog_stages:
        parser.error('--latest-comparison 仅用于窗口模式')
    targets = [path.resolve() for path in (args.output, args.csv, args.chronology_csv, args.review_csv,
                                          args.latest_comparison) if path]
    if len(set(targets)) != len(targets):
        parser.error('JSON 与各类 CSV 必须写入不同文件')
    if args.catalog_stages:
        rows, scope = audit_archive_catalog(), (
            '按各档最新登记版对照非附录相邻条目，并单列有出处的阶段史料先后关系。编辑相邻不证明时序或交接。')
        summary, export = summarize_catalog(rows), write_catalog_csv
        incomplete = summary['unavailable_archives'] + summary['chronology_conflict_groups']
    else:
        rows, scope = audit_windows(all_versions=args.all_window_versions), (
            '按窗口绑定版检查正式登记的相邻阶段。注明文献前后关系，不把它当作状态交接。')
        summary, export = summarize(rows), write_csv
        incomplete = summary['source_unavailable_windows']
    result = {'scope': scope,
              'summary': summary, 'battles': rows}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.csv:
        export(args.csv, rows)
    if args.chronology_csv:
        write_chronology_csv(args.chronology_csv, rows)
    if args.review_csv:
        write_review_csv(args.review_csv, rows)
    if args.latest_comparison:
        comparison = compare_window_archives(rows)
        args.latest_comparison.write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + '\n',
                                          encoding='utf-8')
        incomplete += comparison['summary']['latest_source_errors']
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if incomplete else 0


if __name__ == '__main__':
    raise SystemExit(main())
