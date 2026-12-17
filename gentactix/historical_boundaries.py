"""Read-only coordinates in sealed archive timelines, separate from any state handover."""

from .history_replay import event_citations


def _archive_stages(phase_ids, definition, pack):
    phases = {p['id']: p for p in definition['phases']}
    sources = definition.get('sources', {})
    stages = {identity: {
        'phase_id': identity, 'label': phases[identity]['label'], 'date': phases[identity]['date'],
        'bound_entries': [], 'single_event_changes': [],
        'sources': [{**ref, 'title': sources[ref['source_id']]['title'], 'url': sources[ref['source_id']]['url']}
                    for ref in phases[identity].get('evidence', ())],
    } for identity in phase_ids}
    event_addresses = {}
    for cursor, event in enumerate(pack['events']):
        binding = event.get('historical_binding')
        if not binding or binding['phase_id'] not in stages:
            continue
        identity, operation = binding['phase_id'], binding['operation_id']
        citations = [{key: row[key] for key in ('id', 'title', 'url', 'locator') if key in row}
                     for row in event_citations(event)]
        address = {'entry_number': cursor + 1, 'operation_id': operation, 'date_label': event['date_label'],
                   'sources': citations}
        event_addresses[operation] = cursor + 1
        stages[identity]['bound_entries'].append(address)
    for identity, stage in stages.items():
        for operation in phases[identity].get('operations', ()):
            stage['single_event_changes'].extend({
                'id': change['id'], 'operation_id': operation['id'], 'entry_number': event_addresses.get(operation['id']),
            } for change in operation.get('transitions', ()))
    return stages


def _boundary_pairs(phase_ids, stages, references):
    result = []
    for before, after in zip(phase_ids, phase_ids[1:]):
        left, right = stages[before], stages[after]
        targets = {row['operation_id']: row for row in right['bound_entries']}
        links = []
        for origin in left['bound_entries']:
            for link in references.get(origin['entry_number'] - 1, {}).get('related_phase_events', ()):
                if (link['phase']['relation'] != 'later' or link['phase']['id'] != after
                        or (target := targets.get(link['id'])) is None
                        or target['entry_number'] != link['cursor'] + 1):
                    continue
                links.append({'from': origin, 'to': target, 'sources': link['sources'], 'note': link['note']})
        result.append({'from': left, 'to': right, 'chronology_links': links,
                       'status': 'chronology_link' if links else 'registered_order_only',
                       'carryover_status': 'not_established_by_archive'})
    return result


def stage_boundaries(phase_ids, archive, references):
    """Project existing references onto the exact pairs in the window order."""
    stages = _archive_stages(phase_ids, archive['initial']['definition'], archive['pack'])
    return _boundary_pairs(phase_ids, stages, references)


def window_archive_evidence(window, bound, pack, references):
    """Return the bound archive's phase addresses and the type of evidence at each boundary."""
    phase_ids = window['phase_ids']
    stages = _archive_stages(phase_ids, bound, pack)
    pairs = _boundary_pairs(phase_ids, stages, references)
    return {
        'source_version': bound['version'], 'source_pack_hash': pack['dataset_hash'],
        'status': 'review_boundaries' if pairs else 'single_phase',
        'stages': [{key: stage[key] for key in ('phase_id', 'label', 'bound_entries', 'sources')}
                   for stage in stages.values()],
        'boundaries': [{
            'from_phase_id': row['from']['phase_id'], 'to_phase_id': row['to']['phase_id'],
            'chronology_link_count': len(row['chronology_links']),
            'carryover_status': row['carryover_status'],
        } for row in pairs],
    }


def _shared_context_documents(left, right, references):
    def documents(stage):
        index = {}
        for row in stage['bound_entries']:
            number = row['entry_number']
            for doc in references.get(number - 1, {}).get('related_documents', ()):
                index.setdefault((doc['id'], doc['cursor'] + 1), set()).add(number)
        return index

    first, second = documents(left), documents(right)
    return [{'document_id': identity, 'entry_number': number,
             'from_entries': sorted(first[(identity, number)]),
             'to_entries': sorted(second[(identity, number)])}
            for identity, number in sorted(first.keys() & second.keys(), key=lambda key: (key[1], key[0]))]


def compare_latest_boundary(boundary, archive, references):
    """Compare the exact registered pair in a later archive, not its editorial neighbors."""
    ids = [boundary[side]['phase_id'] for side in ('from', 'to')]
    available = {phase['id'] for phase in archive['initial']['definition']['phases']
                 if not phase.get('archive_only')}
    missing = [identity for identity in ids if identity not in available]
    result = {'carryover_status': 'not_established_by_archive', 'missing_phases': missing,
              'direct_references': [], 'reverse_references': [], 'shared_documents': [],
              'from_latest_entries': [], 'to_latest_entries': []}
    if missing:
        return {**result, 'status': 'phase_not_in_later_archive'}
    pair, = stage_boundaries(ids, archive, references)
    reverse, = stage_boundaries(ids[::-1], archive, references)
    left, right = pair['from'], pair['to']
    shared = _shared_context_documents(left, right, references)
    status = ('later_archive_reverse_reference' if reverse['chronology_links'] else
              'later_archive_direct_reference' if pair['chronology_links'] else
              'later_archive_shared_context' if shared else 'no_reference_for_pair')
    return {**result, 'status': status, 'direct_references': pair['chronology_links'],
            'reverse_references': reverse['chronology_links'], 'shared_documents': shared,
            'from_latest_entries': left['bound_entries'], 'to_latest_entries': right['bound_entries']}


def window_latest_archive_evidence(boundaries, definition, pack, references):
    """Project separate latest-edition citations, never change the bound window."""
    archive = {'initial': {'definition': definition}, 'pack': pack}

    def citation(link):
        return {**{side: {k: link[side][k] for k in ('entry_number', 'date_label')}
                   for side in ('from', 'to')},
                'sources': [{k: source[k] for k in ('id', 'title', 'url', 'locator')}
                            for source in link['sources']], 'note': link['note']}

    def shared_document(address):
        event = pack['events'][address['entry_number'] - 1]
        # The references were resolved against this edition, including its
        # own document inventory. Do not include the live or archival state.
        if event.get('archive_entry_id') != address['document_id']:
            raise ValueError('新版共引文书与封存条号不一致')
        return {**address, 'sources': [
            {key: source[key] for key in ('id', 'title', 'url', 'locator')}
            for source in event_citations(event) if source.get('locator')
        ]}

    rows = []
    for boundary in boundaries:
        left, right = boundary['from_phase_id'], boundary['to_phase_id']
        compared = compare_latest_boundary(
            {'from': {'phase_id': left}, 'to': {'phase_id': right}}, archive, references)
        rows.append({'from_phase_id': left, 'to_phase_id': right, 'status': compared['status'],
                     'carryover_status': compared['carryover_status'],
                     'direct_references': [citation(link) for link in compared['direct_references']],
                     'reverse_references': [citation(link) for link in compared['reverse_references']],
                     'shared_documents': [shared_document(doc) for doc in compared['shared_documents']],
                     'shared_document_count': len(compared['shared_documents'])})
    return {'source_version': definition['version'], 'source_pack_hash': pack['dataset_hash'],
            'boundaries': rows}
