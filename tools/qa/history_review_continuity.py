"""Audit phase dates, roster sources and archival chronology across sealed editions."""

import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gentactix import historical_initial, historical_reviews, history_replay


def _bound_entries(archive):
    frames = {(e['historical_binding']['phase_id'], e['event_key']): (i + 1, e)
              for i, e in enumerate(archive['pack']['events']) if 'historical_binding' in e}
    for phase in archive['initial']['definition']['phases']:
        for operation in phase.get('operations', []):
            pair = phase['id'], operation['id']
            if pair in frames:
                number, frame = frames[pair]
                yield pair, {'phase': phase, 'operation': operation, 'entry_number': number, 'frame': frame,
                             'basis': historical_reviews.phase_date_review_basis(
                                 archive['initial'], archive['pack']['dataset_hash'], phase, operation)}


def _basis_for_comparison(entry, sources, note):
    # Ignore other phases, other documents, and frame index shifts. A changed
    # date, citation, or original bound frame needs its own editorial review.
    phase_date, operation = entry['phase']['date'], entry['operation']
    source_ids = {ref['source_id'] for refs in (
        phase_date.get('evidence', ()), operation['date'].get('evidence', ()),
        operation.get('evidence', ()), note['evidence']) for ref in refs}
    return historical_initial.digest({'phase_date': phase_date, 'event_date': operation['date'],
                                      'event_evidence': operation.get('evidence', ()), 'frame': entry['frame'],
                                      'sources': {key: sources.get(key) for key in source_ids}})


def compare_editions(editions):
    """List comparisons to the last reviewed edition at each phase/event address."""
    previous, rows = {}, []
    for archive, notes in editions:
        initial = archive['initial']
        sources = initial['definition']['sources']
        entries = dict(_bound_entries(archive))
        for pair, (prior, note) in previous.items():
            current = entries.get(pair)
            new_key = current['basis'] if current else None
            unchanged = (current is not None and _basis_for_comparison(current, sources, note) == prior['scope_hash'])
            new_note = notes.get(new_key)
            status = ('bound_event_missing' if not current else
                      'reviewed_changed_basis' if new_note and not unchanged else
                      'retained' if new_note else
                      'missing_unchanged_review' if unchanged else 'evidence_changed')
            rows.append({'profile_id': initial['profile_id'], 'phase_id': pair[0], 'event_id': pair[1],
                         'from_version': prior['version'], 'from_review_key': prior['key'],
                         'from_entry_number': prior['entry_number'], 'to_version': initial['version'],
                         'to_definition_hash': initial['definition_hash'],
                         'to_pack_hash': archive['pack']['dataset_hash'], 'to_review_key': new_key,
                         'to_entry_number': current['entry_number'] if current else None, 'status': status,
                         'review_source_locators': note['evidence']})
        for pair, entry in entries.items():
            if note := notes.get(entry['basis']):
                previous[pair] = ({'scope_hash': _basis_for_comparison(entry, sources, note),
                                   'version': initial['version'], 'key': entry['basis'],
                                   'entry_number': entry['entry_number']}, note)
    return rows


def _parent_basis(coverage, sources, documents, note):
    evidence = note.get('archive_evidence', ())
    source_ids = {note['source_id'], *(entry['source_id'] for entry in (
        *coverage['coverage_evidence'], *note.get('supplementary_evidence', ()), *evidence))}
    return historical_initial.digest({'coverage': coverage,
                                      'sources': {key: sources.get(key) for key in source_ids},
                                      'documents': {ref['archive_document_id']: documents.get(ref['archive_document_id'])
                                                    for ref in evidence}})


def compare_parent_editions(editions):
    """Compare review evidence and coverage without granting broader roster coverage."""
    previous, rows = {}, []
    for archive, notes in editions:
        initial = archive['initial']
        definition = initial['definition']
        sources = definition['sources']
        documents = {entry['id']: entry for entry in definition.get('archive_entries', ())}
        coverage = historical_initial.direct_children_coverage(definition['units'])
        for identity, (version, old_basis, note) in previous.items():
            parent = coverage.get(identity)
            applicable = parent and historical_initial.has_parent_coverage(parent) and parent['unlisted_membership_unknown']
            unchanged = applicable and _parent_basis(parent, sources, documents, note) == old_basis
            status = ('parent_scope_missing' if not applicable else
                      'reviewed_changed_basis' if identity in notes and not unchanged else
                      'retained' if identity in notes else
                      'missing_unchanged_review' if unchanged else 'evidence_changed')
            rows.append({'profile_id': initial['profile_id'], 'parent_id': identity,
                         'from_version': version, 'to_version': initial['version'],
                         'to_definition_hash': initial['definition_hash'],
                         'to_pack_hash': archive['pack']['dataset_hash'], 'status': status,
                         'review_source_id': note['source_id'], 'review_source_locator': note['locator']})
        for identity, note in notes.items():
            previous[identity] = (initial['version'],
                                  _parent_basis(coverage[identity], sources, documents, note), note)
    return rows


def _archive_link_basis(coverage, document, source):
    return historical_initial.digest({'coverage': coverage, 'document': document, 'source': source})


def compare_parent_archive_links(editions):
    """Track each cited document even if a later edition retains only the parent note.

    An edition without the link cannot become that link's new baseline. A changed
    document or roster scope is reported separately and is not an omission of an
    unchanged witness. The caller validates each edition's resolved references.
    """
    previous, rows = {}, []
    for archive, notes in editions:
        initial = archive['initial']
        definition = initial['definition']
        sources = definition['sources']
        documents = {entry['id']: entry for entry in definition.get('archive_entries', ())}
        coverage = historical_initial.direct_children_coverage(definition['units'])
        current = {(parent, ref['archive_document_id'], ref['source_id']): ref
                   for parent, note in notes.items() for ref in note.get('archive_evidence', ())}
        for key, prior in previous.items():
            parent, document_id, source_id = key
            scope = coverage.get(parent)
            applicable = (scope and historical_initial.has_parent_coverage(scope)
                          and scope['unlisted_membership_unknown'])
            unchanged = applicable and _archive_link_basis(
                scope, documents.get(document_id), sources.get(source_id)) == prior['basis']
            status = ('parent_scope_missing' if not applicable else
                      'reviewed_changed_basis' if key in current and not unchanged else
                      'retained' if key in current else
                      'missing_unchanged_archive_link' if unchanged else 'evidence_changed')
            rows.append({'profile_id': initial['profile_id'], 'parent_id': parent,
                         'document_id': document_id, 'source_id': source_id,
                         'source_locator': prior['locator'], 'last_link_scope': prior['scope'],
                         'from_version': prior['version'], 'to_version': initial['version'],
                         'to_definition_hash': initial['definition_hash'],
                         'to_pack_hash': archive['pack']['dataset_hash'], 'status': status})
        for key, ref in current.items():
            parent, document_id, source_id = key
            document = documents[document_id]
            locator = next(cite['locator'] for cite in document['evidence'] if cite['source_id'] == source_id)
            previous[key] = {'basis': _archive_link_basis(coverage[parent], document, sources[source_id]),
                             'version': initial['version'], 'locator': locator, 'scope': ref['scope']}
    return rows


def compare_parent_external_links(editions):
    """Detect lost public bibliography without assuming different URLs are equivalent."""
    previous, rows = {}, []
    for archive, notes in editions:
        initial = archive['initial']
        definition = initial['definition']
        sources = definition['sources']
        coverage = historical_initial.direct_children_coverage(definition['units'])

        def basis(scope, source_id):
            ids = {source_id, *(ref['source_id'] for ref in scope['coverage_evidence'])}
            return historical_initial.digest({'coverage': scope, 'sources': {key: sources.get(key) for key in ids}})

        external = {(parent, ref['id']): ref for parent, note in notes.items()
                    for ref in note.get('external_evidence', ())}
        for (parent, source_id), prior in previous.items():
            scope = coverage.get(parent)
            applicable = scope and historical_initial.has_parent_coverage(scope) and scope['unlisted_membership_unknown']
            unchanged = applicable and basis(scope, prior['primary_id']) == prior['basis']
            current = external.get((parent, source_id))
            match = None
            if not applicable:
                status = 'parent_scope_missing'
            elif current:
                status = 'retained' if unchanged and current == prior['ref'] else 'reviewed_changed_reference'
            else:
                frozen = [ref for ref in notes.get(parent, {}).get('archive_evidence', ())
                          if sources[ref['source_id']]['url'] == prior['ref']['url']]
                if len(frozen) == 1:
                    match = {'document_id': frozen[0]['archive_document_id'], 'source_id': frozen[0]['source_id']}
                    status = 'promoted_to_frozen_reference'
                else:
                    status = 'missing_unchanged_external_link' if unchanged else 'evidence_changed'
            row = {'profile_id': initial['profile_id'], 'parent_id': parent, 'source_id': source_id,
                   'source_locator': prior['ref']['locator'], 'url': prior['ref']['url'],
                   'last_link_scope': prior['ref']['scope'], 'from_version': prior['version'],
                   'to_version': initial['version'], 'to_definition_hash': initial['definition_hash'],
                   'to_pack_hash': archive['pack']['dataset_hash'], 'status': status}
            if match is not None:
                row['matched_reference'] = match
            rows.append(row)
        for (parent, source_id), ref in external.items():
            primary_id = notes[parent]['source_id']
            previous[parent, source_id] = {'basis': basis(coverage[parent], primary_id), 'ref': ref,
                                           'primary_id': primary_id, 'version': initial['version']}
    return rows


def compare_phase_archive_links(archives):
    """Track each same-version chronology citation by stable event and source IDs.

    Inserting new frames changes visible numbers but does not invalidate an
    unchanged pair. Adding a different citation to either frame also leaves
    this citation's prior basis intact. A missing link never becomes a new baseline.
    """
    previous, rows = {}, []
    for archive in archives:
        initial, pack = archive['initial'], archive['pack']
        definition = initial['definition']
        sources = definition['sources']
        current = {}
        for link in definition.get('archive_phase_links', ()):
            for ref in link['evidence']:
                key = link['earlier_event_id'], link['later_event_id'], ref['source_id']
                current.setdefault(key, {'note': link['note'], 'refs': []})['refs'].append(ref)
        if not (previous or current):
            continue
        stages = {op['id']: (phase, op) for phase in definition['phases']
                  for op in phase.get('operations', ())}
        frames = {frame['historical_binding']['operation_id']: (number, frame)
                  for number, frame in enumerate(pack['events'], 1) if 'historical_binding' in frame}

        @lru_cache(maxsize=None)
        def endpoint(identity, source):
            if identity not in frames or identity not in stages:
                return None, None
            phase, operation = stages[identity]
            number, frame = frames[identity]
            # Keep the actual endpoint and this specific witness. A different
            # source can be added without clearing the duty to preserve this link.
            citations = history_replay.event_citations(frame) if frame.get('sources') else []
            return number, historical_initial.digest({
                'phase': {k: phase.get(k) for k in ('id', 'scope', 'archive_only')},
                'phase_date': {k: v for k, v in phase['date'].items() if k != 'evidence'},
                'event_date': {k: v for k, v in operation['date'].items() if k != 'evidence'},
                'frame': {k: v for k, v in frame.items() if k not in ('sources', 'source_locator')},
                'frame_citations': sorted({(cite.get('url') or '', cite.get('locator') or '')
                                           for cite in citations if cite.get('id') == source}),
                'operation_source_locators': sorted({cite['locator'] for cite in operation.get('evidence', ())
                                                     if cite['source_id'] == source}),
            })

        def basis(key):
            earlier, later, source = key
            numbers, identities = zip(endpoint(earlier, source), endpoint(later, source))
            return list(numbers), (identities, sources.get(source, {}).get('url'))

        for key, prior in previous.items():
            earlier, later, source = key
            numbers, signature = basis(key)
            ref = current.get(key)
            unchanged = signature == prior['basis']
            if None in numbers:
                status = 'bound_event_missing'
            elif ref:
                status = 'retained' if unchanged and ref == prior['ref'] else 'reviewed_changed_reference'
            else:
                status = 'missing_unchanged_phase_link' if unchanged else 'evidence_changed'
            rows.append({'profile_id': initial['profile_id'], 'earlier_event_id': earlier,
                         'later_event_id': later, 'source_id': source,
                         'source_locators': [r['locator'] for r in prior['ref']['refs']],
                         'source_url': prior['basis'][1], 'from_version': prior['version'],
                         'from_entry_numbers': prior['numbers'], 'to_version': initial['version'],
                         'to_definition_hash': initial['definition_hash'], 'to_pack_hash': pack['dataset_hash'],
                         'to_entry_numbers': numbers,
                         'to_source_locators': [r['locator'] for r in ref['refs']] if ref else [],
                         'status': status})
        for key, ref in current.items():
            numbers, signature = basis(key)
            previous[key] = {'numbers': numbers, 'basis': signature, 'ref': ref, 'version': initial['version']}
    return rows


def candidate_omissions(editions, candidate_versions):
    """Report unchanged reviews missing in a version about to be sealed.

    Editions are sorted and already validated by the publication path. Use every
    earlier edition as evidence, but never require a rewrite of a sealed edition.
    """
    phase_editions = [(archive, phases) for archive, phases, _ in editions]
    parent_editions = [(archive, parents) for archive, _, parents in editions]
    checks = (
        (compare_editions, phase_editions, 'missing_unchanged_review'),
        (compare_parent_editions, parent_editions, 'missing_unchanged_review'),
        (compare_parent_archive_links, parent_editions, 'missing_unchanged_archive_link'),
        (compare_parent_external_links, parent_editions, 'missing_unchanged_external_link'),
        (compare_phase_archive_links, [archive for archive, _, _ in editions], 'missing_unchanged_phase_link'),
    )
    return [row for compare, values, status in checks
            for row in compare(values)
            if row['to_version'] in candidate_versions and row['status'] == status]


def audit_catalog():
    registry = history_replay._read_frozen_registry()['profiles']
    registered_notes = historical_reviews.read_phase_date_review_registry()
    parent_notes = historical_reviews.read_parent_source_reviews()
    names = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
    rows, parents, archive_links, external_links, phase_links, errors = [], [], [], [], [], []
    for profile in sorted(registered_notes.keys() | parent_notes.keys() | registry.keys()):
        notes_by_version, parents_by_version = registered_notes.get(profile, {}), parent_notes.get(profile, {})
        editions = registry.get(profile, {})
        battle = names.get(profile)
        if not all(isinstance(obj, dict) for obj in (notes_by_version, parents_by_version, editions)):
            errors.append({'profile_id': profile, 'error': '复核版本或封存版本登记格式错误'})
            continue
        if not battle or not editions or (notes_by_version.keys() | parents_by_version.keys()) - editions.keys():
            errors.append({'profile_id': profile, 'error': '复核意见含无封存登记的档案版本'})
            continue
        versions = sorted(editions, key=historical_initial.version_sort_key)
        loaded, loaded_parents = [], []
        for version in versions:
            try:
                archive = history_replay.pin(battle, version=version)
                notes = notes_by_version.get(version, {})
                history_replay.validate_phase_date_reviews(archive['initial'], archive['pack'], notes)
                raw_parents = parents_by_version.get(version)
                historical_reviews.resolve_parent_source_reviews(archive['initial']['definition'], raw_parents)
                loaded.append((archive, notes))
                loaded_parents.append((archive, raw_parents['parents'] if raw_parents else {}))
            except (ValueError, KeyError, TypeError) as exc:
                errors.append({'profile_id': profile, 'version': version, 'error': str(exc)})
        # Never silently skip a bad seal or compute a partial chain.
        if len(loaded) != len(versions):
            continue
        phase_links.extend({**row, 'battle': battle, 'is_latest': row['to_version'] == versions[-1]}
                           for row in compare_phase_archive_links(a for a, _ in loaded))
        if notes_by_version:
            rows.extend({**row, 'battle': battle, 'is_latest': row['to_version'] == versions[-1]}
                        for row in compare_editions(loaded))
        if parents_by_version:
            parents.extend({**row, 'battle': battle, 'is_latest': row['to_version'] == versions[-1]}
                           for row in compare_parent_editions(loaded_parents))
            archive_links.extend({**row, 'battle': battle, 'is_latest': row['to_version'] == versions[-1]}
                                 for row in compare_parent_archive_links(loaded_parents))
            external_links.extend({**row, 'battle': battle, 'is_latest': row['to_version'] == versions[-1]}
                                  for row in compare_parent_external_links(loaded_parents))
    latest_missing = sum(r['is_latest'] and r['status'] == 'missing_unchanged_review' for r in rows)
    latest_parent_missing = sum(r['is_latest'] and r['status'] == 'missing_unchanged_review' for r in parents)
    latest_links_missing = sum(r['is_latest'] and r['status'] == 'missing_unchanged_archive_link'
                               for r in archive_links)
    latest_external_missing = sum(r['is_latest'] and r['status'] == 'missing_unchanged_external_link'
                                 for r in external_links)
    latest_phase_links_missing = sum(r['is_latest'] and r['status'] == 'missing_unchanged_phase_link'
                                     for r in phase_links)
    return {'scope': '核对已登记的阶段日期、史料先后引用、直属名单出处意见及其文书和外部对读链接。未登记过的条目不视为通过。',
            'summary': {'profiles_with_registered_reviews': len(registered_notes), 'comparison_count': len(rows),
                        'comparisons_by_status': dict(Counter(row['status'] for row in rows)),
                        'latest_missing_unchanged_reviews': latest_missing,
                        'profiles_with_parent_reviews': len(parent_notes), 'parent_comparison_count': len(parents),
                        'parent_comparisons_by_status': dict(Counter(row['status'] for row in parents)),
                        'latest_missing_unchanged_parent_reviews': latest_parent_missing,
                        'parent_archive_link_comparison_count': len(archive_links),
                        'parent_archive_link_comparisons_by_status': dict(Counter(row['status'] for row in archive_links)),
                        'latest_missing_unchanged_parent_archive_links': latest_links_missing,
                        'parent_external_link_comparison_count': len(external_links),
                        'parent_external_link_comparisons_by_status': dict(Counter(row['status'] for row in external_links)),
                        'latest_missing_unchanged_parent_external_links': latest_external_missing,
                        'phase_archive_link_comparison_count': len(phase_links),
                        'phase_archive_link_comparisons_by_status': dict(Counter(r['status'] for r in phase_links)),
                        'latest_missing_unchanged_phase_archive_links': latest_phase_links_missing,
                        'errors': len(errors)},
            'comparisons': rows, 'parent_comparisons': parents,
            'parent_archive_link_comparisons': archive_links,
            'parent_external_link_comparisons': external_links, 'phase_archive_link_comparisons': phase_links,
            'errors': errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--check-latest', action='store_true',
                        help='Fail if an unchanged review or evidence link is missing in the latest edition')
    args = parser.parse_args()
    result = audit_catalog()
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result['summary'], ensure_ascii=False))
    summary = result['summary']
    missing = (summary['latest_missing_unchanged_reviews'] or summary['latest_missing_unchanged_parent_reviews']
               or summary['latest_missing_unchanged_parent_archive_links']
               or summary['latest_missing_unchanged_parent_external_links']
               or summary['latest_missing_unchanged_phase_archive_links'])
    return int(bool(result['errors'] or (args.check_latest and missing)))


if __name__ == '__main__':
    raise SystemExit(main())
