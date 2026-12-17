"""Measure capture and compression for a private fixed-reader V3 checkpoint."""
import argparse
import base64
import json
from pathlib import Path
from statistics import median
import time
from unittest.mock import patch
import zlib

from backend import checkpoint_codec as codec, session_store


def compare(path, samples):
    document = json.loads(path.read_bytes())
    if document.get('format') != codec.ARCHIVE_V3:
        raise ValueError('Use a private compressed fixed-reader checkpoint')
    session = codec._decode_archive_checkpoint(document, codec.MAX_BYTES)
    original = zlib.decompress(base64.b64decode(document['session_zlib'], validate=True))
    session_store.share_reader_sources(session)
    result = {'entry':session['turn_count']+1,'expanded_bytes':len(original),'exact_wire_preserved':True}
    for mode in ('baseline','captured'):
        duration = []
        for _ in range(samples):
            start = time.perf_counter()
            wire, plain = (codec._wire(session), None) if mode=='baseline' else codec.capture_reading_wire(session)
            captured = time.perf_counter()
            assert wire == original
            encoded = codec.compress_archive_checkpoint(
                session,wire,_wire_digest=document['session_digest'],_plain_capture=plain)
            end = time.perf_counter()
            assert zlib.decompress(base64.b64decode(json.loads(encoded)['session_zlib'], validate=True)) == original
            duration.append([round((captured-start)*1000), round((end-captured)*1000), round((end-start)*1000)])
        result[mode] = {'samples_ms':duration,'median_ms':[median(col) for col in zip(*duration)]}
    return result


def compare_source_scan(path, samples):
    session = codec.decode_checkpoint_text(path.read_bytes())
    if session.get('history_source_only') is not True:
        raise ValueError('Use a private fixed-reader checkpoint')
    session_store.share_reader_sources(session)
    wire, plain = codec.capture_reading_wire(session)
    digest = codec._sha(wire)

    def original_offsets(value, block):
        cursor = 0
        while (offset := value.find(block, cursor)) >= 0:
            yield offset
            cursor = offset + len(block)

    timings = {'whole_block_search': [], 'prefix_then_exact': []}
    scans = {'whole_block_search': original_offsets, 'prefix_then_exact': codec._archive_source_offsets}
    encoded = None
    for run in range(samples):
        order = tuple(scans) if run % 2 == 0 else tuple(reversed(scans))
        for mode in order:
            with patch.object(codec, '_archive_source_offsets', scans[mode]):
                started = time.perf_counter()
                packed = codec.compress_archive_checkpoint(session, wire, _wire_digest=digest, _plain_capture=plain)
                timings[mode].append(round((time.perf_counter()-started)*1000, 1))
            assert packed and (encoded is None or packed == encoded)
            encoded = packed
    document = json.loads(encoded)
    assert document['format'] == codec.ARCHIVE_V3 and document['session_digest'] == digest
    assert zlib.decompress(base64.b64decode(document['session_zlib'], validate=True)) == wire
    return {'entry': session['turn_count']+1, 'expanded_bytes': len(wire), 'checkpoint_bytes': len(encoded),
            'identical_v3_bytes': True, 'expanded_wire_exact': True, 'samples_ms': timings,
            'median_ms': {mode: median(values) for mode, values in timings.items()}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--samples',type=int,choices=range(1,11),default=3)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--compare-source-scan',action='store_true',help='Compare exact V3 output and source lookup timing')
    args = parser.parse_args()
    result = compare_source_scan(args.source,args.samples) if args.compare_source_scan else compare(args.source,args.samples)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))
