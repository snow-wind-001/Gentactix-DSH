"""Exercise the sealed-source reader across the historical catalog without either engine."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def reader_source_digest(root=ROOT):
    """Fingerprint local Python sources and editorial registries used for reader QA."""
    files = [path for folder in ('backend', 'gentactix') for path in (root / folder).rglob('*.py')]
    files.extend(root / name for name in (
        'tools/qa/history_source_replay_audit.py', 'tools/qa/history_archive_cold_read.py',
        'data/history_replay/independent_source_reviews.json', 'data/history_replay/parent_source_reviews.json',
        'data/history_replay/phase_date_scope_reviews.json'))
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.relative_to(root).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _restore_frame(client, identity, address, world, timeline, checkpoint, *, cold_process=False, peer_source_hash=None):
    from backend import main, session_store

    previous_hash = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    main._SESSIONS.pop(identity)
    restored, errors = session_store.load_all()
    assert not errors and identity in restored, errors
    main._SESSIONS[identity] = restored[identity]
    read = client.get(address)
    assert read.is_success
    restored_snapshot = read.json()
    assert restored_snapshot['war_state'] == world
    assert restored_snapshot['history_timeline'] == timeline
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == previous_hash
    if cold_process:
        from tools.qa.history_archive_cold_read import cold_projection, probe_cold_process

        frame = world['history_replay']
        preview = client.get(address + f'/history-events/{frame["cursor"]}',
                             params={'dataset_hash': frame['dataset_hash']})
        assert preview.is_success, preview.text[:500]
        assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == previous_hash
        return probe_cold_process(checkpoint, cold_projection(restored_snapshot, preview.json()), peer_source_hash)


def _list_native_documents(session, source_hash, version, events):
    from backend import main

    expected = [(cursor + 1, event['archive_entry_id']) for cursor, event in enumerate(events)
                if event.get('archive_entry_id')]
    args, documents, view, pages = {'kind': 'documents', 'limit': 8}, [], None, 0
    while args:
        result = main._native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})
        assert result['ok'] and result['readonly'], 'native document lookup failed'
        assert result['profile_version'] == version and result['dataset_hash'] == source_hash, 'native document version drift'
        assert result['total'] == result['unfiltered_total'] == len(expected), 'native document total'
        assert result['offset'] == len(documents), 'native document page offset'
        view = view or result['view_version']
        assert result['view_version'] == view, 'native document pagination view drift'
        documents.extend(result['documents'])
        pages += 1
        assert pages <= max(1, (len(expected) + 7) // 8), 'native document pagination did not terminate'
        args = result['next_args']
        if args:
            assert args['view_version'] == view and args['offset'] == len(documents), 'native document continuation'
    assert [(row['entry_number'], row['id']) for row in documents] == expected, 'native document order or identity'
    return {row['entry_number'] - 1: row for row in documents}, pages


def _compare_native_document(native, detail):
    """Check both read projections, including absent rather than assumed fields."""
    from gentactix import history_replay

    record, timeline = detail['replay'], detail['timeline']
    event = record['event']
    wanted = {'id': event['archive_entry_id'], 'entry_number': record['cursor'] + 1,
              **{field: event[field] for field in ('date_label', 'precision', 'event')},
              'sources': history_replay._archive_citations(event)}
    for field in ('document_reported_dates', 'document_places', 'related_documents', 'related_context'):
        wanted[field] = record.get(field)
    for field in ('document_phase_dates', 'document_reference_phases'):
        wanted[field] = timeline.get(field)
    for field, expected in wanted.items():
        assert native.get(field) == expected, f"native document {native['id']} differs from reader: {field}"


def _check_peer_preview(client, address, checkpoint, source_hash, peer_source_hash, first_event):
    assert peer_source_hash and peer_source_hash != source_hash, '不同档案版本需要不同的封存摘要'
    before = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    path = address + '/history-events/0'
    rejected = client.get(path, params={'dataset_hash': peer_source_hash})
    assert rejected.status_code == 409, rejected.text[:800]
    detail = rejected.json().get('detail')
    assert isinstance(detail, str) and '史料版本已变化' in detail, rejected.text[:800]
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == before, '错版请求修改了检查点'
    accepted = client.get(path, params={'dataset_hash': source_hash})
    assert accepted.is_success, accepted.text[:800]
    record = accepted.json()
    replay = record['replay']
    assert record['readonly'] is True and record['committed_cursor'] == replay['cursor'] == 0
    assert replay['dataset_hash'] == source_hash and replay['event'] == first_event
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == before, '正确版本的只读请求修改了检查点'
    return {'other_version_preview_rejected': True, 'correct_version_preview_accepted': True,
            'checkpoint_unchanged': True}


def verify_case(client, battle, version, sealed, *, peer_source_hash=None,
                verify_document_dates=False, verify_documents=False, peer_only=False, cold_process=False):
    from backend import main, session_store
    from gentactix import history_replay

    created = client.post('/api/sessions', json={
        'scenario': battle, 'battle': battle, 'product_mode': 'analysis',
        'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': version,
    })
    if not created.is_success:
        raise AssertionError(f'create {created.status_code}: {created.text[:800]}')
    identity = created.json()['session_id']
    address = '/api/sessions/' + identity
    try:
        frozen = main._SESSIONS[identity]['source_replay_snapshot']
        assert frozen == sealed, '会话来源与封存包不同'
        events = sealed['pack']['events']
        first = client.post(address + '/init')
        checkpoint = session_store.directory() / (identity + '.json')
        source_hash = history_replay._pinned_dataset_hash(sealed['pack'], sealed['initial'])
        if peer_source_hash is not None or peer_only:
            assert first.is_success, first.text
            peer_check = _check_peer_preview(client, address, checkpoint, source_hash, peer_source_hash, events[0])
            if peer_only:
                return {**peer_check, 'source_hash': source_hash, 'other_source_hash': peer_source_hash,
                        'pack_hash': sealed['pack']['dataset_hash']}
        previews_by_cursor = {}
        opening_timeline = None
        date_events = []
        native_documents, document_pages = {}, 0
        verified_documents = []
        process_restores = []

        def restore(world, timeline):
            row = _restore_frame(client, identity, address, world, timeline, checkpoint,
                                 cold_process=cold_process, peer_source_hash=peer_source_hash)
            if cold_process:
                process_restores.append(row)

        for index, event in enumerate(events):
            response = first if index == 0 else client.post(address + '/next', json={'expected_turn': index - 1})
            if not response.is_success:
                raise AssertionError(f'frame {index} returned {response.status_code}: {response.text[:800]}')
            snapshot = response.json()
            world = snapshot['war_state']
            replay = world['history_replay']
            timeline = snapshot['history_timeline']
            assert snapshot['settings']['history_source_only'] and snapshot['turn_count'] == index, index
            assert replay['cursor'] == index and replay['total'] == len(events), index
            assert replay['event'] == event and replay['dataset_hash'] == source_hash, index
            assert world['current_time'] == event['date_label'] and event['sources'], index
            assert world['historical_initial']['version'] == version, index
            assert 'afsim' not in world and not world['engagements'], index
            if verify_documents and index == 0:
                before = checkpoint.read_bytes()
                native_documents, document_pages = _list_native_documents(
                    main._SESSIONS[identity], source_hash, version, events)
                assert checkpoint.read_bytes() == before, 'native document lookup wrote checkpoint'
            if index:
                assert previews_by_cursor.pop(index) == timeline, ('committed timeline differs from preview', index)
            else:
                opening_timeline = timeline
            if verify_document_dates and (comparisons := timeline.get('related_document_dates')):
                saved_bytes = checkpoint.read_bytes()
                operation_id = replay['source_operation']['id']
                receipt = main._native_tool_dispatch({'session': main._SESSIONS[identity]}, {
                    'tool': 'retrieve_history', 'args': {'kind': 'events', 'query': operation_id, 'limit': 8},
                })
                assert receipt['ok'] and receipt['dataset_hash'] == source_hash, index
                matching, = [row for row in receipt['events'] if row.get('source_operation_id') == operation_id]
                assert matching['entry_number'] == index + 1, index
                assert matching['related_document_dates'] == comparisons, index
                assert 'related_document_dates' not in replay, ('comparison persisted in frame', index)
                assert checkpoint.read_bytes() == saved_bytes, ('native read wrote checkpoint', index)
                date_events.append({
                    'operation_id': operation_id, 'entry_number': index + 1, 'comparisons': comparisons,
                })
            for team in ('red_units', 'blue_units'):
                assert all(unit['lat'] is None and unit['lng'] is None and unit['personnel']['current'] is None
                           for unit in world[team]), index
            preview_cursor = (index + 1) % len(events)
            saved = checkpoint.stat()
            preview = client.get(address + f'/history-events/{preview_cursor}', params={'dataset_hash': source_hash})
            assert preview.is_success, (index, preview.status_code)
            detail = preview.json()
            assert detail['readonly'] and detail['committed_cursor'] == index, index
            assert detail['replay']['cursor'] == preview_cursor, index
            assert detail['replay']['event'] == events[preview_cursor], index
            assert detail['replay']['dataset_hash'] == source_hash, index
            if verify_documents and events[preview_cursor].get('archive_entry_id'):
                native = native_documents.pop(preview_cursor)
                _compare_native_document(native, detail)
                verified_documents.append(native['id'])
            previews_by_cursor[preview_cursor] = detail['timeline']
            after = checkpoint.stat()
            assert (saved.st_mtime_ns, saved.st_size) == (after.st_mtime_ns, after.st_size), index
            if len(events) > 2 and index == len(events) // 2:
                restore(world, timeline)
        assert previews_by_cursor == {0: opening_timeline}, 'opening timeline differs from terminal preview'
        if verify_documents:
            assert not native_documents, 'some native documents were not previewed'
        assert replay['status'] == 'completed'
        terminal_checkpoint = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
        assert client.post(address + '/next', json={'expected_turn': len(events) - 1}).status_code == 409
        assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == terminal_checkpoint
        restore(world, timeline)
        return {'frames': len(events), 'previews': len(events), 'source_hash': source_hash,
                'pack_hash': sealed['pack']['dataset_hash'],
                'midpoint_restore': len(events) > 2, 'terminal_restore': True,
                'other_version_preview_rejected': peer_source_hash is not None,
                'other_source_hash': peer_source_hash,
                **({'document_date_events': date_events} if verify_document_dates else {}),
                **({'native_document_pages': document_pages, 'native_documents_verified': verified_documents}
                   if verify_documents else {}),
                **({'process_restores': process_restores} if cold_process else {}),
                'checkpoint_format': json.loads(checkpoint.read_bytes())['format'],
                'checkpoint_bytes': checkpoint.stat().st_size}
    finally:
        main._SESSIONS.pop(identity, None)


def verify_catalog(rows, output, *, with_previous=False, verify_document_dates=False,
                   verify_documents=False, guard_previous=False, peer_only=False, cold_process=False):
    from backend import afsim_history, main as backend
    from fastapi.testclient import TestClient
    from gentactix import historical_initial, history_replay

    source_digest = reader_source_digest()
    results = []
    registry = history_replay._read_frozen_registry()
    cases = []
    for row in rows:
        battle = row['battle']
        versions = {item['version'] for item in historical_initial.versions(battle)}
        versions.update(registry['profiles'].get(row['profile_id'], {}))
        if peer_only:
            # A damaged new definition can disappear from reader discovery. Do not
            # count the next readable edition as the catalogue's current edition.
            versions.update(path.stem for path in (historical_initial.DATA_ROOT / row['profile_id']).glob('*.json'))
        ordered = sorted(versions, key=historical_initial.version_sort_key, reverse=True)
        if with_previous and len(ordered) > 1:
            latest, previous = ordered[:2]
            cases.extend(((battle, latest, previous), (battle, previous, latest)))
        else:
            cases.append((battle, ordered[0] if ordered else None,
                          ordered[1] if (guard_previous or peer_only) and len(ordered) > 1 else None))

    with (TestClient(backend.app) as client,
          patch.object(backend.harness_engine, 'ask_xuanji', side_effect=AssertionError('DSH called')) as dsh,
          patch.object(afsim_history, 'execute', side_effect=AssertionError('AFSIM called')) as afsim,
          patch.object(history_replay, 'dataset', side_effect=AssertionError('editable source read')) as editorial,
          patch.object(history_replay.anchors, 'collect_available_nodes',
                       side_effect=AssertionError('current anchor catalog read')) as anchors):
        for battle, version, peer_version in cases:
            start = time.monotonic()
            result = {'battle': battle, 'version': version, 'other_version': peer_version}
            with TemporaryDirectory(prefix='case-', dir=output) as temporary:
                local = Path(temporary)
                with patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': str(local / 'sessions'),
                                             'GENTACTIX_TRACE_DIR': str(local / 'traces')}):
                    try:
                        if version is None:
                            raise ValueError('战役没有可用的历史档案版本')
                        initial = historical_initial.initial(battle, version=version)['historical_initial']
                        sealed = history_replay._frozen_pack(battle, initial, registry)
                        if sealed is None:
                            raise ValueError('所选版本尚未登记封存来源包')
                        peer_source_hash = None
                        if peer_version is not None:
                            peer_snapshot = history_replay.pin(battle, version=peer_version)
                            peer_source_hash = history_replay._pinned_dataset_hash(
                                peer_snapshot['pack'], peer_snapshot['initial'])
                        result.update(**verify_case(client, battle, version, {'pack': sealed, 'initial': initial},
                                                    peer_source_hash=peer_source_hash,
                                                    verify_document_dates=verify_document_dates,
                                                    verify_documents=verify_documents, peer_only=peer_only,
                                                    cold_process=cold_process), passed=True)
                        if peer_only:
                            result['other_pack_hash'] = peer_snapshot['pack']['dataset_hash']
                    except (AssertionError, KeyError, ValueError) as exc:
                        result.update(passed=False, error=f'{type(exc).__name__}: {exc}')
            result['elapsed_seconds'] = round(time.monotonic() - start, 3)
            results.append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)
            if reader_source_digest() != source_digest:
                raise RuntimeError('阅读器源文件在测试期间变化，本批结果不能复用')
            evidence = {'reader_source_sha256': source_digest, 'scope': 'sealed_history_peer_preview_only' if peer_only else 'sealed_history_reader_only',
                        'battles': results, 'expected_battles': len(rows), 'expected_editions': len(cases),
                        'dsh_calls': dsh.call_count,
                        'afsim_calls': afsim.call_count, 'editable_source_calls': editorial.call_count,
                        'current_anchor_calls': anchors.call_count}
            report_path = output / ('peer-results.json' if peer_only else 'results.json')
            pending = report_path.with_suffix('.tmp')
            pending.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
            pending.replace(report_path)
        dsh.assert_not_called()
        afsim.assert_not_called()
        editorial.assert_not_called()
        anchors.assert_not_called()
    return int(any(not row['passed'] for row in results))


def main():
    from gentactix import historical_initial

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--battle', help='Run only battles whose catalog names contain this text')
    parser.add_argument('--with-previous', action='store_true',
                        help='Also audit the previous version and reject previews with the other version hash')
    parser.add_argument('--guard-previous', action='store_true',
                        help='In latest-only runs, reject previews carrying the previous version hash')
    parser.add_argument('--peer-only', action='store_true',
                        help='Probe first-frame preview isolation only; write peer-results.json')
    parser.add_argument('--cold-process', action='store_true',
                        help='Also read copies of the midpoint and final checkpoints in fresh backend processes')
    parser.add_argument('--verify-document-dates', action='store_true',
                        help='Compare event document date checks with Native retrieval without invoking a model')
    parser.add_argument('--verify-documents', action='store_true',
                        help='Compare every paged Native document with its archived reader preview')
    parser.add_argument('--output', type=Path, default=ROOT / '.cache/qa/history-source-replay' / str(time.time_ns()))
    args = parser.parse_args()
    if args.peer_only and (args.with_previous or args.guard_previous or args.verify_documents or args.cold_process
                           or args.verify_document_dates):
        parser.error('--peer-only cannot be combined with full-replay checks')
    rows = [row for row in historical_initial.catalog() if not args.battle or args.battle in row['battle']]
    if not rows:
        parser.error('No matching battles')
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='runtime-', dir=args.output) as temporary:
        root = Path(temporary)
        paths = {
            'SESSION_DIR': 'sessions', 'TRACE_DIR': 'traces', 'ROLE_INDEX': 'roles.json',
            'LLM_CONFIG': 'llm.enc', 'VAULT_KEY_FILE': 'vault.key', 'DSH_HOME': 'dsh-home',
            'DSH_WORKSPACE': 'workspace',
        }
        with patch.dict(os.environ, {'GENTACTIX_' + key: str(root / path) for key, path in paths.items()}):
            return verify_catalog(rows, args.output, with_previous=args.with_previous,
                                  verify_document_dates=args.verify_document_dates,
                                  verify_documents=args.verify_documents, guard_previous=args.guard_previous,
                                  peer_only=args.peer_only, cold_process=args.cold_process)


if __name__ == '__main__':
    raise SystemExit(main())
