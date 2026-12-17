"""Read a copied sealed-archive checkpoint through a fresh backend process."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gentactix.historical_initial import digest

ROOT = Path(__file__).resolve().parents[2]
_CALL_COUNTS = ('dsh_calls', 'afsim_calls', 'editable_source_calls', 'current_anchor_calls')


def cold_projection(snapshot, preview):
    world = snapshot['war_state']
    replay = world['history_replay']
    cursor = replay['cursor']
    assert type(cursor) is int and snapshot['turn_count'] == cursor, '保存位置不一致'
    assert preview['readonly'] is True, '档案预览不是只读'
    assert preview['committed_cursor'] == preview['replay']['cursor'] == cursor, '预览位置不一致'
    assert preview['replay']['dataset_hash'] == replay['dataset_hash'], '预览和保存帧的版本不同'
    return {'version': world['historical_initial']['version'], 'source_hash': replay['dataset_hash'],
            'cursor': cursor,
            'reading_digest': digest({'war_state': world, 'history_timeline': snapshot['history_timeline']}),
            'preview_digest': digest(preview)}


def validate_cold_receipt(receipt, expected, parent_pid, peer_source_hash, *, require_catalogue=False):
    pid = receipt.get('pid')
    assert type(pid) is int and pid > 0 and pid != parent_pid, '没有使用独立进程'
    assert receipt.get('initial_memory_empty') is True, '新进程在启动前已有内存会话'
    assert receipt.get('reading') == expected, '独立进程读回的版本、内容或位置不一致'
    assert receipt.get('checkpoint_unchanged') is True, '独立进程修改了检查点'
    assert receipt.get('other_source_hash') == peer_source_hash, '独立进程的错版对照摘要不同'
    assert receipt.get('other_version_rejected') is (peer_source_hash is not None), '独立进程错版拒收未证实'
    assert all(type(receipt.get(k)) is int and receipt[k] == 0 for k in _CALL_COUNTS), '读档触发外部依赖'
    if require_catalogue or 'startup_registry' in receipt or 'startup_listed' in receipt:
        assert receipt.get('startup_registry') in ('eager','deferred'), '独立进程没有登记唯一预期会话'
        assert receipt.get('startup_listed') is True, '独立进程存档列表未验证正确档案及位置'
    return receipt


def _disk_identity(path):
    return hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns


def probe_cold_process(checkpoint, expected, peer_source_hash):
    """Exercise startup, read, and shutdown against a single temporary copy."""
    original = _disk_identity(checkpoint)
    with TemporaryDirectory(prefix='cold-read-', dir=checkpoint.parent.parent) as runtime:
        target = Path(runtime) / 'sessions' / checkpoint.name
        target.parent.mkdir()
        shutil.copy2(checkpoint, target)
        request = {'checkpoint': str(target.resolve()), 'source_hash': expected['source_hash'],
                   'cursor': expected['cursor'], 'other_source_hash': peer_source_hash}
        try:
            result = subprocess.run([sys.executable, '-B', '-m', 'tools.qa.history_archive_cold_read'],
                                    cwd=ROOT, input=json.dumps(request), text=True, capture_output=True, timeout=45)
        except subprocess.TimeoutExpired as exc:
            raise AssertionError('独立读档超过 45 秒') from exc
        assert result.returncode == 0, '独立读档进程失败：' + result.stderr[-1200:]
        receipt = validate_cold_receipt(json.loads(result.stdout), expected, os.getpid(), peer_source_hash,
                                        require_catalogue=True)
        assert _disk_identity(target) == original, '独立进程改变了临时检查点'
    assert _disk_identity(checkpoint) == original, '原测试检查点发生变化'
    return receipt


def _run_child(request):
    checkpoint = Path(request['checkpoint'])
    assert re.fullmatch(r'[a-f0-9]{12}', checkpoint.stem) and checkpoint.suffix == '.json'
    assert checkpoint.parent.name == 'sessions' and checkpoint.parent.parent.name.startswith('cold-read-')
    assert list(checkpoint.parent.glob('*.json')) == [checkpoint], '独立读档仅接收一份临时归档副本'
    base = checkpoint.parent.parent
    env = {'GENTACTIX_' + key: str(base / key.lower()) for key in
           ('TRACE_DIR', 'ROLE_INDEX', 'LLM_CONFIG', 'VAULT_KEY_FILE', 'DSH_HOME', 'DSH_WORKSPACE')}
    env['GENTACTIX_SESSION_DIR'] = str(checkpoint.parent)
    path = '/api/sessions/' + checkpoint.stem
    address = f'{path}/history-events/{request["cursor"]}'
    with patch.dict(os.environ, env):
        from backend import afsim_history, main
        from fastapi.testclient import TestClient
        from gentactix import history_replay

        assert not main._SESSIONS, '新进程在启动前已有内存会话'
        before = _disk_identity(checkpoint)
        with (patch.object(main.harness_engine, 'ask_xuanji', side_effect=AssertionError('model called')) as model,
              patch.object(afsim_history, 'execute', side_effect=AssertionError('simulator called')) as sim,
              patch.object(history_replay, 'dataset', side_effect=AssertionError('editable source read')) as source,
              patch.object(history_replay.anchors, 'collect_available_nodes',
                           side_effect=AssertionError('current anchors read')) as anchors,
              TestClient(main.app) as client):
            expected_ids = {checkpoint.stem}
            eager = set(main._SESSIONS)
            deferred = set(main._DEFERRED_FIXED_IDS)
            assert eager | deferred == expected_ids and not eager & deferred, '应用启动未登记唯一预期会话'
            startup_registry = 'deferred' if deferred else 'eager'
            # The saved library must expose the exact archive even if startup
            # deliberately avoids decoding a large checkpoint into memory.
            catalog = client.get('/api/sessions')
            assert catalog.is_success, catalog.text[:500]
            listing = catalog.json()
            assert not listing['startup_restore_errors'] and not listing['checkpoint_issues']
            assert listing['remaining_restore_count'] == 0
            rows = listing['sessions']
            assert len(rows) == 1 and rows[0]['session_id'] == checkpoint.stem, '存档列表未找到唯一预期会话'
            row = rows[0]
            assert row['archive_identity']['dataset_hash'] == request['source_hash'], '存档列表档案版本错配'
            assert row['turn_count'] == request['cursor'] and row['archive_progress']['entry'] == request['cursor'] + 1, '存档列表位置错配'
            if deferred:
                assert not main._SESSIONS, '列出大档案不应登记整份快照'
            saved = client.get(path)
            assert saved.is_success, saved.text[:500]
            snapshot = saved.json()
            assert snapshot['settings']['history_source_only'] is True, '读回会话不是固定档案'
            wrong = request['other_source_hash']
            if wrong is not None:
                response = client.get(address, params={'dataset_hash': wrong})
                assert response.status_code == 409 and '史料版本已变化' in response.json()['detail']
            preview = client.get(address, params={'dataset_hash': request['source_hash']})
            assert preview.is_success, preview.text[:500]
            reading = cold_projection(snapshot, preview.json())
        assert _disk_identity(checkpoint) == before, '应用读回或退出期间改写了临时检查点'
        return {'pid': os.getpid(), 'initial_memory_empty': True, 'reading': reading, 'checkpoint_unchanged': True,
                'other_source_hash': wrong, 'other_version_rejected': wrong is not None,
                'startup_registry': startup_registry, 'startup_listed': True,
                **dict(zip(_CALL_COUNTS, (model.call_count, sim.call_count, source.call_count, anchors.call_count)))}


if __name__ == '__main__':
    print(json.dumps(_run_child(json.load(sys.stdin)), ensure_ascii=False))
