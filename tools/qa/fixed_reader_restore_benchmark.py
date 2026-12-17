"""Measure a private completed fixed reader with a fresh offline API per sample."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import urlopen

from backend import checkpoint_codec, session_store
from tools.qa.documentary_backup_transfer import archive_api, read as read_api


def measured(action):
    start = perf_counter()
    result = action()
    return result, round((perf_counter() - start) * 1000, 2)


def measure(source, runs, scratch_parent=None):
    if not re.fullmatch('[a-f0-9]{12}', source.stem):
        raise ValueError('Use an isolated completed fixed-reader checkpoint')

    def snapshot(api):
        with urlopen(api + '/api/sessions/' + source.stem, timeout=15) as reply:
            raw = reply.read()
        doc = json.loads(raw)
        assert doc['session_id'] == source.stem and doc['turn_count'] == 66
        assert doc['settings']['history_source_only'] is True
        return len(raw), doc['archive_identity']

    rows = []
    for index in range(runs):
        with TemporaryDirectory(prefix='gtx-cold-measure-', dir=scratch_parent) as tmp:
            root = Path(tmp)
            folder = root / 'session_dir'
            folder.mkdir()
            saved = folder / source.name
            shutil.copyfile(source, saved)
            data, read = measured(saved.read_bytes)
            fingerprint = sha256(data).hexdigest()
            record, decode = measured(lambda: checkpoint_codec.decode_checkpoint_text(data))
            assert record.get('history_source_only') is True and record['turn_count'] == 66
            assert record['war_state']['history_replay']['status'] == 'completed'
            del data
            _, structure = measured(lambda: session_store._validate_structure(record))
            _, share = measured(lambda: session_store.share_reader_sources(record))
            signature, hash_ms = measured(lambda: checkpoint_codec.capture_reading_signature(record))
            assert signature == session_store._signature(record)
            del record

            with archive_api(root, 'offline-cold') as (api, _):
                # Confirm the first request really loads the disk-only archive.
                assert read_api(api, '/api/health')['session_count'] == 0
                cold_view, cold = measured(lambda: snapshot(api))
                assert read_api(api, '/api/health')['session_count'] == 1
                warm_view, warm = measured(lambda: snapshot(api))
                assert cold_view == warm_view
            assert sha256(saved.read_bytes()).hexdigest() == fingerprint
            rows.append(dict(run=index+1, fileBytes=saved.stat().st_size, readMs=read, decodeMs=decode,
                             structureMs=structure, signatureMs=hash_ms, shareMs=share,
                             httpColdMs=cold, httpWarmMs=warm, snapshotBytes=cold_view[0],
                             checkpointUnchanged=True))
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--runs', type=int, default=3)
    parser.add_argument('--scratch-dir', type=Path)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('--runs must be positive')
    result = measure(args.source.resolve(strict=True), args.runs, args.scratch_dir)
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(result, ensure_ascii=False))
