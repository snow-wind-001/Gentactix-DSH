"""Compare the fixed figure table, native reads and linked document previews."""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gentactix import historical_initial as initial, history_replay as replay
from .history_reader_receipts import _version_pair


FIGURE_FIELDS = ('id', 'side', 'metric', 'value', 'qualifier', 'scope', 'note', 'evidence_status', 'archive_entry_id')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _read_pages(dispatch, session, *, kind, version, dataset_hash, count, limit):
    args = {'kind': kind, 'limit': limit}
    figures_or_docs, view, pages = [], None, 0
    for _ in range(max(1, (count + limit - 1) // limit)):
        offset = len(figures_or_docs)
        result = dispatch(session, args)
        _require(result.get('ok') is True and result.get('readonly') is True, f'{kind} 原生只读接口失败')
        _require(result.get('dataset_hash') == dataset_hash and result.get('profile_version') == version,
                 f'{kind} 档案版本或摘要不一致')
        page = result.get(kind)
        next_view = result.get('view_version')
        _require(isinstance(next_view, str) and bool(next_view) and (view is None or view == next_view),
                 f'{kind} 分页校验令牌变化')
        view = next_view
        _require(isinstance(page, list) and len(page) == min(limit, count - offset)
                 and all(type(result.get(k)) is int for k in ('offset', 'total', 'unfiltered_total'))
                 and result['offset'] == offset and result['total'] == result['unfiltered_total'] == count,
                 f'{kind} 分页范围、数量或偏移不一致')
        figures_or_docs.extend(page)
        pages += 1
        args = result.get('next_args')
        expected = ({'kind': kind, 'query': '', 'limit': limit, 'offset': len(figures_or_docs), 'view_version': view}
                    if len(figures_or_docs) < count else None)
        _require(args == expected, f'{kind} 分页未完整交付或续页参数不一致')
        if args is None:
            return figures_or_docs, pages
    raise ValueError(f'{kind} 分页未结束')


def _frozen_citations(row):
    locators = row.get('source_locator', {})
    result = []
    for frozen in row.get('sources', []):
        picked = {field: frozen[field] for field in replay.ARCHIVE_CITATION_FIELDS if field in frozen}
        locator = locators.get(picked.get('id'))
        if not picked.get('locator') and isinstance(locator, str) and locator:
            picked['locator'] = locator
        result.append(picked)
    return result


def _figure_metadata(definition):
    bindings = definition.get('archive_measurement_figures', {})
    periods = {}
    for phase in definition['phases']:
        for row in phase.get('measurements', []):
            if row['id'] not in bindings:
                continue
            periods[row['id']] = {'measurement_id': row['id'], 'statistic': row['statistic'],
                                  'phase': {'id': phase['id'], 'label': phase['label'],
                                            'date_label': phase['date']['label']}, 'period': row['date']}
    return periods


def verify_archive_figures(snapshot, dispatch, *, limit=8):
    """Require every served field to match its frozen value or linked declaration."""
    pack, pin = snapshot['pack'], snapshot['initial']
    figures = pack['figures']
    world = replay.frame_pinned(snapshot, 0)
    session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world,
               'history_source_only': True, 'use_rag': False}
    before_digest = initial.digest(session)
    digest = replay._pinned_dataset_hash(pack, pin)
    _require(world['history_replay']['dataset_hash'] == digest and world['history_replay']['figures'] == figures,
             '回放首页数字表与封存不一致')
    _require(not world['engagements'] and all(unit['personnel']['current'] is None
             for team in ('red_units', 'blue_units') for unit in world[team]), '只读数字被写成当前人员或损失')
    documents = {number: row['archive_entry_id'] for number, row in enumerate(pack['events'], 1)
                 if row.get('archive_entry_id')}
    verify = {'version': pin['version'], 'dataset_hash': digest, 'limit': limit}
    queried, figure_pages = _read_pages(dispatch, session, kind='figures', count=len(figures), **verify)
    served_docs, document_pages = _read_pages(dispatch, session, kind='documents', count=len(documents), **verify)
    _require(initial.digest(session) == before_digest, '只读数字或文书检索改变了会话')
    _require([(doc.get('entry_number'), doc.get('id')) for doc in served_docs] == list(documents.items()),
             '文书序号或身份与封存不一致')
    linked, periods_by_id = defaultdict(list), {}
    metadata = _figure_metadata(pin['definition'])
    counts = Counter(figures=len(figures), figure_pages=figure_pages, document_pages=document_pages,
                     linked_figures=0, measurement_periods=0, documents_with_figures=0,
                     missing_value=0, explicit_zero=0, numeric_missing_locator=0)
    for number, (frozen, row) in enumerate(zip(figures, queried), 1):
        expected = {key: frozen[key] for key in FIGURE_FIELDS if key in frozen}
        _require(type(row.get('entry_number')) is int and row['entry_number'] == number, '数字序号或顺序不一致')
        check = {key: row[key] for key in FIGURE_FIELDS if key in row}
        _require(check.get('archive_entry_id') == expected.get('archive_entry_id'), '数字文书关联与封存不一致')
        _require(initial.digest(check) == initial.digest(expected), '数值、限定词或统计范围与封存不一致')
        sources = _frozen_citations(frozen)
        _require(initial.digest(row.get('sources')) == initial.digest(sources), '数字出处或定位与封存不一致')
        value = row.get('value')
        counts['missing_value'] += int(value is None)
        counts['explicit_zero'] += int(value == 0)
        counts['numeric_missing_locator'] += int(value is not None and
                                                  (not sources or any(not ref.get('locator') for ref in sources)))
        identity = frozen.get('id')
        if identity in metadata:
            period = row.get('measurement_period')
            _require(isinstance(period, dict) and all(period.get(k) == v for k, v in metadata[identity].items()),
                     '数字统计期间与本版阶段数值登记不一致')
            periods_by_id[identity] = period
        else:
            _require('measurement_period' not in row, '没有阶段登记的数字不得借用统计期间')
        if doc := frozen.get('archive_entry_id'):
            linked[doc].append({'figure_id': identity, 'entry_number': number, 'metric': frozen['metric']})

    for doc in served_docs:
        refs = linked.get(doc['id'], ())
        if not refs:
            _require(not {'related_figures', 'related_figure_count', 'measurement_periods'} & doc.keys(),
                     '未登记文书不应返回关联数字或统计期间')
            continue
        # Pagination counts documents. Every statistic (and its filing period)
        # attached to a served document stays visible even on a one-document
        # page; truncating linked metadata would hide sourced evidence.
        _require(doc.get('related_figures') == refs and type(doc.get('related_figure_count')) is int
                 and doc['related_figure_count'] == len(refs), '文书关联数字、顺序或总数不一致')
        preview = replay.preview_pinned(snapshot, doc['entry_number'] - 1)
        _require(preview['replay']['event']['archive_entry_id'] == doc['id']
                 and preview['replay']['figures'] == figures and preview['replay']['dataset_hash'] == digest,
                 '文书预览数字与封存不一致')
        full_periods = [periods_by_id[ref['figure_id']] for ref in refs if ref['figure_id'] in periods_by_id]
        _require(preview.get('measurement_periods') == (full_periods or None)
                 and doc.get('measurement_periods') == (full_periods or None), '文书预览与检索的统计期间不一致')
        counts['linked_figures'] += len(refs)
        counts['documents_with_figures'] += 1
        counts['measurement_periods'] += len(full_periods)
    _require(set(linked) <= set(documents.values()), '关联数字指向没有封存的文书')
    return {'battle': pack['battle'], 'version': pin['version'], 'source_hash': digest, 'counts': dict(counts)}


def audit_all(dispatch, *, limit=8):
    totals, rows = Counter(), []
    registry = replay._read_frozen_registry()['profiles']
    catalog = [row for row in initial.catalog() if row['status'] == 'profiled']
    _require({row['profile_id'] for row in catalog} == set(registry), '全目录封存档案范围不一致')
    for row in catalog:
        battle, profile = row['battle'], row['profile_id']
        try:
            version, _ = _version_pair(profile, registry[profile])
            result = verify_archive_figures(replay.pin(battle, version=version), dispatch, limit=limit)
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'{battle}: {exc}') from exc
        totals.update(result['counts'])
        rows.append(result)
    return {'scope': 'fixed_archive_figures_only', 'archives': len(rows), 'totals': dict(totals), 'records': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--page-size', type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix='gentactix-archive-figures-') as workdir:
            directories = {f'GENTACTIX_{key}': str(Path(workdir) / key.lower()) for key in
                           ('SESSION_DIR', 'TRACE_DIR', 'ROLE_INDEX', 'LLM_CONFIG', 'VAULT_KEY_FILE', 'DSH_HOME', 'DSH_WORKSPACE')}
            with patch.dict(os.environ, directories):
                from backend import afsim_history, main as backend, session_store
                with (patch.object(backend.harness_engine, 'ask_xuanji', side_effect=AssertionError('模型调用')),
                      patch.object(afsim_history, 'execute', side_effect=AssertionError('仿真调用')),
                      patch.object(session_store, 'save', side_effect=AssertionError('写入会话')),
                      patch.object(replay, 'dataset', side_effect=AssertionError('读取未封存编辑资料'))):
                    report = audit_all(lambda session, options: backend._native_tool_dispatch(
                        {'session': session}, {'tool': 'retrieve_history', 'args': options}), limit=args.page_size)
    except (OSError, ValueError, TypeError, KeyError, AssertionError) as exc:
        print(f'档案数字验收未通过：{exc}', file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
