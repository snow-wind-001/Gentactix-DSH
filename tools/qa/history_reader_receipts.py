"""Verify full-catalogue source-reader coverage from completed read-only runs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from backend.checkpoint_codec import ARCHIVE_V3, V1, V2
from gentactix import historical_initial, history_replay
from . import history_process_audit


def _require(valid, message):
    if not valid:
        raise ValueError(message)


def _strict_int(value, expected):
    return type(value) is int and value == expected


def _index(rows, field, label):
    _require(isinstance(rows, list), f'{label}缺少记录列表')
    result = {}
    for row in rows:
        identity = row.get(field) if isinstance(row, dict) else None
        _require(isinstance(identity, str) and identity and identity not in result, f'{label}身份缺载或重复')
        result[identity] = row
    return result


def _version_pair(profile, sealed):
    # UI discovery skips unreadable definitions. QA must not accidentally
    # bless a previous edition because a newer one was hidden by that filter.
    files = {path.stem for path in (historical_initial.DATA_ROOT / profile).glob('*.json')}
    pair = sorted(files | sealed.keys(), key=historical_initial.version_sort_key, reverse=True)[:2]
    _require(bool(pair) and all(version in files and version in sealed for version in pair),
             f'{profile} 最新版或对照版未封存或缺少定义')
    return pair[0], pair[1] if len(pair) > 1 else None


def sealed_inventory():
    """Independently produce the expected addresses from registered editions."""
    audit = history_process_audit.audit()
    catalogue = historical_initial.catalog()
    _require({row['battle'] for row in audit} == {row['battle'] for row in catalogue if row['status'] == 'profiled'},
             '史料审计范围与已登记档案范围不同')
    versions = history_replay._read_frozen_registry()['profiles']
    dates = {row['battle']: {} for row in audit}
    for row in history_process_audit.event_document_review_rows(audit):
        if comparisons := row['document_comparisons']:
            dates[row['battle']][row['operation_id']] = {
                'operation_id': row['operation_id'], 'entry_number': row['entry_number'],
                'comparisons': [{'document_id': related['document_id'],
                                 'cursor': related['document_entry_number'] - 1,
                                 'items': related['reported_date_checks']} for related in comparisons],
            }

    profiles = {row['battle']: row['profile_id'] for row in catalogue if row['status'] == 'profiled'}
    inventory = {}
    for row in audit:
        battle, archive = row['battle'], row['event_association']
        profile = profiles[battle]
        version, prior_version = _version_pair(profile, versions.get(profile, {}))
        snapshot = history_replay.pin(battle, version=version)
        peer = history_replay.pin(battle, version=prior_version) if prior_version is not None else None
        _require(archive['latest_source_version'] == version and archive['pin_error'] is None
                 and archive['event_dataset_hash'] == snapshot['pack']['dataset_hash']
                 and archive['source_event_count'] == len(snapshot['pack']['events']),
                 f'{battle} 封存和独立史料审计的范围不一致')
        inventory[battle] = {'version': version, 'prior_version': prior_version,
            'source_hash': history_replay._pinned_dataset_hash(snapshot['pack'], snapshot['initial']),
            'prior_source_hash': (history_replay._pinned_dataset_hash(peer['pack'], peer['initial'])
                                  if peer is not None else None),
            'prior_pack_hash': peer['pack']['dataset_hash'] if peer is not None else None,
            'pack_hash': archive['event_dataset_hash'], 'frames': archive['source_event_count'],
            'document_ids': [doc['archive_entry_id'] for doc in archive['archive_documents']],
            'dates': dates[battle],
            'older_versions': tuple(v for v in versions[profile] if
                                    historical_initial.version_sort_key(v) < historical_initial.version_sort_key(version))}
    return inventory


def _batch_records(evidence, *, peer_only=False):
    _require(isinstance(evidence, dict), '回执缺载')
    scope = evidence.get('scope', 'sealed_history_reader_only')
    if peer_only:
        _require(scope == 'sealed_history_peer_preview_only', '回执范围不是首帧版本隔离')
    else:
        _require(scope == 'sealed_history_reader_only', '回执范围不是完整回放')
    records = _index(evidence.get('battles'), 'battle', '回放回执')
    _require(bool(records) and all(_strict_int(evidence.get(k), len(records))
             for k in ('expected_battles', 'expected_editions')), '回执未完成，记录数量与批次声明不符')
    for key in ('dsh_calls', 'afsim_calls', 'editable_source_calls', 'current_anchor_calls'):
        _require(_strict_int(evidence.get(key), 0), f'回执没有证明 {key} 调用数为零')
    return records


def _verify_row(battle, row, scope):
    _require(row.get('passed') is True, f'{battle} 回放未通过')
    _require(row.get('version') == scope['version'] and row.get('other_version') == scope['prior_version'],
             f'{battle} 回执版本不是当前封存版及其对照版')
    _require(all(row.get(key) == scope[key] for key in ('source_hash', 'pack_hash')), f'{battle} 封存摘要不符')
    frames = scope['frames']
    _require(all(_strict_int(row.get(field), frames) for field in ('frames', 'previews')), f'{battle} 回放或预览帧数欠缺')
    _require(row.get('terminal_restore') is True and row.get('midpoint_restore') is (frames > 2),
             f'{battle} 缺少该档案应有的恢复结果')
    wrong_version = scope['prior_version'] is not None
    _require(row.get('other_version_preview_rejected') is wrong_version, f'{battle} 错版拒收结果不符')
    peer_check = 'not_applicable'
    if 'other_source_hash' in row:
        digest = scope['prior_source_hash']
        _require((isinstance(digest, str) and digest and digest != scope['source_hash']
                  if wrong_version else digest is None) and row['other_source_hash'] == digest,
                 f'{battle} 错版拒收所用对照档案摘要不符')
        if wrong_version:
            peer_check = 'exact_prior_digest'
    elif wrong_version:
        peer_check = 'legacy_version_only'
    checkpoint_format, checkpoint_bytes = row.get('checkpoint_format'), row.get('checkpoint_bytes')
    _require(checkpoint_format in (V1, V2, ARCHIVE_V3) and type(checkpoint_bytes) is int and checkpoint_bytes > 0,
             f'{battle} 缺少受支持的检查点格式或有效文件大小')
    docs = row.get('native_documents_verified')
    _require(isinstance(docs, list) and all(isinstance(doc, str) for doc in docs)
             and Counter(docs) == Counter(scope['document_ids']), f'{battle} 文书对照身份缺漏或重复')
    pages = max(1, (len(docs) + 7) // 8)
    _require(_strict_int(row.get('native_document_pages'), pages), f'{battle} 原生文书分页数不符')
    dates = _index(row.get('document_date_events'), 'operation_id', f'{battle} 日期对照')
    _require(historical_initial.digest(dates) == historical_initial.digest(scope['dates']),
             f'{battle} 日期回执与独立导出的事件和文书对应关系不符')
    counts = {'archives': 1, 'frames': frames, 'previews': frames, 'restores': 1 + int(frames > 2),
              'wrong_version_rejections': int(wrong_version), 'documents': len(docs),
              'document_pages': pages, 'date_event_checks': len(dates)}
    verification = {'peer_check': peer_check, 'checkpoint_format': checkpoint_format,
                    'checkpoint_bytes': checkpoint_bytes}
    if peer_check == 'exact_prior_digest':
        verification['other_source_hash'] = row['other_source_hash']
    return counts, verification


def _coverage_report(expected, counts_by_archive):
    per_archive, totals, peer_checks = [], Counter(), Counter()
    for battle, scope in expected.items():
        counts, verification = counts_by_archive[battle]
        per_archive.append({'battle': battle, 'version': scope['version'], 'source_hash': scope['source_hash'],
                            'pack_hash': scope['pack_hash'], **counts, 'verification': verification})
        totals.update(counts)
        peer_checks[verification['peer_check']] += 1
    return {'scope': 'sealed_history_reader_only', 'totals': dict(totals), 'peer_checks': dict(peer_checks),
            'archives': per_archive}


def verify_complete_receipts(evidence, expected):
    """Check report coverage and lineage, not the truth of historical claims."""
    _require(bool(expected), '预期档案范围缺载')
    records = _batch_records(evidence)
    _require(len(records) == len(expected), '回执数量不等于全目录最新版数量')
    _require(records.keys() == expected.keys(), '回执档案范围与当前目录不一致')
    return _coverage_report(expected, {b: _verify_row(b, records[b], scope) for b, scope in expected.items()})


def _verify_cold_row(battle, record, scope, verification):
    from .history_archive_cold_read import validate_cold_receipt

    frames = scope['frames']
    _require(frames > 0, f'{battle} 独立进程复验没有可读取的档案帧')
    if scope['prior_version'] is not None:
        _require(verification['peer_check'] == 'exact_prior_digest',
                 f'{battle} 独立进程复验缺少精确错版摘要')
    cursors = [frames // 2, frames - 1] if frames > 2 else [frames - 1]
    proofs = record.get('process_restores')
    _require(isinstance(proofs, list) and len(proofs) == len(cursors),
             f'{battle} 独立进程读回数量与中点、末帧要求不符')
    for cursor, proof in zip(cursors, proofs):
        reading = proof.get('reading') if isinstance(proof, dict) else None
        keys = ('reading_digest', 'preview_digest')
        _require(isinstance(reading, dict) and all(isinstance(reading.get(k), str)
                 and re.fullmatch(r'[a-f0-9]{64}', reading[k]) for k in keys),
                 f'{battle} 独立进程的阅读或预览摘要缺失')
        wanted = {'version': scope['version'], 'source_hash': scope['source_hash'], 'cursor': cursor,
                  **{k: reading[k] for k in keys}}
        _require(type(reading.get('cursor')) is int, f'{battle} 独立进程读回位置无效')
        try:
            # The producer also verifies that the child is not its parent.
            validate_cold_receipt(proof, wanted, None, scope['prior_source_hash'])
        except AssertionError as exc:
            raise ValueError(f'{battle} 独立进程读回未通过：{exc}') from exc
    return proofs


def _collect_processes(battle, proofs, seen):
    for proof in proofs:
        pid = proof['pid']
        _require(pid not in seen, f'{battle} 独立进程标识重复')
        seen.add(pid)


def _with_cold_process_report(report, by_battle):
    processes, midpoints, terminals = set(), 0, 0
    for row in report['archives']:
        battle = row['battle']
        proofs = by_battle[battle]
        _collect_processes(battle, proofs, processes)
        row['process_restores'] = proofs
        midpoints += int(len(proofs) == 2)
        terminals += 1
    report['cold_process_checks'] = {'archives': len(by_battle), 'distinct_processes': len(processes),
                                     'midpoints': midpoints, 'terminal_frames': terminals}
    return report


def verify_cold_process_receipts(evidence, expected):
    """Check independent-process records, separately from in-process disk reloads."""
    report = verify_complete_receipts(evidence, expected)
    records = _batch_records(evidence)
    proofs = {}
    for row in report['archives']:
        battle = row['battle']
        proofs[battle] = _verify_cold_row(battle, records[battle], expected[battle], row['verification'])
    return _with_cold_process_report(report, proofs)


def verify_peer_previews(evidence, expected):
    """Verify first-frame guards independently without upgrading replay coverage."""
    _require(bool(expected), '预期档案范围缺载')
    records = _batch_records(evidence, peer_only=True)
    _require(records.keys() == expected.keys(), '首帧版本隔离回执范围与当前目录不一致')
    same_pack = 0
    bindings = (('version', 'version'), ('other_version', 'prior_version'),
                ('source_hash', 'source_hash'), ('other_source_hash', 'prior_source_hash'),
                ('pack_hash', 'pack_hash'), ('other_pack_hash', 'prior_pack_hash'))
    for battle, current in expected.items():
        row = records[battle]
        _require(all(isinstance(current[target], str) and current[target] and row.get(field) == current[target]
                     for field, target in bindings), f'{battle} 首帧版本或摘要不符')
        _require(current['source_hash'] != current['prior_source_hash'], f'{battle} 版本摘要未区分')
        flags = ('passed', 'other_version_preview_rejected', 'correct_version_preview_accepted',
                 'checkpoint_unchanged')
        _require(all(row.get(k) is True for k in flags), f'{battle} 未证明错版拒收、正确预览及检查点不变')
        same_pack += current['pack_hash'] == current['prior_pack_hash']
    return {'scope': 'sealed_history_peer_preview_only', 'verified_archives': len(records),
            'same_pack_distinct_editions': same_pack, 'different_pack_pairs': len(records) - same_pack,
            'archives': [records[battle] for battle in expected]}


def verify_latest_batches(batches, expected, *, cold_process=False):
    """Reuse only fully checked current rows from completed latest-only batches."""
    _require(bool(expected) and bool(batches), '回执批次或预期档案范围缺载')
    verified, origins, cold = {}, {}, {}
    stale_count = overlap_count = 0
    for batch_number, evidence in enumerate(batches, 1):
        batch_processes = set()
        try:
            for battle, row in _batch_records(evidence).items():
                _require(battle in expected, f'{battle} 回执档案不在当前目录范围')
                _require(row.get('passed') is True, f'{battle} 回放未通过')
                scope = expected[battle]
                if row.get('version') != scope['version']:
                    _require(row.get('version') in scope.get('older_versions', ()), f'{battle} 回执版本未登记')
                    stale_count += 1
                    continue
                # Validate every current row, even when another batch already has good evidence.
                result = _verify_row(battle, row, scope)
                if cold_process:
                    proofs = _verify_cold_row(battle, row, scope, result[1])
                    _collect_processes(battle, proofs, batch_processes)
                existing = verified.get(battle)
                overlap_count += int(existing is not None)
                if (existing is not None and existing[1]['peer_check'] == 'exact_prior_digest'
                        and result[1]['peer_check'] == 'legacy_version_only'):
                    continue
                verified[battle], origins[battle] = result, batch_number
                if cold_process:
                    cold[battle] = proofs
        except ValueError as exc:
            raise ValueError(f'第 {batch_number} 批 {exc}') from exc
    missing = [f'{battle} ({scope["version"]})' for battle, scope in expected.items() if battle not in verified]
    _require(not missing, '缺少当前版回执：' + '、'.join(missing))
    report = _coverage_report(expected, verified)
    for row in report['archives']:
        row['receipt_batch'] = origins[row['battle']]
    report['receipt_batches'] = {'count': len(batches), 'stale_rows': stale_count,
                                 'overlapping_current_rows': overlap_count}
    return _with_cold_process_report(report, cold) if cold_process else report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipts', type=Path, nargs='+', help='Latest-only results.json with both document checks and --guard-previous')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--reuse-unchanged', action='store_true', help='Verify coverage across complete latest-only batches')
    mode.add_argument('--peer-preview-only', action='store_true', help='Validate a complete catalogue peer-results.json')
    parser.add_argument('--require-current-reader', action='store_true', help='Reject used receipts with missing or changed reader source fingerprints')
    parser.add_argument('--cold-process', action='store_true', help='Require independent-process recovery evidence')
    args = parser.parse_args()
    if args.peer_preview_only and args.cold_process:
        parser.error('--cold-process 不适用于首帧版本隔离')
    if not args.reuse_unchanged and len(args.receipts) != 1:
        parser.error('只有 --reuse-unchanged 接受多批回执')
    try:
        inputs = [json.loads(path.read_bytes()) for path in args.receipts]
        expected = sealed_inventory()
        if args.peer_preview_only:
            report = verify_peer_previews(inputs[0], expected)
        elif args.reuse_unchanged:
            report = verify_latest_batches(inputs, expected, cold_process=args.cold_process)
            report['receipt_files'] = [str(path) for path in args.receipts]
        elif args.cold_process:
            report = verify_cold_process_receipts(inputs[0], expected)
        else:
            report = verify_complete_receipts(inputs[0], expected)
        from .history_source_replay_audit import reader_source_digest
        digest = reader_source_digest()
        used = {row['receipt_batch'] for row in report.get('archives', []) if 'receipt_batch' in row} or {1}
        states = {str(n): ('unrecorded' if 'reader_source_sha256' not in inputs[n-1] else
                           'matches' if inputs[n-1]['reader_source_sha256'] == digest else 'changed')
                  for n in sorted(used)}
        report['reader_source_check'] = {'current_sha256': digest, 'used_batches': states}
        if args.require_current_reader and any(state != 'matches' for state in states.values()):
            raise ValueError(f'所用回执无法证明当前阅读器源码：{states}')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'全目录封存回放回执未通过：{exc}', file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
