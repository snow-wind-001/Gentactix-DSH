"""Check every sealed roster's parent-review citations and read-only document links."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from gentactix import historical_initial, historical_reviews, history_replay
from tools.qa.history_archive_lineage_audit import inventory


def _expected_projection(definition, edition):
    """Derive the public notes from the authored rows, without the review resolver."""
    notes, links = {}, []
    sources = definition['sources']
    documents = {row['id']: row for row in definition.get('archive_entries', ())}

    def cite(row):
        source = sources[row['source_id']]
        return {**row, 'title': source['title'], 'url': source['url']}

    for identity, raw in (edition or {}).get('parents', {}).items():
        note = cite({key: raw[key] for key in ('source_id', 'locator', 'finding')})
        if 'source_uncertain' in raw:
            note['source_uncertain'] = raw['source_uncertain']
        extra = [cite(row) for row in raw.get('supplementary_evidence', ())]
        for link in raw.get('archive_evidence', ()):
            doc_id, source_id = link['archive_document_id'], link['source_id']
            locators = [ref['locator'] for ref in documents[doc_id]['evidence'] if ref['source_id'] == source_id]
            if len(locators) != 1:
                raise ValueError(f'{identity}/{doc_id} 的文书出处定位不唯一')
            resolved = cite({**link, 'locator': locators[0]})
            links.append(resolved)
            extra.append(resolved)
        for row in raw.get('external_evidence', ()):
            extra.append({**{key: row[key] for key in ('title', 'url', 'locator', 'scope')},
                          'source_id': row['id'], 'external': True})
        if extra:
            note['supplementary_evidence'] = extra
        notes[identity] = note
    return notes, links


def _document_targets(events, links):
    by_document = defaultdict(list)
    for cursor, event in enumerate(events):
        if 'archive_entry_id' in event:
            by_document[event['archive_entry_id']].append(cursor)
    targets = defaultdict(list)
    for link in links:
        identity = link['archive_document_id']
        entries = by_document.get(identity, ())
        if len(entries) != 1:
            raise ValueError(f'封存文书 {identity} 没有唯一条号')
        targets[entries[0]].append(link)
    return targets


def _check_preview(archive, cursor, digest, links):
    record = history_replay.preview_pinned(archive, cursor)['replay']
    event = record['event']
    if (record['cursor'] != cursor or record['dataset_hash'] != digest
            or event.get('archive_entry_id') != links[0]['archive_document_id']):
        raise ValueError(f'文书预览第 {cursor + 1} 条的版次、条号或编号错误')
    citations = history_replay.event_citations(event)
    for link in links:
        found = [cite for cite in citations if cite.get('id') == link['source_id']]
        keys = ('title', 'url', 'locator')
        if len(found) != 1 or any(found[0].get(key) != link[key] for key in keys):
            raise ValueError(f"文书预览第 {cursor + 1} 条的出处与编制复核不一致：{link['source_id']}")


def verify_archive(archive, edition):
    pack, initial = archive['pack'], archive['initial']
    original = historical_initial.digest(archive)
    definition = initial['definition']
    notes, links = _expected_projection(definition, edition)
    targets = _document_targets(pack['events'], links)
    coverage = historical_initial.direct_children_coverage(definition['units'])
    states = {identity: ('source_uncertain' if notes[identity].get('source_uncertain') else 'scope_reviewed')
              if identity in notes else 'unreviewed' for identity, row in coverage.items()
              if historical_initial.has_parent_coverage(row) and row['unlisted_membership_unknown']}
    digest = history_replay._pinned_dataset_hash(pack, initial)
    actual = history_replay.parent_review_index(archive, digest)
    if actual != {'readonly': True, 'dataset_hash': digest, 'definition_hash': initial['definition_hash'],
                  'entries': notes, 'review_state_by_parent': states}:
        raise ValueError('编制出处接口的版次、意见、出处或状态与本版登记不一致')

    for cursor, references in targets.items():
        _check_preview(archive, cursor, digest, references)

    if states:
        world = history_replay.frame_pinned(archive, 0)
        review = history_replay.roster_review_snapshot(world, coverage=coverage)
        parents = list(states)
        for offset in range(0, len(parents), 16):
            page = parents[offset:offset + 16]
            observation = history_replay.observation(world, roster_ids=page, roster_details=True,
                                                     roster_review=review, limit=16)
            if (not observation['readonly'] or observation['dataset_hash'] != digest
                    or observation['profile_version'] != initial['version']
                    or [row['historical_unit_id'] for row in observation['units']] != page):
                raise ValueError('编制观察的版次、只读状态或身份顺序错误')
            if observation.get('parent_review_unavailable'):
                raise ValueError('编制观察未能读取本版登记')
            for row in observation['units']:
                identity = row['historical_unit_id']
                details = row['subordinate_coverage']
                if (details.get('source_scope_review') != notes.get(identity)
                        or ('source_scope_review' in details) != (identity in notes)
                        or details.get('source_review_state') != states[identity]):
                    raise ValueError(f'编制观察 {identity} 的意见或状态与本版登记不一致')
        if world['history_replay']['cursor'] != 0:
            raise ValueError('编制观察改动了阅读位置')
    if historical_initial.digest(archive) != original:
        raise ValueError('只读核对改动了封存快照')
    return {'dataset_hash': digest, 'source_pack_hash': pack['dataset_hash'], 'parent_notes_checked': len(notes),
            'unreviewed_parents_checked': len(states) - len(notes), 'archive_links_checked': len(links),
            'document_previews_checked': len(targets)}


def audit_inventory(editions=None, *, registry=None):
    full = editions is None
    rows = list(inventory() if full else editions)
    registry = historical_reviews.read_parent_source_reviews() if registry is None else registry
    reports, errors = [], []
    for battle, profile, version, _, latest, definition in rows:
        identity = {'profile_id': profile, 'version': version, 'latest': latest}
        try:
            archive = history_replay.pin(battle, version=version)
            if archive['initial']['definition'] != definition:
                raise ValueError('目录清点后已封存版本的定义变化')
            result = verify_archive(archive, registry.get(profile, {}).get(version))
        except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
            errors.append({**identity, 'error': str(exc)})
        else:
            reports.append({**identity, **result})
    orphaned = []
    if full:
        sealed = {(profile, version) for _, profile, version, *_ in rows}
        orphaned = sorted((profile, version) for profile, editions in registry.items() for version in editions
                          if (profile, version) not in sealed)
    fields = ('parent_notes_checked', 'unreviewed_parents_checked', 'archive_links_checked', 'document_previews_checked')
    return {
        'scope': '只核对同版编制复核、只读观察及文书入口。不证明完整编制、实际到场或阶段交接。',
        'summary': {'profiles': len({profile for _, profile, *_ in rows}), 'editions': len(rows),
                    'passed_editions': len(reports), 'failed_editions': len(errors),
                    'orphaned_review_editions': len(orphaned),
                    **{field: sum(row[field] for row in reports) for field in fields}},
        'editions': reports, 'errors': errors, 'orphaned_review_editions': orphaned,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = audit_inventory()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False))
    return int(bool(report['errors'] or report['orphaned_review_editions']))


if __name__ == '__main__':
    raise SystemExit(main())
