"""Version-pinned historical OOB facts, independent of purpose and executor.

This layer preserves source precision. It does not invent deployments, strengths
or combat effects. Process models and their estimates belong to a separate layer.
"""
import copy
from datetime import date, datetime
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

from . import adjudication_lib

DATA_ROOT = Path(__file__).resolve().parent.parent / 'data/historical_initial'
FORMAT = 'gentactix-historical-initial-v1'
ROLES = {'command', 'formation', 'support', 'naval', 'aviation'}
PRESENCE = {'reported_present', 'campaign_participant', 'later_participant', 'outside_scope', 'unverified'}
FILE_ID = r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}'


def digest(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def children_coverage_status(unit):
    declaration = unit.get('children_coverage')
    if not isinstance(declaration, dict):
        return 'undeclared'
    status = declaration.get('status')
    if status == 'complete' and declaration.get('covered_child_ids'):
        return 'complete'
    return 'partial' if status == 'partial' else 'unknown'


def direct_children_coverage(units):
    """Describe archival links and their declared coverage by source unit ID."""
    children = {}
    for unit in units:
        if unit['parent_id'] is not None:
            children.setdefault(unit['parent_id'], []).append({
                key: unit[key] for key in ('id', 'name', 'echelon')
            })
    result = {}
    for unit in units:
        identity = unit['id']
        declaration = unit.get('children_coverage') or {}
        status = children_coverage_status(unit)
        complete_ids = declaration.get('covered_child_ids')
        legacy_complete = declaration.get('status') == 'complete' and status == 'unknown'
        result[identity] = {
            'parent_id': identity,
            'parent_name': unit['name'],
            'registered_direct_children': children.get(identity, []),
            'coverage_status': status,
            'coverage_scope': declaration.get('scope'),
            'coverage_evidence': [dict(reference) for reference in declaration.get('evidence', [])],
            'unlisted_membership_unknown': status != 'complete',
            **({'covered_child_ids': list(complete_ids)} if status == 'complete' else {}),
            **({'declared_coverage_status': 'complete'} if legacy_complete else {}),
        }
    return result


def has_parent_coverage(record):
    """A named child or a scoped coverage declaration identifies a parent entry."""
    return bool(record['registered_direct_children'] or record['coverage_status'] in ('partial', 'complete')
                or record.get('declared_coverage_status') == 'complete')


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _identity(value):
    return isinstance(value, str) and re.fullmatch(FILE_ID, value) is not None


def _fields(value, fields, message):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(message)


def _evidence(value, sources):
    if not isinstance(value, list) or not value:
        raise ValueError('历史事实必须逐项保留来源与定位依据')
    for item in value:
        if (not isinstance(item, dict) or set(item) - {'source_id', 'locator', 'note'}
                or not isinstance(item.get('source_id'), str)
                or item['source_id'] not in sources or not _text(item.get('locator'))
                or ('note' in item and not isinstance(item['note'], str))):
            raise ValueError('历史事实来源或定位依据非法')


def _sources(sources):
    if not isinstance(sources, dict) or not sources:
        raise ValueError('历史初态缺少来源注册表')
    for key, source in sources.items():
        fields = {'title', 'url', 'publisher', 'evidence_kind', 'original_archive_examined', 'limitations'}
        if isinstance(source, dict) and 'facsimile_review' in source:
            fields.add('facsimile_review')
        _fields(source, fields, '历史初态来源元数据非法')
        if 'facsimile_review' in source and not _text(source['facsimile_review']):
            raise ValueError('公开影像已核读范围须为非空文本')
        if not _identity(key) or any(not _text(source[k]) for k in ('title', 'url', 'publisher', 'limitations')):
            raise ValueError('历史初态来源元数据非法')
        try:
            url = urlsplit(source['url'])
        except ValueError as exc:
            raise ValueError('历史来源网址非法') from exc
        if url.scheme not in ('http', 'https') or not url.hostname:
            raise ValueError('历史来源必须是公开网页地址')
        if (type(source['original_archive_examined']) is not bool
                or source['evidence_kind'] not in ('archive_publication', 'published_memoir',
                                                   'published_secondary', 'official_history')):
            raise ValueError('历史来源类型或原件核验状态非法')


def _phases(phases, sources):
    if not isinstance(phases, list) or not phases:
        raise ValueError('历史初态缺少阶段')
    phase_ids = set()
    for phase in phases:
        optional = {'execution_window', 'geographic_scope', 'process_requirements', 'interaction',
                    'input_constraints', 'operations', 'relations', 'measurements', 'archive_only',
                    'archive_document_ids'}
        _fields({key: value for key, value in phase.items() if key not in optional},
                {'id', 'label', 'date', 'scope', 'evidence'}, '历史阶段字段非法')
        if 'archive_only' in phase and (phase['archive_only'] is not True or
                phase.keys() & {'execution_window', 'geographic_scope', 'process_requirements',
                                'interaction', 'input_constraints'}):
            raise ValueError('史料附录须明确标记且不得声明计算参数')
        if 'interaction' in phase:
            interaction=phase['interaction']
            _fields(interaction,{'kind','active_teams','scope','evidence'},'阶段交互范围字段非法')
            if (interaction['kind']!='non_contact_transfer' or interaction['active_teams'] not in (['red'],['blue'])
                    or not _text(interaction['scope'])):
                raise ValueError('非接敌转移须声明单一在场方及有来源的范围，不是任意单方战斗开关')
            _evidence(interaction['evidence'],sources)
        if 'process_requirements' in phase:
            requirements=phase['process_requirements']
            if not isinstance(requirements,list) or not requirements or len(requirements)>4:raise ValueError('阶段过程需求必须为非空有界列表')
            for requirement in requirements:
                _fields(requirement,{'kind','scope','evidence'},'阶段过程需求字段非法')
                if requirement['kind'] not in ('formation_crossing','combined_operation') or not _text(requirement['scope']):raise ValueError('阶段过程需求尚未实现，不能宣称通用支持')
                _evidence(requirement['evidence'],sources)
        if 'geographic_scope' in phase:
            region=phase['geographic_scope']
            _fields(region, {'center','radius_km','kind','note','evidence'}, '阶段地域字段非法')
            _fields(region['center'], {'lat','lng'}, '阶段地域中心非法')
            if (any(type(region['center'][k]) not in (int,float) or not math.isfinite(region['center'][k]) for k in ('lat','lng'))
                    or not -90<=region['center']['lat']<=90 or not -180<=region['center']['lng']<=180
                    or type(region['radius_km']) not in (int,float) or not math.isfinite(region['radius_km'])
                    or not .1<=region['radius_km']<=2000 or region['kind']!='model_scope_limit' or not _text(region['note'])):
                raise ValueError('阶段地域必须保留有限的计算范围与参考说明')
            _evidence(region['evidence'],sources)
        if 'execution_window' in phase:
            window=phase['execution_window']
            if not isinstance(window,dict):raise ValueError('阶段计算窗口字段非法')
            _fields({k:v for k,v in window.items() if k!='start'}, {'end','kind','note','evidence'}, '阶段计算窗口字段非法')
            try:end=datetime.fromisoformat(window['end'])
            except (ValueError,TypeError) as exc:raise ValueError('阶段计算窗口结束时间非法') from exc
            if end.tzinfo is not None or window['kind']!='model_scope_limit' or not _text(window['note']):
                raise ValueError('阶段计算窗口须说明模型范围，不能冒充史实准确时刻')
            if 'start' in window:
                try:start=datetime.fromisoformat(window['start'])
                except (ValueError,TypeError) as exc:raise ValueError('阶段计算窗口开始时间非法') from exc
                if start.tzinfo is not None or start>=end:
                    raise ValueError('阶段计算窗口须按当地时间先开始后结束')
            _evidence(window['evidence'], sources)
        if (not isinstance(phase['id'], str) or not re.fullmatch(r'[a-z0-9_-]+', phase['id'])
                or phase['id'] in phase_ids or not _text(phase['label']) or not _text(phase['scope'])):
            raise ValueError('历史阶段身份非法')
        phase_ids.add(phase['id'])
        _evidence(phase['evidence'], sources)
        date = phase['date']
        _fields(date, {'label', 'precision', 'evidence'}, '历史日期字段非法')
        if (not _text(date['label']) or not isinstance(date['precision'], str)
                or date['precision'] not in ('day', 'month', 'year', 'period', 'range')):
            raise ValueError('历史阶段必须保留日期精度')
        _evidence(date['evidence'], sources)
    return phase_ids


def _facts(facts, sources, phase_ids):
    _fields(facts, {'personnel', 'equipment', 'position'}, '历史单位事实字段不完整')
    for kind, fact in facts.items():
        _fields(fact, {'value', 'evidence', 'scope'}, '历史事实字段非法')
        if not _text(fact['scope']) or not isinstance(fact['evidence'], list):
            raise ValueError('历史事实必须说明统计范围和来源精度')
        if fact['value'] is not None or fact['evidence']:
            _evidence(fact['evidence'], sources)
        number = fact['value']
        if kind == 'personnel' and number is not None and (type(number) is not int or number < 0):
            raise ValueError('历史人数非法')
        if kind == 'equipment' and number is not None and not isinstance(number, list):
            raise ValueError('历史装备必须分类记载')
        if kind == 'position' and number is not None:
            _fields(number, {'kind', 'lat', 'lng', 'uncertainty_km', 'phase_id'}, '历史位置字段非法')
            if (number['kind'] not in ('unit_position', 'deployment_area_reference')
                    or not isinstance(number['phase_id'], str) or number['phase_id'] not in phase_ids):
                raise ValueError('历史位置必须区分阵地与区域参考')
            if (any(type(number[k]) not in (int, float) or not math.isfinite(number[k])
                    for k in ('lat', 'lng', 'uncertainty_km'))
                    or not -90 <= number['lat'] <= 90 or not -180 <= number['lng'] <= 180
                    or number['uncertainty_km'] < 0):
                raise ValueError('历史位置坐标或不确定度非法')


def _archive_entries(entries, sources):
    if not isinstance(entries, list) or not entries:
        raise ValueError('文书史料条目必须为非空列表')
    seen = set()
    digests = set()
    for entry in entries:
        references_event = isinstance(entry, dict) and 'event_digest' in entry
        fields = {'id', 'event_digest'} if references_event else {'id', 'date', 'description', 'evidence'}
        if not references_event and isinstance(entry, dict) and 'time' in entry:
            fields.add('time')
        _fields(entry, fields, '文书史料条目字段非法')
        if not _identity(entry['id']) or entry['id'] in seen:
            raise ValueError('文书史料条目身份非法')
        seen.add(entry['id'])
        if references_event:
            checksum = entry['event_digest']
            if (not isinstance(checksum, str) or not re.fullmatch(r'[a-f0-9]{64}', checksum)
                    or checksum in digests):
                raise ValueError('文书史料引用的原条目摘要非法或重复')
            digests.add(checksum)
            continue
        if not _text(entry['description']):
            raise ValueError('文书史料条目正文非法')
        document_date = entry['date']
        month_only = isinstance(document_date, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}', document_date)
        if document_date is not None:
            try:
                canonical = date.fromisoformat(document_date + '-01' if month_only else document_date).isoformat()
            except (TypeError, ValueError) as exc:
                raise ValueError('文书史料日期非法') from exc
            if (canonical[:7] if month_only else canonical) != document_date:
                raise ValueError('文书史料须使用 YYYY-MM 或 YYYY-MM-DD 日期')
        if 'time' in entry and (document_date is None or month_only or not isinstance(entry['time'], str)
                                or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', entry['time'])):
            raise ValueError('文书史料钟点须关联已知日级日期并使用 HH:MM')
        _evidence(entry['evidence'], sources)


def _archive_figures(figures, sources):
    if not isinstance(figures, list) or not figures:
        raise ValueError('档案数字须使用非空列表')
    seen = set()
    for row in figures:
        _fields(row, {'id', 'side', 'metric', 'value', 'qualifier', 'scope', 'note',
                      'evidence_status', 'evidence'}, '档案数字条目字段非法')
        if not _identity(row['id']) or row['id'] in seen:
            raise ValueError('档案数字条目标识非法或重复')
        seen.add(row['id'])
        number = row['value']
        if (type(number) not in (int, float) or number < 0
                or (type(number) is float and not math.isfinite(number))):
            raise ValueError('档案数字须为有限非负数')
        if any(not _text(row[key]) for key in ('side', 'metric', 'qualifier', 'scope', 'note')):
            raise ValueError('档案数字须注明统计对象、单位及范围')
        if row['evidence_status'] not in ('published_account', 'source_conflict', 'received_text_with_disputes'):
            raise ValueError('档案数字须注明出处性质')
        _evidence(row['evidence'], sources)
        if len({ref['source_id'] for ref in row['evidence']}) != len(row['evidence']):
            raise ValueError('档案数字引用同一出处时须合并定位')


def _archive_document_links(links, entries):
    if not isinstance(links, list) or not links:
        raise ValueError('关联文书须为非空列表')
    pairs = set()
    for link in links:
        _fields(link, {'document_ids', 'note', 'evidence'}, '关联文书字段非法')
        documents = link['document_ids']
        if (not isinstance(documents, list) or len(documents) != 2
                or any(not _identity(identity) or identity not in entries for identity in documents)
                or documents[0] == documents[1] or not _text(link['note'])):
            raise ValueError('关联文书须引用同版两个不同条目并说明关系')
        pair = frozenset(documents)
        if pair in pairs:
            raise ValueError('同一对文书只能登记一次关系')
        pairs.add(pair)
        evidence = link['evidence']
        if not isinstance(evidence, list) or not evidence:
            raise ValueError('关联文书缺少出处')
        citations = set()
        for reference in evidence:
            _fields(reference, {'document_id', 'source_id'}, '关联文书出处字段非法')
            if reference['document_id'] not in documents or not _identity(reference['source_id']):
                raise ValueError('关联文书出处须属于两条文书之一')
            identity = (reference['document_id'], reference['source_id'])
            if identity in citations:
                raise ValueError('关联文书出处重复')
            citations.add(identity)


def _archive_place_unit_mentions(mentions, source_ids, units):
    if not isinstance(mentions, list) or not 1 <= len(mentions) <= 32:
        raise ValueError('文书地点的单位记载须为有界列表')
    names = set()
    for mention in mentions:
        fields = {'name', 'scope', 'source_ids'}
        if isinstance(mention, dict):
            fields.update(mention.keys() & {'roster_unit_id', 'kind'})
        _fields(mention, fields, '文书单位记载字段非法')
        name, scope, evidence = mention['name'], mention['scope'], mention['source_ids']
        if not _text(name) or not _text(scope) or name in names:
            raise ValueError('文书单位名称与范围须明确，名称不得重复')
        if (not isinstance(evidence, list) or not evidence
                or any(not _identity(key) or key not in source_ids for key in evidence)
                or len(set(evidence)) != len(evidence)):
            raise ValueError('文书单位记载须使用不重复的同一地点出处')
        if 'kind' in mention and (mention['kind'] != 'organization' or 'roster_unit_id' in mention):
            raise ValueError('文书所载机构不得绑定推演编制身份')
        if 'roster_unit_id' in mention:
            identity = mention['roster_unit_id']
            if not _identity(identity) or identity not in units or units[identity]['name'] != name:
                raise ValueError('文书单位名称须与已登记的同版身份一致')
        names.add(name)


def _archive_document_places(places, entries, units):
    if not isinstance(places, dict) or not places:
        raise ValueError('文书地点须按本版文书登记')
    for identity, references in places.items():
        if identity not in entries or not isinstance(references, list) or not references:
            raise ValueError('文书地点须引用本版本登记的文书')
        names = set()
        for reference in references:
            fields = {'name', 'scope', 'source_ids'}
            if isinstance(reference, dict) and 'unit_mentions' in reference:
                fields.add('unit_mentions')
            _fields(reference, fields, '文书地点只登记名称、范围和出处及具名单位')
            name, source_ids = reference['name'], reference['source_ids']
            if not _text(name) or not _text(reference['scope']) or name in names:
                raise ValueError('文书地点名称与范围须明确，名称不得重复')
            if (not isinstance(source_ids, list) or not source_ids
                    or not all(_identity(source_id) for source_id in source_ids)
                    or len(set(source_ids)) != len(source_ids)):
                raise ValueError('文书地点须登记唯一出处编号')
            if 'unit_mentions' in reference:
                _archive_place_unit_mentions(reference['unit_mentions'], source_ids, units)
            names.add(name)


def _archive_document_reported_dates(records, entries, sources):
    if not isinstance(records, dict) or not records:
        raise ValueError('文书所述日期须按本版文书登记')
    for identity, dates in records.items():
        if identity not in entries or not isinstance(dates, list) or not 1 <= len(dates) <= 8:
            raise ValueError('文书所述日期须引用本版文书并使用有界列表')
        for row in dates:
            fields = {'kind', 'bounds', 'scope', 'evidence'}
            if isinstance(row, dict) and 'source_date_label' in row:
                fields.add('source_date_label')
                if not _text(row['source_date_label']):
                    raise ValueError('文书日期原词须为非空文本')
            _fields(row, fields, '文书所述日期字段非法')
            if row['kind'] not in ('planned', 'reported') or not _text(row['scope']) or len(row['scope']) > 1000:
                raise ValueError('文书所述日期须区分计划与记述并说明范围')
            if (bounds := row['bounds']) is not None:
                try:
                    if (not isinstance(bounds, list) or len(bounds) != 2
                            or any(date.fromisoformat(day).isoformat() != day for day in bounds)
                            or bounds[0] > bounds[1]):
                        raise ValueError
                except (ValueError, TypeError) as exc:
                    raise ValueError('文书所述日期须登记按序排列的起止日期或保留缺载') from exc
            _evidence(row['evidence'], sources)


def _archive_context_links(links, entries):
    if not isinstance(links, list) or not links:
        raise ValueError('史料上下文关联须为非空列表')
    pairs = set()
    for link in links:
        fields = {'event_digest', 'document_id', 'source_id', 'note'}
        if isinstance(link, dict) and 'document_source_id' in link:
            fields.add('document_source_id')
        if isinstance(link, dict) and 'relation' in link:
            fields.add('relation')
        _fields(link, fields, '史料上下文关联字段非法')
        if 'relation' in link and (link['relation'] != 'comparison' or 'document_source_id' not in link):
            raise ValueError('不同出处对读须明确登记原条目与文书出处')
        digest, document = link['event_digest'], link['document_id']
        if (not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)
                or not _identity(document) or document not in entries
                or not _identity(link['source_id']) or not _text(link['note'])
                or not _identity(link.get('document_source_id', link['source_id']))):
            raise ValueError('史料上下文关联须登记原条目摘要、同版文书、共有出处和关系说明')
        pair = (digest, document)
        if pair in pairs:
            raise ValueError('同一史料上下文关联重复登记')
        pairs.add(pair)


def _archive_phase_links(links, phases, sources):
    if not isinstance(links, list) or not 1 <= len(links) <= 128:
        raise ValueError('阶段史料关联须为非空有界列表')
    registered = {op['id']: (phase['id'], op) for phase in phases for op in phase.get('operations', [])}
    pairs = set()
    for link in links:
        _fields(link, {'earlier_event_id', 'later_event_id', 'note', 'evidence'}, '阶段史料关联字段非法')
        earlier, later = link['earlier_event_id'], link['later_event_id']
        if (not _identity(earlier) or not _identity(later)
                or earlier not in registered or later not in registered
                or registered[earlier][0] == registered[later][0] or not _text(link['note'])):
            raise ValueError('阶段史料关联须指向同版不同阶段的事件并说明范围')
        pair = frozenset((earlier, later))
        if pair in pairs:
            raise ValueError('阶段史料关联重复登记')
        _evidence(link['evidence'], sources)
        first_sources = {ref['source_id'] for ref in registered[earlier][1]['evidence']}
        second_sources = {ref['source_id'] for ref in registered[later][1]['evidence']}
        if not {ref['source_id'] for ref in link['evidence']} <= first_sources & second_sources:
            raise ValueError('阶段史料关联须引用两条事件共用的固定出处')
        pairs.add(pair)


def _validate_definition_structure(value, *, require_complete_child_lists=False, catalog_battle=None):
    fields={'format', 'id', 'version', 'battle', 'coverage', 'sources', 'phases', 'units'}
    if isinstance(value, dict):
        fields.update(value.keys() & {'event_order', 'archive_entries', 'archive_figures', 'archive_figure_links',
                                     'archive_source_ids', 'archive_source_locators',
                                     'archive_document_links', 'archive_document_places', 'archive_context_links',
                                     'archive_phase_links', 'archive_measurement_figures',
                                     'archive_document_reported_dates', 'archive_reference_documents'})
    _fields(value, fields,
            '历史初态档案格式非法')
    if 'event_order' in value and value['event_order']!='dated-events-1':
        raise ValueError('史料事件排序版本非法；不得猜测缺载钟点')
    if value['format'] != FORMAT or not _identity(value['id']) or not _identity(value['version']):
        raise ValueError('历史初态格式、ID或版本非法')
    if (not isinstance(value['battle'], str)
            or (value['battle'] != catalog_battle if catalog_battle is not None
                else value['battle'] not in adjudication_lib.list_battles())):
        raise ValueError('历史初态未关联有效战役')
    coverage = value['coverage']
    _fields(coverage, {'order_of_battle_complete', 'opening_deployment_complete',
                       'strength_complete', 'notes'}, '历史初态覆盖状态字段非法')
    if (any(type(coverage[k]) is not bool for k in coverage if k != 'notes')
            or not isinstance(coverage['notes'], list) or not coverage['notes']
            or any(not _text(x) for x in coverage['notes'])):
        raise ValueError('历史初态覆盖状态必须明确')
    sources = value['sources']
    _sources(sources)
    if 'archive_source_ids' in value:
        aliases = value['archive_source_ids']
        if (not isinstance(aliases, dict) or not aliases
                or not all(_identity(identity) for identity in aliases.values())
                or len(set(aliases.values())) != len(aliases)):
            raise ValueError('档案出处编号必须唯一')
        for url, identity in aliases.items():
            address = urlsplit(url) if isinstance(url, str) else None
            if address is None or address.scheme not in ('http', 'https') or not address.hostname:
                raise ValueError('档案出处编号必须引用公开网页地址')
            if identity in sources and sources[identity]['url'] != url:
                raise ValueError('档案出处编号与已登记来源冲突')
    if 'archive_source_locators' in value:
        locator_updates = value['archive_source_locators']
        if (not isinstance(locator_updates, dict) or not locator_updates
                or any(not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)
                       or not isinstance(updates, dict) or not updates
                       or any(not _identity(identity) or not _text(location)
                              for identity, location in updates.items())
                       for digest, updates in locator_updates.items())):
            raise ValueError('档案出处定位需要原条目摘要和按来源编号登记的段落或页码')
    if 'archive_entries' in value:
        entries = value['archive_entries']
        _archive_entries(entries, sources)
        # A digest can label an existing frame in place. Inserting frames
        # still requires the date-grouped archive format.
        if (value.get('event_order') != 'dated-events-1'
                and any('event_digest' not in entry for entry in entries)):
            raise ValueError('文书史料需要按来源日期分组')
    if 'archive_figures' in value:
        _archive_figures(value['archive_figures'], sources)
    if 'archive_figure_links' in value:
        links = value['archive_figure_links']
        entries = {entry['id'] for entry in value.get('archive_entries', [])}
        if (not isinstance(links, dict) or not links or any(
                not _identity(figure_id) or not _identity(document_id) or document_id not in entries
                for figure_id, document_id in links.items())):
            raise ValueError('数字与文书关联必须引用本版本登记的文书')
    if 'archive_document_links' in value:
        _archive_document_links(value['archive_document_links'],
                                {entry['id'] for entry in value.get('archive_entries', [])})
    if 'archive_context_links' in value:
        _archive_context_links(value['archive_context_links'],
                               {entry['id'] for entry in value.get('archive_entries', [])})
    phase_ids = _phases(value['phases'], sources)
    document_ids = {entry['id'] for entry in value.get('archive_entries', [])}
    if 'archive_document_reported_dates' in value:
        _archive_document_reported_dates(value['archive_document_reported_dates'], document_ids, sources)
    if 'archive_reference_documents' in value:
        references = value['archive_reference_documents']
        eligible = {phase['id'] for phase in value['phases']
                    if phase['id'] in ('reference', 'campaign_reference')
                    and not phase.get('archive_only') and 'execution_window' not in phase
                    and not phase.get('operations')}
        if (not isinstance(references, dict) or not references or any(
                phase_id not in eligible or not isinstance(entries, dict) or not entries
                or any(identity not in document_ids or not _text(scope) for identity, scope in entries.items())
                for phase_id, entries in references.items())):
            raise ValueError('累计阶段对读须引用同版文书并说明所载范围')
    for phase in value['phases']:
        if 'archive_document_ids' not in phase:
            continue
        references = phase['archive_document_ids']
        if (phase.get('archive_only') is not True or not isinstance(references, list) or not references
                or any(not _identity(identity) or identity not in document_ids for identity in references)
                or len(references) != len(set(references))):
            raise ValueError('文书阶段须为只读附录并引用不重复的同版文书')
    rows = value['units']
    if not isinstance(rows, list) or not rows:
        raise ValueError('历史初态不允许空单位名单')
    units, names = {}, set()
    for unit in rows:
        _fields({k:v for k,v in unit.items() if k!='children_coverage'}, {'id', 'name', 'team', 'role', 'echelon', 'parent_id', 'evidence',
                       'presence', 'facts'}, '历史单位字段非法')
        if 'children_coverage' in unit:
            coverage=unit['children_coverage']
            coverage_fields = {'status', 'scope', 'evidence'}
            if isinstance(coverage, dict) and 'covered_child_ids' in coverage:
                coverage_fields.add('covered_child_ids')
            _fields(coverage, coverage_fields, '下级覆盖字段非法')
            if coverage['status'] not in ('complete','partial','unknown') or not _text(coverage['scope']):
                raise ValueError('下级覆盖必须声明完整/部分/未知及统计范围')
            if 'covered_child_ids' in coverage and coverage['status'] != 'complete':
                raise ValueError('仅完整覆盖声明可以绑定完整名单')
            _evidence(coverage['evidence'],sources)
        identity, name, team = unit['id'], unit['name'], unit['team']
        if (not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}', identity)
                or identity in units or not _text(name) or not isinstance(team, str)
                or team not in ('red', 'blue') or (team, name) in names):
            raise ValueError('历史单位身份重复或非法')
        if (not isinstance(unit['role'], str) or unit['role'] not in ROLES
                or not _text(unit['echelon'])
                or (unit['parent_id'] is not None and not isinstance(unit['parent_id'], str))):
            raise ValueError('历史单位角色、层级或上级身份非法')
        units[identity] = unit
        names.add((team, name))
        _evidence(unit['evidence'], sources)
        if not isinstance(unit['presence'], list) or not unit['presence']:
            raise ValueError('历史单位必须说明参战阶段与精度')
        seen = set()
        for row in unit['presence']:
            _fields(row, {'phase_id', 'status', 'evidence'}, '历史单位参战阶段字段非法')
            if (not isinstance(row['phase_id'], str) or row['phase_id'] not in phase_ids
                    or row['phase_id'] in seen or not isinstance(row['status'], str)
                    or row['status'] not in PRESENCE):
                raise ValueError('历史单位参战阶段非法')
            seen.add(row['phase_id'])
            _evidence(row['evidence'], sources)
        _facts(unit['facts'], sources, phase_ids)
    if 'archive_document_places' in value:
        _archive_document_places(value['archive_document_places'], document_ids, units)
    teams = {u['team'] for u in rows}
    if teams != {'red', 'blue'}:
        local = [phase for phase in value['phases']
                 if phase['id'] != 'campaign_reference' and not phase.get('archive_only')]
        if not local or any(set(p.get('interaction', {}).get('active_teams', [])) != teams for p in local):
            raise ValueError('接敌历史初态必须整理双方；单方仅限逐阶段有来源的非接敌转移')
    direct_membership = {}
    for identity, unit in units.items():
        parent = unit['parent_id']
        if parent is not None and (parent not in units or units[parent]['team'] != unit['team']):
            raise ValueError('历史单位父级缺失或跨阵营')
        if parent is not None:
            direct_membership.setdefault(parent, set()).add(identity)
        chain = {identity}
        while parent is not None:
            if parent in chain:
                raise ValueError('历史单位隶属关系成环')
            chain.add(parent)
            parent = units[parent]['parent_id']
    for identity, unit in units.items():
        declaration = unit.get('children_coverage', {})
        if declaration.get('status') != 'complete':
            continue
        if 'covered_child_ids' not in declaration and not require_complete_child_lists:
            continue
        claimed = declaration.get('covered_child_ids')
        if (not isinstance(claimed, list) or not claimed or any(not _text(item) for item in claimed)
                or len(set(claimed)) != len(claimed)
                or set(claimed) != direct_membership.get(identity, set())):
            raise ValueError(f'完整覆盖声明须绑定本版全部直属下级且不得重复（{identity}）')
    from . import historical_constraints
    for phase in value['phases']:
        historical_constraints.validate_source(phase, units, sources)
    from . import historical_links
    historical_links.validate(value)
    if 'archive_measurement_figures' in value:
        references = value['archive_measurement_figures']
        measurements = {row['id'] for phase in value['phases'] for row in phase.get('measurements', [])}
        documents = {entry['id'] for entry in value.get('archive_entries', [])}
        reserved = set(value.get('archive_figure_links', {}))
        if not isinstance(references, dict) or not references:
            raise ValueError('阶段数值的原数字条目关联须为非空对象')
        digests = set()
        for identity, reference in references.items():
            _fields(reference, {'figure_digest', 'document_id'}, '阶段数值的原数字条目关联字段非法')
            digest, document = reference['figure_digest'], reference['document_id']
            if (identity not in measurements or identity in reserved or not _identity(document)
                    or document not in documents or not isinstance(digest, str)
                    or not re.fullmatch(r'[a-f0-9]{64}', digest) or digest in digests):
                raise ValueError('阶段数值须关联本版文书与唯一原数字条目')
            digests.add(digest)
    if 'archive_phase_links' in value:
        _archive_phase_links(value['archive_phase_links'], value['phases'], sources)


def validate_definition(value, *, require_complete_child_lists=False):
    _validate_definition_structure(value, require_complete_child_lists=require_complete_child_lists)
    json.dumps(value, ensure_ascii=False, allow_nan=False)
    return True


def catalog():
    path = DATA_ROOT / 'index.json'
    try:
        index = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'profiles': []}
    except (OSError, ValueError) as exc:
        raise ValueError('历史初态索引不可读') from exc
    _fields(index, {'profiles'}, '历史初态索引格式非法')
    if not isinstance(index['profiles'], list):
        raise ValueError('历史初态索引必须为列表')
    battles = adjudication_lib.list_battles()
    profiles, ids = {}, set()
    for row in index['profiles']:
        _fields(row, {'battle', 'id', 'default_version'}, '历史初态索引条目非法')
        if (not isinstance(row['battle'], str) or row['battle'] not in battles
                or row['battle'] in profiles or not _identity(row['id']) or row['id'] in ids
                or not _identity(row['default_version'])):
            raise ValueError('历史初态索引身份、版本重复或非法')
        profiles[row['battle']] = row
        ids.add(row['id'])
    return [{'battle': battle, 'profile_id': profiles.get(battle, {}).get('id'),
             'version': profiles.get(battle, {}).get('default_version'),
             'status': 'profiled' if battle in profiles else 'not_profiled'} for battle in battles]


def version_sort_key(version):
    """Order numeric archive releases by components, retaining legacy identifiers."""
    if re.fullmatch(r'[0-9]+(?:\.[0-9]+)*', version):
        return 1, tuple(map(int, version.split('.'))), version
    return 0, (), version


def versions(battle):
    """Available fact snapshots in version order, independent of the default."""
    row = next((x for x in catalog() if x['battle'] == battle), None)
    if not row or not row['profile_id']:
        return []
    result = []
    for path in sorted((DATA_ROOT / row['profile_id']).glob('*.json'),
                       key=lambda item: version_sort_key(item.stem)):
        if not _identity(path.stem):
            continue
        try:
            record = _definition_from_catalog_row(row, path.stem)
        except ValueError:
            continue
        result.append({'version': record['version'], 'default': record['version'] == row['version'],
                       'coverage': copy.deepcopy(record['coverage'])})
    return result


def definition(battle, version=None):
    row = next((x for x in catalog() if x['battle'] == battle), None)
    if not row or not row['profile_id']:
        raise ValueError('本战役的历史单位初态尚未整理，不能用局部教学编组替代')
    return _definition_from_catalog_row(row, version)


def _definition_from_catalog_row(row, version, *, with_digest=False):
    """Read using a row from this operation's validated catalogue snapshot."""
    version = version or row['version']
    if not _identity(version):
        raise ValueError('历史档案版本非法')
    path = DATA_ROOT / row['profile_id'] / (version + '.json')
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('指定历史初态版本不存在或不可读') from exc
    _validate_definition_structure(value, catalog_battle=row['battle'])
    if value['id'] != row['profile_id'] or value['version'] != version:
        raise ValueError('历史初态文件身份不一致')
    if with_digest:
        # The canonical digest's strict encoder also verifies every nested number.
        return value, digest(value)
    json.dumps(value, ensure_ascii=False, allow_nan=False)
    return value


def _materialize(record, phase_id):
    validate_definition(record)
    phase = next((p for p in record['phases'] if p['id'] == phase_id), None)
    if phase is None:
        raise ValueError('未知历史初始阶段')
    units = {'red_units': [], 'blue_units': []}
    for source in record['units']:
        facts = source['facts']
        present = next((r for r in source['presence'] if r['phase_id'] == phase_id), None)
        point = facts['position']['value']
        point = point if point and point['phase_id'] == phase_id else None
        actual = point if point and point['kind']=='unit_position' else None
        unit = {'historical_unit_id': source['id'], 'name': source['name'],
                'type': '指挥机构' if source['role'] == 'command' else '历史编制（兵种待核）',
                'historical_role': source['role'], 'echelon': source['echelon'],
                'parent_id': source['parent_id'],
                'historical_presence': present['status'] if present else 'unverified',
                'lat': actual['lat'] if actual else None, 'lng': actual['lng'] if actual else None,
                'deployment': copy.deepcopy(facts['position']),
                'personnel': {'current': facts['personnel']['value'], 'committed': None,
                              'casualties': None, 'noncombat_losses': None,
                              'source': '历史初态档案；未载字段为未知'},
                'historical_facts': copy.deepcopy(facts),
                'historical_evidence': copy.deepcopy(source['evidence'])}
        units[source['team'] + '_units'].append(unit)
    return {'current_time': phase['date']['label'], **units, 'engagements': [],
            'historical_initial': {'format': FORMAT, 'profile_id': record['id'],
                                   'version': record['version'], 'definition_hash': digest(record),
                                   'phase_id': phase_id, 'definition': copy.deepcopy(record)},
            'source_note': '历史单位档案；参战名单与阶段到场分别记录。人数、装备和精确位置未载时保持未知；档案覆盖程度见说明。'}


def initial(battle, phase_id=None, *, version=None, purpose='historical', engine='afsim'):
    if purpose not in ('analysis', 'historical', 'synthetic') or engine not in ('narrative', 'afsim'):
        raise ValueError('未知用途或执行引擎')
    record = definition(battle, version)
    return _materialize(record, phase_id or record['phases'][0]['id'])


def validate_snapshot(snapshot):
    """Validate a frozen definition and its selected phase without building a roster."""
    _fields(snapshot, {'format', 'profile_id', 'version', 'definition_hash', 'phase_id', 'definition'},
            '缺少完整的历史初态定义快照')
    value = snapshot['definition']
    validate_definition(value)
    if (snapshot['format'] != FORMAT or digest(value) != snapshot['definition_hash']
            or value['id'] != snapshot['profile_id'] or value['version'] != snapshot['version']):
        raise ValueError('历史初态定义或版本摘要被修改')
    if not any(phase['id'] == snapshot['phase_id'] for phase in value['phases']):
        raise ValueError('未知历史初始阶段')


def restore(snapshot):
    """Materialize a frozen fact snapshot without consulting the live index."""
    validate_snapshot(snapshot)
    return _materialize(snapshot['definition'], snapshot['phase_id'])


def selected_phase(snapshot):
    return next(phase for phase in snapshot['definition']['phases'] if phase['id'] == snapshot['phase_id'])


def require_computable_phase(snapshot):
    if selected_phase(snapshot).get('archive_only'):
        raise ValueError('本阶段为史料附录，不能生成推演配置')


def validate_initial(world):
    if not isinstance(world, dict):
        raise ValueError('历史初态必须为对象')
    record = world.get('historical_initial')
    _fields(record, {'format', 'profile_id', 'version', 'definition_hash', 'phase_id', 'definition'},
            '缺少完整的历史初态定义快照')
    if record['format'] != FORMAT:
        raise ValueError('历史初态快照格式非法')
    expected = restore(record)
    for key in ('current_time', 'red_units', 'blue_units', 'historical_initial'):
        if world.get(key) != expected[key]:
            raise ValueError('共同历史初态被改写：' + key)
    if any(k in world for k in ('mission', 'combined_arms', 'synthetic_configuration')):
        raise ValueError('历史初态不能混入局部教学编组')
    return True


def readiness(world):
    """Report factual coverage, without certifying an unbound process model."""
    validate_initial(world)
    units = world['red_units'] + world['blue_units']
    record = world['historical_initial']['definition']
    located = sum(u['lat'] is not None and u['lng'] is not None for u in units)
    missing = []
    if selected_phase(world['historical_initial']).get('archive_only'):
        missing.append('本阶段为史料附录')
    if not record['coverage']['order_of_battle_complete']:
        missing.append('战斗序列尚未完整')
    if located < len(units) or not record['coverage']['opening_deployment_complete']:
        missing.append('缺少本阶段可核部署')
    if (any(u['personnel']['current'] is None for u in units)
            or not record['coverage']['strength_complete']):
        missing.append('缺少逐单位兵力／装备基数')
    if any(u['historical_presence'] != 'reported_present' for u in units):
        missing.append('参战名单尚未全部绑定阶段到场')
    # This module intentionally has no execution-model binding. A nonempty OOB
    # must not be advertised as a validated AFSIM/DSH combat model.
    missing.append('尚未绑定和验收历史部队过程计算模型')
    return {'roster_count': len(units), 'command_count': sum(u['historical_role'] == 'command' for u in units),
            'located_unit_count': located, 'unknown_position_count': len(units) - located,
            'ready_for_process_simulation': False, 'missing': missing,
            'release_status': 'teaching_internal_only',
            'release_scope': '资料覆盖不足时仅允许参数化教学推演；不宣称完整历史会战复原。',
            'coverage': copy.deepcopy(record['coverage'])}
