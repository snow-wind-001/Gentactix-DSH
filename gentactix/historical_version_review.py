"""Read-only differences between two published historical archive editions."""

import json
from functools import cache

from . import historical_boundaries, historical_initial as hi, historical_operations as ho, history_replay


ARCHIVE_PRESENTATION_FIELDS = frozenset({
    'version', 'event_order', 'archive_entries', 'archive_figures', 'archive_figure_links',
    'archive_source_ids', 'archive_source_locators', 'archive_document_links',
    'archive_document_places', 'archive_context_links', 'archive_phase_links',
    'archive_measurement_figures', 'archive_document_reported_dates', 'archive_reference_documents',
})


def _bound_objective_phases(definition, binding):
    """Return independently checked rows, or None for an invalid edition binding."""
    digest = hi.digest(definition)
    if (not isinstance(binding, dict) or set(binding) != {'initial_definition_hash', 'phases'}
            or binding['initial_definition_hash'] != digest
            or not isinstance(binding['phases'], dict)):
        return None
    phases = binding['phases']
    profile, version = definition['id'], definition['version']
    registry = {'format': 'historical-objective-bindings-1', 'profiles': {profile: {version: binding}}}
    snapshot = {'profile_id': profile, 'version': version, 'definition_hash': digest, 'definition': definition}
    checked = {}
    for phase_id, row in phases.items():
        try:
            ho.objective_guidance({**snapshot, 'phase_id': phase_id}, registry=registry)
        except ho.GuidanceUnavailable:
            # A versioned correction is itself a valid record, not permission
            # to use a different edition or a missing-source error.
            pass
        except ho.GuidanceEvidenceError:
            # The definition still matches. Keep unrelated phase records visible.
            checked[phase_id] = None
            continue
        checked[phase_id] = row
    return checked


def _objective_entries(bound, latest, bound_objectives, latest_objectives):
    earlier = _bound_objective_phases(bound, bound_objectives)
    recent = (earlier if bound is latest and bound_objectives is latest_objectives
              else _bound_objective_phases(latest, latest_objectives))
    return {'bound': earlier, 'latest': recent}


def archive_version_difference(bound, latest, bound_objectives, latest_objectives):
    """Flag differences for review without issuing a new binding."""
    return _archive_version_difference(bound, latest, _objective_entries(
        bound, latest, bound_objectives, latest_objectives))


def _archive_version_difference(bound, latest, entries):
    fields = bound.keys() | latest.keys()
    absent = object()
    changed = {field for field in fields if bound.get(field, absent) != latest.get(field, absent)}
    review = changed - ARCHIVE_PRESENTATION_FIELDS - {'phases', 'coverage', 'sources'}
    bound_phases = [phase for phase in bound['phases'] if not phase.get('archive_only')]
    latest_phases = [phase for phase in latest['phases'] if not phase.get('archive_only')]
    if bound_phases != latest_phases:
        review.add('phases')
    if ({key: value for key, value in bound['coverage'].items() if key != 'notes'}
            != {key: value for key, value in latest['coverage'].items() if key != 'notes'}):
        review.add('coverage')
    if any(latest['sources'].get(key) != original for key, original in bound['sources'].items()):
        review.add('sources')
    validation = {side: ('missing_or_invalid' if rows is None or any(row is None for row in rows.values())
                         else 'valid') for side, rows in entries.items()}
    if entries['bound'] != entries['latest'] or 'missing_or_invalid' in validation.values():
        review.add('objective_bindings')
    return {
        'change_kind': 'review_required' if review else 'archive_only',
        'changed_definition_fields': sorted(changed),
        'review_fields': sorted(review),
        'objective_binding_validation': validation,
    }


def _phase_labels(bound, latest):
    # In a comparison the neutral heading names the bound phase, if it exists.
    # Keep a renamed phase's newer caption separate from that historic record.
    result = {'label': (bound if bound is not None else latest)['label']}
    if bound is not None and latest is not None and bound['label'] != latest['label']:
        result.update(bound_label=bound['label'], latest_label=latest['label'])
    return result


def window_phase_difference(window, bound, latest):
    """Compare declared phase entries, without assessing other window dependencies."""
    before = {phase['id']: phase for phase in bound['phases']}
    after = {phase['id']: phase for phase in latest['phases']}
    declared_ids = window['phase_ids']
    declared = set(declared_ids)

    def compare(identity, old, new):
        status = ('added' if old is None else 'missing' if new is None else
                  'unchanged' if old == new else 'changed')
        return {'id': identity, **_phase_labels(old, new), 'status': status}

    declared_phases = [compare(identity, before[identity], after.get(identity)) for identity in declared_ids]
    common = declared.intersection(after)
    order_changed = [identity for identity in declared_ids if identity in common] != [
        identity for identity in after if identity in common]
    other_before = {identity: phase for identity, phase in before.items()
                    if identity not in declared and not phase.get('archive_only')}
    other_after = {identity: phase for identity, phase in after.items()
                   if identity not in declared and not phase.get('archive_only')}
    other_differences = [compare(identity, other_before.get(identity), other_after.get(identity))
                         for identity in other_before | other_after
                         if other_before.get(identity) != other_after.get(identity)]
    return {'window_id': window['id'], 'window_version': window['version'],
            'opening_phase_id': window['start_phase_id'], 'declared_phases': declared_phases,
            'phase_order_changed': order_changed, 'other_phase_differences': other_differences}


def _validated_objective_entries(pins, versions, validation):
    return {side: pins[version]['phases'] if validation[side] == 'valid' else None
            for side, version in versions.items()}


def _objective_record_status(identity, phases):
    if phases is None:
        return 'registry_invalid'
    if identity not in phases:
        return 'not_registered'
    if phases[identity] is None:
        return 'registry_invalid'
    return 'explicit_unavailable' if 'unavailable_reason' in phases[identity] else 'registered'


def _window_objective_records(declared_phases, pins, versions, validation, *, validated_entries=None):
    """Report checked availability and corrections, never objective guidance."""
    entries = validated_entries if validated_entries is not None else _validated_objective_entries(
        pins, versions, validation)
    return [_objective_availability(phase['id'], entries, bound_exists=True, latest_exists=phase['status'] != 'missing')
            for phase in declared_phases]


def _objective_availability(identity, entries, *, bound_exists, latest_exists):
    row = {'phase_id': identity}
    for side, exists in (('bound', bound_exists), ('latest', latest_exists)):
        status = _objective_record_status(identity, entries[side]) if exists else 'phase_missing'
        row[side] = status
        if status == 'explicit_unavailable':
            row[side + '_reason'] = entries[side][identity]['unavailable_reason']
    return row


def archive_objective_records(bound, latest, pins, validation, *, validated_entries=None):
    """Give archival readers status and explicit corrections, not objective content."""
    entries = validated_entries if validated_entries is not None else _validated_objective_entries(
        pins, {'bound': bound['version'], 'latest': latest['version']}, validation)
    phases = {side: {phase['id']: phase for phase in definition['phases']}
              for side, definition in (('bound', bound), ('latest', latest))}
    rows = []
    for identity in dict.fromkeys([*phases['bound'], *phases['latest']]):
        earlier, recent = (phases[side].get(identity) for side in ('bound', 'latest'))
        if all(phase is None or phase.get('archive_only') for phase in (earlier, recent)):
            continue
        rows.append({**_phase_labels(earlier, recent), **_objective_availability(
            identity, entries, bound_exists=earlier is not None, latest_exists=recent is not None)})
    return rows


def sealed_window_entry(window_id, window_version, source_version, source_pack_hash, entry_number):
    """Read archived prose for one in-window frame without creating a session."""
    from . import campaign_windows

    window = campaign_windows.pin(window_id, window_version)['definition']
    source = window['historical_initial']
    if source['version'] != source_version:
        raise ValueError('史料版本与窗口绑定不一致，请重新核对窗口')
    battle = window['battle']
    definition = hi.definition(battle, source_version)
    if definition['id'] != source['profile_id'] or hi.digest(definition) != source['definition_hash']:
        raise ValueError('史料初态与窗口绑定不一致，请重新核对窗口')
    pack = history_replay._frozen_pack(battle, {**source, 'definition': definition},
                                       history_replay._read_frozen_registry())
    if pack is None or pack['dataset_hash'] != source_pack_hash:
        raise ValueError('封存来源包与窗口对照不一致，请重新核对窗口')
    if not 1 <= entry_number <= len(pack['events']):
        return None
    event = pack['events'][entry_number - 1]
    if (event.get('historical_binding') or {}).get('phase_id') not in window['phase_ids']:
        return None
    return {'readonly': True, 'battle': battle, 'source_version': source_version,
            'source_pack_hash': source_pack_hash, 'window_id': window_id, 'window_version': window_version,
            'entry_number': entry_number, 'date_label': event['date_label'], 'text': event['event']}


def sealed_window_shared_document(window_id, window_version, source_version, source_pack_hash,
                                  entry_number, document_id):
    """Read only a common document listed in this window's separate archive comparison."""
    from . import campaign_windows

    window = campaign_windows.pin(window_id, window_version)['definition']
    battle = window['battle']
    report = sealed_comparison(battle, window['historical_initial']['version'],
                               window_id=window_id, window_version=window_version)
    candidate = (report or {}).get('window_latest_archive_evidence')
    if (not candidate or candidate['source_version'] != source_version
            or candidate['source_pack_hash'] != source_pack_hash):
        raise ValueError('共引文书版本与当前对照不一致')
    if not any(document['entry_number'] == entry_number and document['document_id'] == document_id
               for row in candidate['boundaries'] for document in row['shared_documents']):
        return None
    pack = history_replay.pin(battle, version=source_version)['pack']
    if pack['dataset_hash'] != source_pack_hash or not 1 <= entry_number <= len(pack['events']):
        raise ValueError('共引文书与封存来源包不一致')
    event = pack['events'][entry_number - 1]
    if event.get('archive_entry_id') != document_id or 'historical_binding' in event:
        raise ValueError('共引文书与封存条目不一致')
    return {'readonly': True, 'battle': battle, 'source_version': source_version,
            'source_pack_hash': source_pack_hash, 'window_id': window_id, 'window_version': window_version,
            'entry_number': entry_number, 'document_id': document_id,
            'date_label': event['date_label'], 'text': event['event']}


def sealed_comparison(battle, bound_version, *, window_id=None, window_version=None):
    """Compare the exact requested base with the newest independently readable seal."""
    row = next((item for item in hi.catalog() if item['battle'] == battle), None)
    if row is None:
        return None
    profile = row['profile_id']
    registry = history_replay._read_frozen_registry()
    versions = registry['profiles'].get(profile, {})
    if not isinstance(versions, dict) or bound_version not in versions:
        raise ValueError('窗口绑定版本未登记为可对读的封存档案')
    read_pack = cache(history_replay._read_sealed_pack)
    try:
        bound = history_replay._sealed_catalog_definition(row, bound_version, registry, read_pack=read_pack)
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError('窗口绑定版本的封存档案暂不可读，不能比较') from exc
    window = None
    if window_id is not None or window_version is not None:
        from . import campaign_windows

        if not window_id or not window_version:
            raise ValueError('须同时指定会战窗口编号与版本')
        window = campaign_windows.pin(window_id, window_version)['definition']
        expected = {'profile_id': profile, 'version': bound_version, 'definition_hash': hi.digest(bound)}
        if window['battle'] != battle or window['historical_initial'] != expected:
            raise ValueError('会战窗口与所选战役或封存版本的绑定不一致')
    unreadable_newer = []
    for version in sorted(versions, key=hi.version_sort_key, reverse=True):
        try:
            latest = bound if version == bound_version else history_replay._sealed_catalog_definition(
                row, version, registry, read_pack=read_pack)
        except (ValueError, KeyError, TypeError):
            unreadable_newer.append(version)
            continue
        break
    try:
        pins = ho.objective_profiles(json.loads(ho.OBJECTIVE_BINDINGS_PATH.read_bytes())).get(profile, {})
    except (OSError, ValueError):
        pins = {}
    if not isinstance(pins, dict):
        pins = {}
    entries = _objective_entries(bound, latest, pins.get(bound_version), pins.get(latest['version']))
    difference = _archive_version_difference(bound, latest, entries)
    if latest is bound and not difference['review_fields']:
        difference['change_kind'] = 'same_version'
    result = {'battle': battle, 'bound_version': bound_version, 'latest_readable_version': latest['version'],
              'unreadable_newer_versions': unreadable_newer, **difference, 'readonly': True}
    if window:
        # Reuse validated packs within this request, but resolve each edition's
        # own references. Editions can share a pack with different link records.
        pack = read_pack(versions[bound_version]['pack_hash'])
        references = history_replay._archive_reference_index(pack, {'definition': bound})
        scope = window_phase_difference(window, bound, latest)
        scope['objective_records'] = _window_objective_records(
            scope['declared_phases'], pins, {'bound': bound_version, 'latest': latest['version']},
            difference['objective_binding_validation'], validated_entries=entries)
        result['window_scope'] = scope
        bound_evidence = historical_boundaries.window_archive_evidence(window, bound, pack, references)
        result['window_archive_evidence'] = bound_evidence
        if latest is not bound and bound_evidence['boundaries']:
            latest_pack = read_pack(versions[latest['version']]['pack_hash'])
            latest_refs = history_replay._archive_reference_index(latest_pack, {'definition': latest})
            result['window_latest_archive_evidence'] = historical_boundaries.window_latest_archive_evidence(
                bound_evidence['boundaries'], latest, latest_pack, latest_refs)
    else:
        result['archive_objective_records'] = archive_objective_records(
            bound, latest, pins, difference['objective_binding_validation'], validated_entries=entries)
    return result
