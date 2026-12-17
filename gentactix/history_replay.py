"""Immutable sourced event frames. Missing tactical state is never synthesized."""
import copy
from calendar import monthrange
from collections import Counter
from datetime import date
from functools import cache
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path

from . import anchors

ROOT = Path(__file__).resolve().parent.parent
FROZEN_SOURCE_DIR = ROOT / 'data/history_replay/frozen'
FROZEN_SOURCE_FORMAT = 'gentactix-replay-sources-v1'
VERSION = 'strict-history-1'
PINNED_VERSION = 'strict-history-2'
SCOPE = '史料事件级重现；地名点不是部队部署；不补全缺载钟点、轨迹或逐回合伤亡。'
PINNED_SCOPE = '来源事件与部队身份已固定版本；参战参考不表示本帧到场。缺载的本帧位置、人数与损失保持未知。'
ORDER_VERSION = 'dated-events-1'
ORDER_SCOPE = '未载明确日日期的概览在前；明确日期事件按所记日期分组，同日保留来源顺序。范围可能重叠，排序不补造钟点，也不代表各阶段串行发生。'
UNIT_EVIDENCE_VERSION = 'unit-evidence-1'
REFERENCE_UNIT_STATUS = '参战参考；本帧部署、实到与损失未载'
ARCHIVE_CITATION_FIELDS = ('id', 'title', 'publisher', 'url', 'locator', 'evidence_type',
                           'evidence_kind', 'original_archive_examined', 'facsimile_review', 'limitations')
ARCHIVE_CITATION_SEARCH_FIELDS = ('id', 'title', 'publisher', 'locator', 'facsimile_review', 'limitations')
_ISO_DAY = r'\d{4}-\d{2}-\d{2}'
_CLOCK = r'(?:\d{1,2}时(?:\d{1,2}分)?|\d{1,2}:\d{2})'
_SEPARATOR = r'\s*(?:至|到|—|~|～)\s*'
_DATED_RANGE = re.compile(
    rf'({_ISO_DAY})(?:\s+({_CLOCK}))?{_SEPARATOR}({_ISO_DAY})(?:\s+({_CLOCK}))?'
)
_DATED_DAY = re.compile(
    rf'({_ISO_DAY})(?:[\s，,]*(?:凌晨|早晨|清晨|拂晓|天亮前|晨|上午|中午|午后|下午|傍晚|黄昏|晚间|晚|夜间|夜|突破后'
    rf'|{_CLOCK}(?:{_SEPARATOR}{_CLOCK})?)|[；;]\s*钟点未载)?'
)
_CHINESE_DATE = re.compile(
    r'(\d{4})年(\d{1,2})月(\d{1,2})日(?:至(?:(\d{4})年)?(?:(\d{1,2})月)?(\d{1,2})日)?')
_DOTTED_DAYS = re.compile(r'(\d{4})\.(\d{2})\.(\d{2})(?:至(\d{4})\.(\d{2})\.(\d{2}))?')
_DOTTED_MONTHS = re.compile(r'(\d{4})\.(\d{2})(?:至(\d{4})\.(\d{2}))?')
_CHINESE_MONTHS = re.compile(r'(\d{4})年(\d{1,2})月(?:至(?:(\d{4})年)?(\d{1,2})月)?')
_NAMED_MONTH_PERIOD = re.compile(r'(\d{4})年(\d{1,2})月(?:初|上旬|中旬|下旬|末)(?: · 旬)?')
_SHORT_DATE_RANGE = re.compile(r'(\d{4})-(\d{2})-(\d{2})(?:夜|晚)?至(?:(\d{2})-(\d{2})|(\d{1,2})日)')
_ARCHIVE_CLOCK = r'(?:(?:[01]?\d|2[0-3])时(?:[0-5]?\d分|半)?|24时)'
_CLOCK_DETAIL = rf'(?:原文|命令要求)?夜?{_ARCHIVE_CLOCK}(?:许)?(?:开始|起|发电|下反攻令|指挥所命令|出击|完成准备)?'
_DAY_WITH_CLOCK_DETAIL = re.compile(
    rf'({_ISO_DAY})[\s，；]*{_CLOCK_DETAIL}(?:[、，及]{_CLOCK_DETAIL})*'
    r'(?:（论文(?:记述|转引)）|；[A-Z]+\d+(?:、[A-Z]+\d+)*(?:公开回顾)?所载)?'
)
_EXPLICIT_RANGE_WITH_NOTE = re.compile(
    rf'({_ISO_DAY})至({_ISO_DAY})\s+(?:夜间|半夜时分|(\d{{1,2}})日晚起)'
)
_SAME_MONTH_NIGHT_RANGE = re.compile(rf'({_ISO_DAY})(?:夜|晚)至(\d{{1,2}})日{_ARCHIVE_CLOCK}(?:（论文记述）)?')
_DAY_WITH_NOTE = re.compile(
    r'(\d{4}-\d{2}-\d{2})[\s，]*(?:当日|未载钟点|逐日行程，出发和抵达钟点未载'
    r'|日期级；具体接防钟点未统一核定|当日上午|临近傍晚|当日；电报时刻缺载|当日；具体时刻缺载'
    r'|拂晓前|拂晓至天明后|午后或晚间，公开回顾异文)')


def _clock_minutes(clock):
    parts = [int(part) for part in re.findall(r'\d+', clock)]
    hour, minute = parts if len(parts) == 2 else (parts[0], 0)
    if minute >= 60 or hour > 24 or (hour == 24 and minute):
        return None
    return hour * 60 + minute


def event_day_bounds(label):
    """Compare explicit calendar days without inferring year, clock or duration."""
    text, _, detail = label.partition(' · ')
    text = text.strip()
    full_range = _DATED_RANGE.fullmatch(text)
    if full_range:
        start, start_clock, end, end_clock = full_range.groups()
        clocks = [clock for clock in (start_clock, end_clock) if clock is not None]
    else:
        day = _DATED_DAY.fullmatch(text)
        if day is None or re.search(r'次日|翌日|次晨|次年|截至|日起|前后|夜.*至.*(?:晨|天明|拂晓)', detail):
            return None
        clocks = re.findall(_CLOCK, text[day.end(1):])
        start = end = day[1]
    minutes = [_clock_minutes(clock) for clock in clocks]
    if None in minutes or (start == end and len(minutes) == 2 and minutes[1] < minutes[0]):
        return None
    try:
        if date.fromisoformat(start) <= date.fromisoformat(end):
            return [start, end]
    except ValueError:
        pass
    return None


def archival_day_bounds(label):
    """Read explicit date scopes without converting a model window or an approximate period."""
    if bounds := event_day_bounds(label):
        return bounds
    text = label.strip()
    try:
        if match := (_CHINESE_DATE.fullmatch(text) or _DOTTED_DAYS.fullmatch(text)):
            year, month, day, end_year, end_month, end_day = match.groups()
            start = date(int(year), int(month), int(day))
            end = date(int(end_year or year), int(end_month or month), int(end_day or day))
        elif match := (_DOTTED_MONTHS.fullmatch(text) or _CHINESE_MONTHS.fullmatch(text)):
            year, month, end_year, end_month = match.groups()
            start = date(int(year), int(month), 1)
            end_year, end_month = int(end_year or year), int(end_month or month)
            end = date(end_year, end_month, monthrange(end_year, end_month)[1])
        elif match := _SHORT_DATE_RANGE.fullmatch(text):
            year, month, day, end_month, month_day, same_month_day = match.groups()
            start = date(int(year), int(month), int(day))
            end = date(int(year), int(end_month or month), int(month_day or same_month_day))
        elif match := _EXPLICIT_RANGE_WITH_NOTE.fullmatch(text):
            start, end = date.fromisoformat(match[1]), date.fromisoformat(match[2])
            if match[3] and int(match[3]) != start.day:
                return None
        elif match := _SAME_MONTH_NIGHT_RANGE.fullmatch(text):
            start = date.fromisoformat(match[1])
            end = start.replace(day=int(match[2]))
        elif match := (_DAY_WITH_NOTE.fullmatch(text) or _DAY_WITH_CLOCK_DETAIL.fullmatch(text)):
            start = end = date.fromisoformat(match[1])
        else:
            return None
    except ValueError:
        return None
    return [start.isoformat(), end.isoformat()] if start <= end else None


def date_scope_relation(phase_bounds, evidence_bounds):
    if not phase_bounds or not evidence_bounds:
        return 'incomparable'
    phase_start, phase_end = phase_bounds
    start, end = evidence_bounds
    if end < phase_start or start > phase_end:
        return 'disjoint'
    if start < phase_start or end > phase_end:
        return 'partial_overlap'
    return 'within_phase'


def document_event_date_checks(frame_date, operation_date, link_sources, document_sources, reported_dates):
    """Compare only matters from the citation on the document side of the link."""
    def keys(sources):
        return {(source['id'], source['url']) for source in sources if source.get('id') and source.get('url')}

    eligible = keys(link_sources) & keys(document_sources)
    frame_bounds = archival_day_bounds(frame_date)
    operation_bounds = archival_day_bounds(operation_date)
    result = []
    for row in reported_dates:
        sources = [source for source in row['sources'] if (source.get('id'), source.get('url')) in eligible]
        if not sources:
            continue
        result.append({
            **row, 'sources': sources,
            'operation_relation': date_scope_relation(operation_bounds, row['bounds']),
            'frame_relation': date_scope_relation(frame_bounds, row['bounds']),
        })
    return result


def event_document_comparison(frame, operation, link, document):
    """Compare registered metadata, without treating a match as corroboration."""
    def source_key(source):
        return source.get('id'), source.get('url')

    def locator_key(source):
        return (*source_key(source), source.get('locator'))

    document_sources = {source_key(source) for source in document['sources']}
    link_sources = document_sources & {source_key(source) for source in link['sources']}
    event_places = {place['name'] for place in operation.get('places', ())}
    unit_scopes = operation.get('unit_scopes') or {}
    unit_ids = set(operation['unit_ids'])
    dates = document_event_date_checks(
        frame['date_label'], operation['date']['label'], link['sources'], document['sources'],
        document.get('document_reported_dates', ()))
    frame_days = archival_day_bounds(frame['date_label'])
    operation_days = archival_day_bounds(operation['date']['label'])
    shared_days = None
    if frame_days and operation_days:
        start, end = max(frame_days[0], operation_days[0]), min(frame_days[1], operation_days[1])
        if start <= end:
            shared_days = (start, end)
    date_sources, date_locators = set(), set()
    for row in dates:
        # A broad document can overlap two mutually disjoint ranges. It is a
        # review lead only when all three refer to at least one common day.
        if (row['kind'] == 'reported'
                and date_scope_relation(shared_days, row['bounds']) in ('within_phase', 'partial_overlap')):
            date_sources.update(source_key(source) for source in row['sources'])
            date_locators.update(locator_key(source) for source in row['sources']
                                 if isinstance(source.get('locator'), str) and source['locator'].strip())

    place_matches = []
    unit_place_mentions = []
    for place in document.get('document_places', ()):
        if place['name'] not in event_places:
            continue
        common = {source_key(source) for source in place['sources']} & link_sources
        if not common:
            continue
        place_matches.append(place['name'])
        for mention in place.get('unit_mentions', ()):
            identity = mention.get('roster_unit_id')
            if mention.get('kind') == 'organization' or identity not in unit_ids:
                continue
            sources = [source for source in mention['sources'] if source_key(source) in common]
            if sources:
                unit_place_mentions.append({
                    'unit_id': identity, 'place': place['name'], 'document_scope': mention['scope'],
                    'event_extent': unit_scopes.get(identity, {}).get('extent'),
                    'sources': sources,
                    'reported_date_overlap_in_same_source': any(source_key(source) in date_sources
                                                               for source in sources),
                    'reported_date_overlap_at_same_locator': any(locator_key(source) in date_locators
                                                                 for source in sources),
                })
    return {
        'document_id': link['id'], 'document_entry_number': document['entry_number'],
        'document_date_label': document['date_label'],
        'relation': link.get('relation', 'shared_source'), 'note': link['note'], 'sources': link['sources'],
        'same_named_places': place_matches, 'unit_place_mentions': unit_place_mentions,
        'reported_date_checks': dates,
    }


def document_position_review_status(mentions, comparisons):
    """Rank documentary review leads, never infer attendance or deployment."""
    participants = [row for row in mentions if row['event_extent'] in ('whole', 'elements')]
    if any(row['reported_date_overlap_at_same_locator'] for row in participants):
        return 'participant_same_locator_candidate'
    if any(row['reported_date_overlap_in_same_source'] for row in participants):
        return 'participant_same_source_candidate'
    if participants:
        return 'participant_scope_only'
    if any(row['event_extent'] != 'reference' for row in mentions):
        return 'event_scope_unstated'
    if mentions:
        return 'reference_only'
    return 'context_only' if comparisons else 'no_linked_document'


def phase_event_date_comparison(phase, operation):
    phase_date = phase['date']['label']
    event_date = operation['date']['label']
    phase_bounds = archival_day_bounds(phase_date)
    event_bounds = archival_day_bounds(event_date)
    return {
        'phase_date': phase_date, 'phase_bounds': phase_bounds,
        'event_date': event_date, 'event_bounds': event_bounds,
        'relation': date_scope_relation(phase_bounds, event_bounds),
    }


def phase_document_date_comparison(phase, document, measurement_date=None):
    """Compare filing dates with either the document date or its linked statistic."""
    phase_date = phase['date']['label']
    phase_bounds = archival_day_bounds(phase_date)
    document_date = document.get('date_label')
    document_precision = document.get('precision')
    comparison_date = measurement_date['label'] if measurement_date else document_date
    comparison_bounds = archival_day_bounds(comparison_date) if comparison_date else None
    return {
        'kind': 'measurement_period' if measurement_date else 'direct_document',
        'phase_date': phase_date, 'phase_bounds': phase_bounds,
        'document_date': document_date, 'document_precision': document_precision,
        'comparison_date': comparison_date,
        'comparison_precision': measurement_date['precision'] if measurement_date else document_precision,
        'comparison_bounds': comparison_bounds,
        'relation': date_scope_relation(phase_bounds, comparison_bounds),
    }


def _reference_document_phases(definition, identity):
    reference_links = definition.get('archive_reference_documents', {})
    if not identity or not reference_links:
        return []
    return [{'phase_id': phase['id'], 'phase_label': phase['label'],
             'phase_date': phase['date']['label'], 'document_scope': scope}
            for phase in definition['phases'] if (scope := reference_links.get(phase['id'], {}).get(identity))]


def _document_phase_dates(initial, event):
    if not (initial and (identity := event.get('archive_entry_id'))):
        return {}
    definition = initial['definition']
    phases = []
    for phase in definition['phases']:
        if identity not in phase.get('archive_document_ids', ()):
            continue
        comparison = phase_document_date_comparison(phase, event)
        relation = comparison['relation']
        date_scope = {
            'phase_id': phase['id'], 'phase_label': phase['label'], 'phase_scope': phase['scope'],
            **{key: comparison[key] for key in ('phase_date', 'document_date', 'document_precision', 'relation')},
            'phase_date_sources': [
                {**ref, 'title': definition['sources'][ref['source_id']]['title'],
                 'url': definition['sources'][ref['source_id']]['url']} for ref in phase['date'].get('evidence', ())
            ],
        }
        if relation == 'disjoint':
            date_scope['disjoint_order'] = ('before_phase' if comparison['comparison_bounds'][1]
                                           < comparison['phase_bounds'][0] else 'after_phase')
        phases.append(date_scope)
    references = _reference_document_phases(definition, identity)
    return {**({'document_phase_dates': phases} if phases else {}),
            **({'document_reference_phases': references} if references else {})}


def validate_phase_date_reviews(initial, pack, reviews):
    """Validate the optional catalog notes before publishing their archive."""
    from . import historical_reviews

    historical_reviews.validate_phase_date_review_entries(reviews)
    if not reviews:
        return
    definition = initial['definition']
    bound = {event['event_key']: event['historical_binding']['phase_id']
             for event in pack['events'] if 'historical_binding' in event}
    unmatched = set(reviews)
    for phase in definition['phases']:
        for operation in phase.get('operations', []):
            if bound.get(operation['id']) != phase['id']:
                continue
            basis = historical_reviews.phase_date_review_basis(initial, pack['dataset_hash'], phase, operation)
            if basis not in unmatched:
                continue
            if phase_event_date_comparison(phase, operation)['relation'] not in ('partial_overlap', 'disjoint'):
                raise ValueError(f"阶段日期复核须对应日期范围不一致的事件：{operation['id']}")
            historical_reviews.match_phase_date_review(reviews[basis], phase, operation, definition['sources'])
            unmatched.remove(basis)
    if unmatched:
        raise ValueError(f'阶段日期复核未匹配本版本封存事件：{min(unmatched)}')


def timeline_context(world):
    """Project reading order and dates from a frame without changing its digest."""
    record = (world or {}).get('history_replay')
    if not record:
        return None
    return _event_timeline(record, (record.get('source_snapshot') or {}).get('events', []),
                           world.get('historical_initial'))


def _related_document_dates(event, operation, links, events, initial, *, references=None):
    if not operation or not links:
        return {}
    registered = (initial or {}).get('definition', {}).get('archive_document_reported_dates', {})
    comparisons = []
    for link in links:
        cursor = link['cursor']
        if not 0 <= cursor < len(events):
            continue
        document = events[cursor]
        if document.get('archive_entry_id') != link['id']:
            continue
        dates = (_document_reported_date_projection(document, registered.get(link['id'], ())) if references is None
                 else references.get(cursor, {}).get('document_reported_dates', ()))
        dates = document_event_date_checks(event['date_label'], operation['date']['label'], link['sources'],
                                          event_citations(document), dates)
        comparisons.append({'document_id': link['id'], 'cursor': cursor, 'items': dates})
    return {'related_document_dates': comparisons} if comparisons else {}


def _related_document_place_review(event, operation, links, events, references, *, unit_id=None):
    if not operation or not links:
        return None
    comparisons = []
    matched = []
    for link in links:
        cursor = link['cursor']
        if not 0 <= cursor < len(events):
            continue
        document = events[cursor]
        if document.get('archive_entry_id') != link['id']:
            continue
        cited = {'entry_number': cursor + 1, 'date_label': document['date_label'],
                 'sources': event_citations(document), **references.get(cursor, {})}
        comparison = event_document_comparison(event, operation, link, cited)
        comparisons.append(comparison)
        mentions = [row for row in comparison['unit_place_mentions'] if unit_id is None or row['unit_id'] == unit_id]
        if mentions:
            matched.append({'document_id': link['id'], 'document_entry_number': cursor + 1,
                            'unit_place_mentions': mentions})
    if not comparisons:
        return None
    mentions = [row for match in matched for row in match['unit_place_mentions']]
    return {'status': document_position_review_status(mentions, comparisons),
            'linked_document_count': len(comparisons), 'documents': matched,
            'deployment_verified': False,
            'scope': '同版具名地域和事项日期仅作查证线索，不证明当时到场、部署或精确阵位。'}


def _timeline_document_references(events, links, initial):
    """Project only linked documents when reading a saved frame."""
    definition = (initial or {}).get('definition', {})
    places = definition.get('archive_document_places', {})
    dates = definition.get('archive_document_reported_dates', {})
    references = {}
    for link in links:
        cursor, identity = link['cursor'], link['id']
        if not 0 <= cursor < len(events) or events[cursor].get('archive_entry_id') != identity:
            continue
        event = events[cursor]
        references[cursor] = {'document_places': _document_place_projection(event, places.get(identity, ())),
                              'document_reported_dates': _document_reported_date_projection(event, dates.get(identity, ()))}
    return references


def _event_timeline(record, events, initial=None, *, references=None):
    def entry(label):
        return {'label': label, 'bounds': event_day_bounds(label)}

    cursor = record['cursor']
    current = entry(record['event']['date_label'])
    previous = entry(events[cursor - 1]['date_label']) if 0 < cursor <= len(events) else None
    relation = 'first' if cursor == 0 else 'incomparable'
    if previous and current['bounds'] and previous['bounds']:
        start, end = current['bounds']
        prev_start, prev_end = previous['bounds']
        if end < prev_start:
            relation = 'earlier'
        elif start > prev_end:
            relation = 'later'
        else:
            relation = 'overlap'

    linked_scope = None
    operation = record.get('source_operation')
    if operation and current['bounds']:
        declared = entry(operation['date']['label'])
        if declared['bounds'] and declared['bounds'] != current['bounds']:
            linked_scope = declared
    links = record.get('related_documents', ())
    if operation and links and references is None:
        references = _timeline_document_references(events, links, initial)
    place_review = _related_document_place_review(record['event'], operation, links, events, references)
    return {'relation': relation, 'current': current, 'previous': previous, 'linked_date_scope': linked_scope,
            **_document_phase_dates(initial, record['event']),
            **_related_document_dates(record['event'], operation, links, events, initial, references=references),
            **({'related_document_place_review': place_review} if place_review is not None else {})}


def unit_event_evidence(operation, unit_id):
    """Describe the source's scope without inferring presence or deployment."""
    if not operation:
        return REFERENCE_UNIT_STATUS
    if unit_id not in operation['unit_ids']:
        return '未绑定本事件；不证明当前在场'
    scope = (operation.get('unit_scopes') or {}).get(unit_id, {})
    return {
        'reference': '仅关联参考；本事件未证明该单位到场或执行任务',
        'elements': '史料记载部分部队；本帧部署、实到与损失未载',
        'whole': '史料以全建制为记载对象；本帧部署、实到与损失未载',
    }.get(scope.get('extent'), '史料具名；本事件未声明投入范围')


def _event_binding_status(operation, event, *, reference_points=(), document_places=()):
    """Describe source association without promoting it to live deployment."""
    catalog_anchor_references = []
    unit_scope_gaps = []
    if operation:
        scopes = operation.get('unit_scopes')
        places = operation.get('places') or []
        for unit_id in operation.get('unit_ids', []):
            if not isinstance(scopes, dict):
                unit_scope_gaps.append({'unit_id': unit_id, 'status': 'undeclared'})
            elif unit_id not in scopes:
                unit_scope_gaps.append({'unit_id': unit_id, 'status': 'partial'})
        for place in places:
            reference = anchors.resolve_place_reference(place.get('name'), reference_points=reference_points)
            if reference:
                catalog_anchor_references.append({
                    'place': place.get('name'),
                    'anchor': reference['name'],
                    'coordinates': reference['coordinates'],
                    'match': reference['match'],
                    'metadata': reference['metadata'],
                    'deployment_claim': False,
                })
        binding = 'operation_bound'
        unit_binding = 'scoped' if isinstance(scopes, dict) else 'identified'
        geography = ('coordinate_reference' if any(p.get('position') is not None for p in places)
                     else 'named_reference' if places else 'none')
    else:
        if event.get('archive_entry_id'):
            binding = 'archive_document'
        else:
            binding = 'event_key_unresolved' if event.get('event_key') else 'event_unbound'
        unit_binding = 'document_named' if any(place.get('unit_mentions') for place in document_places or ()) else 'none'
        geography = 'named_reference' if document_places else 'none'
    return {
        'version': 'history-event-binding-1',
        'binding': binding,
        'unit_binding': unit_binding,
        'geography_reference': geography,
        'catalog_anchor_references': catalog_anchor_references,
        'unit_scope_gaps': unit_scope_gaps,
        'live_deployment': False,
        'live_losses': False,
        'scope': '单位绑定只表示来源事件关联；地名/坐标是参考，严格回放不提供当前部署、实时兵力或战损。',
    }


def _sort_dated_events(events):
    def key(event):
        found=re.match(r'(\d{4}-\d{2}-\d{2})(?=$|[^\d])',event['date_label'])
        if found:
            try:day=date.fromisoformat(found.group(1))
            except ValueError as exc:raise ValueError('史料事件包含非法日日期')from exc
            return day.year, day.month, day.day
        if event.get('archive_entry_id') and event.get('precision') == '月':
            try:
                month = date.fromisoformat(event['date'] + '-01')
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError('文书条目包含非法月日期') from exc
            return month.year, month.month, 0
        return 0, 0, 0
    return sorted(events,key=key)


def _apply_event_order(pack,source):
    if source.get('event_order')!=ORDER_VERSION:return
    pack['events']=_sort_dated_events(pack['events'])
    pack['ordering']={'version':ORDER_VERSION,'scope':ORDER_SCOPE}
    if ORDER_SCOPE not in pack.setdefault('uncertainties',[]):pack['uncertainties'].append(ORDER_SCOPE)


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def dataset(battle):
    for family in ('long_march', 'anti_japanese_war'):
        folder = ROOT / 'data' / family
        records = json.loads((folder / 'scenarios.json').read_text())['scenarios']
        for record in records:
            if record['name'] != battle:
                continue
            registry = json.loads((folder / 'sources.json').read_text())['sources']
            def resolve(row):
                return {**copy.deepcopy(row), 'sources': [
                    {'id': key, **copy.deepcopy(registry[key])} for key in row.get('sources', [])]}
            events = []
            for row in record['events']:
                event = resolve(row)
                event['date_label'] = row['date'] + ' · ' + row.get('time_label', '未载钟点')
                events.append(event)
            value = {'battle': battle, 'events': events, 'forces': [resolve(r) for r in record['forces']],
                     'figures': [resolve(r) for r in record['figures']], 'outcome': record['outcome'],
                     'uncertainties': copy.deepcopy(record.get('uncertainties', [])),
                     'evidence': '公开资料审订档案；未核原始命令簿，不将记载升级为唯一确证'}
            break
        else:
            continue
        break
    else:
        records = json.loads((ROOT / 'data/history_replay/curated_events.json').read_text())['battles']
        found = next((r for r in records if r['battle'] == battle), None)
        if found is None:
            raise ValueError('本战役缺少已整理的史料事件，不能使用模型替代严格回放')
        value = {**copy.deepcopy(found), 'forces': [], 'figures': [],
                 'outcome': '以所列史料事件及原卡为准，不从战役总数反推逐帧伤亡。',
                 'evidence': '现有史料卡的事件摘编；具体指令与逐帧部署未载'}
    if not value['events'] or any(not e.get('sources') for e in value['events']):
        raise ValueError('史实事件必须逐项保留来源')
    points = []
    for name, coords in anchors.collect_available_nodes(battle, battle=battle).items():
        meta = anchors.node_metadata(name)
        if not meta.get('source_url'):
            continue
        points.append({'name': name, 'lat': coords[0], 'lng': coords[1],
                       'kind': '地名参考点，非本帧部队位置', 'metadata': copy.deepcopy(meta)})
    value.update(version=VERSION, scope=SCOPE, geo_references=points)
    value['dataset_hash'] = _digest(value)
    return value


def frame(battle, cursor):
    pack = dataset(battle)
    if type(cursor) is not int or not 0 <= cursor < len(pack['events']):
        raise ValueError('史料事件索引超出范围，回放已经结束或序号无效')
    event = copy.deepcopy(pack['events'][cursor])
    record = {k: copy.deepcopy(v) for k, v in pack.items() if k != 'events'}
    record.update(cursor=cursor, total=len(pack['events']), event=event,
                  status='completed' if cursor == len(pack['events']) - 1 else 'active')
    record['event_binding_status'] = _event_binding_status(None, event)
    citations = '；'.join(s.get('title', s.get('id', '来源')) for s in event['sources'])
    return {'current_time': event['date_label'], 'red_units': [], 'blue_units': [], 'engagements': [],
            'history_replay': record, 'current_terrain': '地名仅供定位，不代表已核部队部署',
            'situation_report': f"【史料重现 {cursor + 1}/{record['total']}】{event['date_label']}\n\n{event['event']}\n\n时间精度：{event['precision']}。\n\n来源：{citations}\n\n{SCOPE}",
            'source_note': pack['evidence']}


def validate(world):
    record = world.get('history_replay')
    if not isinstance(record, dict) or not record:
        raise ValueError('缺少有效的史料帧')
    if record.get('version') == PINNED_VERSION:
        expected = frame_pinned({'pack': record.get('source_snapshot'),
                                 'initial': world.get('historical_initial')}, record.get('cursor'))
        if set(world) - (set(expected) | {'afsim'}):
            raise ValueError('史料帧不得附加无来源战局字段')
        for key, value in expected.items():
            if world.get(key) != value:
                raise ValueError('固定史料帧被改写：' + key)
        return True
    expected = frame(record.get('battle'), record.get('cursor'))
    if set(world) - (set(expected) | {'afsim'}):
        raise ValueError('史料帧不得附加无来源战局字段')
    for key in ('history_replay', 'current_time', 'red_units', 'blue_units', 'engagements', 'situation_report', 'source_note', 'current_terrain'):
        if world.get(key) != expected[key]:
            raise ValueError('史料帧与审订数据不一致，拒绝改写：' + key)
    if any(key in world for key in ('mission', 'combined_arms', 'simulation_clock', 'air_operations')):
        raise ValueError('严格回放不得混入合成教学规则或固定回合时钟')
    return True


def _located_source_keys(record):
    sources = record.get('sources')
    if not isinstance(sources, list) or any(
            not isinstance(source, dict) or (source.get('id') is not None and not isinstance(source['id'], str))
            for source in sources):
        return set()
    return {(ref['id'], ref['url']) for ref in event_citations(record)
            if all(isinstance(ref.get(key), str) and ref[key].strip() for key in ('id', 'url', 'locator'))}


def _validate_pack(pack):
    fields = {'battle', 'dataset_hash', 'events', 'evidence', 'figures', 'forces',
              'geo_references', 'outcome', 'scope', 'version'}
    if (not isinstance(pack, dict) or not fields <= set(pack)
            or set(pack) - fields - {'corpus', 'uncertainties', 'ordering', 'unit_evidence_version'}
            or pack['version'] != PINNED_VERSION):
        raise ValueError('固定来源包格式非法')
    if 'unit_evidence_version' in pack and pack['unit_evidence_version'] != UNIT_EVIDENCE_VERSION:
        raise ValueError('固定来源包的单位证据版本非法')
    if pack['dataset_hash'] != _digest({k: v for k, v in pack.items() if k != 'dataset_hash'}):
        raise ValueError('固定来源包摘要不一致')
    for key in ('battle', 'evidence', 'outcome', 'scope'):
        if not isinstance(pack[key], str) or not pack[key].strip():
            raise ValueError('固定来源包缺少说明：' + key)
    for key in ('events', 'forces', 'figures', 'geo_references'):
        if not isinstance(pack[key], list):
            raise ValueError('固定来源包列表非法：' + key)
    if not pack['events']:
        raise ValueError('固定来源包不能没有事件')
    for event in pack['events']:
        if (not isinstance(event, dict) or any(not isinstance(event.get(k), str) or not event[k].strip()
                for k in ('date_label', 'event', 'precision')) or not isinstance(event.get('sources'), list)
                or not event['sources'] or any(not isinstance(s, dict) or not s.get('title') for s in event['sources'])):
            raise ValueError('固定来源事件缺少日期、精度或出处')
    for figure in pack['figures']:
        if not isinstance(figure, dict):
            raise ValueError('固定来源数字条目格式非法')
        if 'archive_entry_id' in figure:
            matching_documents = [event for event in pack['events'] if 'archive_entry_id' in event
                                  and event['archive_entry_id'] == figure['archive_entry_id']]
            if len(matching_documents) != 1:
                raise ValueError('固定来源数字与文书关联缺失或不唯一')
            if not _located_source_keys(figure) & _located_source_keys(matching_documents[0]):
                raise ValueError('固定来源数字与文书关联缺少共同可定位出处')
    if 'ordering' in pack:
        if pack['ordering']!={'version':ORDER_VERSION,'scope':ORDER_SCOPE} or pack['events']!=_sort_dated_events(pack['events']):
            raise ValueError('固定来源日期分组被改写，或排序版本非法')
    point_names = set()
    for point in pack['geo_references']:
        if (not isinstance(point, dict) or not isinstance(point.get('name'), str)
                or not point['name'].strip() or point['name'] in point_names
                or not isinstance(point.get('metadata'), dict)
                or any(type(point.get(k)) not in (int, float)
                or not math.isfinite(point[k]) for k in ('lat', 'lng'))
                or not -90 <= point['lat'] <= 90 or not -180 <= point['lng'] <= 180):
            raise ValueError('固定地名参考格式或坐标非法')
        point_names.add(point['name'])
    json.dumps(pack, ensure_ascii=False, allow_nan=False)


def _archive_event(entry, sources):
    document_date = entry['date']
    clock = entry.get('time')
    if document_date is None:
        label = precision = '日期未定'
    elif len(document_date) == 7:
        year, month = document_date.split('-')
        label, precision = f'{year}年{int(month)}月', '月'
    else:
        label = f'{document_date} · {clock or "未载钟点"}'
        precision = '钟点' if clock else '日'
    return {
        'archive_entry_id': entry['id'],
        'date': document_date,
        'date_label': label,
        'precision': precision,
        'event': entry['description'],
        'sources': [
            {**copy.deepcopy(sources[ref['source_id']]),
             'id': ref['source_id'], 'locator': ref['locator']}
            for ref in entry['evidence']
        ],
    }


def _classify_archive_events(events, entries):
    """Label exact existing source records without changing their original fields."""
    targets = {entry['event_digest']: entry['id'] for entry in entries if 'event_digest' in entry}
    if not targets:
        return
    seen = set()
    for event in events:
        checksum = _digest(event)
        if checksum not in targets:
            continue
        if (checksum in seen or any(field in event for field in (
                'event_key', 'historical_binding', 'archive_entry_id'))):
            raise ValueError('文书史料引用须唯一命中未关联操作的原条目')
        if not any(ref.get('url') and ref.get('locator') for ref in event_citations(event)):
            raise ValueError('文书史料引用的原条目缺少可定位的出处')
        event['archive_entry_id'] = targets[checksum]
        seen.add(checksum)
    if seen != targets.keys():
        raise ValueError('文书史料引用的原条目缺失或来源摘要已变化')


def _fill_archive_source_locators(events, updates):
    """Apply point corrections only to the exact prior event and citation."""
    seen = set()
    for event in events:
        digest = _digest(event)
        if digest not in updates:
            continue
        if digest in seen:
            raise ValueError('档案出处定位的原条目不唯一')
        seen.add(digest)
        citations = event_citations(event)
        for identity, location in updates[digest].items():
            matches = [reference for reference in citations if reference.get('id') == identity]
            if len(matches) != 1:
                raise ValueError('档案出处定位不能唯一对应原引用')
            if matches[0].get('locator'):
                raise ValueError('档案出处定位不能覆盖已有定位')
            event.setdefault('source_locator', {})[identity] = location
    if seen != updates.keys():
        raise ValueError('档案出处定位的原条目缺失或已修改')


def archive_figure_rows(definition):
    """Compile version-local documentary figures for the archive and its audit."""
    rows = []
    for figure in definition.get('archive_figures', []):
        sources = definition['sources']
        rows.append({
            **{key: value for key, value in figure.items() if key != 'evidence'},
            'sources': [{'id': ref['source_id'], **copy.deepcopy(sources[ref['source_id']])}
                        for ref in figure['evidence']],
            'source_locator': {ref['source_id']: ref['locator'] for ref in figure['evidence']},
        })
    return rows


def _validate_figure_bindings(pack, definition):
    references = definition.get('archive_measurement_figures', {})
    links = {**definition.get('archive_figure_links', {}),
             **{identity: ref['document_id'] for identity, ref in references.items()}}
    observed = {}
    attached = {}
    for row in pack['figures']:
        identity = row.get('id')
        if references and isinstance(identity, str) and identity in references and 'archive_entry_id' not in row:
            raise ValueError('阶段数值的固定数字条目缺少文书关联：' + identity)
        if 'archive_entry_id' in row:
            if not isinstance(identity, str) or identity in observed:
                raise ValueError('数字与文书关联的固定档案条目标识非法或重复')
            observed[identity] = row['archive_entry_id']
            attached[identity] = row
    if observed != links:
        raise ValueError('数字与文书关联和选定的固定档案不一致')

    expected = archive_figure_rows(definition)
    ids = {row['id'] for row in expected}
    for row in expected:
        if row['id'] in links:
            row['archive_entry_id'] = links[row['id']]
    if [row for row in pack['figures'] if isinstance(row.get('id'), str) and row['id'] in ids] != expected:
        raise ValueError('数字条目与选定的固定档案不一致')
    if references:
        measurements = {row['id']: row for phase in definition['phases'] for row in phase.get('measurements', [])}
        documents = {row['archive_entry_id']: row for row in pack['events'] if 'archive_entry_id' in row}
        for identity, reference in references.items():
            figure = attached[identity]
            original = {k: v for k, v in figure.items() if k not in ('id', 'archive_entry_id')}
            if _digest(original) != reference['figure_digest']:
                raise ValueError('原数字条目与固定档案不一致：' + identity)
            measurement = measurements[identity]
            quantity, qualifier = measurement['quantity'], figure.get('qualifier')
            if not isinstance(qualifier, str):
                raise ValueError('原数字条目缺少原有限定词：' + identity)
            approximate = any(word in qualifier for word in ('约', '左右'))
            lower_bound = any(word in qualifier for word in ('余', '逾', '超过'))
            expected_relation = 'approx' if approximate else 'gt' if lower_bound else 'eq'
            if (figure.get('value') != quantity['lower'] or approximate and lower_bound
                    or quantity['relation'] != expected_relation):
                raise ValueError('原数字条目与阶段数值的数量或限定词不一致：' + identity)
            scope = figure.get('scope')
            if isinstance(scope, str):
                # A date heading may also be written directly before a table title.
                date_segment = re.split('[；;]', scope, maxsplit=1)[0].strip()
                table = re.match(rf'({_ISO_DAY})\s*(?:公开)?统计表', date_segment)
                if table:
                    date_segment = table[1]
                explicit_days = event_day_bounds(date_segment)
                if explicit_days and explicit_days != event_day_bounds(measurement['date']['label']):
                    raise ValueError('原数字条目与阶段数值的统计期间不一致：' + identity)
            document = documents.get(reference['document_id'])
            measurement_sources = {(ref['source_id'], definition['sources'][ref['source_id']]['url'])
                                   for ref in measurement['evidence']}
            if (document is None
                    or not (_located_source_keys(figure) & _located_source_keys(document) & measurement_sources)):
                raise ValueError('原数字条目、阶段数值与文书缺少共有的可定位出处：' + identity)


def _bind_original_measurement_figures(pack, definition):
    references = definition.get('archive_measurement_figures', {})
    if not references:
        return
    by_digest = {ref['figure_digest']: identity for identity, ref in references.items()}
    used_ids = {row['id'] for row in pack['figures'] if 'id' in row}
    for row in pack['figures']:
        if (identity := by_digest.get(_digest(row))) is None:
            continue
        if 'id' in row or 'archive_entry_id' in row or identity in used_ids:
            raise ValueError('原数字条目重复或已关联：' + identity)
        row.update(id=identity, archive_entry_id=references[identity]['document_id'])
        used_ids.add(identity)
    _validate_figure_bindings(pack, definition)


def _author_pack(battle, initial):
    """Compile a new source pack from the editable archive and selected definition."""
    pack = copy.deepcopy(dataset(battle))
    pack.pop('dataset_hash')
    pack.update(version=PINNED_VERSION, scope=PINNED_SCOPE, unit_evidence_version=UNIT_EVIDENCE_VERSION)
    definition = (initial or {}).get('definition', {})
    entries = definition.get('archive_entries', [])
    pack['events'].extend(_archive_event(entry, definition['sources'])
                          for entry in entries if 'event_digest' not in entry)
    _merge_missing_operations(pack, initial)
    from . import historical_links
    historical_links.bind_events(pack,initial)
    aliases = definition.get('archive_source_ids', {})
    if aliases:
        matched = set()
        for event in pack['events']:
            for source in event['sources']:
                url = source.get('url')
                if url not in aliases:
                    continue
                if source.get('id', aliases[url]) != aliases[url]:
                    raise ValueError('档案出处编号与原条目冲突')
                source['id'] = aliases[url]
                matched.add(url)
        if matched != aliases.keys():
            raise ValueError('档案出处编号未命中固定来源条目')
    if definition.get('archive_source_locators'):
        _fill_archive_source_locators(pack['events'], definition['archive_source_locators'])
    _bind_original_operation_events(pack['events'], definition)
    _classify_archive_events(pack['events'], entries)
    _validate_stage_bindings(pack, definition)
    _archive_reference_index(pack, initial)
    version_figures = archive_figure_rows(definition)
    if {row['id'] for row in version_figures} & {row.get('id') for row in pack['figures']}:
        raise ValueError('档案数字条目标识与资料卡冲突')
    pack['figures'].extend(version_figures)
    figure_links = dict(definition.get('archive_figure_links', {}))
    measurement_links = definition.get('archive_measurement_figures', {})
    for figure in version_figures:
        if reference := measurement_links.get(figure['id']):
            figure_links[figure['id']] = reference['document_id']
    for figure_id, document_id in figure_links.items():
        matches = [figure for figure in pack['figures'] if figure.get('id') == figure_id]
        if len(matches) != 1:
            raise ValueError('数字与文书关联引用的数字条目缺失或不唯一')
        matches[0]['archive_entry_id'] = document_id
    _bind_original_measurement_figures(pack, definition)
    pack['dataset_hash'] = _digest(pack)
    _validate_pack(pack)
    return pack


def _read_frozen_registry():
    try:
        registry = json.loads((FROZEN_SOURCE_DIR / 'index.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('历史回放封存索引缺失或不可读') from exc
    if (not isinstance(registry, dict) or set(registry) != {'format', 'profiles'}
            or registry['format'] != FROZEN_SOURCE_FORMAT or not isinstance(registry['profiles'], dict)):
        raise ValueError('历史回放封存索引格式非法')
    return registry


def _validate_frozen_event_order(pack, definition):
    if (pack.get('ordering') or {}).get('version') != definition.get('event_order'):
        raise ValueError('来源事件排序与固定档案版本不一致')


def _read_sealed_pack(checksum):
    try:
        pack = json.loads((FROZEN_SOURCE_DIR / (checksum + '.json')).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('该版本的历史回放封存包缺失或不可读') from exc
    _validate_pack(pack)
    if pack['dataset_hash'] != checksum:
        raise ValueError('历史回放封存包与版本登记不一致')
    return pack


def _frozen_pack(battle, initial, registry, *, read_pack=_read_sealed_pack):
    versions = registry['profiles'].get(initial['profile_id'], {})
    if not isinstance(versions, dict):
        raise ValueError('历史回放封存版本索引非法')
    if initial['version'] not in versions:
        return None
    entry = versions[initial['version']]
    if (not isinstance(entry, dict) or set(entry) != {'definition_hash', 'pack_hash'}
            or entry['definition_hash'] != initial['definition_hash']):
        raise ValueError('历史回放封存与该版本初态摘要不一致')
    checksum = entry['pack_hash']
    if not isinstance(checksum, str) or not re.fullmatch(r'[a-f0-9]{64}', checksum):
        raise ValueError('历史回放封存摘要非法')
    pack = read_pack(checksum)
    if pack['battle'] != battle:
        raise ValueError('历史回放封存包与版本登记不一致')
    _validate_frozen_event_order(pack, initial['definition'])
    _validate_pinned_references(pack, initial)
    return pack


def pin(battle, *, version=None):
    """Pin a sealed archive version for a new replay."""
    from . import historical_initial
    row = next((r for r in historical_initial.catalog() if r['battle'] == battle), None)
    if not row or row['status'] != 'profiled':
        raise ValueError('所选战役没有可用的封存初态')
    initial = historical_initial.initial(battle, version=version)['historical_initial']
    pack = _frozen_pack(battle, initial, _read_frozen_registry())
    if pack is None:
        raise ValueError(f"{initial['profile_id']}/{initial['version']} 缺少封存登记，请选择已封存的档案版本")
    return {'pack': pack, 'initial': initial}


def _sealed_catalog_definition(row, version, registry, *, read_pack=_read_sealed_pack):
    from . import historical_initial

    definition, definition_hash = historical_initial._definition_from_catalog_row(row, version, with_digest=True)
    initial = {'definition': definition, 'definition_hash': definition_hash,
               'profile_id': row['profile_id'], 'version': version}
    if _frozen_pack(row['battle'], initial, registry, read_pack=read_pack) is None:
        raise ValueError('所选版本尚无封存来源包')
    return definition


def sealed_version_inventory(battle):
    """List usable editions from the sealed registry without materializing a world."""
    from . import historical_initial

    row = next((record for record in historical_initial.catalog() if record['battle'] == battle), None)
    if row is None:
        return None
    inventory = {'versions': [], 'unavailable_versions': [], 'latest_registered_version': None}
    if row['status'] != 'profiled':
        return inventory
    profile_id = row['profile_id']
    registry = _read_frozen_registry()
    versions = registry['profiles'].get(profile_id, {})
    if not isinstance(versions, dict):
        raise ValueError('历史回放封存版本索引非法')
    ordered = sorted(versions, key=historical_initial.version_sort_key, reverse=True)
    inventory['latest_registered_version'] = ordered[0] if ordered else None
    # Editions may share a content-addressed pack. Its schema and checksum
    # need checking only once per request, but every edition is cross-checked.
    uses = Counter(entry['pack_hash'] for entry in versions.values()
                   if isinstance(entry, dict) and isinstance(entry.get('pack_hash'), str))
    shared_pack = cache(_read_sealed_pack)

    def read_pack(checksum):
        return shared_pack(checksum) if uses[checksum] > 1 else _read_sealed_pack(checksum)

    for version in ordered:
        try:
            definition = _sealed_catalog_definition(row, version, registry, read_pack=read_pack)
        except (ValueError, KeyError, TypeError):
            inventory['unavailable_versions'].append(version)
        else:
            inventory['versions'].append({'version': version, 'default': version == row['version'],
                                          'coverage': definition['coverage']})
    return inventory


def _bind_original_operation_events(events, definition):
    """Bind after source metadata has been resolved for the selected version."""
    bindings = {op['replay_event_digest']: {'operation_id': op['id'], 'phase_id': phase['id']}
                for phase in definition.get('phases', []) for op in phase.get('operations', [])
                if 'replay_event_digest' in op}
    if not bindings:
        return
    remaining = set(bindings)
    for event in events:
        digest = _digest(event)
        if digest not in bindings:
            continue
        binding = bindings[digest]
        if digest not in remaining or any(key in event for key in (
                'event_key', 'historical_binding', 'archive_entry_id')):
            raise ValueError('原回放条目重复或已关联：' + binding['operation_id'])
        event.update(event_key=binding['operation_id'], historical_binding=binding)
        remaining.remove(digest)
    if remaining:
        raise ValueError('缺少阶段事件指定的原回放条目：' + bindings[min(remaining)]['operation_id'])


def _merge_missing_operations(pack, initial):
    """Include the selected version's sourced events, never live effects.

    Legacy versions retain the original phase/operation ordering. Explicit
    dated-events-1 source versions group known dates across overlapping axes;
    unknown dates and same-day order never acquire inferred clock values.
    """
    if initial is None:
        return
    source = initial['definition']
    operations = [op for phase in source['phases'] for op in phase.get('operations', [])
                  if 'replay_event_digest' not in op]
    identities = {op['id'] for op in operations}
    linked = [e['event_key'] for e in pack['events'] if e.get('event_key') in identities]
    if len(linked) != len(set(linked)):
        raise ValueError('同一史料事件不能绑定多个回放帧；扩展版本不得静默消除重复来源')
    existing = {e.get('event_key'):e for e in pack['events'] if e.get('event_key')}
    if not any(op['id'] not in existing for op in operations):
        _apply_event_order(pack,source)
        return
    events = [copy.deepcopy(e) for e in pack['events'] if e.get('event_key') not in identities]
    for op in operations:
        if op['id'] in existing:
            events.append(copy.deepcopy(existing[op['id']]))
        else:
            sources = [{**copy.deepcopy(source['sources'][ev['source_id']]),
                        'id':ev['source_id'],'locator':ev['locator']} for ev in op['evidence']]
            events.append(dict(event_key=op['id'],date_label=op['date']['label'],precision=op['date']['precision'],
                event=op['description']+'\n\n核验限制：'+op['limitations'],sources=sources))
    pack['events'] = events
    if source.get('event_order')==ORDER_VERSION:
        _apply_event_order(pack,source)
    else:
        pack.setdefault('uncertainties', []).append(
            '扩展版本保留既有概览在前，具名事件按固定版本阶段顺序展示；命令不等于到场，日级记录不补造钟点或单位状态。')


def _pinned_request(snapshot, cursor):
    if not isinstance(snapshot, dict) or set(snapshot) != {'pack', 'initial'}:
        raise ValueError('缺少完整来源及初态快照')
    pack, initial = snapshot['pack'], snapshot['initial']
    _validate_pack(pack)
    if type(cursor) is not int or not 0 <= cursor < len(pack['events']):
        raise ValueError('史料事件索引超出范围，回放已经结束或序号无效')
    if initial is not None:
        if not isinstance(initial, dict) or not isinstance(initial.get('definition'), dict):
            raise ValueError('缺少完整的历史初态定义快照')
        definition = initial['definition']
        if definition.get('battle') != pack['battle']:
            raise ValueError('历史单位档案与固定来源战役不一致')
    else:
        definition = {}
    _validate_frozen_event_order(pack, definition)
    return pack, initial


def _pinned_event_record(pack, initial, cursor, references, dataset_hash, *, include_snapshot=False):
    # The projection can share frozen fields during validation. Public readers
    # detach the values before returning them.
    document = references.get(cursor, {})
    event = pack['events'][cursor]
    from . import historical_links
    linked=historical_links.frame_binding(initial,event)
    record = {k: v for k, v in pack.items() if k != 'events'}
    record.update(cursor=cursor, total=len(pack['events']), event=event,
                  status='completed' if cursor == len(pack['events']) - 1 else 'active',
                  **({'source_snapshot': pack} if include_snapshot else {}),
                  dataset_hash=dataset_hash,
                  roster_status='partial_reference' if initial is not None else 'not_profiled',
                  unit_state_scope='有出处的参战参考；未建立逐事件的部队部署与损耗，不能作为当前到场或交战证据',
                  event_binding_status=_event_binding_status(
                      linked, event, reference_points=pack['geo_references'],
                      document_places=document.get('document_places')), **document)
    if linked:
        record['source_operation']=linked
        record['unit_state_scope']='本事件具名单位与地名已关联；任务记载不证明精确阵位、当时兵额或已计算战损。'
    return record


def _validate_archive_event(event, entry, sources):
    if entry is not None:
        if 'event_digest' in entry:
            original = {key: value for key, value in event.items() if key != 'archive_entry_id'}
            if _digest(original) == entry['event_digest']:
                return
        elif event == _archive_event(entry, sources):
            return
    raise ValueError('文书史料条目与固定档案不一致')


def _pinned_dataset_hash(pack, initial):
    return _digest({'source_hash': pack['dataset_hash'], 'historical_initial': initial})


def preview_pinned(snapshot, cursor):
    """Read the selected archival record and date context without a new world."""
    from . import historical_initial
    pack, initial = _pinned_request(snapshot, cursor)
    if initial is not None:
        historical_initial.validate_snapshot(initial)
    references = _validate_pinned_references(pack, initial)
    record = copy.deepcopy(_pinned_event_record(
        pack, initial, cursor, references, _pinned_dataset_hash(pack, initial)))
    document_id = record['event'].get('archive_entry_id')
    contexts = _measurement_period_contexts(initial, document_id=document_id) if document_id else {}
    periods = [contexts[row['figure_id']] for row in _document_figures(pack).get(document_id, ())
               if row['figure_id'] in contexts] if contexts else []
    return {'replay': record, 'timeline': _event_timeline(record, pack['events'], initial, references=references),
            **({'measurement_periods': periods} if periods else {})}


def phase_date_review_context(pack, initial, operation):
    """Read the optional editorial note for one bound event."""
    if operation is None:
        return {}
    from . import historical_reviews

    definition = initial['definition']
    phase = next(p for p in definition['phases'] if p['id'] == operation['phase_id'])
    comparison = phase_event_date_comparison(phase, operation)
    if comparison['relation'] not in ('partial_overlap', 'disjoint'):
        return {}
    basis = historical_reviews.phase_date_review_basis(initial, pack['dataset_hash'], phase, operation)
    try:
        reviews = historical_reviews.read_phase_date_reviews(initial)
        note = historical_reviews.match_phase_date_review(reviews.get(basis), phase, operation, definition['sources'])
    except (OSError, ValueError):
        return {'phase_date_review_unavailable': True}
    if note is None:
        return {}
    return {'phase_date_review': {
        'phase_id': phase['id'], 'operation_id': operation['id'],
        **{field: comparison[field] for field in ('phase_date', 'event_date', 'relation')}, **note,
    }}


def _pinned_report(event, cursor, total):
    citations = '；'.join(s.get('title', s.get('id', '来源')) for s in event['sources'])
    return (f"【史料重现 {cursor + 1}/{total}】{event['date_label']}\n\n{event['event']}"
            f"\n\n时间精度：{event['precision']}。\n\n来源：{citations}\n\n{PINNED_SCOPE}")


def frame_pinned(snapshot, cursor):
    """Render immutable references; do not pretend a roster is live deployment."""
    from . import historical_initial
    pack, initial = _pinned_request(snapshot, cursor)
    baseline = historical_initial.restore(initial) if initial is not None else None
    projected = _pinned_event_record(
        pack, initial, cursor, _validate_pinned_references(pack, initial),
        _pinned_dataset_hash(pack, initial), include_snapshot=True)
    # In particular, the current event and the one embedded in the complete
    # source pack must remain independently mutable in the returned frame.
    record = {key: copy.deepcopy(value) for key, value in projected.items()}
    return _source_frame(pack, copy.deepcopy(initial), baseline, record)


def _source_frame(pack, initial, baseline, record):
    linked = record.get('source_operation')
    event = record['event']
    units = {team: [dict(unit) for unit in baseline[team]] if baseline else []
             for team in ('red_units', 'blue_units')}
    for unit in units['red_units'] + units['blue_units']:
        unit.update(lat=None, lng=None, frame_evidence_status=REFERENCE_UNIT_STATUS)
        unit['personnel'] = {'current': None, 'committed': None, 'casualties': None,
                             'noncombat_losses': None, 'source': '本帧未载，不能从参战名单反推'}
        if linked:
            unit_id = unit['historical_unit_id']
            related = unit_id in linked['unit_ids']
            unit['frame_operation_ids'] = [linked['id']] if related else []
            if 'unit_evidence_version' in pack:
                unit['frame_evidence_status'] = unit_event_evidence(linked, unit_id)
            else:
                # Previously saved frames must still match their frozen state exactly.
                unit['frame_evidence_status'] = ('本事件记载任务/行动；精确阵位与兵额未核'
                                                 if related else '未绑定本事件；不证明当前在场')
    return {'current_time': event['date_label'], **units, 'engagements': [],
            **({'historical_initial': initial} if baseline else {}),
            'history_replay': record, 'current_terrain': '地名仅供定位，不代表已核部队部署',
            'situation_report': _pinned_report(event, record['cursor'], record['total']),
            'source_note': pack['evidence']}


def validate_source_reading_chain(session):
    """Check the pin once and compare every saved frame with its frozen source."""
    from . import historical_initial

    current = session['war_state']
    previous = session['last_war_state']
    cursor = session['turn_count']
    records = session['trajectory']
    reports = session['history']
    pack, initial = _pinned_request(session['source_replay_snapshot'], cursor)
    if pack['battle'] != session.get('battle_choice'):
        raise ValueError('固定来源包与会话战役不一致')
    if current is None:
        if previous is not None or cursor or records or reports:
            raise ValueError('尚未打开史料时不能包含已保存的阅读记录')
        if initial is not None:
            historical_initial.validate_snapshot(initial)
        _validate_pinned_references(pack, initial)
        return
    if len(records) != cursor + 1 or len(reports) != len(records):
        raise ValueError('史料阅读记录数量与保存位置不一致')
    total = len(pack['events'])

    def check_position(world, index, label):
        replay = world.get('history_replay') if isinstance(world, dict) else None
        # Python equality treats True as 1 and False as 0. Each saved copy
        # must carry a number before it is compared with the frozen frame.
        if (not isinstance(replay, dict)
                or type(replay.get('cursor')) is not int or replay['cursor'] != index
                or type(replay.get('total')) is not int or replay['total'] != total):
            raise ValueError(f'{label}的史料条号或总条数无效')

    check_position(current, cursor, '当前存档')
    if cursor:
        check_position(previous, cursor - 1, '上一条存档')
    baseline = historical_initial.restore(initial) if initial is not None else None
    references = _validate_pinned_references(pack, initial)
    if current != records[-1].get('after') or previous != records[-1].get('before'):
        raise ValueError('固定史料帧被改写：当前及上一条须与最近一次阅读记录一致')
    dataset_hash = _pinned_dataset_hash(pack, initial)
    epoch = session.get('role_epoch', 0)
    before = None
    for index, record in enumerate(records):
        after = record.get('after')
        if index:
            check_position(record.get('before'), index - 1, f'第 {index + 1} 条记录的前序史料')
        check_position(after, index, f'第 {index + 1} 条阅读记录')
        if (type(record.get('turn')) is not int or record['turn'] != index
                or type(record.get('epoch')) is not int or record['epoch'] != epoch
                or 'before' not in record or record['before'] != before):
            raise ValueError(f'第 {index + 1} 条史料阅读记录与固定档案或前一条不一致')
        projection = _pinned_event_record(pack, initial, index, references, dataset_hash, include_snapshot=True)
        expected = _source_frame(pack, initial, baseline, projection)
        if after != expected:
            fields = expected.keys() | after.keys()
            field = min(key for key in fields if key not in expected or key not in after or after[key] != expected[key])
            raise ValueError(f'第 {index + 1} 条史料阅读帧与固定档案不一致：{field}')
        report = expected['situation_report']
        if record.get('report') != report or reports[-index - 1] != report:
            raise ValueError(f'第 {index + 1} 条史料阅读正文与固定档案不一致')
        before = after


def frame_for_session(session, cursor):
    if session.get('source_replay_snapshot') is not None:
        return frame_pinned(session['source_replay_snapshot'], cursor)
    return frame(session['battle_choice'], cursor)


def event_citations(event):
    """Resolve stored citations without changing the frozen record."""
    cites = copy.deepcopy(event['sources'])
    locators = event.get('source_locator')
    if isinstance(locators, dict):
        for citation in cites:
            locator = locators.get(citation.get('id'))
            if not citation.get('locator') and isinstance(locator, str) and locator:
                citation['locator'] = locator
    return cites


def _archive_citations(record):
    citations = event_citations(record) if record.get('sources') else []
    return [{key: cite[key] for key in ARCHIVE_CITATION_FIELDS if key in cite} for cite in citations]


def _document_citation(event, source_id):
    matches = [source for source in event_citations(event) if source.get('id') == source_id]
    if len(matches) != 1 or not matches[0].get('locator') or not matches[0].get('url'):
        raise ValueError('文书参照缺少唯一且可定位的固定出处')
    return matches[0]


def _document_place_projection(event, places):
    return [
        {'name': ref['name'], 'scope': ref['scope'],
         'sources': [_document_citation(event, source_id) for source_id in ref['source_ids']],
         **({'unit_mentions': [
             {**{key: value for key, value in mention.items() if key != 'source_ids'},
              'sources': [_document_citation(event, source_id) for source_id in mention['source_ids']]}
             for mention in ref['unit_mentions']
         ]} if 'unit_mentions' in ref else {})}
        for ref in places
    ]


def _document_reported_date_projection(event, dates):
    return [
        {'kind': row['kind'], 'bounds': copy.deepcopy(row['bounds']), 'scope': row['scope'],
         **({'source_date_label': row['source_date_label']} if 'source_date_label' in row else {}),
         'sources': [{**_document_citation(event, ref['source_id']), 'locator': ref['locator']}
                     for ref in row['evidence']]}
        for row in dates
    ]


def _phase_link_day_bounds(label):
    """Use calendar envelopes only to verify the order of archival links."""
    if bounds := event_day_bounds(label):
        return bounds
    date_label, separator, detail = label.partition(' · ')
    date_label = date_label.strip()
    # A frozen frame can repeat its source label after the separator. Accept
    # that compact range, but never discard different accompanying date detail.
    if _SHORT_DATE_RANGE.fullmatch(date_label) and (not separator or detail.strip() == date_label):
        return archival_day_bounds(date_label)
    period = _NAMED_MONTH_PERIOD.fullmatch(label.strip())
    if not period:
        return None
    year, month = map(int, period.groups())
    try:
        start = date(year, month, 1)
    except ValueError:
        return None
    return [start.isoformat(), start.replace(day=monthrange(year, month)[1]).isoformat()]


def _add_archive_phase_references(pack, definition, index):
    links = definition.get('archive_phase_links', [])
    if not links:
        return
    phases = {phase['id']: phase for phase in definition['phases']}
    entries = {event['historical_binding']['operation_id']: (cursor, event)
               for cursor, event in enumerate(pack['events']) if 'historical_binding' in event}
    sources = definition['sources']
    for link in links:
        earlier, later = link['earlier_event_id'], link['later_event_id']
        if earlier not in entries or later not in entries:
            raise ValueError('阶段史料关联缺少固定回放条目')
        earlier_days = _phase_link_day_bounds(entries[earlier][1]['date_label'])
        later_days = _phase_link_day_bounds(entries[later][1]['date_label'])
        if not earlier_days or not later_days or earlier_days[1] >= later_days[0]:
            raise ValueError('阶段史料关联的前后日期须由固定条目明确区分')
        citations = [{**sources[ref['source_id']], 'id': ref['source_id'], 'locator': ref['locator']}
                     for ref in link['evidence']]
        for origin, target, relation in ((earlier, later, 'later'), (later, earlier, 'earlier')):
            cursor, event = entries[target]
            phase = phases[event['historical_binding']['phase_id']]
            index.setdefault(entries[origin][0], {}).setdefault('related_phase_events', []).append({
                'id': target, 'cursor': cursor, 'date_label': event['date_label'],
                'phase': {'id': phase['id'], 'label': phase['label'], 'relation': relation},
                'note': link['note'], 'sources': citations,
            })


def _archive_reference_index(pack, initial):
    """Validate the fixed archive inventory and resolve its references."""
    definition = (initial or {}).get('definition', {})
    registered_documents = {entry['id']: entry for entry in definition.get('archive_entries', [])}
    links = definition.get('archive_document_links', [])
    places = definition.get('archive_document_places', {})
    reported_dates = definition.get('archive_document_reported_dates', {})
    contexts = definition.get('archive_context_links', [])
    documents = {}
    context_digests = {link['event_digest'] for link in contexts}
    bound_event_digests = ({op['id']: op.get('replay_event_digest')
                            for phase in definition.get('phases', [])
                            for op in phase.get('operations', [])} if context_digests else {})
    context_events = {}
    for cursor, event in enumerate(pack['events']):
        if 'archive_entry_id' in event:
            identity = event['archive_entry_id']
            entry = registered_documents.get(identity) if isinstance(identity, str) else None
            _validate_archive_event(event, entry, definition.get('sources', {}))
            if identity in documents:
                raise ValueError('关联文书未能唯一定位固定档案条目')
            documents[identity] = (cursor, event)
        elif context_digests:
            if event.get('event_key') or 'historical_binding' in event:
                key = event.get('event_key')
                if key not in bound_event_digests or 'historical_binding' not in event:
                    continue
                # A legacy bound frame can cite its exact frozen record. An explicit
                # excerpt keeps the digest already verified by the binding validator.
                digest = bound_event_digests[key] or _digest(event)
            else:
                digest = _digest(event)
            if digest in context_digests:
                if digest in context_events:
                    raise ValueError('史料上下文关联未能唯一定位原条目')
                context_events[digest] = (cursor, event)
    if documents.keys() != registered_documents.keys():
        raise ValueError('固定档案缺少已登记的文书史料条目')
    index = {}
    for link in links:
        first, second = link['document_ids']
        if first not in documents or second not in documents:
            raise ValueError('关联文书缺失固定档案条目')
        sources = [_document_citation(documents[ref['document_id']][1], ref['source_id'])
                   for ref in link['evidence']]
        for origin, target in ((first, second), (second, first)):
            cursor, event = documents[target]
            index.setdefault(documents[origin][0], {}).setdefault('related_documents', []).append({
                'id': target, 'cursor': cursor, 'date_label': event['date_label'],
                'note': link['note'], 'sources': sources,
            })
    for identity, references in places.items():
        if identity not in documents:
            raise ValueError('文书地点缺失固定档案条目')
        cursor, event = documents[identity]
        index.setdefault(cursor, {})['document_places'] = _document_place_projection(event, references)
    for identity, dates in reported_dates.items():
        if identity not in documents:
            raise ValueError('文书所述日期缺失固定档案条目')
        cursor, event = documents[identity]
        index.setdefault(cursor, {})['document_reported_dates'] = _document_reported_date_projection(event, dates)
    for link in contexts:
        digest, document_id = link['event_digest'], link['document_id']
        if digest not in context_events or document_id not in documents:
            raise ValueError('史料上下文关联缺少原叙述或同版文书')
        narrative, document = context_events[digest], documents[document_id]
        sources = [
            _document_citation(narrative[1], link['source_id']),
            _document_citation(document[1], link.get('document_source_id', link['source_id'])),
        ]
        comparison = link.get('relation') == 'comparison'
        same_address = sources[0]['url'] == sources[1]['url']
        if comparison and same_address:
            raise ValueError('不同出处对读须使用两个出处地址')
        if not comparison and not same_address:
            raise ValueError('史料上下文关联须使用同一出处地址')
        if sources[0] == sources[1]:
            sources.pop()
        for origin, target, field, identity in ((narrative, document, 'related_documents', document_id),
                                                (document, narrative, 'related_context', digest)):
            index.setdefault(origin[0], {}).setdefault(field, []).append({
                'id': identity, 'cursor': target[0], 'date_label': target[1]['date_label'],
                'note': link['note'], 'sources': sources,
                **({'relation': 'comparison'} if comparison else {}),
            })
    _add_archive_phase_references(pack, definition, index)
    return index


def _validate_stage_bindings(pack, definition):
    expected = {op['id']: (phase['id'], op.get('replay_event_digest'))
                for phase in definition.get('phases', [])
                for op in phase.get('operations', [])}
    seen = set()
    for event in pack['events']:
        key = event.get('event_key')
        if key is not None and (not isinstance(key, str) or not key.strip()):
            raise ValueError('固定来源事件编号非法')
        if key not in expected:
            if 'historical_binding' in event:
                raise ValueError('回放关联引用未登记的阶段史料事件')
            continue
        phase_id, original_digest = expected[key]
        if ('archive_entry_id' in event
                or event.get('historical_binding') != {'operation_id': key, 'phase_id': phase_id}):
            raise ValueError('阶段史料事件缺少正确的回放关联：' + key)
        if original_digest is not None:
            original = {field: value for field, value in event.items()
                        if field not in ('event_key', 'historical_binding')}
            if _digest(original) != original_digest:
                raise ValueError('阶段史料事件与原回放条目不一致：' + key)
        if key in seen:
            raise ValueError('阶段史料事件不能绑定多个回放帧：' + key)
        seen.add(key)
    if missing := [key for key in expected if key not in seen]:
        raise ValueError('固定档案缺少阶段史料事件：' + missing[0])


def _validate_pinned_references(pack, initial):
    definition = (initial or {}).get('definition', {})
    _validate_stage_bindings(pack, definition)
    _validate_figure_bindings(pack, definition)
    return _archive_reference_index(pack, initial)


def _archive_search_text(value):
    return ''.join(unicodedata.normalize('NFKC', value).casefold().split())


def _archive_query_day(term):
    try:
        return term if len(term) == 10 and date.fromisoformat(term).isoformat() == term else None
    except ValueError:
        return None


def _archive_citation_terms(sources):
    for source in sources:
        for key in ARCHIVE_CITATION_SEARCH_FIELDS:
            if isinstance(value := source.get(key), str) and value:
                yield value


def _operation_citations(operation, sources):
    return [
        {'id': row['source_id'], 'locator': row['locator'],
         **{field: sources[row['source_id']][field] for field in (*ARCHIVE_CITATION_SEARCH_FIELDS, 'url')
            if field not in ('id', 'locator') and field in sources[row['source_id']]}}
        for row in operation['evidence']
    ]


def _archive_view_hash(kind, dataset_hash, term, limit, *, phase_id=None, unit_id=None,
                       additional_cursors=(), reference_document_search=False, date_role=None):
    identity = {'dataset_hash': dataset_hash, 'query': term, 'limit': limit}
    if kind != 'documents':
        identity['kind'] = kind
    if kind in ('events', 'documents') and _archive_query_day(term):
        identity['search_version'] = 'reported-date-range-1'
    elif term:
        identity['search_version'] = 'operation-citations-2' if kind == 'events' else 'citation-evidence-1'
    elif kind in ('documents', 'figures'):
        identity['search_version'] = 'document-figures-1'
    elif kind == 'events':
        identity['search_version'] = 'event-document-figures-1'
    if phase_id is not None:
        identity['phase_id'] = phase_id
    if unit_id is not None:
        identity['unit_id'] = unit_id
    if date_role is not None:
        identity['date_role'] = date_role
    if additional_cursors:
        identity['additional_review_cursors'] = list(additional_cursors)
    if reference_document_search:
        identity['reference_document_search'] = 1
    return _digest(identity)


def _validate_archive_page(args, kind, offset, view_version):
    if (offset and 'view_version' not in args) or (
            'view_version' in args and args['view_version'] != view_version):
        if kind == 'documents':
            raise ValueError('文书版本或检索条件已变化。新查询只传kind及可选的phase_id、unit_id、query、date_role和limit；'
                             '只有继续相同查询才原样使用next_args')
        label = {'figures': '数字', 'events': '事件'}[kind]
        raise ValueError(f'{label}版本或检索条件已变化。请从第一页读取并原样使用 next_args')


def _archive_query(world, args, kind):
    """Validate the archive and bind paging to one view of its frozen pack."""
    from . import historical_initial

    label = {'documents': '文书', 'figures': '数字', 'events': '事件'}[kind]
    allowed = {'kind', 'query', 'offset', 'limit', 'view_version'}
    if kind == 'documents':
        allowed.update(('phase_id', 'date_role'))
    if kind in ('documents', 'events'):
        allowed.add('unit_id')
    if set(args) - allowed:
        raise ValueError(f'{label}检索参数非法')
    phase_id = args.get('phase_id')
    if 'phase_id' in args and (not isinstance(phase_id, str) or not re.fullmatch(r'[a-z0-9_-]+', phase_id)):
        raise ValueError('文书检索的阶段编号非法')
    query, offset, limit = args.get('query', ''), args.get('offset', 0), args.get('limit', 4)
    if not isinstance(query, str) or len(query) > 120:
        raise ValueError(f'{label}检索关键词须为不超过120字符的文本')
    term = _archive_search_text(query)
    date_role = args.get('date_role')
    if 'date_role' in args and (date_role not in ('entry', 'reported') or not _archive_query_day(term)):
        raise ValueError('文书日期口径 date_role 须为 entry 或 reported，并使用有效的 YYYY-MM-DD 查询')
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 8:
        raise ValueError(f'{label}检索每页1至8条，偏移须为非负整数')
    record = (world or {}).get('history_replay') or {}
    if record.get('version') != PINNED_VERSION:
        raise ValueError(f'仅固定版本的史料回放可检索{label}')
    pack, initial = _pinned_request({'pack': record.get('source_snapshot'),
                                     'initial': world.get('historical_initial')}, record.get('cursor'))
    if initial is not None:
        historical_initial.validate_snapshot(initial)
    unit_id = args.get('unit_id')
    if 'unit_id' in args and (not isinstance(unit_id, str) or not initial
                              or not any(unit['id'] == unit_id for unit in initial['definition']['units'])):
        raise ValueError(f'{label}检索须使用本版档案的单位编号')
    references = _validate_pinned_references(pack, initial)
    dataset_hash = _pinned_dataset_hash(pack, initial)
    if record.get('dataset_hash') != dataset_hash:
        raise ValueError(f'{label}检索的固定来源摘要不一致')

    view_version = _archive_view_hash(kind, dataset_hash, term, limit, phase_id=phase_id, unit_id=unit_id, date_role=date_role,
                                      reference_document_search=_uses_reference_document_search(kind, initial, term))
    if kind != 'events':
        _validate_archive_page(args, kind, offset, view_version)
    context = {'ok': True, 'readonly': True, 'battle': pack['battle'],
               'profile_version': initial['version'] if initial else None,
               'dataset_hash': dataset_hash, 'view_version': view_version, 'query': query, 'offset': offset}
    if phase_id is not None:
        context['phase_id'] = phase_id
    if unit_id is not None:
        context['unit_id'] = unit_id
    if date_role is not None:
        context['date_role'] = date_role
    return pack, term, context, limit, references


def _measurement_period_contexts(initial, *, document_id=None):
    """Compare statistics with their filing phase using explicit calendar bounds."""
    definition = (initial or {}).get('definition', {})
    links = definition.get('archive_measurement_figures', {})
    targets = {identity for identity, link in links.items()
               if document_id is None or link['document_id'] == document_id}
    contexts = {}
    if not targets:
        return contexts
    for phase in definition['phases']:
        measurements = [row for row in phase.get('measurements', []) if row['id'] in targets]
        if not measurements:
            continue
        phase_date = phase['date']['label']
        phase_bounds = archival_day_bounds(phase_date)
        for measurement in measurements:
            period = measurement['date']
            bounds = archival_day_bounds(period['label'])
            relation = date_scope_relation(phase_bounds, bounds)
            context = {
                'measurement_id': measurement['id'], 'statistic': measurement['statistic'],
                'phase': {'id': phase['id'], 'label': phase['label'], 'date_label': phase_date},
                'period': dict(period), 'relation': relation,
            }
            if relation == 'disjoint':
                context['disjoint_order'] = 'before_phase' if bounds[1] < phase_bounds[0] else 'after_phase'
            contexts[measurement['id']] = context
    return contexts


def _document_figures(pack):
    figures_by_document = {}
    for number, figure in enumerate(pack['figures'], start=1):
        if 'archive_entry_id' in figure:
            figures_by_document.setdefault(figure['archive_entry_id'], []).append({
                'figure_id': figure['id'], 'entry_number': number, 'metric': figure['metric'],
            })
    return figures_by_document


def _document_phase_index(initial):
    definition = (initial or {}).get('definition', {})
    measurement_links = definition.get('archive_measurement_figures', {})
    phases, by_document = {}, {}
    for phase in definition.get('phases', []):
        identity = phase['id']
        documents = set(phase.get('archive_document_ids', ()))
        documents.update(definition.get('archive_reference_documents', {}).get(identity, ()))
        documents.update(
            measurement_links[row['id']]['document_id'] for row in phase.get('measurements', [])
            if row['id'] in measurement_links
        )
        if documents:
            phases[identity] = {'id': identity, 'label': phase['label'], 'document_count': len(documents)}
            for document in documents:
                by_document.setdefault(document, []).append(identity)
    return phases, by_document


def _document_search_terms(document):
    for place in document.get('document_places', []):
        yield place['name']
        yield place['scope']
        for mention in place.get('unit_mentions', []):
            yield mention['name']
            yield mention['scope']
            if 'roster_unit_id' in mention:
                yield mention['roster_unit_id']
    for record in document.get('document_reported_dates', ()):
        yield record['scope']
        if 'source_date_label' in record:
            yield record['source_date_label']
        yield from record['bounds'] or ()
        yield from _archive_citation_terms(record['sources'])


def _uses_reference_document_search(kind, initial, term):
    return bool(term and kind in ('documents', 'events') and initial
                and initial['definition'].get('archive_reference_documents'))


def _document_reference_search_terms(definition, identity):
    for context in _reference_document_phases(definition, identity):
        # A reference stage's dates do not assert when a document was made or what it describes.
        yield from (context['phase_id'], context['phase_label'], context['document_scope'])


def _document_reported_date_hits(document, day):
    if day is not None:
        for row in document.get('document_reported_dates', ()):
            if (bounds := row['bounds']) is not None and bounds[0] <= day <= bounds[1]:
                yield row


def _document_reported_date_contains(document, day):
    return next(_document_reported_date_hits(document, day), None) is not None


def _document_reported_date_kinds(document, day):
    return list(dict.fromkeys(row['kind'] for row in _document_reported_date_hits(document, day)))


def _document_mentions_unit(document, unit_id):
    return any(mention.get('roster_unit_id') == unit_id
               for place in document.get('document_places', ())
               for mention in place.get('unit_mentions', ()))


def document_observation(world, args):
    """Read source documents across frames without selecting or committing a frame."""
    pack, term, context, limit, references = _archive_query(world, args, 'documents')
    day = _archive_query_day(term)
    offset = context['offset']
    initial = world.get('historical_initial')
    definition = (initial or {}).get('definition', {})
    figures_by_document = _document_figures(pack)
    periods_by_measurement = _measurement_period_contexts(initial)
    phases, by_document = _document_phase_index(initial)
    phase_filter = context.get('phase_id')
    unit_filter = context.get('unit_id')
    date_role = context.get('date_role')
    if phase_filter is not None and phase_filter not in phases:
        raise ValueError('本版档案未登记该阶段的文书索引，请先查阅 document_phases')

    documents = []
    unfiltered_total = 0
    for cursor, event in enumerate(pack['events']):
        identity = event.get('archive_entry_id')
        phase_ids = by_document.get(identity, [])
        if not identity or (phase_filter is not None and phase_filter not in phase_ids):
            continue
        document = references.get(cursor, {})
        if unit_filter is not None and not _document_mentions_unit(document, unit_filter):
            continue
        unfiltered_total += 1
        sources = _archive_citations(event)
        figures = figures_by_document.get(identity, [])
        entry_date_match = day is not None and event.get('date') == day
        reported_kinds = _document_reported_date_kinds(document, day)
        if date_role == 'entry':
            matches = entry_date_match
        elif date_role == 'reported':
            matches = bool(reported_kinds)
        else:
            # Keep legacy keyword membership (and hence existing page tokens) unchanged.
            fields = [str(cursor + 1), identity, event['date_label'], event['event']]
            fields.extend(_document_search_terms(document))
            fields.extend(_document_reference_search_terms(definition, identity))
            fields.extend(figure[key] for figure in figures for key in ('figure_id', 'metric'))
            fields.extend(_archive_citation_terms(sources))
            matches = not term or bool(reported_kinds) or any(term in _archive_search_text(value) for value in fields)
        if matches:
            documents.append({'entry_number': cursor + 1, 'id': identity,
                              'date_label': event['date_label'], 'precision': event['precision'],
                              'event': event['event'], 'sources': sources, **document,
                              **({'entry_date_match': True} if entry_date_match else {}),
                              **({'reported_date_match': True, 'reported_date_match_kinds': reported_kinds}
                                 if reported_kinds else {}),
                              **({'phase_ids': phase_ids} if phase_ids else {})})

    continuation = {'kind': 'documents', 'query': context['query'], 'limit': limit,
                    'offset': offset + limit, 'view_version': context['view_version']}
    if phase_filter is not None:
        continuation['phase_id'] = phase_filter
    if unit_filter is not None:
        continuation['unit_id'] = unit_filter
    if date_role is not None:
        continuation['date_role'] = date_role
    page = documents[offset:offset + limit]
    for document in page:
        # Pagination counts documents. A matching statistic and its period
        # must remain visible even on a one-document page.
        figures = figures_by_document.get(document['id'], [])
        if figures:
            document.update(related_figures=figures, related_figure_count=len(figures))
            periods = [periods_by_measurement[row['figure_id']] for row in figures
                       if row['figure_id'] in periods_by_measurement]
            if periods:
                document['measurement_periods'] = periods
        document.update(_document_phase_dates(initial, pack['events'][document['entry_number'] - 1]))
    return {**context, 'total': len(documents),
            **({'document_phases': list(phases.values())} if phases else {}),
            'unfiltered_total': unfiltered_total, 'documents': page,
            'next_args': continuation if offset + limit < len(documents) else None,
            'scope': '仅返回当前固定版本登记的文书史料。条目序号用于查阅，检索不改变已保存位置。'}


def _archive_unit_event_cursors(pack, initial, references, unit_id):
    if unit_id is None:
        return range(len(pack['events']))
    operation_ids = {op['id'] for phase in initial['definition']['phases'] for op in phase.get('operations', ())
                     if unit_id in op['unit_ids']}
    return [
        cursor for cursor, event in enumerate(pack['events'])
        if event.get('event_key') in operation_ids or _document_mentions_unit(references.get(cursor, {}), unit_id)
    ]


def _matching_archive_event_cursors(pack, initial, term, references, eligible_cursors, *, day=None):
    from .historical_links import TRANSITION_LABELS

    if not term:
        return eligible_cursors
    definition = (initial or {}).get('definition', {})
    operations = {(phase['id'], operation['id']): operation for phase in definition.get('phases', [])
                  for operation in phase.get('operations', [])}
    operation_sources = definition.get('sources', {})
    names = {unit['id']: unit['name'] for unit in definition.get('units', [])}
    figures_by_document = _document_figures(pack)
    matches = []
    for cursor in eligible_cursors:
        event = pack['events'][cursor]
        binding = event.get('historical_binding') or {}
        operation = (operations.get((binding['phase_id'], binding['operation_id']))
                     if binding and binding['operation_id'] == event.get('event_key') else None)
        document = references.get(cursor, {})
        fields = [str(cursor + 1), *(event.get(key) for key in (
            'date_label', 'event', 'event_key', 'archive_entry_id', 'precision',
        ))]
        if operation:
            fields.extend(place['name'] for place in operation['places'])
            fields.extend(value for identity in operation['unit_ids'] for value in (identity, names[identity]))
            fields.extend(_archive_citation_terms(_operation_citations(operation, operation_sources)))
            for transition in operation.get('transitions', ()):
                kind = transition['kind']
                fields.extend((transition['id'], kind, TRANSITION_LABELS[kind], transition['scope']))
                fields.extend(_archive_citation_terms(_operation_citations(transition, operation_sources)))
        fields.extend(_document_search_terms(document))
        fields.extend(_document_reference_search_terms(definition, event.get('archive_entry_id')))
        fields.extend(_archive_citation_terms(event_citations(event)))
        fields.extend(figure[key] for figure in figures_by_document.get(event.get('archive_entry_id'), [])
                      for key in ('figure_id', 'metric'))
        if _document_reported_date_contains(document, day) or any(
                term in _archive_search_text(value) for value in fields if value):
            matches.append(cursor)
    return matches


def _supplementary_source_terms(review):
    return list(dict.fromkeys(source[key] for source in review.get('supplementary_evidence', ())
                              for key in ('id', 'title', 'locator', 'scope')))


def _archive_supplementary_reviews(pack, candidates, initial=None):
    from . import historical_links, historical_reviews

    if not candidates:
        return {}, False
    matches = {}
    unavailable = False
    for cursor, event in enumerate(pack['events']):
        try:
            operation = None
            if initial and event.get('historical_binding'):
                phase, op = historical_links.find(initial, event.get('event_key'))
                operation = {'phase_id': phase['id'], **op}
            review = historical_reviews.match(event, _archive_citations(event), candidates, operation=operation)
        except ValueError:
            unavailable = True
            continue
        if review:
            matches[cursor] = review
    return matches, unavailable


def _review_archive(snapshot, dataset_hash):
    from . import historical_initial

    pack, initial = _pinned_request(snapshot, 0)
    if initial is not None:
        historical_initial.validate_snapshot(initial)
    if _pinned_dataset_hash(pack, initial) != dataset_hash:
        raise ValueError('史料版本已变化，请重新打开查找')
    return pack, initial


def review_source_index(snapshot, dataset_hash):
    """Project review citation search fields for one pinned archive."""
    from . import historical_reviews

    pack, initial = _review_archive(snapshot, dataset_hash)
    result = {'readonly': True, 'dataset_hash': dataset_hash, 'entries': []}
    if initial is None:
        return result
    try:
        reviews = historical_reviews.read_profile(initial['profile_id'])
    except (OSError, ValueError):
        return {**result, 'archive_review_unavailable': True}
    matches, unavailable = _archive_supplementary_reviews(
        pack, {digest: note for digest, note in reviews.items() if note.get('supplementary_evidence')}, initial)
    result['entries'] = [{'cursor': cursor, 'terms': _supplementary_source_terms(note)}
                         for cursor, note in matches.items()]
    if unavailable:
        result['archive_review_unavailable'] = True
    return result


def parent_review_index(snapshot, dataset_hash):
    """Read parent-list source notes without touching the frozen roster."""
    from . import historical_initial, historical_reviews

    _, initial = _review_archive(snapshot, dataset_hash)
    result = {'readonly': True, 'dataset_hash': dataset_hash, 'entries': {}}
    if initial is not None:
        definition = initial['definition']
        result['definition_hash'] = initial['definition_hash']
        coverage = historical_initial.direct_children_coverage(definition['units'])
        try:
            notes = historical_reviews.parent_source_reviews(definition, coverage=coverage)
        except (OSError, ValueError):
            result['parent_review_unavailable'] = True
        else:
            result['entries'] = notes
            result['review_state_by_parent'] = historical_reviews.parent_review_states(coverage, notes)
    return result


def event_observation(world, args):
    """Search frozen entries across the archive without advancing the replay."""
    from . import historical_links, historical_reviews

    pack, term, context, limit, references = _archive_query(world, args, 'events')
    day = _archive_query_day(term)
    initial = world.get('historical_initial')
    operation_sources = (initial or {}).get('definition', {}).get('sources', {})
    unit_id = context.get('unit_id')
    eligible_cursors = _archive_unit_event_cursors(pack, initial, references, unit_id)
    matches = _matching_archive_event_cursors(pack, initial, term, references, eligible_cursors, day=day)
    offset = context['offset']
    events = []
    reviews = {}
    reviews_unavailable = False
    phase_reviews_unavailable = False
    if initial and (term or offset < len(matches)):
        try:
            reviews = historical_reviews.read_profile(initial['profile_id'])
        except (OSError, ValueError):
            reviews_unavailable = True
    review_matches, search_unavailable = _archive_supplementary_reviews(pack, {
        digest: note for digest, note in reviews.items()
        if term and any(term in _archive_search_text(value) for value in _supplementary_source_terms(note))
    }, initial)
    additional_cursors = sorted((review_matches.keys() & eligible_cursors) - set(matches))
    if additional_cursors:
        matches = sorted(set(matches).union(additional_cursors))
        context['view_version'] = _archive_view_hash(
            'events', context['dataset_hash'], term, limit, unit_id=unit_id, additional_cursors=additional_cursors,
            reference_document_search=_uses_reference_document_search('events', initial, term))
    _validate_archive_page(args, 'events', offset, context['view_version'])
    reviews_unavailable |= search_unavailable
    for cursor in matches[offset:offset + limit]:
        event = pack['events'][cursor]
        operation = historical_links.frame_binding(initial, event)
        document = references.get(cursor, {})
        places = operation['places'] if operation else document.get('document_places', [])
        status = _event_binding_status(operation, event, reference_points=pack['geo_references'],
                                       document_places=document.get('document_places'))
        sources = _archive_citations(event)
        try:
            review = review_matches.get(cursor) or historical_reviews.match(event, sources, reviews, operation=operation)
        except ValueError:
            reviews_unavailable = True
            review = None
        phase_review = phase_date_review_context(pack, initial, operation)
        phase_reviews_unavailable |= phase_review.pop('phase_date_review_unavailable', False)
        place_review = _related_document_place_review(
            event, operation, document.get('related_documents'), pack['events'], references, unit_id=unit_id)
        transitions = [
            {**transition, 'sources': _operation_citations(transition, operation_sources)}
            for transition in (operation or {}).get('transitions', ())
        ]
        unit_transitions = []
        if unit_id is not None:
            for transition in transitions:
                from_unit = unit_id in transition['from_unit_ids']
                to_unit = unit_id in transition['to_unit_ids']
                if from_unit or to_unit:
                    side = 'both' if from_unit and to_unit else 'from' if from_unit else 'to'
                    unit_transitions.append({**transition, 'unit_side': side})
        events.append({
            'entry_number': cursor + 1,
            **{key: event[key] for key in ('date_label', 'precision', 'event', 'evidence_status',
                                           'event_key', 'archive_entry_id') if key in event},
            'event_binding_status': {key: status[key] for key in (
                'binding', 'unit_binding', 'geography_reference', 'live_deployment', 'live_losses',
            )},
            'source_operation_id': operation['id'] if operation else None,
            'units': [{**unit, 'evidence_scope': unit_event_evidence(operation, unit['id'])}
                      for unit in operation['units']] if operation else [],
            'places': [place['name'] for place in places],
            'sources': sources,
            **({'operation_sources': _operation_citations(operation, operation_sources)} if operation else {}),
            **({'transitions': transitions} if transitions else {}),
            **({'unit_transitions': unit_transitions} if unit_id is not None and transitions else {}),
            **document,
            **({'reported_date_match': True} if _document_reported_date_contains(document, day) else {}),
            **_document_phase_dates(initial, event),
            **_related_document_dates(event, operation, document.get('related_documents'), pack['events'], initial,
                                      references=references),
            **({'related_document_place_review': place_review} if place_review is not None else {}),
            **phase_review,
            **({'archive_review': review} if review else {}),
        })
    continuation = {'kind': 'events', 'query': context['query'], 'limit': limit,
                    'offset': offset + limit, 'view_version': context['view_version']}
    if unit_id is not None:
        continuation['unit_id'] = unit_id
    unfiltered = {**continuation, 'query': '', 'offset': 0,
                  'view_version': _archive_view_hash('events', context['dataset_hash'], '', limit, unit_id=unit_id)}
    return {**context, 'total': len(matches), 'unfiltered_total': len(eligible_cursors), 'events': events,
            **({'archive_review_unavailable': True} if reviews_unavailable else {}),
            **({'phase_date_review_unavailable': True} if phase_reviews_unavailable else {}),
            'next_args': continuation if offset + limit < len(matches) else None,
            'unfiltered_args': unfiltered if term else None,
            'scope': '固定档案的史料记载。序号为浏览顺序。关联部队和地名只供引用，部署和战损缺载。'}


def read_evidence_links(world, tool_results):
    """Link current read-only receipts with the exact citations from the sealed archive."""
    record = world.get('history_replay') or {}
    if record.get('version') != PINNED_VERSION:
        return None
    digest = record['dataset_hash']
    pack = record['source_snapshot']
    entries = pack['events']
    documents = {event['archive_entry_id']: cursor for cursor, event in enumerate(entries)
                 if 'archive_entry_id' in event}
    cursors = set()
    references = None
    for args, reply, _ in tool_results:
        if (not isinstance(args, dict) or not isinstance(reply, dict)
                or reply.get('ok') is not True or reply.get('readonly') is not True
                or reply.get('dataset_hash') != digest):
            continue
        kind = args.get('kind')
        if kind not in ('events', 'documents', 'figures') or not isinstance(reply.get(kind), list):
            continue
        if kind == 'figures':
            for hit in reply[kind]:
                number = hit.get('entry_number') if isinstance(hit, dict) else None
                if type(number) is not int or not 1 <= number <= len(pack['figures']):
                    continue
                figure = pack['figures'][number - 1]
                document_id = figure.get('archive_entry_id')
                if (document_id in documents and all(hit.get(key) == figure.get(key) for key in (
                        'id', 'metric', 'value', 'qualifier', 'scope', 'archive_entry_id'))
                        and hit.get('sources') == _archive_citations(figure)):
                    cursors.add(documents[document_id])
            continue
        for hit in reply[kind]:
            number = hit.get('entry_number') if isinstance(hit, dict) else None
            if type(number) is not int or not 1 <= number <= len(entries):
                continue
            source = entries[number - 1]
            if (any(hit.get(key) != source[key] for key in ('event', 'date_label', 'precision'))
                    or hit.get('sources') != _archive_citations(source)):
                continue
            document_id = source.get('archive_entry_id')
            identity_key = 'id' if kind == 'documents' else 'archive_entry_id'
            if hit.get(identity_key) != document_id or (kind == 'documents' and not document_id):
                continue
            cursors.add(number - 1)
            place_review = hit.get('related_document_place_review')
            if kind == 'events' and isinstance(place_review, dict) and place_review.get('documents'):
                from . import historical_links

                initial = world.get('historical_initial')
                if references is None:
                    references = _archive_reference_index(pack, initial)
                bound = historical_links.frame_binding(initial, source)
                expected = _related_document_place_review(
                    source, bound, references.get(number - 1, {}).get('related_documents'),
                    entries, references, unit_id=args.get('unit_id'))
                # A source receipt may navigate to a document only when the
                # full projected match is reproduced from this frozen edition.
                if place_review == expected:
                    cursors.update(item['document_entry_number'] - 1 for item in expected['documents'])
    return {'dataset_hash': digest, 'cursors': sorted(cursors)} if cursors else None


def figure_observation(world, args):
    """Read the fixed archive's editorial statistics without resolving alternate claims."""
    pack, term, context, limit, _ = _archive_query(world, args, 'figures')
    offset = context['offset']
    periods = _measurement_period_contexts(world.get('historical_initial'))
    figures = []
    for entry_number, figure in enumerate(pack['figures'], start=1):
        sources = _archive_citations(figure)
        fields = [str(entry_number), *(str(figure[key]) for key in ('side', 'metric', 'scope', 'note',
                  'evidence_status', 'id', 'archive_entry_id') if figure.get(key))]
        value = figure.get('value')
        fields.append('数值缺载' if value is None else f"{value}{figure.get('qualifier') or ''}")
        fields.extend(_archive_citation_terms(sources))
        if term and not any(term in _archive_search_text(text) for text in fields):
            continue
        fields_to_copy = ('id', 'side', 'metric', 'value', 'qualifier', 'scope', 'note',
                          'evidence_status', 'archive_entry_id')
        period = periods.get(figure.get('id'))
        figures.append({'entry_number': entry_number,
                        **{key: copy.deepcopy(figure[key]) for key in fields_to_copy if key in figure},
                        **({'measurement_period': period} if period else {}),
                        'sources': sources})
    continuation = {'kind': 'figures', 'query': context['query'], 'limit': limit,
                    'offset': offset + limit, 'view_version': context['view_version']}
    unfiltered = {**continuation, 'query': '', 'offset': 0,
                  'view_version': _archive_view_hash('figures', context['dataset_hash'], '', limit)}
    return {**context, 'total': len(figures), 'unfiltered_total': len(pack['figures']),
            'figures': figures[offset:offset + limit],
            'next_args': continuation if offset + limit < len(figures) else None,
            'unfiltered_args': unfiltered if term else None,
            'scope': '固定回放档案的数字表。按来源和范围解读；缺载保留为空，零值照录，异文各自保留。'}


def roster_review_snapshot(world, *, coverage=None):
    """Capture the current edition's resolved notes once for a roster response."""
    from . import historical_reviews

    initial = world.get('historical_initial')
    notes, unavailable = {}, False
    if initial is not None:
        try:
            notes = historical_reviews.parent_source_reviews(initial['definition'], coverage=coverage)
        except (OSError, ValueError):
            unavailable = True
    result = {'notes': notes, 'unavailable': unavailable}
    return {**result, 'revision': _digest(result)}


def roster_view_version(record, query, *, review_revision=None):
    """Bind the query to its frame and the read-only review snapshot it can open."""
    return _digest({'dataset_hash': record['dataset_hash'], 'cursor': record['cursor'], 'query': query,
                    'review_revision': review_revision})


def observation(world, *, limit=8, offset=0, roster_ids=None, roster_details=False, roster_review=None):
    """Bounded source facts for DSH; full definitions stay outside messages."""
    from . import historical_initial, historical_links, historical_reviews

    if type(limit) is not int or not 1 <= limit <= 16 or type(offset) is not int or offset < 0:
        raise ValueError('历史编制观察每页1—16条，分页须为非负整数')
    validate(world)
    record = world['history_replay']
    units = [(team, unit) for team in ('red', 'blue') for unit in world.get(team + '_units', [])]
    selected = units
    if roster_ids is not None:
        registered = {unit['historical_unit_id']: (team, unit) for team, unit in units}
        selected = [registered[identity] for identity in roster_ids]
    initial = world.get('historical_initial')
    operation = record.get('source_operation')
    event = copy.deepcopy(record['event'])
    event['sources'] = event_citations(record['event'])
    definition = initial['definition'] if initial else {}
    source_units = definition.get('units', [])
    phase = next((row for row in definition.get('phases', [])
                  if operation and row['id'] == operation['phase_id']), None)
    phase_relationships = historical_links.phase_relationships(
        definition, phase_id=phase['id']) if roster_details and phase else {}
    presence_by_unit = {unit['id']: ref for unit in source_units for ref in unit['presence']
                        if phase and ref['phase_id'] == phase['id']}
    coverage = historical_initial.direct_children_coverage(source_units)
    sources = definition.get('sources', {})
    parent_notes, parent_review_states = {}, {}
    parent_review_unavailable = False
    if roster_details and initial is not None:
        review = roster_review if roster_review is not None else roster_review_snapshot(world, coverage=coverage)
        parent_notes, parent_review_unavailable = review['notes'], review['unavailable']
        if not parent_review_unavailable:
            parent_review_states = historical_reviews.parent_review_states(coverage, parent_notes)

    def citations(references):
        return [{**ref, 'title': sources[ref['source_id']]['title'], 'url': sources[ref['source_id']]['url']}
                for ref in references]

    registered_parent_counts = dict.fromkeys(('complete', 'partial', 'unknown', 'undeclared'), 0)
    parent_counts = registered_parent_counts.copy()
    for parent in coverage.values():
        status = parent['coverage_status']
        if parent['registered_direct_children']:
            registered_parent_counts[status] += 1
        if historical_initial.has_parent_coverage(parent):
            parent_counts[status] += 1
    rows = []
    for team, unit in selected[offset:offset + limit]:
        identity = unit['historical_unit_id']
        presence = presence_by_unit.get(identity, {})
        row = {'team': team, **{key: copy.deepcopy(unit.get(key)) for key in (
            'historical_unit_id', 'name', 'echelon', 'parent_id', 'historical_role',
        )}, 'historical_presence': presence.get('status', 'unverified'),
            'historical_presence_recorded': identity in presence_by_unit,
            'frame_evidence_status': unit_event_evidence(operation, identity)}
        if roster_details:
            row['historical_presence_evidence'] = citations(presence.get('evidence', []))
        if identity in coverage:
            parent = coverage[identity]
            row['subordinate_coverage'] = {
                'status': parent['coverage_status'],
                'registered_direct_child_count': len(parent['registered_direct_children']),
                'unlisted_membership_unknown': parent['unlisted_membership_unknown'],
            }
            if roster_details:
                row['subordinate_coverage'].update({
                    'scope': parent['coverage_scope'],
                    'registered_direct_children': parent['registered_direct_children'],
                    'evidence': citations(parent['coverage_evidence']),
                    **{key: parent[key] for key in ('covered_child_ids', 'declared_coverage_status') if key in parent},
                    **({'source_scope_review': parent_notes[identity]} if identity in parent_notes else {}),
                    **({'source_review_state': parent_review_states[identity]} if identity in parent_review_states else {}),
                    **({'phase_relationships': phase_relationships[identity]} if identity in phase_relationships else {}),
                })
        rows.append(row)
    return {'readonly': True, 'battle': record['battle'], 'cursor': record['cursor'],
            'entry_number': record['cursor'] + 1,
            **({'source_operation':copy.deepcopy(record['source_operation'])} if record.get('source_operation') else {}),
            **({'document_places': copy.deepcopy(record['document_places'])} if record.get('document_places') else {}),
            **({'document_reported_dates': copy.deepcopy(record['document_reported_dates'])}
               if record.get('document_reported_dates') else {}),
            **({'related_phase_events': copy.deepcopy(record['related_phase_events'])}
               if record.get('related_phase_events') else {}),
            'event_binding_status': copy.deepcopy(record['event_binding_status']),
            'timeline': timeline_context(world),
            'total_events': record['total'], 'dataset_hash': record['dataset_hash'],
            'current_time': world['current_time'], 'event': event,
            'recent_events': [{k: copy.deepcopy(e.get(k)) for k in ('date_label', 'event', 'precision')}
                              for e in record.get('source_snapshot', {}).get('events', [])[
                                  max(0, record['cursor'] - 3):record['cursor'] + 1]],
            'scope': record['scope'], 'unit_state_scope': record.get('unit_state_scope', SCOPE),
            'profile_id': initial['profile_id'] if initial else None,
            'profile_version': initial['version'] if initial else None,
            'coverage': copy.deepcopy(initial['definition']['coverage']) if initial else None,
            'roster_phase': ({'id': phase['id'], 'label': phase['label'],
                              'date_label': phase['date']['label'], 'precision': phase['date']['precision']}
                             if phase else None),
            'registered_parent_coverage_counts': registered_parent_counts if initial else None,
            'parent_coverage_counts': parent_counts if initial else None,
            **({'parent_review_unavailable': True} if parent_review_unavailable else {}),
            'roster_total': len(units), 'selected_roster_total': len(selected), 'offset': offset,
            'next_offset': offset + limit if offset + limit < len(selected) else None,
            'units': rows}


def analysis_prompt(world, question, recent_dialogue=(), *, tools_available=False):
    tools = ('本轮已提供只读工具。全档统计先查retrieve_history(kind="figures")，用指标或出处关键词筛选。'
             '按单位和阶段登记的数值查retrieve_history(kind="measurements")。按单位查全档关联数值时传across_phases=true和unit_id，省略phase_id。'
             '按population和统计日期解读数值。archive_phase是归档阶段，关联单位可能是报告方或对方。'
             '阶段检索的phase_origin说明所读阶段从何选定。archive_default是档案默认阶段；frame_phase_id为空表示本条阶段待核。'
             '阶段检索续页原样使用next_args。要换阶段、单位或关键词，请重新读第一页。'
             '要核对当前帧之外的史料记载，先查retrieve_history(kind="events")，以日期、地名或出处关键词筛选。'
             '按固定名册身份筛选事件时附unit_id。仅匹配同版事件登记或文书中的具名关联，不计入下级或正文相似名称。'
             '补充出处可用编号、题名、定位或适用范围检索；返回的是附有该出处的原条目。'
             'related_phase_events提供前后阶段的固定史料入口和出处，只表示文献所载的关系。'
             'transitions记载同一事件的接替、任务或编制变化，可按分类、编号、范围或出处查找。按每条scope和sources引用，人员装备与库存交接另有证据才可确认。'
             'relation=comparison表示不同出处对读，应分别保留各自的日期、地域范围及定位。'
             '逐条保留date_label和precision。sources列原条目出处，operation_sources列同版关联事件出处，引用时保留编号和定位。event_unbound的正文可以引用，部队范围继续保持缺载。'
             '核对日期差异和缺载时查events的archive_review。evidence列原条目出处，supplementary_evidence列复核补充出处及适用范围，按各自支持内容引用。'
             'archive_review_unavailable为真表示部分或全部意见暂不可读，仍可引用固定条目。'
             'phase_date_review并列阶段栏日期和关联事件记载日期。引用时保留各自范围并查阅evidence。'
             'phase_date_review_unavailable为真时可继续读取原条目。'
             'document_reported_dates按出处列出文书所述日期，kind区分计划和报道。bounds为空表示该事项日期缺载；文书条目日期与归档阶段另列。'
             '只查文书条目日期时用retrieve_history(kind="documents", query="YYYY-MM-DD", date_role="entry")；查所述日期时改为date_role="reported"。'
             'entry只匹配登记的文书条目单日；reported只匹配所述时段。reported_date_match_kinds区分计划与资料记述；保留日期出处及范围。'
             '仅当回答当前帧或参考编制需要更多细节时，调用get_afsim_observation(limit=1)；'
             '需要指定参考单位时，将该单位的历史编号放入get_afsim_observation的ids数组。'
             'historical_unit_id是返回字段，回执同时保留同一单位的注册id。'
             '问下级覆盖时查看history_replay.units的subordinate_coverage。detail=true可读直属下级名录与声明出处。'
             'parent_coverage_counts包含已列直属下级或有部分、完整覆盖声明的上级；registered_parent_coverage_counts只计已列直属下级的上级。'
             'registered_direct_child_count只是本版登记条数。status为partial、unknown或undeclared时，未列下级和余部保持未知。'
             'status=complete的结论只适用于所列scope。编制登记不证明同日实到。'
             'historical_presence只对应history_replay.roster_phase；reported_present表示该档案阶段有记载。'
             'historical_presence_recorded说明该单位是否有此阶段的登记。为false时，unverified只表示缺少记录。'
             '本条无阶段关联时roster_phase为空，historical_presence为unverified；可按文献原文说明。'
             '当前条目的具名与投入范围以frame_evidence_status为准。detail=true可读阶段参战记载的出处。'
             'subordinate_coverage.source_scope_review记录名单引文的适用范围，直属名单及未列余部仍按原档可证范围表述。'
             'phase_relationships仅列当前关联阶段的建制、临时指挥或支援证据，按各条scope和出处解读。'
             '跨阶段查同版单位的关系用retrieve_history(kind="relations", across_phases=true, unit_id=历史编号)。'
             '每条按archive_phase、kind和scope解释。queried_unit_role说明被查询单位在该条中的角色，'
             'roster_parent是该条下级单位的名册登记上级。'
             '史料名录续页沿用get_afsim_observation返回的next_args。若史料条目、编制复核或查询已变更，重新读第一页。'
             '解释当前帧时核对observation.event_binding_status：binding=event_unbound或event_key_unresolved时不能称事件已绑定部队；unit_binding=identified/scoped只说明来源身份或投入范围，geography_reference=none/named_reference/coordinate_reference不能改写为部署。需要核实关联事件出处时按source_operation的ID查operations。'
             '当前事件的文书出处及定位见history_replay.event.sources。'
             '只有问题需要固定版本文书时才用retrieve_history(kind="documents")。'
             '按单位查文书时传unit_id，只匹配文书明确关联的本版名册身份。'
             'events 的 related_document_place_review 只标同版地域复核线索。reference_only 或 context_only 不代表到场；同源或同页段也不证明阵位。'
             '按阶段查文书时，phase_id取document_phases中的id。换阶段、单位、日期口径或关键词时新查询只带适用的筛选参数。'
             'document_phase_dates区分文书所载日期与归档阶段日期。后出的记述可归档到早期阶段，事件时间须另查正文。'
             '不要带上次的view_version或offset。只有继续相同文书查询才原样使用next_args。'
             '数字条目若有archive_entry_id，可用该值检索对应文书，也可按数字编号或指标从events查到关联文书。'
             '文书的related_figures只是统计索引。可用文书id或figure_id在figures中查数值、范围和逐项出处。'
             '资料足以回答问题时停止检索。想确认并列数字时检查同一结果的next_args；确需后续页时原样用next_args。'
             'query按文字子串筛选。结果未命中时可用返回的unfiltered_args核对，空结果仅表示此次检索未命中。'
             '查到的数字按每条scope、qualifier和对应出处回答；null为缺载，0仅适用于该条范围。'
             'get_afsim_observation是既有工具名，不表示启用了AFSIM或发生物理交战。'
             '工具读取不下令、不推进、不执行；不能仅依靠旧会话记忆或谎称已检索。\n'
             if tools_available else '')
    return ('你是只读历史回溯分析员。依据固定来源事件和参考编制回答问题；'
            '参战名单不证明当前到场，地名点不代表阵地，未知人数不等于零。'
            '本次不是模型计算的交战过程，不得宣称AFSIM产生了部队运动、毁伤或资源消耗。'
            '区分来源记载与分析假说，保持时间精度；不下令、不改节点、不补造部署。'
            '文书题头的发出、收到或刊登时间与正文所述事项分别注明。只有正文明确系于该时刻的事项才可认定当时发生。'
            '相邻条目之间没有单独登记，不表示该期间没有史料记载。正文、出处或补充复核明确记载的日期及事项应照引。'
            '仅把缺乏依据的具体事项标为未知，不只凭相邻条目概括整个区间无记载，也不由报道先后推断期间持续或中断。'
            '回放帧序号表示资料浏览顺序。timeline 给出当前条目与上一条目的日期关系。日期范围重合、不可直接比较或本帧更早时，不从帧序号推断历史先后。'
            '向学员报告当前保存位置时直接使用 observation.entry_number，表述为“第几条”。'
            '只问阅读进度或排序含义时，用一句日常中文回答各项问题，省略程序字段、事件背景与引文。'
            'linked_date_scope 有值时，分别保留本帧与关联条目记载的日期范围。'
            '全范围合计缺载时，首句直接说明缺载，再列有依据的局部数字。'
            '如果问题问整个战役是否零伤亡、档案的全范围合计为空，首句应为“全战役伤亡合计未载”。'
            '这种情形的标题、首句和结论都不可写“是零”“不是零”或“可确认非零”，即使局部有零值或遇难个案。'
            '并列记载保留“近”“余”等限定词及出处，不能相加、求均值或无据判定同源或哪个更准确。'
            '仅有下界、无上界的两个人数分别引用，不能由两个下界推断差值、差值区间或净增减方向。'
            '概数保留原表述，不能补推取整方法。多个条目引用同一文献时，区分条目数与出处数。'
            '注释提到的异文不能写成单独收录的数字条目。证据待核或出处定位未登记时明确说明，只称档案所报，不能声称已核读来源正文。'
            'facsimile_review 只记录已核读的公开影像范围，馆藏实体原件核验仍以 original_archive_examined 为准。'
            '引用时保留 sources 中与问题有关的 limitations，例如摘录范围、未核材料或原始统计口径。'
            '具体方位、行军方向、部队到场、指挥动作和伤亡数字须有当前事件或实际检索结果的来源定位；'
            '地名、现代参考点与军事常识不能补成这些史实，资料未载就写未载。'
            '说明来源明确记载什么；额外因果解释标为“分析推断（非史料记载）”并说明条件，不能改写成当时确定发生。'
            '对话和旧模型讲解不是新的史料；来源未支持的说法不能因为重复而获得证实。'
            '对照同一机构的多个阶段时，沿用题中阶段名称，保持机构身份一致。按题目要求的句数作答。'
            '先直接回答，再列必要范围与出处；只有回答需要时才说明当前帧。只给出公开分析与来源依据，不输出内部思维过程。\n' + tools
            + json.dumps({'observation': observation(world), 'question': question,
                'recent_dialogue': [{'role': str(m.get('role')), 'content': str(m.get('content') or '')[:700]}
                                    for m in list(recent_dialogue)[-4:]]}, ensure_ascii=False))
