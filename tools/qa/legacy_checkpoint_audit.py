"""Offline inspection of former gzip V3/V4 saves, without rewriting them."""
import argparse
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zlib

from backend import checkpoint_codec

GZIP_V3 = 'gentactix-session-v3'
GZIP_V4 = 'gentactix-session-v4'
_GZIP_FIELDS = {'format', 'session_gzip', 'session_digest', 'expanded_bytes'}
_CAPSULE_FIELDS = {'trajectory_storage', 'id', 'turn', 'epoch', 'index', 'checkpoint'}
_IDENTITY_FIELDS = ('id', 'turn', 'epoch')


def _encoded_limit(size):
    return (size + 1024) * 4 // 3 + 4


def _inflate(document, limit, formats):
    if (not isinstance(document, dict) or set(document) != _GZIP_FIELDS
            or document['format'] not in formats):
        raise ValueError('仅接受旧版 gzip 检查点，不接受混用字段或其他封装')
    size = document['expanded_bytes']
    if type(limit) is not int or type(size) is not int or not 0 < size <= limit:
        raise ValueError('旧存档声明大小非法或超过展开上限')
    packed, digest = document['session_gzip'], document['session_digest']
    if (not isinstance(packed, str) or not 0 < len(packed) <= _encoded_limit(size)
            or not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest)):
        raise ValueError('旧存档载荷或摘要非法')
    decoder = zlib.decompressobj(wbits=31)
    try:
        wire = decoder.decompress(base64.b64decode(packed, validate=True), size + 1)
    except (binascii.Error, ValueError, zlib.error) as exc:
        raise ValueError('旧存档压缩流损坏') from exc
    if (len(wire) != size or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail
            or hashlib.sha256(wire).hexdigest() != digest):
        raise ValueError('旧存档长度、压缩流完整性或摘要不一致')
    value = json.loads(wire, parse_constant=checkpoint_codec._reject_archive_constant)
    if not isinstance(value, dict):
        raise ValueError('旧存档内容必须是对象')
    return value


def _has_same_identity(record, capsule):
    return all(type(record.get(key)) is type(capsule[key]) and record[key] == capsule[key]
               for key in _IDENTITY_FIELDS)


def decode_legacy(document, *, max_bytes=checkpoint_codec.MAX_BYTES):
    """Expand original records. Never substitute a cached index for evidence."""
    session = _inflate(document, max_bytes, (GZIP_V3, GZIP_V4))
    remaining = max_bytes - document['expanded_bytes']
    entries = session.get('trajectory')
    if not isinstance(entries, list) or any(not isinstance(row, dict) for row in entries):
        raise ValueError('旧会话缺少轨迹目录')
    archived = [i for i, row in enumerate(entries) if 'trajectory_storage' in row]
    if bool(archived) != (document['format'] == GZIP_V4):
        raise ValueError('轨迹封装与旧存档版本不匹配')
    for i in archived:
        capsule = entries[i]
        if (set(capsule) != _CAPSULE_FIELDS or capsule['trajectory_storage'] != 'trajectory-capsule-1'
                or not isinstance(capsule['id'], str)
                or any(type(capsule[k]) is not int or capsule[k] < 0 for k in ('turn', 'epoch'))
                or not isinstance(capsule['index'], dict) or not _has_same_identity(capsule['index'], capsule)
                or any(not isinstance(capsule['index'].get(k), list) for k in ('changes', 'decisions'))):
            raise ValueError(f'第 {i + 1} 个轨迹封装的字段或索引身份非法')
        raw = _inflate(capsule['checkpoint'], remaining, (GZIP_V3,))
        remaining -= capsule['checkpoint']['expanded_bytes']
        if not _has_same_identity(raw, capsule) or 'trajectory_storage' in raw:
            raise ValueError(f'第 {i + 1} 个轨迹封装与原条目身份不一致')
        entries[i] = raw
    if any('trajectory_read_view' in row for row in entries):
        raise ValueError('旧存档含只读轨迹投影，不能替代原条目')
    return session


def _write_new(output, data):
    # Publish only complete bytes. Linking a closed sibling file refuses
    # existing outputs even if they appear after the audit has started.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix='.legacy-checkpoint-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        os.link(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _read_legacy(source, max_bytes):
    if type(max_bytes) is not int or not 0 < max_bytes <= checkpoint_codec.MAX_BYTES:
        raise ValueError('展开上限超出检查点读取范围')
    with source.open('rb') as stream:
        limit = _encoded_limit(max_bytes) + 4096
        size = os.fstat(stream.fileno()).st_size
        if size > limit:
            raise ValueError('旧存档文件超过读取上限')
        raw = stream.read(min(size, limit) + 1)
    if len(raw) > limit:
        raise ValueError('旧存档文件超过读取上限')
    document = json.loads(raw, parse_constant=checkpoint_codec._reject_archive_constant)
    session = decode_legacy(document, max_bytes=max_bytes)
    return session, document['format'], hashlib.sha256(raw).hexdigest()


def audit_handoff(source, target, *, max_bytes=checkpoint_codec.MAX_BYTES):
    """Compare two old records, without importing either or validating them for play."""
    from .archived_handoff_audit import compare_handoff

    before, before_format, before_hash = _read_legacy(source, max_bytes)
    after, after_format, after_hash = _read_legacy(target, max_bytes)
    return {**compare_handoff(before, after),
            'source_archive': {'format': before_format, 'sha256': before_hash},
            'target_archive': {'format': after_format, 'sha256': after_hash}}


def audit(source, *, output=None, review=None, max_bytes=checkpoint_codec.MAX_BYTES):
    if output is not None and review is not None:
        raise ValueError('便携导出和只读回看只能选择一种')
    session, original_format, original_hash = _read_legacy(source, max_bytes)
    report = {'original_format': original_format, 'decoded': True, 'original_sha256': original_hash,
              'trajectory_records': len(session['trajectory']), 'current_schema': 'compatible', 'portable_export': False}
    from backend import session_store
    if review is not None:
        from . import legacy_checkpoint_review

        summary = legacy_checkpoint_review.capture(session)

    try:
        session_store.validate(session)
    except (ValueError, TypeError, KeyError) as exc:
        report.update(current_schema='incompatible', reason=str(exc))
    compatible = report['current_schema'] == 'compatible'
    if review is not None:
        content = legacy_checkpoint_review.render(summary, compatible)
        _write_new(review, content.encode('utf-8'))
        report['review_written'] = True
    elif output is not None and compatible:
        _write_new(output, checkpoint_codec._wire(checkpoint_codec.encode(session)))
        report['portable_export'] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    files = parser.add_mutually_exclusive_group()
    files.add_argument('--out', type=Path, help='New portable copy, only after current schema validation')
    files.add_argument('--review', type=Path, help='New read-only Markdown review, never playable')
    files.add_argument('--handoff-to', type=Path, help='Compare this archived parent with an archived child at turn 0')
    parser.add_argument('--require-different-archive-phase', action='store_true',
                        help='Require two different embedded phases in the same exact archive edition')
    args = parser.parse_args()
    if args.require_different_archive_phase and args.handoff_to is None:
        parser.error('--require-different-archive-phase requires --handoff-to')
    try:
        result = (audit_handoff(args.source, args.handoff_to) if args.handoff_to is not None
                  else audit(args.source, output=args.out, review=args.review))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2
    if args.handoff_to is not None:
        if args.require_different_archive_phase:
            result['distinct_phase_check_passed'] = result['archive_relation'] == 'different_phases_same_edition'
        print(json.dumps(result, ensure_ascii=False))
        return int(result['status'] != 'records_match' or not result.get('distinct_phase_check_passed', True))
    print(json.dumps(result, ensure_ascii=False))
    return int(result['current_schema'] != 'compatible' and not result.get('review_written'))


if __name__ == '__main__':
    raise SystemExit(main())
