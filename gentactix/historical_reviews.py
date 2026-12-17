"""Read editorial notes attached to unchanged, sealed history entries."""
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from . import historical_initial


REVIEW_PATH = Path(__file__).resolve().parent.parent / 'data/history_replay/independent_source_reviews.json'
FORMAT = 'independent-source-reviews-1'
PARENT_REVIEW_PATH = REVIEW_PATH.with_name('parent_source_reviews.json')
PHASE_DATE_REVIEW_PATH = REVIEW_PATH.with_name('phase_date_scope_reviews.json')
PHASE_DATE_REVIEW_FORMAT = 'phase-date-scope-reviews-1'
PHASE_DATE_REVIEW_DISPOSITIONS = ('opening_date', 'editorial_end', 'following_event', 'preceding_event')


def read_phase_date_review_registry(path=None):
    registry = json.loads((path if path is not None else PHASE_DATE_REVIEW_PATH).read_bytes())
    if (not isinstance(registry, dict) or registry.get('format') != PHASE_DATE_REVIEW_FORMAT
            or not isinstance(registry.get('profiles'), dict)):
        raise ValueError('阶段日期复核登记格式错误')
    return registry['profiles']


def validate_phase_date_review_entries(reviews):
    if not isinstance(reviews, dict):
        raise ValueError('阶段日期复核版本登记格式错误')
    for key, note in reviews.items():
        if (not re.fullmatch(r'[a-f0-9]{64}', key)
                or not isinstance(note, dict) or set(note) != {'disposition', 'reason', 'evidence'}
                or note['disposition'] not in PHASE_DATE_REVIEW_DISPOSITIONS
                or not isinstance(note['reason'], str) or not note['reason'].strip()):
            raise ValueError('阶段日期复核意见格式错误')


def read_phase_date_reviews(initial, path=None):
    versions = read_phase_date_review_registry(path).get(initial['profile_id'], {})
    reviews = versions.get(initial['version'], {}) if isinstance(versions, dict) else None
    validate_phase_date_review_entries(reviews)
    return reviews


def phase_date_review_basis(initial, pack_hash, phase, operation):
    return historical_initial.digest({
        'definition_hash': initial['definition_hash'], 'pack_hash': pack_hash,
        'phase_id': phase['id'], 'operation_id': operation['id'],
    })


def match_phase_date_review(note, phase, operation, sources):
    if note is None:
        return None
    historical_initial._evidence(note['evidence'], sources)
    linked = phase['date']['evidence'] + operation['evidence']
    source_ids = {ref['source_id'] for ref in linked}
    if not {ref['source_id'] for ref in note['evidence']} <= source_ids:
        raise ValueError('阶段日期复核引用了未关联到本阶段日期或本事件的出处')
    return {**note, 'evidence': [
        {**ref, 'title': sources[ref['source_id']]['title'], 'url': sources[ref['source_id']]['url']}
        for ref in note['evidence']
    ]}


def read_parent_source_reviews(*, strict=True):
    """Validate the envelope, and all entries for authoring and release checks."""
    registry = json.loads(PARENT_REVIEW_PATH.read_bytes())
    if (not isinstance(registry, dict) or registry.get('format') != 'historical-parent-source-reviews-1'
            or not isinstance(registry.get('profiles'), dict)):
        raise ValueError('直属名单出处复核登记格式非法')
    profiles = registry['profiles']
    if strict:
        for profile, versions in profiles.items():
            if not isinstance(versions, dict):
                raise ValueError(f'{profile} 的直属名单复核版本登记格式非法')
            for version, entry in versions.items():
                if not isinstance(entry, dict):
                    raise ValueError(f'{profile}/{version} 的直属名单复核条目格式非法')
    return profiles


def _resolve_parent_supplements(references, *, primary, identities, units, sources):
    if not isinstance(references, list) or not references:
        raise ValueError('名单复核补充出处须为非空列表')
    allowed = {ref['source_id'] for identity in identities for ref in units[identity].get('evidence', [])
               if ref['source_id'] in sources}
    seen = {primary}
    resolved = []
    for ref in references:
        if (not isinstance(ref, dict) or set(ref) != {'source_id', 'locator', 'scope'}
                or any(not isinstance(value, str) or not value.strip() for value in ref.values())
                or ref['source_id'] not in allowed or ref['source_id'] in seen):
            raise ValueError('名单复核补充出处须为本版上级或已登记直属下级的身份出处，且各自有定位及适用范围')
        source_id = ref['source_id']
        seen.add(source_id)
        resolved.append({**ref, 'title': sources[source_id]['title'], 'url': sources[source_id]['url']})
    return resolved


def _resolve_parent_archive_evidence(references, *, definition, used):
    if not isinstance(references, list) or not references:
        raise ValueError('名单复核须引用同版文书')
    documents = {entry['id']: entry for entry in definition.get('archive_entries', [])}
    sources = definition['sources']
    resolved = []
    for ref in references:
        if (not isinstance(ref, dict) or set(ref) != {'archive_document_id', 'source_id', 'scope'}
                or any(not isinstance(value, str) or not value.strip() for value in ref.values())):
            raise ValueError('名单复核须引用同版文书并说明适用范围')
        source_id = ref['source_id']
        document = documents.get(ref['archive_document_id'], {})
        locations = [evidence['locator'] for evidence in document.get('evidence', [])
                     if evidence['source_id'] == source_id]
        if source_id not in sources or source_id in used or len(locations) != 1:
            raise ValueError('名单复核须引用同版文书中唯一可定位且未重复的出处')
        source = sources[source_id]
        resolved.append({**ref, 'title': source['title'], 'url': source['url'], 'locator': locations[0]})
        used.add(source_id)
    return resolved


def resolve_parent_source_reviews(definition, edition, *, coverage=None):
    """Resolve only notes about this edition's still-unverified parent entries."""
    if edition is None:
        return {}
    if (not isinstance(edition, dict) or set(edition) != {'initial_definition_hash', 'parents'}
            or not isinstance(edition['parents'], dict)):
        raise ValueError('直属名单出处复核条目格式非法')
    if edition['initial_definition_hash'] != historical_initial.digest(definition):
        raise ValueError('直属名单出处复核的初态摘要不一致')
    if coverage is None:
        coverage = historical_initial.direct_children_coverage(definition['units'])
    units = {unit['id']: unit for unit in definition['units']}
    sources = definition['sources']
    notes = {}
    required = {'source_id', 'locator', 'finding'}
    optional = {'supplementary_evidence', 'external_evidence', 'archive_evidence', 'source_uncertain'}
    for identity, note in edition['parents'].items():
        parent = coverage.get(identity)
        if (parent is None or not historical_initial.has_parent_coverage(parent)
                or not parent['unlisted_membership_unknown']):
            raise ValueError('出处复核包含未列入本版待核清单的上级')
        if (not isinstance(note, dict) or set(note) - optional != required
                or any(not isinstance(note[key], str) or not note[key].strip() for key in required)
                or note['source_id'] not in {ref['source_id'] for ref in parent['coverage_evidence']}):
            raise ValueError(f'{identity} 的名单复核须引用同版覆盖出处及具体篇页')
        if 'source_uncertain' in note and note['source_uncertain'] is not True:
            raise ValueError(f'{identity} 的名单出处待核标记须为 true')
        source = sources[note['source_id']]
        resolved = {key: value for key, value in note.items() if key not in {'external_evidence', 'archive_evidence'}}
        resolved.update(title=source['title'], url=source['url'])
        supplements = []
        if 'supplementary_evidence' in note:
            identities = [identity, *(child['id'] for child in parent['registered_direct_children'])]
            supplements = _resolve_parent_supplements(
                note['supplementary_evidence'], primary=note['source_id'], identities=identities,
                units=units, sources=sources)
        if 'archive_evidence' in note:
            used = {note['source_id'], *(entry['source_id'] for entry in supplements)}
            supplements.extend(_resolve_parent_archive_evidence(note['archive_evidence'], definition=definition, used=used))
        if 'external_evidence' in note:
            _validate_supplementary_evidence(note['external_evidence'], sources)
            for entry in note['external_evidence']:
                public_reference = {key: entry[key] for key in ('title', 'url', 'locator', 'scope')}
                supplements.append(dict(public_reference, source_id=entry['id'], external=True))
        if supplements:
            resolved['supplementary_evidence'] = supplements
        notes[identity] = resolved
    return notes


def parent_source_reviews(definition, *, coverage=None):
    # Browsing a pinned edition does not depend on any sibling edition's shape.
    profile, version = definition['id'], definition['version']
    editions = read_parent_source_reviews(strict=False).get(profile, {})
    if not isinstance(editions, dict):
        raise ValueError(f'{profile} 的直属名单复核版本登记格式非法')
    if version not in editions:
        return {}
    edition = editions[version]
    if not isinstance(edition, dict):
        raise ValueError(f'{profile}/{version} 的直属名单复核条目格式非法')
    return resolve_parent_source_reviews(definition, edition, coverage=coverage)


def parent_review_states(coverage, notes):
    """Classify editorial review, independently of actual subordinate coverage."""
    def state(identity):
        if identity not in notes:
            return 'unreviewed'
        return 'source_uncertain' if notes[identity].get('source_uncertain') else 'scope_reviewed'

    return {identity: state(identity) for identity, parent in coverage.items()
            if historical_initial.has_parent_coverage(parent) and parent['unlisted_membership_unknown']}


def _validate_supplementary_evidence(sources, original_ids):
    if not isinstance(sources, list) or not sources:
        raise ValueError('史料复核补充出处须为非空列表')
    identities = set(original_ids)
    for source in sources:
        if (not isinstance(source, dict) or set(source) != {'id', 'title', 'url', 'locator', 'scope'}
                or not all(isinstance(value, str) and value.strip() for value in source.values())
                or not historical_initial._identity(source['id']) or source['id'] in identities):
            raise ValueError('史料复核补充出处须有独立编号、标题、网址、定位和适用范围')
        try:
            url = urlsplit(source['url'])
            if url.scheme not in ('https', 'http') or not url.hostname or url.username is not None:
                raise ValueError('unsupported URL')
        except ValueError as exc:
            raise ValueError('史料复核补充出处须为公开网页地址') from exc
        identities.add(source['id'])


def read_profile(profile_id, path=None):
    registry = json.loads((path if path is not None else REVIEW_PATH).read_bytes())
    if (not isinstance(registry, dict) or registry.get('format') != FORMAT
            or not isinstance(registry.get('profiles'), dict)):
        raise ValueError('独立史料复核登记格式错误')
    reviews = registry['profiles'].get(profile_id, {})
    if not isinstance(reviews, dict):
        raise ValueError('独立史料复核档案登记格式错误')
    for digest, note in reviews.items():
        if (not re.fullmatch(r'[a-f0-9]{64}', digest)
                or not isinstance(note, dict) or set(note) - {'supplementary_evidence'} != {'reason', 'source_ids'}
                or not isinstance(note['reason'], str) or not note['reason'].strip()
                or not isinstance(note['source_ids'], list) or not note['source_ids']
                or any(not isinstance(identity, str) or not identity for identity in note['source_ids'])
                or len(set(note['source_ids'])) != len(note['source_ids'])):
            raise ValueError('独立史料复核意见格式错误')
        if 'supplementary_evidence' in note:
            _validate_supplementary_evidence(note['supplementary_evidence'], note['source_ids'])
    return reviews


def match(event, citations, reviews, *, operation=None):
    """Match the exact original narrative, even after a verified archival binding."""
    if not reviews or event.get('archive_entry_id'):
        return None
    if 'event_key' in event or 'historical_binding' in event:
        if (not operation or not operation.get('replay_event_digest')
                or event.get('event_key') != operation['id']
                or event.get('historical_binding') != {
                    'operation_id': operation['id'], 'phase_id': operation['phase_id']}):
            return None
        digest = historical_initial.digest({
            key: value for key, value in event.items() if key not in ('event_key', 'historical_binding')
        })
        if digest != operation['replay_event_digest']:
            return None
    else:
        digest = historical_initial.digest(event)
    note = reviews.get(digest)
    if note is None:
        return None
    evidence = {ref['id']: ref for ref in citations if ref.get('id') and ref.get('locator') and ref.get('url')}
    if not set(note['source_ids']) <= evidence.keys():
        raise ValueError('独立史料复核引用了本帧未登记或不可定位的出处')
    return {
        'event_digest': digest, 'reason': note['reason'],
        'evidence': [evidence[identity] for identity in note['source_ids']],
        **({'supplementary_evidence': [dict(source) for source in note['supplementary_evidence']]}
           if 'supplementary_evidence' in note else {}),
    }
