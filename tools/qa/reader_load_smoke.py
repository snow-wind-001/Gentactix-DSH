"""Local, bounded HTTP load check for fixed-source reading, without a model."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import math
from statistics import median
import sys
from threading import Barrier
from time import perf_counter

_HOST = '127.0.0.1'
_SHORT = ('抗日战争-第二次长沙会战-1941.09.07至1941.10.09', '1.2.4')
_LONG = ('抗日战争-万家岭战役-1938.09下旬至1938.10', '2.3.26')


def request(port, method, path, data=None):
    connection = http.client.HTTPConnection(_HOST, port, timeout=35)
    started = perf_counter()
    try:
        connection.request(method, path, json.dumps(data) if data is not None else None,
                           {'Content-Type': 'application/json'})
        result = connection.getresponse()
        body = result.read()
        elapsed = (perf_counter() - started) * 1000
        return result.status, json.loads(body), elapsed, len(body)
    finally:
        connection.close()


def ok(result):
    code, value, _, _ = result
    if code != 200:
        raise AssertionError(f'expected HTTP 200, got {code}')
    return value


def create(port, fixture):
    battle, version = fixture
    value = ok(request(port, 'POST', '/api/sessions', {
        'scenario': '固定史料并发验收', 'battle': battle, 'product_mode': 'analysis',
        'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': version,
    }))
    path = '/api/sessions/' + value['session_id']
    initial = ok(request(port, 'POST', path + '/init'))
    assert initial['settings']['history_source_only'] and not initial.get('afsim')
    assert initial['war_state']['historical_initial']['version'] == version
    return path, initial['war_state']['history_replay']['dataset_hash'], initial['war_state']['history_replay']['total']


def advance(port, path, cursor, expected_hash):
    result = request(port, 'POST', path + '/next', {'expected_turn': cursor})
    if result[0] == 200:
        snapshot = result[1]
        assert snapshot['session_id'] == path.rsplit('/', 1)[1]
        assert snapshot['turn_count'] == cursor + 1
        assert snapshot['war_state']['history_replay']['dataset_hash'] == expected_hash
        assert not snapshot.get('afsim')
    return result[0], round(result[2], 1)


def batch(port, paths):
    start = Barrier(len(paths))

    def turn(item):
        path, digest, _ = item
        start.wait(timeout=10)
        return advance(port, path, 0, digest)

    with ThreadPoolExecutor(max_workers=len(paths)) as executor:
        return list(executor.map(turn, paths))


def measure(port, count):
    health = ok(request(port, 'GET', '/api/health'))
    assert not health['harness_started']
    assert health.get('runtime', {}).get('enabled') is False, 'use the isolated read-only QA server'
    short = [create(port, _SHORT) for _ in range(4)]
    concurrent = batch(port, short)
    same = batch(port, [create(port, _SHORT)] * 2)
    assert sorted(status for status, _ in same) == [200, 409]
    path, dataset_hash, total = create(port, _LONG)
    assert total > 40 and count < total, 'requested turns must fit the long fixed fixture'
    for index in range(count):
        status, elapsed = advance(port, path, index, dataset_hash)
        assert status == 200, f'long archive failed at entry {index + 2}: {status}'
        yield (index + 2, elapsed)
    assert not ok(request(port, 'GET', '/api/health'))['harness_started']
    body = ok(request(port, 'GET', path))
    assert body['turn_count'] == count
    completed = count == total - 1
    assert (body['war_state']['history_replay']['status'] == 'completed') is completed
    if completed:
        assert request(port, 'POST', path + '/next', {'expected_turn': count})[0] == 409
    yield {'four_readers': concurrent, 'same_reader_conflict': same, 'long_total': total,
           'entries_advanced': count, 'completed': completed, 'model_started': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18732)
    parser.add_argument('--steps', type=int, choices=range(1, 67), default=12, metavar='1..66')
    args = parser.parse_args()
    timing = []
    for record in measure(args.port, args.steps):
        if isinstance(record, dict):
            ordered = sorted(elapsed for _, elapsed in timing)
            record.update(frame_timings_ms=timing, median_ms=median(ordered),
                          p95_ms=ordered[math.ceil(0.95*len(ordered))-1])
            print(json.dumps(record), flush=True)
        else:
            timing.append(record)
            if len(timing) % 10 == 0:
                print(f'advanced {len(timing)} long archive entries', file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
