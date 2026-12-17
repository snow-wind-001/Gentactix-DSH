"""Measure exact portable export of a private fixed-reader checkpoint."""
import argparse
import json
from pathlib import Path
from statistics import median
import time
from unittest.mock import patch

from backend import checkpoint_codec as codec, session_store


def compare(source, samples, baseline=None):
    checkpoint = codec.decode_checkpoint_text(source.read_text(encoding='utf-8'))
    if checkpoint.get('history_source_only') is not True:
        raise ValueError('Use a private fixed-reader checkpoint')
    session_store.share_reader_sources(checkpoint)
    for key in ('_local_import_receipt','_local_archive_instance','_local_fixed_launch'):
        checkpoint.pop(key,None)
    original = codec._wire(session_store.serializable(checkpoint))
    duration = []
    digest = None
    for _ in range(samples):
        start = time.perf_counter()
        wire = session_store.archive_download(checkpoint)
        duration.append(round((time.perf_counter()-start)*1000,1))
        checksum = codec._sha(wire)
        assert digest is None or digest==checksum
        digest = checksum
    document = json.loads(wire)
    restored = codec.decode_owned_export(document)
    assert codec._wire(restored)==original
    result = {'entry':checkpoint['turn_count']+1,'bytes':len(wire),'sha256':digest,
              'expanded_bytes':len(original),'roundtrip_exact':True,'samples_ms':duration,'median_ms':median(duration)}
    if baseline is not None:
        prior = json.loads(baseline.read_text(encoding='utf-8'))
        assert (result['bytes'],result['sha256'])==(prior['bytes'],prior['sha256'])
        result['matches_baseline'] = True
    return result


def compare_expanded(source, samples, expected_digest=None):
    from backend import main

    checkpoint = codec.decode_checkpoint_text(source.read_bytes())
    if checkpoint.get('history_source_only') is not True:
        raise ValueError('Use a private fixed-reader checkpoint')
    session_store.share_reader_sources(checkpoint)
    baseline, optimized = [], []
    sid = checkpoint['id']
    fingerprints = set()

    def legacy(document, _snapshot):
        return json.dumps(document,ensure_ascii=False,indent=4).encode('utf-8')

    def measure(results):
        start = time.perf_counter()
        response = main.export_session(sid,expected_archive_instance=None,expected_dataset_hash=None)
        results.append(round((time.perf_counter()-start)*1000,1))
        fingerprints.add((len(response.body),response.headers['x-gentactix-archive-sha256']))

    with patch.dict(main._SESSIONS,{sid:checkpoint},clear=True):
        for _ in range(samples):
            with patch.object(codec,'encode_expanded_archive_download',legacy):
                measure(baseline)
            measure(optimized)
    assert len(fingerprints)==1
    size, digest = fingerprints.pop()
    if expected_digest is not None:
        assert digest==expected_digest, 'Expanded API response differs from the previous browser result'
    return {'entry':checkpoint['turn_count']+1,'bytes':size,'sha256':digest,
            'baseline_ms':baseline,'optimized_ms':optimized,'baseline_median_ms':median(baseline),
            'optimized_median_ms':median(optimized),'matches_previous_browser_digest':expected_digest is not None}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--samples',type=int,choices=range(1,11),default=3)
    parser.add_argument('--expanded',action='store_true',help='Compare legacy and optimized pretty-printing')
    parser.add_argument('--expected-expanded-digest',help='Previously observed SHA-256 for the exact same expanded archive')
    args = parser.parse_args()
    result = (compare_expanded(args.source,args.samples,args.expected_expanded_digest)
              if args.expanded else compare(args.source,args.samples,args.baseline))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))
