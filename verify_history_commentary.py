"""Read-only historical narration is prose; quoted sources cannot corrupt frames."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


class HistoryCommentaryTests(unittest.TestCase):
    def setUp(self):
        from backend import main,harness_engine
        from fastapi.testclient import TestClient
        self.main,self.h=main,harness_engine;self.root=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':self.root.name+'/sessions','GENTACTIX_TRACE_DIR':self.root.name+'/traces'});self.env.start()
        dsh_home=patch.object(harness_engine,'DSH_HOME',self.root.name+'/dsh-home');dsh_home.start();self.addCleanup(dsh_home.stop)
        self.run=patch.object(harness_engine,'_run_brain',return_value=SimpleNamespace(final_response='来源记载“形成包围”，不是"全师已歼"。',events=[]));self.model=self.run.start()
        self.json=patch.object(harness_engine,'get_ai_response',side_effect=AssertionError('Narration must not use battle JSON parser'));self.json.start()
        self.client=TestClient(main.app)
        r=self.client.post('/api/sessions',json={'scenario':'来源讲解引号回归','battle':'抗日战争-万家岭战役-1938.09下旬至1938.10',
            'product_mode':'analysis','simulation_mode':'replay','execution_backend':'narrative','historical_source_version':'1.1.0','persist_roles':False})
        self.assertEqual(r.status_code,200,r.text);self.sid=r.json()['session_id'];self.url='/api/sessions/'+self.sid

    def tearDown(self):
        self.main._SESSIONS.pop(self.sid,None);self.json.stop();self.run.stop();self.env.stop();self.root.cleanup()

    def _committed_role(self, session, role):
        from backend import documentary_roles, session_store

        base = self.main._brain_role_id(session, role)
        if base and session_store.is_documentary(session):
            saved = documentary_roles._read(documentary_roles._state_path(self.h.DSH_HOME, base))
            self.assertIsNotNone(saved)
            self.assertTrue(saved['committed'])
            return base + '-t' + saved['generation']
        return base

    def test_ordinary_quoted_prose_commits_exact_source_frame_without_json_parse(self):
        from gentactix import history_replay
        r=self.client.post(self.url+'/init');self.assertEqual(r.status_code,200,r.text)
        s=self.main._SESSIONS[self.sid]
        self.assertEqual(s['history_commentary']['explanation'],'来源记载“形成包围”，不是"全师已歼"。')
        self.assertEqual(s['war_state'],history_replay.frame_for_session(s,0))
        self.assertIn('只读历史回溯分析员',self.model.call_args.args[0])
        self.assertNotIn('source_snapshot',self.model.call_args.args[0])
        self.assertEqual(self.model.call_args.kwargs['role'],'chat')

    def test_first_documentary_launch_is_atomic_and_retryable_by_receipt(self):
        import errno
        from backend import session_store

        ticket = 'fa6e7d88b901' + '9' * 20
        sid = ticket[:12]
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        body = {'launch_id':ticket, 'scenario':'封存公开文书阅读',
                'battle':self.main._SESSIONS[self.sid]['battle_choice'], 'historical_source_version':'1.1.0',
                'product_mode':'analysis', 'simulation_mode':'replay', 'persist_roles':True}
        launch = '/api/sessions/documentary-launch'
        status = launch + '/' + ticket
        checkpoint = session_store.directory() / (sid + '.json')
        self.model.side_effect = RuntimeError('isolated commentary service unavailable')
        failure = self.client.post(launch, json=body)
        self.assertEqual(failure.status_code, 502, failure.text)
        self.assertEqual(failure.json()['detail']['code'], 'documentary_launch_not_saved')
        self.assertNotIn(sid, self.main._SESSIONS)
        self.assertFalse(checkpoint.exists())
        self.assertEqual(self.client.get(status).json()['state'], 'missing')

        self.model.side_effect = TimeoutError('isolated provider transport failure')
        provider_error = self.client.post(launch, json=body)
        self.assertEqual(provider_error.status_code,502,provider_error.text)
        self.assertNotIn('storage_reason',provider_error.json()['detail'])

        self.model.side_effect = None
        with patch.object(session_store,'_save',side_effect=OSError(errno.ENOSPC,'fixture full','/private/launch.tmp')):
            storage_error = self.client.post(launch, json=body)
        self.assertEqual(storage_error.status_code,507,storage_error.text)
        detail = storage_error.json()['detail']
        self.assertEqual((detail['code'],detail['launch_id'],detail['storage_reason']),
                         ('documentary_launch_not_saved',ticket,'full'))
        self.assertNotIn('/private',storage_error.text)
        self.assertEqual(self.client.get(status).json()['state'],'missing')
        self.assertFalse(checkpoint.exists())

        calls = self.model.call_count
        with patch.object(self.main.documentary_roles,'begin',
                          side_effect=OSError(errno.ENOSPC,'fixture full','/private/role.json')):
            role_error = self.client.post(launch, json=body)
        self.assertEqual(role_error.status_code,507,role_error.text)
        self.assertEqual(role_error.json()['detail']['launch_id'],ticket)
        self.assertNotIn('/private',role_error.text)
        self.assertEqual(self.model.call_count,calls)

        with patch.object(self.main.extensions,'prepare_record',
                          side_effect=OSError(errno.ENOSPC,'fixture full','/private/trace.json')):
            trace_error = self.client.post(launch, json=body)
        self.assertEqual(trace_error.status_code,507,trace_error.text)
        self.assertEqual(trace_error.json()['detail']['launch_id'],ticket)
        self.assertNotIn('/private',trace_error.text)
        self.assertEqual(self.client.get(status).json()['state'],'missing')
        self.assertFalse(checkpoint.exists())

        with patch.object(session_store,'_sync_archive_directory',side_effect=OSError(errno.EIO,'fixture directory sync')):
            ready = self.client.post(launch, json=body)
        self.assertEqual(ready.status_code, 200, ready.text[:200])
        self.assertEqual(ready.json()['history_commentary']['cursor'], 0)
        self.assertTrue(ready.json()['archive_progress']['directory_sync_unconfirmed'])
        self.assertTrue(checkpoint.exists())
        saved_bytes = checkpoint.read_bytes()
        calls = self.model.call_count
        self.main._SESSIONS.pop(sid)
        cold = self.client.get(status)
        self.assertEqual(cold.status_code, 200, cold.text[:200])
        self.assertEqual(cold.json()['snapshot']['archive_identity'], ready.json()['archive_identity'])
        repeated = self.client.post(launch, json=body)
        self.assertEqual(repeated.status_code, 200, repeated.text[:200])
        altered = self.client.post(launch, json={**body, 'scenario':'改用另一份课堂记录'})
        self.assertEqual(altered.status_code, 409, altered.text)
        self.assertEqual(altered.json()['detail']['code'], 'documentary_launch_conflict')
        self.assertEqual(self.model.call_count, calls)
        self.assertEqual(checkpoint.read_bytes(), saved_bytes)
        exported = self.client.get('/api/sessions/'+sid+'/export').json()
        self.assertNotIn(self.main._LOCAL_DOCUMENTARY_LAUNCH, exported['session'])

        restarted = self.client.post('/api/sessions/'+sid+'/init')
        self.assertEqual(restarted.status_code, 200, restarted.text[:200])
        self.assertEqual(self.client.get(status).status_code, 409)

    def test_documentary_launch_rechecks_a_concurrent_publication(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event, Lock
        from backend import session_store

        class BoundedLock:
            # A non-reentrant registration lock must fail this test promptly on recursion.
            def __init__(self):
                self.lock = Lock()

            def __enter__(self):
                if not self.lock.acquire(timeout=2):
                    raise AssertionError('documentary launch stalled waiting for the session lock')

            def __exit__(self, *args):
                self.lock.release()

        endpoint = '/api/sessions/documentary-launch'
        lookup = self.main._known_documentary_launch
        for index, (disk_only, changed) in enumerate(((False, False), (True, False), (False, True), (True, True))):
            with self.subTest(disk_only=disk_only, changed=changed):
                ticket = f'fbca0000000{index}' + 'a' * 20
                sid = ticket[:12]
                self.addCleanup(self.main._SESSIONS.pop, sid, None)
                body = {'launch_id':ticket, 'scenario':'课堂讲解',
                        'battle':self.main._SESSIONS[self.sid]['battle_choice'], 'historical_source_version':'1.1.0',
                        'product_mode':'analysis', 'simulation_mode':'replay', 'persist_roles':False}
                delayed = {**body, 'scenario':'另一份讲解'} if changed else body
                waiting, resume = Event(), Event()

                def after_lookup(*args, **kwargs):
                    result = lookup(*args, **kwargs)
                    if result is None and not waiting.is_set():
                        waiting.set()
                        self.assertTrue(resume.wait(15))
                    return result

                calls = self.model.call_count
                with patch.object(self.main, '_SESSION_LOCK', BoundedLock()), \
                        patch.object(self.main, '_known_documentary_launch', side_effect=after_lookup), \
                        ThreadPoolExecutor(max_workers=1) as worker:
                    request = worker.submit(self.client.post, endpoint, json=delayed)
                    try:
                        self.assertTrue(waiting.wait(5))
                        winner = self.client.post(endpoint, json=body)
                        self.assertEqual(winner.status_code, 200, winner.text[:200])
                        checkpoint = session_store.directory() / (sid + '.json')
                        saved = checkpoint.read_bytes()
                        if disk_only:
                            self.main._SESSIONS.pop(sid)
                    finally:
                        resume.set()
                    retry = request.result(10)
                if changed:
                    self.assertEqual(retry.status_code, 409)
                    self.assertEqual(retry.json()['detail']['code'], 'documentary_launch_conflict')
                else:
                    self.assertEqual(retry.status_code, 200, retry.text[:200])
                    self.assertEqual(retry.json()['archive_identity'], winner.json()['archive_identity'])
                self.assertEqual(self.model.call_count, calls + 1)
                self.assertEqual(checkpoint.read_bytes(), saved)
                self.assertNotIn(sid, self.main._DOCUMENTARY_LAUNCH_CLAIMS)
                self.assertEqual(self.client.get(endpoint + '/' + ticket).json()['state'], 'ready')

    def test_documentary_first_launch_stays_unpublished_while_model_runs(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store

        active, release = Event(), Event()
        answer = self.model.return_value

        def delayed(*args, **kwargs):
            active.set()
            if not release.wait(10):
                raise RuntimeError('The first launch test did not release the model')
            return answer

        self.model.side_effect = delayed
        ticket = 'fabace009012' + '8' * 20
        sid = ticket[:12]
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        body = {'launch_id':ticket,'scenario':'公开史料首条讲解',
                'battle':self.main._SESSIONS[self.sid]['battle_choice'], 'historical_source_version':'1.1.0',
                'product_mode':'analysis','simulation_mode':'replay'}
        endpoint = '/api/sessions/documentary-launch'
        status = endpoint + '/' + ticket
        with ThreadPoolExecutor(max_workers=1) as worker:
            opening = worker.submit(self.client.post, endpoint, json=body)
            try:
                self.assertTrue(active.wait(8))
                self.assertNotIn(sid, self.main._SESSIONS)
                self.assertFalse((session_store.directory() / (sid + '.json')).exists())
                self.assertEqual(self.client.get(status).json()['state'], 'pending')
                repeat = self.client.post(endpoint, json=body)
                self.assertEqual(repeat.status_code, 409)
                self.assertEqual(repeat.json()['detail']['code'], 'documentary_launch_pending')
                self.assertEqual(self.model.call_count, 1)
            finally:
                release.set()
            self.assertEqual(opening.result(10).status_code, 200)
        self.assertEqual(self.client.get(status).json()['state'], 'ready')
        self.assertEqual(self.model.call_count, 1)

    def test_first_documentary_launch_can_cancel_only_its_current_generation(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store

        active, release = Event(), Event()
        answer = self.model.return_value

        def delayed(*args, **kwargs):
            active.set()
            if not release.wait(10):
                raise RuntimeError('Isolated model test timed out')
            return answer

        self.model.side_effect = delayed
        ticket = 'fa00ce009015' + '7' * 20
        sid = ticket[:12]
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        body = {'launch_id':ticket,'scenario':'公开史料首条讲解取消',
                'battle':self.main._SESSIONS[self.sid]['battle_choice'], 'historical_source_version':'1.1.0',
                'product_mode':'analysis','simulation_mode':'replay'}
        endpoint = '/api/sessions/documentary-launch'
        status = endpoint + '/' + ticket
        cancel = status + '/cancel'
        checkpoint = session_store.directory() / (sid + '.json')
        with ThreadPoolExecutor(max_workers=1) as worker:
            opening = worker.submit(self.client.post, endpoint, json=body)
            try:
                self.assertTrue(active.wait(8))
                first = self.client.get(status).json()['operation_id']
                stale = self.client.post(cancel, json={'operation_id':'1'*32})
                self.assertFalse(stale.json()['accepted'])
                wrong_launch = self.client.post(endpoint + '/' + sid + '5'*20 + '/cancel', json={'operation_id':first})
                self.assertFalse(wrong_launch.json()['accepted'])
                accepted = self.client.post(cancel, json={'operation_id':first})
                self.assertTrue(accepted.json()['accepted'])
                self.assertFalse(checkpoint.exists())
            finally:
                release.set()
            cancelled = opening.result(10)
            self.assertEqual(cancelled.status_code, 409, cancelled.text)
            self.assertEqual(cancelled.json()['detail']['code'], 'documentary_launch_cancelled')
            self.assertFalse(checkpoint.exists())
            self.assertNotIn(sid, self.main._SESSIONS)
            self.assertEqual(self.client.get(status).json()['state'], 'missing')

            active.clear()
            release.clear()
            retried = worker.submit(self.client.post, endpoint, json=body)
            try:
                self.assertTrue(active.wait(8))
                second = self.client.get(status).json()['operation_id']
                self.assertNotEqual(first, second)
                self.assertFalse(self.client.post(cancel, json={'operation_id':first}).json()['accepted'])
            finally:
                release.set()
            self.assertEqual(retried.result(10).status_code, 200)
        before = checkpoint.read_bytes()
        self.assertFalse(self.client.post(cancel, json={'operation_id':second}).json()['accepted'])
        self.assertEqual(self.client.get(status).json()['state'], 'ready')
        self.assertEqual(checkpoint.read_bytes(), before)

    def test_documentary_first_launch_can_cancel_after_model_finishes_before_publish(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store

        staged, release = Event(), Event()
        initial_save = session_store._save

        def hold_candidate(session, path, *, publish=None):
            def pause_before_publish(commit):
                staged.set()
                if not release.wait(10):
                    raise RuntimeError('Isolated checkpoint test timed out')
                publish(commit)
            return initial_save(session, path, publish=pause_before_publish if publish else None)

        ticket = 'fa00ce009016' + '6' * 20
        sid = ticket[:12]
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        body = {'launch_id':ticket, 'scenario':'公开史料首条保存取消',
                'battle':self.main._SESSIONS[self.sid]['battle_choice'], 'historical_source_version':'1.1.0',
                'product_mode':'analysis','simulation_mode':'replay'}
        launch = '/api/sessions/documentary-launch'
        status = launch + '/' + ticket
        checkpoint = session_store.directory() / (sid + '.json')
        temporary = checkpoint.with_suffix('.documentary.tmp' if session_store.fcntl is not None else '.tmp')
        with patch.object(session_store, '_save', side_effect=hold_candidate), ThreadPoolExecutor(max_workers=1) as worker:
            pending = worker.submit(self.client.post, launch, json=body)
            try:
                self.assertTrue(staged.wait(8))
                self.assertEqual(self.model.call_count, 1)
                self.assertTrue(temporary.is_file())
                self.assertFalse(checkpoint.exists())
                operation = self.client.get(status).json()['operation_id']
                self.assertTrue(self.client.post(status+'/cancel', json={'operation_id':operation}).json()['accepted'])
            finally:
                release.set()
            response = pending.result(10)
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(response.json()['detail']['code'], 'documentary_launch_cancelled')
        self.assertFalse(temporary.exists())
        self.assertFalse(checkpoint.exists())
        self.assertEqual(self.client.get(status).json()['state'], 'missing')

    def test_invalid_or_failed_narration_never_advances_or_rewrites_saved_frame(self):
        from backend import session_store
        self.assertEqual(self.client.post(self.url+'/init').status_code,200)
        s=self.main._SESSIONS[self.sid];before=copy.deepcopy(session_store.serializable(s))
        for value in ('','\ufeff \u200b',None,{'updated_state':{'red_units':[{'name':'invented'}]}}):
            self.model.return_value=SimpleNamespace(final_response=value,events=[])
            r=self.client.post(self.url+'/next',json={'expected_turn':0})
            self.assertEqual(r.status_code,409,r.text)
            self.assertEqual(s['war_state'],before['war_state']);self.assertEqual(s['turn_count'],0)
            self.assertEqual(s['trajectory'],before['trajectory'])
        self.model.side_effect=RuntimeError('harness unfinished: max-tokens')
        r=self.client.post(self.url+'/next',json={'expected_turn':0});self.assertEqual(r.status_code,502,r.text)
        loaded,errors=session_store.load_all();self.assertFalse(errors);self.assertEqual(loaded[self.sid]['war_state'],before['war_state'])

    def test_documentary_annotations_do_not_publish_unsaved_results(self):
        from backend import session_store

        self.main._SESSIONS[self.sid]['persist_roles'] = True
        warm = patch.object(self.h, 'get_role_session');warm.start();self.addCleanup(warm.stop)
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        self.assertEqual(self.client.post(self.url + '/chat', json={'message':'请核对出处。'}).status_code, 200)
        self.assertEqual(self.client.post(self.url + '/review').status_code, 200)
        checkpoint = session_store.directory() / (self.sid + '.json')
        audit = Path(os.environ['GENTACTIX_TRACE_DIR']) / self.sid / 'epoch-0' / 'review-audit'
        replace = os.replace

        def unavailable(source, target):
            if Path(target) == checkpoint:
                raise OSError('fixture cannot replace checkpoint')
            return replace(source, target)

        for route, payload in (('/chat', {'message':'这条文书的日期标注是什么？'}), ('/review', {})):
            with self.subTest(route=route):
                earlier = self.client.get(self.url).json()
                before = checkpoint.read_bytes()
                recorded = {f.name for f in audit.glob('*.json')}
                self.model.return_value = SimpleNamespace(final_response='这段新释义尚未保存。', events=[])
                with patch.object(session_store.os, 'replace', side_effect=unavailable):
                    failed = self.client.post(self.url + route, json=payload)
                failed_role = self.model.call_args.args[1]
                self.assertEqual(failed.status_code, 502, failed.text)
                self.assertIn('无法保存史料结果，原存档未改动', failed.json()['detail'])
                self.assertEqual(checkpoint.read_bytes(), before)
                self.assertEqual({f.name for f in audit.glob('*.json')}, recorded)
                after = self.client.get(self.url).json()
                for field in ('war_state', 'turn_count', 'review', 'chat_messages', 'history_commentary'):
                    self.assertEqual(after[field], earlier[field])
                outcome = self.client.get(self.url + '/progress').json()['last_operation']
                self.assertEqual(outcome['outcome'], 'failed')
                self.main._SESSIONS.pop(self.sid)
                self.assertEqual(self.client.get(self.url).status_code, 200)
                self.model.return_value = SimpleNamespace(final_response='本次明确重试后保存的史料释义。', events=[])
                retry = self.client.post(self.url + route, json=payload)
                self.assertEqual(retry.status_code, 200, retry.text)
                saved = session_store.load_checkpoint(self.sid)
                self.assertNotEqual(self.model.call_args.args[1], failed_role)
                self.assertEqual(self.model.call_args.args[1], self._committed_role(
                    saved, 'chat' if route == '/chat' else 'strategist'))
                if route == '/chat':
                    self.assertIn('请核对出处。', self.model.call_args.args[0])
                    self.assertEqual(len(saved['chat_messages']), len(earlier['chat_messages']) + 2)
                    self.assertEqual(saved['chat_messages'][-1]['content'], '本次明确重试后保存的史料释义。')
                else:
                    self.assertIn('本次明确重试后保存的史料释义。', saved['review_text'])
                    self.assertEqual(len(list(audit.glob('*.json'))), len(recorded) + 1)

    def test_documentary_provider_unavailability_preserves_source_and_explains_retry(self):
        started=self.client.post(self.url+'/init').json()
        for phase, body, runtime_code, label in (
            ('chat', {'message':'这份公开文书的出处是什么？'}, 'SERVER', '问答'),
            ('review', {}, 'TRANSPORT', '复盘'),
        ):
            with self.subTest(phase=phase):
                with self.assertRaises(self.h.HarnessRunError) as reason:
                    self.h._gate(SimpleNamespace(finish_reason='error',events=[{
                        'type':'turn/end','data':{'reason':{'error':{'code':runtime_code}}}}]))
                self.assertEqual(reason.exception.code,runtime_code)
                self.model.side_effect=reason.exception
                response=self.client.post(self.url+'/'+phase,json=body)
                self.assertEqual(response.status_code,502)
                detail=response.json()['detail']
                self.assertEqual(detail['code'],'documentary_annotation_unavailable')
                self.assertIn(f'本次{label}未保存',detail['message'])
                self.assertIn('稍后重试',detail['message'])
                self.assertNotIn('密钥',detail['message'])
                progress=self.client.get(self.url+'/progress').json()
                self.assertFalse(progress['active'])
                self.assertEqual(progress['last_operation']['outcome'],'failed')
                self.assertIn(f'本次{label}未保存',progress['last_operation']['error'])
                snapshot=self.client.get(self.url).json()
                for field in ('war_state','history_commentary','chat_messages','review','turn_count'):
                    self.assertEqual(snapshot[field],started[field],field)

    def test_documentary_cancel_ignores_an_old_operation_id_while_question_is_active(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        entered, release = Event(), Event()

        def held(*args, **kwargs):
            entered.set()
            if not release.wait(8):
                raise RuntimeError('The documentary cancellation fixture did not release')
            return SimpleNamespace(final_response='这份公开文书可按登记的出处查阅。', events=[])

        self.model.side_effect=held
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(self.client.post,self.url+'/chat',json={'message':'请核对这份文书的出处。'})
            try:
                self.assertTrue(entered.wait(5))
                active=self.client.get(self.url+'/progress').json()
                prior='0'*32 if active['operation_id']!='0'*32 else '1'*32
                self.assertTrue(active['active'])
                stale=self.client.post(self.url+'/cancel',json={'operation_id':prior})
                self.assertFalse(stale.json()['accepted'])
                self.assertEqual(self.client.get(self.url+'/progress').json()['operation_id'],active['operation_id'])
                current=self.client.post(self.url+'/cancel',json={'operation_id':active['operation_id']})
                self.assertTrue(current.json()['accepted'])
            finally:
                release.set()
            result=pending.result(timeout=8)
        self.assertEqual(result.status_code,409)
        self.assertEqual(result.json()['detail']['code'],'documentary_annotation_cancelled')
        self.assertFalse(self.client.get(self.url).json()['chat_messages'])

    def test_documentary_busy_does_not_change_the_active_annotation_or_store_a_result(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        entered, release = Event(), Event()
        question_id, other_id, review_id = 'a'*32, 'b'*32, 'c'*32

        def held(*args, **kwargs):
            entered.set()
            if not release.wait(10):
                raise RuntimeError('The documentary concurrency fixture did not release')
            return SimpleNamespace(final_response='日期和出处见公开文书。', events=[])

        self.model.side_effect = held
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.client.post,self.url+'/chat',json={
                'message':'请核对文书日期。','question_request_id':question_id})
            try:
                self.assertTrue(entered.wait(6))
                active = self.client.get(self.url+'/progress').json()
                self.assertTrue(active['active'])
                self.assertEqual(active['progress']['annotation_request_id'],question_id)
                for endpoint, body, action in (
                    ('chat', {'message':'请核对公开出处。','question_request_id':other_id}, '问答'),
                    ('review', {'review_request_id':review_id}, '复盘'),
                ):
                    with self.subTest(endpoint=endpoint):
                        before = self.model.call_count
                        response = self.client.post(self.url+'/'+endpoint,json=body)
                        self.assertEqual(response.status_code,409)
                        self.assertEqual(response.json()['detail'], {'code':'documentary_annotation_busy',
                            'message':f'模型正在处理其他操作，本次{action}未开始。请稍后手动重试。'})
                        current = self.client.get(self.url+'/progress').json()
                        self.assertEqual(current['operation_id'],active['operation_id'])
                        self.assertEqual(current['progress']['annotation_request_id'],question_id)
                        self.assertEqual(self.model.call_count,before)
            finally:
                release.set()
            result = pending.result(timeout=8)
        self.assertEqual(result.status_code,200,result.text)
        saved = result.json()
        self.assertEqual([item['content'] for item in saved['chat_messages']], ['请核对文书日期。','日期和出处见公开文书。'])
        self.assertNotIn('annotation_request_id',saved['engine_meta'])
        self.assertNotIn('annotation_request_id',self.client.get(self.url+'/progress').json()['progress'])

    def test_documentary_review_exposes_its_request_id_only_while_active(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        self.assertEqual(self.client.post(self.url+'/init').status_code,200)
        entered, release = Event(), Event()
        review_id = 'd'*32

        def held(*args, **kwargs):
            entered.set()
            if not release.wait(10):
                raise RuntimeError('The documentary review fixture did not release')
            return SimpleNamespace(final_response='本条仅说明公开文书的出处。', events=[])

        self.model.side_effect = held
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.client.post,self.url+'/review',json={'review_request_id':review_id})
            try:
                self.assertTrue(entered.wait(6))
                active = self.client.get(self.url+'/progress').json()
                self.assertEqual(active['progress']['annotation_request_id'],review_id)
                self.assertEqual(active['progress']['label'],'战略复盘')
                stopped = self.client.post(self.url+'/cancel',json={'operation_id':active['operation_id']})
                self.assertTrue(stopped.json()['accepted'])
            finally:
                release.set()
            result = pending.result(timeout=8)
        self.assertEqual(result.json()['detail']['code'],'documentary_annotation_cancelled')
        terminal = self.client.get(self.url+'/progress').json()
        self.assertFalse(terminal['active'])
        self.assertNotIn('annotation_request_id',terminal['progress'])
        self.assertFalse(self.client.get(self.url).json()['review']['text'])

    def test_documentary_question_can_be_cancelled_before_checkpoint_publication(self):
        from backend import session_store

        self.main._SESSIONS[self.sid]['persist_roles'] = True
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        original_save = session_store._save

        def cancel_before_publish(*args, **kwargs):
            if kwargs.get('publish') is not None:
                self.main._SESSIONS[self.sid]['active_observer'].cancel_requested = True
            return original_save(*args, **kwargs)

        with patch.object(session_store, '_save', side_effect=cancel_before_publish):
            result = self.client.post(self.url + '/chat', json={'message':'请核对这条文书的出处。未保存标记-729'})
        cancelled_role = self.model.call_args.args[1]
        self.assertEqual(result.status_code, 409, result.text)
        self.assertFalse(self.client.get(self.url).json()['chat_messages'])
        self.assertFalse(session_store.load_checkpoint(self.sid)['chat_messages'])
        self.assertEqual(self.client.get(self.url + '/progress').json()['last_operation']['outcome'], 'cancelled')
        retry = self.client.post(self.url + '/chat', json={'message':'请核对这条文书的日期。'})
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertNotIn('未保存标记-729', self.model.call_args.args[0])
        self.assertNotEqual(self.model.call_args.args[1], cancelled_role)

    def test_role_marker_write_failure_does_not_call_model_or_undo_saved_result(self):
        from backend import documentary_roles, session_store

        session = self.main._SESSIONS[self.sid]
        session['persist_roles'] = True
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        store = documentary_roles._store

        with patch.object(documentary_roles, '_store', side_effect=OSError('fixture role storage unavailable')):
            before = self.model.call_count
            failed = self.client.post(self.url + '/chat', json={'message':'请核对来源目录。'})
            self.assertEqual(failed.status_code, 502, failed.text)
            self.assertIn('尚未调用模型', failed.json()['detail'])
            self.assertEqual(self.model.call_count, before)

        def fail_confirmation(path, data):
            if data['committed']:
                raise OSError('fixture role confirmation unavailable')
            return store(path, data)

        with patch.object(documentary_roles, '_store', side_effect=fail_confirmation):
            result = self.client.post(self.url + '/chat', json={'message':'请核对原件登记。'})
            self.assertEqual(result.status_code, 200, result.text)
        unconfirmed_role = self.model.call_args.args[1]
        self.assertEqual(len(session_store.load_checkpoint(self.sid)['chat_messages']), 2)

        retry = self.client.post(self.url + '/chat', json={'message':'请核对原件日期。'})
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertNotEqual(self.model.call_args.args[1], unconfirmed_role)
        self.assertIn('请核对原件登记。', self.model.call_args.args[0])
        committed = self._committed_role(session, 'chat')
        self.main._SESSIONS.pop(self.sid)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        next_question = self.client.post(self.url + '/chat', json={'message':'请说明文本出处。'})
        self.assertEqual(next_question.status_code, 200, next_question.text)
        self.assertEqual(self.model.call_args.args[1], committed)

    def test_documentary_question_replays_a_saved_request_without_regenerating(self):
        from backend import session_store

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        base = self.client.get(self.url).json()
        archive = base['archive_identity']
        question = '请核对这条公开史料的出处。'
        payload = {'message':question, 'expected_turn':0, 'question_request_id':'1' * 32,
                   'expected_archive_instance':archive['instance'], 'expected_dataset_hash':archive['dataset_hash']}
        first = self.client.post(self.url + '/chat', json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        old_messages = first.json()['chat_messages']
        self.assertEqual(len(old_messages), 2)
        self.assertEqual(old_messages[0]['question_request_id'], payload['question_request_id'])
        checkpoint = session_store.directory() / (self.sid + '.json')
        saved = checkpoint.read_bytes()
        model_calls = self.model.call_count
        self.main._SESSIONS.pop(self.sid)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        replayed = self.client.post(self.url + '/chat', json=payload)
        self.assertEqual(replayed.status_code, 200, replayed.text)
        self.assertEqual(replayed.json()['chat_messages'], old_messages)
        self.assertEqual(self.model.call_count, model_calls)
        self.assertEqual(checkpoint.read_bytes(), saved)

        conflict = self.client.post(self.url + '/chat', json={**payload, 'message':'请核对另一项内容。'})
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json()['detail']['code'], 'documentary_question_conflict')
        self.assertEqual(checkpoint.read_bytes(), saved)
        self.assertEqual(self.model.call_count, model_calls)

        repeated = self.client.post(self.url + '/chat', json={**payload, 'question_request_id':'2' * 32})
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(len(repeated.json()['chat_messages']), 4)
        self.assertEqual(self.model.call_count, model_calls + 1)
        self.assertEqual(self.client.post(self.url + '/next', json={'expected_turn':0}).status_code, 200)
        wrong_frame = self.client.post(self.url + '/chat', json={**payload, 'expected_turn':1})
        self.assertEqual(wrong_frame.status_code, 409, wrong_frame.text)
        self.assertEqual(wrong_frame.json()['detail']['code'], 'documentary_question_conflict')
        self.assertEqual(len(self.client.get(self.url).json()['chat_messages']), 4)

    def test_documentary_annotations_preserve_cancel_status_for_native_abort(self):
        from backend import session_store

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        def aborted(_prompt, _role_id, *, observer, **_kwargs):
            observer.cancel_requested = True
            raise RuntimeError('harness finish_reason=aborted，请检查模型配置')

        for suffix, data, expected in (
            ('/chat', {'message':'请核对文书日期。'}, '已取消史料问答，问题和答复均未保存。'),
            ('/review', {}, '已取消史料复盘，本次结果未保存。'),
        ):
            with self.subTest(annotation=suffix):
                with patch.object(self.h, '_run_brain', side_effect=aborted):
                    response = self.client.post(self.url+suffix, json=data)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.json()['detail'], {'code':'documentary_annotation_cancelled', 'message':expected})
                status = self.client.get(self.url+'/progress').json()['last_operation']
                self.assertEqual(status['outcome'], 'cancelled')
                self.assertEqual(status['error'], expected)
                s = session_store.load_checkpoint(self.sid)
                self.assertEqual(s['failed_operations'][-1]['error'], expected)
                self.assertFalse(s['chat_messages'])
                self.assertIsNone(s['review_text'])

        with patch.object(self.h, '_run_brain', side_effect=RuntimeError('harness finish_reason=aborted')):
            failed = self.client.post(self.url+'/chat', json={'message':'请查看下一份文书出处。'})
        self.assertEqual(failed.status_code, 502)
        self.assertEqual(self.client.get(self.url+'/progress').json()['last_operation']['outcome'], 'failed')

    def test_documentary_review_replays_its_receipt_without_regenerating(self):
        from backend import documentary_receipts, session_store

        self.assertEqual(self.client.post(self.url+'/init').status_code, 200)
        archive = self.client.get(self.url).json()['archive_identity']
        body = {'expected_turn':0, 'expected_archive_instance':archive['instance'],
                'expected_dataset_hash':archive['dataset_hash'], 'review_request_id':'a'*32}
        saved = self.client.post(self.url+'/review', json=body)
        self.assertEqual(saved.status_code, 200, saved.text[:300])
        checkpoint = session_store.directory()/(self.sid+'.json')
        bytes_before = checkpoint.read_bytes()
        count = self.model.call_count
        self.main._SESSIONS.pop(self.sid)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.model.return_value = SimpleNamespace(final_response='重复生成会替换此前保存的文书解读。',events=[])
        repeated = self.client.post(self.url+'/review', json=body)
        self.assertEqual(repeated.status_code, 200, repeated.text[:300])
        self.assertEqual(self.model.call_count, count, 'A persisted documentary review was generated twice')
        self.assertEqual(repeated.json()['review'], saved.json()['review'])
        self.assertEqual(repeated.json()['documentary_review_receipt'], {'request_id':'a'*32,'status':'current'})
        self.assertEqual(checkpoint.read_bytes(), bytes_before)

        # The user may explicitly make a new review. An older retry can
        # confirm completion but must not replace the currently visible result.
        replacement = self.client.post(self.url+'/review', json={**body,'review_request_id':'b'*32})
        self.assertEqual(replacement.status_code, 200, replacement.text[:300])
        after = checkpoint.read_bytes()
        self.assertEqual(self.model.call_count, count + 1)
        stale = self.client.post(self.url+'/review', json=body)
        self.assertEqual(stale.status_code, 200, stale.text[:300])
        self.assertEqual(stale.json()['review'], replacement.json()['review'])
        self.assertEqual(stale.json()['documentary_review_receipt'], {'request_id':'a'*32,'status':'superseded'})
        self.assertEqual(self.model.call_count, count + 1)
        self.assertEqual(checkpoint.read_bytes(), after)

        exported = self.client.get(self.url+'/export').json()
        exported['session'][documentary_receipts.REVIEW_FIELD]['current'] = 'c'*32
        invalid = self.client.post('/api/sessions/import/preview', json={'export':exported})
        self.assertEqual(invalid.status_code, 422, invalid.text[:300])
        self.assertIn('史料复盘的请求回执格式无效',invalid.json()['detail'])
        self.assertEqual(checkpoint.read_bytes(), after)
        self.assertEqual(self.client.post(self.url+'/next', json={'expected_turn':0}).status_code, 200)
        after_advance = checkpoint.read_bytes()
        wrong_frame = self.client.post(self.url+'/review', json={**body,'expected_turn':1})
        self.assertEqual(wrong_frame.status_code, 409, wrong_frame.text)
        self.assertEqual(wrong_frame.json()['detail']['code'], 'documentary_review_conflict')
        self.assertEqual(self.model.call_count, count + 2)
        self.assertEqual(checkpoint.read_bytes(), after_advance)

    def test_documentary_review_keeps_source_binding_without_battle_ledger_summary(self):
        from backend import session_store

        first = self.client.post(self.url+'/init').json()
        dataset = first['archive_identity']['dataset_hash']
        self.model.return_value = SimpleNamespace(final_response='这是来源文书解读，不能作为数值推演结果。',events=[])
        response = self.client.post(self.url+'/review')
        self.assertEqual(response.status_code, 200, response.text[:200])
        review = response.json()['review']
        self.assertNotIn('状态核对摘要（程序生成）', review['text'], 'A source review must not present a battle ledger')
        self.assertEqual(review['text'], '这是来源文书解读，不能作为数值推演结果。')
        self.assertEqual(review['archive_context'], {'dataset_hash':dataset,'cursor':0})
        self.assertIn('文献出处', self.model.call_args.args[0])
        advanced = self.client.post(self.url+'/next', json={'expected_turn':0})
        self.assertEqual(advanced.status_code, 200, advanced.text[:200])
        self.assertEqual(advanced.json()['turn_count'], 1)
        self.assertEqual(advanced.json()['review'], review)
        self.main._SESSIONS.pop(self.sid)
        self.assertEqual(self.client.get(self.url).json()['review'], review)
        saved = session_store.load_checkpoint(self.sid)
        self.assertEqual(saved['review_audit']['archive_context'], review['archive_context'])

        export = self.client.get(self.url+'/export').json()
        mismatched = copy.deepcopy(export)
        mismatched['session']['review_audit']['archive_context']['dataset_hash'] = '0' * 64
        rejected = self.client.post('/api/sessions/import/preview', json={'export':mismatched})
        self.assertEqual(rejected.status_code, 422, rejected.text[:200])
        self.assertIn('史料复盘与所属档案条目不一致', rejected.json()['detail'])

        # Existing backups have review text but not a recorded source frame.
        export['session']['review_audit'] = {'version':1,'status':'screened'}
        self.assertEqual(self.client.delete(self.url).status_code, 200)
        legacy = self.client.post('/api/sessions/import', json={'export':export})
        self.assertEqual(legacy.status_code, 200, legacy.text[:200])
        old_review = self.client.get(self.url).json()['review']
        self.assertEqual(old_review['text'], review['text'])
        self.assertNotIn('archive_context', old_review)

    def test_held_documentary_delete_reports_pending_and_preserves_failed_checkpoint(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store

        self.assertEqual(self.client.post(self.url+'/init').status_code,200)
        old = self.client.get(self.url).json()['archive_identity']
        checkpoint = session_store.directory()/(self.sid+'.json')
        original = checkpoint.read_bytes()
        started,release = Event(),Event()

        def fail_delete(sid):
            self.assertEqual(sid,self.sid)
            started.set()
            if not release.wait(8):
                raise AssertionError('The fixture did not release deletion')
            raise OSError('isolated deletion failure')

        with patch.object(session_store,'remove',side_effect=fail_delete), ThreadPoolExecutor(2) as workers:
            deleting=workers.submit(self.client.delete,self.url)
            try:
                self.assertTrue(started.wait(5))
                status=workers.submit(self.client.get,self.url+'/progress?check=deletion').result(4)
                self.assertEqual(status.status_code,200,status.text)
                self.assertTrue(status.json()['archive_delete_pending'])
                self.assertEqual(status.json()['archive_identity'],old)
                duplicate=workers.submit(self.client.delete,self.url).result(4)
                self.assertEqual(duplicate.status_code,409,duplicate.text)
                self.assertEqual(checkpoint.read_bytes(),original)
            finally:
                release.set()
            failed=deleting.result(5)
            self.assertEqual(failed.status_code,500,failed.text)
            self.assertEqual(failed.json()['detail']['code'],'saved_session_delete_failed')
        self.assertEqual(checkpoint.read_bytes(),original)
        status=self.client.get(self.url+'/progress?check=deletion').json()
        self.assertNotIn('archive_delete_pending',status)
        self.assertEqual(status['archive_identity'],old)
        self.assertEqual(self.client.delete(self.url).status_code,200)

    def test_documentary_import_rejects_misbound_question_origin_without_hiding_legacy_text(self):
        from backend import checkpoint_codec, session_store

        self.assertEqual(self.client.post(self.url+'/init').status_code, 200)
        self.assertEqual(self.client.post(self.url+'/next', json={'expected_turn':0}).status_code, 200)
        current = self.client.get(self.url).json()
        identity = current['archive_identity']
        asked = self.client.post(self.url+'/chat', json={'message':'请核对这份公开史料的出处。',
            'expected_turn':1, 'expected_archive_instance':identity['instance'],
            'expected_dataset_hash':identity['dataset_hash'], 'question_request_id':'9'*32})
        self.assertEqual(asked.status_code, 200, asked.text[:200])
        export = self.client.get(self.url+'/export').json()
        question, answer = export['session']['chat_messages']
        self.assertEqual(answer['archive_context'], {'dataset_hash':identity['dataset_hash'],'cursor':1})
        for edit in ({'cursor':0},{'cursor':2},{'cursor':True},{'dataset_hash':'0'*64}):
            with self.subTest(edit=edit):
                invalid = copy.deepcopy(export)
                invalid['session']['chat_messages'][-1]['archive_context'].update(edit)
                invalid['session']['id'] = '9ab5a0f25e3d'
                for endpoint in ('/api/sessions/import/preview','/api/sessions/import'):
                    result = self.client.post(endpoint,json={'export':invalid})
                    self.assertEqual(result.status_code,422,(endpoint,result.text[:220]))
                    self.assertIn('史料问答与所属档案条目不一致',result.json()['detail'])
                self.assertFalse((session_store.directory()/'9ab5a0f25e3d.json').exists())

        # A checkpoint accepted by an older version remains readable without
        # presenting the incorrect origin or silently altering the saved text.
        checkpoint = session_store.directory()/(self.sid+'.json')
        saved = checkpoint_codec.decode_checkpoint_text(checkpoint.read_text())
        saved['chat_messages'][-1]['archive_context']['cursor'] = 0
        checkpoint.write_text(json.dumps(checkpoint_codec.encode(saved),ensure_ascii=False))
        original = checkpoint.read_bytes()
        self.main._SESSIONS.pop(self.sid)
        reopened = self.client.get(self.url)
        self.assertEqual(reopened.status_code, 200, reopened.text[:200])
        self.assertEqual(reopened.json()['chat_messages'][0], question)
        self.assertEqual(reopened.json()['chat_messages'][1], {k:v for k,v in answer.items() if k!='archive_context'})
        for compact in ('false','true'):
            corrected = self.client.get(self.url+'/export?compact='+compact).json()
            self.assertEqual(checkpoint_codec.decode(corrected)['chat_messages'],reopened.json()['chat_messages'])
            preview = self.client.post('/api/sessions/import/preview', json={'export':corrected})
            self.assertEqual(preview.status_code, 200, preview.text[:200])
            self.assertTrue(preview.json()['conflict'])
        self.assertEqual(checkpoint.read_bytes(), original)

    def test_trimmed_documentary_question_receipt_survives_cold_reload_without_regeneration(self):
        from backend import checkpoint_codec, documentary_receipts, session_store

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        base = self.client.get(self.url).json()['archive_identity']
        original = {'message':'请核对第一份文书的出处。', 'expected_turn':0, 'question_request_id':'a' * 32,
                    'expected_archive_instance':base['instance'], 'expected_dataset_hash':base['dataset_hash']}
        for index in range(21):
            payload = original if index == 0 else {**original, 'message':f'请核对课堂笔记第 {index} 条。',
                                                     'question_request_id':format(index, '032x')}
            self.assertEqual(self.client.post(self.url + '/chat', json=payload).status_code, 200)
        checkpoint = session_store.directory() / (self.sid + '.json')
        saved = checkpoint.read_bytes()
        before = self.model.call_count
        self.main._SESSIONS.pop(self.sid)
        reopened = self.client.get(self.url).json()
        self.assertEqual(len(reopened['chat_messages']), 40)
        self.assertNotIn(original['message'], [row.get('content') for row in reopened['chat_messages']])

        retried = self.client.post(self.url + '/chat', json=original)
        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertEqual(self.model.call_count, before, 'Retry regenerated a previously committed answer')
        self.assertEqual(retried.json()['chat_messages'], reopened['chat_messages'])
        self.assertEqual(retried.json()['documentary_question_receipt'], {
            'request_id':original['question_request_id'], 'status':'trimmed',
        })
        self.assertEqual(checkpoint.read_bytes(), saved)
        conflict = self.client.post(self.url + '/chat', json={**original, 'message':'请核对另一份文书。'})
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json()['detail']['code'], 'documentary_question_conflict')
        self.assertEqual(self.model.call_count, before)
        self.assertEqual(checkpoint.read_bytes(), saved)

        for suffix in ('', '?compact=true'):
            with self.subTest(backup=suffix):
                response = self.client.get(self.url + '/export' + suffix)
                self.assertEqual(response.status_code, 200, response.text[:200])
                export = response.json()
                payload = checkpoint_codec.decode(export)
                receipts = payload[documentary_receipts.FIELD]
                self.assertEqual(receipts, {original['question_request_id']:
                    documentary_receipts.identity(original['message'], 0)})
                receipts[original['question_request_id']]['cursor'] = True
                bad = self.client.post('/api/sessions/import/preview', json={
                    'export':checkpoint_codec.encode(payload),
                })
                self.assertEqual(bad.status_code, 422, bad.text)
                self.assertIn('旧请求回执格式无效', bad.json()['detail'])

                self.assertEqual(self.client.delete(self.url).status_code, 200)
                restored = self.client.post('/api/sessions/import', json={'export':export})
                self.assertEqual(restored.status_code, 200, restored.text[:200])
                bound = self.client.get(self.url).json()['archive_identity']
                replay = self.client.post(self.url + '/chat', json={**original, 'expected_archive_instance':bound['instance']})
                self.assertEqual(replay.status_code, 200, replay.text[:200])
                self.assertEqual(replay.json()['documentary_question_receipt']['status'], 'trimmed')
                self.assertEqual(self.model.call_count, before)

    def test_documentary_question_keeps_its_original_source_even_without_tool_links(self):
        from backend import extensions, session_store

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        original = self.client.get(self.url).json()
        identity = original['archive_identity']
        with patch.object(extensions, 'public_tool_results', return_value=[]):
            answer = self.client.post(self.url + '/chat', json={'message':'请说明原文记载的精度。'})
        self.assertEqual(answer.status_code, 200, answer.text)
        record = answer.json()['chat_messages'][-1]
        self.assertEqual(record['archive_context'], {'dataset_hash':identity['dataset_hash'], 'cursor':0})
        self.assertNotIn('archive_evidence', record)
        advanced = self.client.post(self.url + '/next', json={'expected_turn':0})
        self.assertEqual(advanced.status_code, 200, advanced.text)
        self.assertEqual(advanced.json()['chat_messages'][-1], record)
        checkpoint = session_store.directory() / (self.sid + '.json')
        before = checkpoint.read_bytes()
        preview = self.client.get(self.url + '/history-events/0', params={
            'dataset_hash':identity['dataset_hash'], 'expected_archive_instance':identity['instance'],
        })
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertTrue(preview.json()['readonly'])
        self.assertEqual(preview.json()['replay']['event'], original['war_state']['history_replay']['event'])
        self.assertEqual(preview.json()['committed_cursor'], 1)
        self.assertEqual(checkpoint.read_bytes(), before)
        self.assertEqual(session_store.load_checkpoint(self.sid)['chat_messages'][-1], record)

    def test_documentary_role_memory_uses_the_local_registration_not_the_portable_id(self):
        from backend import session_store

        original = self.main._SESSIONS[self.sid]
        original['persist_roles'] = True
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        role_base = self.main._brain_role_id(original, 'chat')
        role = self._committed_role(original, 'chat')
        strategist = self.main._brain_role_id(original, 'strategist')
        self.assertEqual(self.model.call_args.args[1], role)
        self.assertEqual(self.main._brain_role_id(session_store.load_checkpoint(self.sid), 'chat'), role_base)
        bookmark = self.client.get(self.url + '/export?compact=true').json()

        self.assertEqual(self.client.post(self.url + '/chat', json={'message':'请核对当前公开文书的日期。'}).status_code, 200)
        self.assertEqual(self.model.call_args.args[1], role)
        self.assertEqual(self.client.delete(self.url).status_code, 200)
        restored = self.client.post('/api/sessions/import', json={'export':bookmark})
        self.assertEqual(restored.status_code, 200, restored.text)
        replacement = self.main._SESSIONS[self.sid]
        self.assertEqual(replacement['role_epoch'], original['role_epoch'])
        self.assertEqual(replacement['source_replay_snapshot'], original['source_replay_snapshot'])
        self.assertFalse(replacement['chat_messages'])
        self.assertNotEqual(self.main._brain_role_id(replacement, 'chat'), role_base)
        self.assertNotEqual(self.main._brain_role_id(replacement, 'strategist'), strategist)
        self.assertEqual(self.client.post(self.url + '/chat', json={'message':'请核对本条史料的出处。'}).status_code, 200)
        self.assertEqual(self.model.call_args.args[1], self._committed_role(replacement, 'chat'))
        self.assertNotEqual(self.model.call_args.args[1], role)

        legacy = dict(original)
        legacy.pop(self.main._LOCAL_ARCHIVE_INSTANCE, None)
        unsafe_old_scope = self.h.role_session_id(f"{legacy['id']}e{legacy['role_epoch']}", 'chat')
        self.assertNotEqual(self.main._brain_role_id(legacy, 'chat'), unsafe_old_scope)
        self.assertEqual(self.main._brain_role_id(legacy, 'chat'),
                         self.main._brain_role_id(copy.deepcopy(legacy), 'chat'))

    def test_documentary_backup_requires_the_commentary_to_match_its_frozen_entry(self):
        from backend import checkpoint_codec, session_store

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        self.assertEqual(self.client.post(self.url + '/next', json={'expected_turn': 0}).status_code, 200)
        before = self.client.get(self.url).json()
        exports = [self.client.get(self.url + '/export' + suffix).json()
                   for suffix in ('', '?compact=true')]
        original = session_store.directory() / (self.sid + '.json')
        original_bytes = original.read_bytes()
        model_calls = self.model.call_count

        # A backup may be a valid JSON envelope while its declared explanation
        # points to a different entry. Both preview and commit must reject it.
        valid_session = checkpoint_codec.decode(exports[0])
        good = valid_session['history_commentary']
        for record in ({**good, 'cursor': 0}, {**good, 'dataset_hash': 'f' * 64},
                       {**good, 'explanation': ' '}, {**good, 'scope': 'unknown'}, None):
            corrupt = {**valid_session, 'history_commentary': record}
            document = checkpoint_codec.encode(corrupt)
            for route in ('/api/sessions/import/preview', '/api/sessions/import'):
                with self.subTest(route=route, record=record):
                    response = self.client.post(route, json={'document_json': json.dumps(document)})
                    self.assertEqual(response.status_code, 422, response.text)
                    self.assertIn('讲解记录与封存史料条目不一致', response.json()['detail'])
        self.assertEqual(original.read_bytes(), original_bytes)
        self.main._SESSIONS.pop(self.sid)
        for index, document in enumerate(exports):
            target = Path(self.root.name) / f'transfer-{index}'
            payload = {'document_json': json.dumps(document)}
            with patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': str(target)}):
                preview = self.client.post('/api/sessions/import/preview', json=payload)
                self.assertEqual(preview.status_code, 200, preview.text)
                self.assertFalse(preview.json()['conflict'])
                self.assertFalse(list(target.glob('*.json')))
                imported = self.client.post('/api/sessions/import', json=payload)
                self.assertEqual(imported.status_code, 200, imported.text)
                after = self.client.get(self.url).json()
                for field in ('turn_count', 'war_state', 'history', 'history_commentary'):
                    self.assertEqual(after[field], before[field])
                # Older exports did not separate generated prose into a field.
                # They remain readable through the existing history report.
                legacy = dict(valid_session)
                legacy.pop('history_commentary')
                compatible = self.client.post('/api/sessions/import/preview',
                    json={'export': checkpoint_codec.encode(legacy)})
                self.assertEqual(compatible.status_code, 200, compatible.text)
                self.main._SESSIONS.pop(self.sid)
        self.assertEqual(original.read_bytes(), original_bytes)
        self.assertEqual(self.model.call_count, model_calls)

    def test_source_only_replay_uses_frozen_frames_without_either_engine(self):
        from backend import afsim_history, session_store
        from gentactix import history_replay
        self.model.side_effect = AssertionError('Source-only reading must not call DSH')
        source = self.main._SESSIONS[self.sid]
        request = {'scenario': '仅浏览史料', 'battle': source['battle_choice'],
                   'product_mode': 'analysis', 'simulation_mode': 'replay',
                   'execution_backend': 'narrative', 'historical_source_version': '1.1.0',
                   'history_source_only': True}
        created = self.client.post('/api/sessions', json=request)
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        path = '/api/sessions/' + sid
        session = self.main._SESSIONS[sid]
        with patch.object(afsim_history, 'execute', side_effect=AssertionError('Source-only reading must not call AFSIM')) as afsim:
            for cursor in (0, 1):
                with patch.object(session_store, 'commit_source_reading',
                                  wraps=session_store.commit_source_reading) as commit:
                    response = self.client.post(path + ('/next' if cursor else '/init'),
                                                json={'expected_turn': 0} if cursor else {})
                    commit.assert_called_once()
                self.assertEqual(response.status_code, 200, response.text)
                snapshot = response.json()
                self.assertTrue(snapshot['settings']['history_source_only'])
                self.assertEqual(snapshot['war_state'], history_replay.frame_for_session(session, cursor))
                self.assertNotIn('DSH节点分析', snapshot['history'][0])
            self.assertEqual(self.client.post(path + '/chat', json={'message': '讲解'}).status_code, 409)
            self.assertEqual(self.client.post(path + '/review').status_code, 409)
            proposal = {'revision': 0, 'turn': 1, 'world_version': 'source-frame', 'text': '标注'}
            blocked = self.client.post(path + '/plotting/propose', json=proposal)
            self.assertEqual(blocked.status_code, 409)
            self.assertIn('纯史料', blocked.json()['detail'])
            self.assertEqual(self.client.post(path + '/next', json={'expected_turn': 0}).status_code, 409)
            checkpoint = session_store.directory() / (sid + '.json')
            unpublished_trace = Path(os.environ['GENTACTIX_TRACE_DIR']) / sid / 'epoch-0' / 'turn-000002.json'
            saved_bytes = checkpoint.read_bytes()
            before = session_store.serializable(session)
            with patch.object(session_store, '_save', side_effect=OSError('fixture write failure')) as write:
                failed = self.client.post(path + '/next', json={'expected_turn': 1})
                self.assertEqual(failed.status_code, 502, failed.text)
                write.assert_called_once()
            self.assertEqual(session_store.serializable(session), before)
            self.assertEqual(checkpoint.read_bytes(), saved_bytes)
            self.assertFalse(unpublished_trace.exists())
            retry = self.client.post(path + '/next', json={'expected_turn': 1})
            self.assertEqual(retry.status_code, 200, retry.text)
            self.assertEqual(retry.json()['turn_count'], 2)
            self.assertEqual(len(session['trajectory']), 3)
            self.assertTrue(unpublished_trace.is_file())
            afsim.assert_not_called()
        self.model.assert_not_called()
        loaded, errors = session_store.load_all()
        self.assertFalse(errors)
        self.assertTrue(loaded[sid]['history_source_only'])
        self.assertNotIn('history_commentary', loaded[sid])
        self.assertEqual(loaded[sid]['war_state'], session['war_state'])
        forged = copy.deepcopy(loaded[sid])
        forged['execution_backend'] = 'afsim'
        with self.assertRaisesRegex(ValueError, '纯史料'):
            session_store.validate(forged)
        restarted = self.client.post(path + '/init')
        self.assertEqual(restarted.status_code, 200, restarted.text)
        loaded, errors = session_store.load_all()
        self.assertFalse(errors)
        reset = loaded[sid]
        self.assertEqual(reset['turn_count'], 0)
        self.assertEqual(reset['role_epoch'], 1)
        self.assertIsNone(reset['last_war_state'])
        self.assertEqual([row['epoch'] for row in reset['trajectory']], [1])
        self.model.assert_not_called()

    def test_source_only_checkpoint_validates_the_pin_without_materializing_an_unused_roster(self):
        from backend import session_store
        from gentactix import historical_initial

        created = self.client.post('/api/sessions', json={
            'scenario': '封存资料只读校验', 'battle': self.main._SESSIONS[self.sid]['battle_choice'],
            'product_mode': 'analysis', 'simulation_mode': 'replay',
            'history_source_only': True, 'historical_source_version': '1.1.0',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        session = self.main._SESSIONS[sid]
        with patch.object(historical_initial, '_materialize', side_effect=AssertionError('Unused roster')):
            session_store.validate(session)
            tampered = session_store.serializable(session)
            tampered['source_replay_snapshot']['initial']['phase_id'] = 'missing'
            with self.assertRaisesRegex(ValueError, '未知历史初始阶段'):
                session_store.validate(tampered)
        self.assertEqual(self.client.post(f'/api/sessions/{sid}/init').status_code, 200)
        self.assertEqual(self.client.post(f'/api/sessions/{sid}/next', json={'expected_turn': 0}).status_code, 200)
        with patch.object(historical_initial, 'restore', wraps=historical_initial.restore) as restore:
            session_store.validate(session)
        self.assertEqual(restore.call_count, 1)
        tampered = session_store.serializable(session)
        tampered['last_war_state']['current_time'] = '错误日期'
        with self.assertRaisesRegex(ValueError, '固定史料帧被改写'):
            session_store.validate(tampered)
        for field, index in (('war_state', 1), ('last_war_state', 0)):
            with self.subTest(field=field):
                tampered = session_store.serializable(session)
                changed = copy.deepcopy(tampered[field])
                changed['afsim'] = {'status': 'injected'}
                tampered[field] = changed
                tampered['trajectory'][index]['after'] = changed
                if field == 'last_war_state':
                    tampered['trajectory'][index + 1]['before'] = changed
                with self.assertRaisesRegex(ValueError, '第 .* 条史料阅读帧'):
                    session_store.validate(tampered)

    def test_source_only_step_checks_and_serializes_the_same_candidate_once(self):
        from backend import session_store

        created = self.client.post('/api/sessions', json={
            'scenario': '史料事务编码检查', 'battle': self.main._SESSIONS[self.sid]['battle_choice'],
            'product_mode': 'analysis', 'simulation_mode': 'replay',
            'history_source_only': True, 'historical_source_version': '1.1.0',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        address = '/api/sessions/' + sid
        self.assertEqual(self.client.post(address + '/init').status_code, 200)
        session = self.main._SESSIONS[sid]
        path = session_store.directory() / (sid + '.json')
        previous = path.read_bytes()
        captured = []
        original = json.dumps

        def count(value, *args, **kwargs):
            if isinstance(value, dict) and value.get('id') == sid and value.get('turn_count') == 1:
                captured.append(kwargs.get('allow_nan'))
            return original(value, *args, **kwargs)

        with patch.object(session_store.json, 'dumps', side_effect=count):
            result = self.client.post(address + '/next', json={'expected_turn': 0})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(captured, [False])
        self.assertNotEqual(path.read_bytes(), previous)

        previous = path.read_bytes()
        old = session_store.serializable(session)
        prepare = self.main.extensions.prepare_record

        def invalid(*args, **kwargs):
            return {**prepare(*args, **kwargs), 'test_invalid_value': float('nan')}

        with patch.object(self.main.extensions, 'prepare_record', side_effect=invalid):
            rejected = self.client.post(address + '/next', json={'expected_turn': 1})
        self.assertEqual(rejected.status_code, 409, rejected.text)
        self.assertEqual(session_store.serializable(session), old)
        self.assertEqual(path.read_bytes(), previous)
        self.assertEqual(self.client.post(address + '/next', json={'expected_turn': 1}).status_code, 200)

    def test_source_checkpoint_restore_reuses_finite_wire_check_for_its_signature(self):
        import base64
        import zlib
        from backend import checkpoint_codec, session_store

        created = self.client.post('/api/sessions', json={
            'scenario': '史料恢复编码检查', 'battle': self.main._SESSIONS[self.sid]['battle_choice'],
            'product_mode': 'analysis', 'simulation_mode': 'replay',
            'history_source_only': True, 'historical_source_version': '1.1.0',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        with patch.object(checkpoint_codec, 'ARCHIVE_COMPRESSION_MIN_BYTES', 1):
            self.assertEqual(self.client.post(f'/api/sessions/{sid}/init').status_code, 200)
        path = session_store.directory() / (sid + '.json')
        raw = path.read_bytes()
        document = json.loads(raw)
        self.assertEqual(document['format'], checkpoint_codec.ARCHIVE_V3)
        original = json.dumps
        captured = []

        def count(value, *args, **kwargs):
            if isinstance(value, dict) and value.get('id') == sid:
                captured.append(kwargs.get('allow_nan'))
            return original(value, *args, **kwargs)

        with patch.object(session_store.json, 'dumps', side_effect=count):
            loaded, errors = session_store.load_all()
        self.assertEqual(errors, [])
        self.assertEqual(captured, [False])
        self.assertEqual(loaded[sid]['war_state'], self.main._SESSIONS[sid]['war_state'])
        self.assertEqual(path.read_bytes(), raw)

        wire = zlib.decompress(base64.b64decode(document['session_zlib']))
        # Valid JSON numeric syntax, but the parser produces a non-finite value.
        unsafe = wire[:-1] + b',"test_invalid_value":1e999}'
        malformed = checkpoint_codec._wire({
            **document, 'session_zlib': base64.b64encode(zlib.compress(unsafe)).decode('ascii'),
            'session_digest': checkpoint_codec._sha(unsafe), 'expanded_bytes': len(unsafe),
        })
        path.write_bytes(malformed)
        loaded, errors = session_store.load_all()
        self.assertNotIn(sid, loaded)
        self.assertIn(path.name, errors)
        self.assertEqual(path.read_bytes(), malformed)

    def test_source_only_trace_uses_compact_lossless_json(self):
        created = self.client.post('/api/sessions', json={
            'scenario': '固定史料原始轨迹', 'battle': self.main._SESSIONS[self.sid]['battle_choice'],
            'product_mode': 'analysis', 'simulation_mode': 'replay',
            'history_source_only': True, 'historical_source_version': '1.1.0',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        self.assertEqual(self.client.post(f'/api/sessions/{sid}/init').status_code, 200)
        self.assertEqual(self.client.post(f'/api/sessions/{sid}/next', json={'expected_turn': 0}).status_code, 200)
        traces = Path(os.environ['GENTACTIX_TRACE_DIR']) / sid / 'epoch-0'
        session = self.main._SESSIONS[sid]
        for record in session['trajectory']:
            raw = (traces / f"turn-{record['turn']:06d}.json").read_text()
            expected = json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            self.assertTrue(raw == expected, '固定史料轨迹须使用紧凑且内容等价的 JSON')
        last = session['trajectory'][-1]
        for field, world in (('after', session['war_state']), ('before', session['last_war_state'])):
            self.assertEqual(last[field], world)
            self.assertIsNot(last[field], world)
            self.assertIsNot(last[field]['history_replay'], world['history_replay'])
            self.assertIs(last[field]['history_replay']['source_snapshot'],
                          session['source_replay_snapshot']['pack'])

    def test_source_only_checkpoint_rejects_altered_early_frames_with_consistent_neighbours(self):
        from backend import checkpoint_codec, session_store
        from gentactix import history_replay

        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        pin = history_replay.pin(battle, version='1.5.4')
        target = next(i for i, row in enumerate(pin['pack']['events'])
                      if row.get('archive_entry_id') == 'reunion-reg1-sept18')
        frames = [history_replay.frame_pinned(pin, i) for i in range(target + 3)]
        session = self.main._new_session('早期史料存档校验', '1小时', False, battle, False, False)
        session.update(history_source_only=True, product_mode='analysis', simulation_mode='replay',
                       source_replay_snapshot=pin, turn_count=len(frames) - 1, role_epoch=0,
                       war_state=frames[-1], last_war_state=frames[-2],
                       history=[row['situation_report'] for row in reversed(frames)],
                       trajectory=[dict(turn=i, epoch=0, after=frame, report=frame['situation_report'],
                                        before=copy.deepcopy(frames[i-1]) if i else None)
                                   for i, frame in enumerate(frames)])
        session_store.validate(session)
        original = session_store.serializable(session)
        untouched = self.client.post('/api/sessions/import/preview',
                                     json={'format': checkpoint_codec.V1, 'session': original})
        self.assertEqual(untouched.status_code, 200, untouched.text)
        for field, replace in (
            ('文书地点', lambda frame: frame['history_replay']['document_places'][0].update(name='误写地名')),
            ('部队出处', lambda frame: frame['red_units'][0]['historical_evidence'][0].update(locator='误写出处')),
            ('绑定状态', lambda frame: frame['history_replay']['event_binding_status'].update(live_deployment=True)),
        ):
            with self.subTest(field=field):
                modified = copy.deepcopy(original)
                replace(modified['trajectory'][target]['after'])
                replace(modified['trajectory'][target + 1]['before'])
                self.assertEqual(modified['trajectory'][target]['after'], modified['trajectory'][target + 1]['before'])
                with self.assertRaisesRegex(ValueError, f'第 {target + 1} 条史料阅读帧'):
                    session_store.validate(modified)
                candidate = checkpoint_codec.encode(modified)
                checkpoint = session_store.directory() / (modified['id'] + '.json')
                for endpoint in ('/api/sessions/import/preview', '/api/sessions/import'):
                    rejected = self.client.post(endpoint, json=candidate)
                    self.assertEqual(rejected.status_code, 422, rejected.text)
                    self.assertIn(f'第 {target + 1} 条史料阅读帧', rejected.json()['detail'])
                self.assertFalse(checkpoint.exists())
                checkpoint.write_text(json.dumps(candidate), encoding='utf-8')
                saved = checkpoint.read_bytes()
                restored, errors = session_store.load_all()
                self.assertIn(checkpoint.name, errors)
                self.assertNotIn(modified['id'], restored)
                self.assertEqual(checkpoint.read_bytes(), saved)
                checkpoint.unlink()

    def test_source_only_archive_rejects_invalid_positions_in_every_saved_copy(self):
        from backend import checkpoint_codec, session_store

        created = self.client.post('/api/sessions/fixed-launch', json={
            'launch_id':'a3'*16, 'battle':'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
            'source_version':'1.2.4',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        address = '/api/sessions/' + sid
        self.assertEqual(self.client.post(address + '/next', json={'expected_turn':0}).status_code, 200)
        export = self.client.get(address + '/export')
        self.assertEqual(export.status_code, 200, export.text)
        session = export.json()['session']
        total = session['war_state']['history_replay']['total']
        self.assertEqual(self.client.delete(address).status_code, 200)
        mutations = (
            (('war_state',), 'cursor', True, '当前存档'),
            (('last_war_state',), 'cursor', False, '上一条存档'),
            (('trajectory',1,'before'), 'cursor', False, '第 2 条记录的前序史料'),
            (('trajectory',0,'after'), 'total', float(total), '第 1 条阅读记录'),
        )
        checkpoint = session_store.directory() / (sid + '.json')
        for path, field, value, label in mutations:
            with self.subTest(path=path, field=field):
                invalid = copy.deepcopy(session)
                frame = invalid
                for key in path:
                    frame = frame[key]
                frame['history_replay'][field] = value
                # Python's ordinary equality misses all of these changes.
                self.assertEqual(invalid, session)
                for document, fmt in ((dict(format=checkpoint_codec.V1, session=invalid), checkpoint_codec.V1),
                                      (checkpoint_codec.encode(invalid), checkpoint_codec.V2)):
                    self.assertEqual(document['format'], fmt)
                    raw = json.dumps(document, ensure_ascii=False)
                    for suffix in ('/preview', ''):
                        rejected = self.client.post('/api/sessions/import'+suffix, json={'document_json':raw})
                        self.assertEqual(rejected.status_code, 422, rejected.text)
                        self.assertIn(label+'的史料条号或总条数无效', rejected.json()['detail'])
                    self.assertFalse(checkpoint.exists())
                    self.assertNotIn(sid, self.main._SESSIONS)
                checkpoint.write_text(raw, encoding='utf-8')
                before = checkpoint.read_bytes()
                try:
                    with self.assertRaisesRegex(session_store.CheckpointUnreadable, '存档内容未通过当前版本的结构校验'):
                        session_store.load_checkpoint(sid)
                    self.assertEqual(checkpoint.read_bytes(), before)
                finally:
                    checkpoint.unlink()
        valid = self.client.post('/api/sessions/import/preview', json={'export':export.json()})
        self.assertEqual(valid.status_code, 200, valid.text)
        self.assertEqual(valid.json()['historical_replay']['cursor'], 1)
        self.assertFalse(checkpoint.exists())
        self.model.assert_not_called()

    def test_archival_event_preview_does_not_advance_or_persist(self):
        from backend import afsim_history, session_store
        from gentactix import historical_initial, history_replay
        created = self.client.post('/api/sessions', json={
            'scenario': '史料查阅测试', 'battle': self.main._SESSIONS[self.sid]['battle_choice'],
            'product_mode': 'analysis', 'simulation_mode': 'replay',
            'history_source_only': True, 'historical_source_version': '1.1.0',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        address = '/api/sessions/' + sid
        self.assertEqual(self.client.post(address + '/init').status_code, 200)
        session = self.main._SESSIONS[sid]
        before = session_store.serializable(session)
        checkpoint = session_store.directory() / (sid + '.json')
        raw = checkpoint.read_bytes()
        trace_dir = os.environ['GENTACTIX_TRACE_DIR']
        traces = {p.relative_to(trace_dir).as_posix(): p.read_bytes() for p in Path(trace_dir).rglob('*.json')}
        source_hash = before['war_state']['history_replay']['dataset_hash']
        path = address + '/history-events/'
        expected = history_replay.frame_for_session(session, 3)
        different_archive = history_replay.pin(session['battle_choice'], version='1.0.0')
        with (patch.object(history_replay, 'dataset', side_effect=AssertionError('Live sources not needed')),
              patch.object(historical_initial, '_materialize', side_effect=AssertionError('Preview must not build a roster')),
              patch.object(session_store, 'save', side_effect=AssertionError('Preview must not save')) as save,
              patch.object(afsim_history, 'execute', side_effect=AssertionError('Preview must not execute')) as afsim):
            response = self.client.get(path + '3', params={'dataset_hash': source_hash})
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            archived = dict(expected['history_replay'])
            archived.pop('source_snapshot')
            self.assertEqual(payload['replay'], archived)
            self.assertEqual(payload['timeline'], history_replay.timeline_context(expected))
            self.assertEqual(payload['committed_cursor'], 0)
            self.assertTrue(payload['readonly'])
            self.assertEqual(self.client.get(path + '3', params={'dataset_hash': '0' * 64}).status_code, 409)
            self.assertEqual(self.client.get(path + '999', params={'dataset_hash': source_hash}).status_code, 404)
            self.assertEqual(self.client.get(self.url + '/history-events/0',
                                             params={'dataset_hash': source_hash}).status_code, 409)
            with patch.dict(session, {'source_replay_snapshot': different_archive}):
                self.assertEqual(self.client.get(path + '3', params={'dataset_hash': source_hash}).status_code, 409)
            save.assert_not_called()
            afsim.assert_not_called()
        self.model.assert_not_called()
        self.assertEqual(session_store.serializable(session), before)
        self.assertEqual(checkpoint.read_bytes(), raw)
        self.assertEqual({p.relative_to(trace_dir).as_posix(): p.read_bytes() for p in Path(trace_dir).rglob('*.json')}, traces)

    def test_phase_date_review_matches_only_its_frozen_event_and_edition(self):
        from backend import afsim_history, session_store
        from gentactix import historical_reviews, history_replay

        operation = 'WJL-Oct10-66'

        def open_archive(version):
            created = self.client.post('/api/sessions', json={
                'scenario': '阶段日期复核预览', 'battle': '抗日战争-万家岭战役-1938.09下旬至1938.10',
                'product_mode': 'analysis', 'simulation_mode': 'replay', 'history_source_only': True,
                'historical_source_version': version, 'persist_roles': False,
            })
            self.assertEqual(created.status_code, 200, created.text)
            sid = created.json()['session_id']
            self.addCleanup(self.main._SESSIONS.pop, sid, None)
            address = '/api/sessions/' + sid
            opened = self.client.post(address + '/init')
            self.assertEqual(opened.status_code, 200, opened.text)
            return sid, address, self.main._SESSIONS[sid]

        def preview(address, session, cursor):
            response = self.client.get(f'{address}/history-events/{cursor}', params={
                'dataset_hash': session['war_state']['history_replay']['dataset_hash'],
            })
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        sid, address, session = open_archive('2.3.3')
        _, old_address, old = open_archive('2.3.2')
        archive = session['source_replay_snapshot']

        def event_cursor(snapshot):
            return next(i for i, row in enumerate(snapshot['pack']['events']) if row.get('event_key') == operation)

        cursor = event_cursor(archive)
        checkpoint = session_store.directory() / f'{sid}.json'
        saved = checkpoint.read_bytes()
        with (patch.object(session_store, 'save', side_effect=AssertionError('预览不得写存档')),
              patch.object(afsim_history, 'execute', side_effect=AssertionError('预览不得调用执行引擎'))):
            result = preview(address, session, cursor)
            absent = session_store.directory() / 'missing-review-registry.json'
            with (patch.object(historical_reviews, 'REVIEW_PATH', absent),
                  patch.object(historical_reviews, 'PHASE_DATE_REVIEW_PATH', absent)):
                missing_files = preview(address, session, cursor)
                self.assertTrue(missing_files.get('archive_review_unavailable'))
                self.assertTrue(missing_files.get('phase_date_review_unavailable'))
                self.assertEqual(missing_files['replay'], result['replay'])
            note = result['phase_date_review']
            self.assertEqual(result['replay'], history_replay.preview_pinned(archive, cursor)['replay'])
            self.assertEqual(note['phase_date'], '1938-10-10')
            self.assertEqual(note['event_date'], '1938-10-09夜至10日3时（论文记述）')
            self.assertEqual(note['relation'], 'partial_overlap')
            self.assertEqual(note['disposition'], 'preceding_event')
            self.assertEqual(note['operation_id'], operation)
            source, = note['evidence']
            self.assertEqual(source['source_id'], 'WJL_GUO')
            self.assertIn('印刷第120页', source['locator'])
            self.assertTrue(source['url'].startswith('https://'))
            self.assertNotIn('phase_date_review', preview(address, session, 0))
            self.assertNotIn('phase_date_review', preview(old_address, old, event_cursor(old['source_replay_snapshot'])))
            native = history_replay.event_observation(session['war_state'], {'query': operation})
            self.assertEqual(native['events'][0]['phase_date_review'], note)
            initial = archive['initial']
            invalid_reviews = historical_reviews.read_phase_date_reviews(initial)
            phase = next(row for row in initial['definition']['phases'] if row['id'] == note['phase_id'])
            linked = phase['date']['evidence'] + result['replay']['source_operation']['evidence']
            other_source = min(initial['definition']['sources'].keys() - {ref['source_id'] for ref in linked})
            review, = invalid_reviews.values()
            review['evidence'][0]['source_id'] = other_source
            with patch.object(historical_reviews, 'read_phase_date_reviews', return_value=invalid_reviews):
                invalid = preview(address, session, cursor)
                self.assertTrue(invalid['phase_date_review_unavailable'])
                self.assertNotIn('phase_date_review', invalid)
                self.assertEqual(invalid['replay'], result['replay'])
            with patch.object(historical_reviews, 'read_phase_date_reviews', side_effect=ValueError('invalid')):
                missing = preview(address, session, cursor)
                self.assertTrue(missing['phase_date_review_unavailable'])
                self.assertEqual(missing['replay'], result['replay'])
                unavailable = history_replay.event_observation(session['war_state'], {'query': operation})
                self.assertTrue(unavailable['phase_date_review_unavailable'])
                self.assertNotIn('phase_date_review', unavailable['events'][0])
                restored, errors = session_store.load_all()
                self.assertFalse(errors)
                self.assertEqual(restored[sid]['war_state']['history_replay'], session['war_state']['history_replay'])
        self.assertEqual(checkpoint.read_bytes(), saved)
        self.model.assert_not_called()

    def test_archival_preview_shows_only_the_exact_frame_review(self):
        from backend import afsim_history, session_store
        from gentactix import historical_initial

        battle = '红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12'
        created = self.client.post('/api/sessions', json={
            'scenario': '复核意见预览', 'battle': battle, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.4.2',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        address = '/api/sessions/' + sid
        opened = self.client.post(address + '/init')
        self.assertEqual(opened.status_code, 200, opened.text)
        session = self.main._SESSIONS[sid]
        before = session_store.serializable(session)
        checkpoint = session_store.directory() / (sid + '.json')
        saved = checkpoint.read_bytes()
        replay = before['war_state']['history_replay']
        events = replay['source_snapshot']['events']
        reviewed, = [i for i, row in enumerate(events) if row['date_label'] == '1935-07-21 · 未载钟点']
        separate, = [i for i, row in enumerate(events) if row['date_label'] == '1935-08-20 · 未载钟点'
                     and not row.get('archive_entry_id')]

        def preview(cursor):
            response = self.client.get(address + '/history-events/' + str(cursor),
                                       params={'dataset_hash': replay['dataset_hash']})
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        with (patch.object(session_store, 'save', side_effect=AssertionError('预览不得写存档')),
              patch.object(afsim_history, 'execute', side_effect=AssertionError('预览不得调用执行引擎'))):
            result = preview(reviewed)
            opinion = result['archive_review']
            self.assertEqual(opinion['event_digest'], historical_initial.digest(events[reviewed]))
            self.assertIn('21日至22日', opinion['reason'])
            self.assertEqual([row['id'] for row in opinion['evidence']], ['S26'])
            additional, = opinion['supplementary_evidence']
            self.assertEqual(additional['id'], 'LM06_LUHUA_PERIOD_12371')
            self.assertIn('芦花会议', additional['locator'])
            self.assertIn('会期', additional['scope'])
            self.assertNotIn(additional['id'], {row['id'] for row in result['replay']['event']['sources']})
            self.assertNotIn('archive_review', result['replay'])
            self.assertEqual(result['replay']['event'], events[reviewed])
            self.assertNotIn('archive_review', preview(separate))

            from gentactix import historical_reviews
            with tempfile.TemporaryDirectory() as directory:
                register = Path(directory) / 'reviews.json'
                register.write_text('not json', encoding='utf-8')
                with patch.object(historical_reviews, 'REVIEW_PATH', register):
                    unavailable = preview(reviewed)
                    self.assertTrue(unavailable['archive_review_unavailable'])
                    self.assertNotIn('archive_review', unavailable)
                    self.assertEqual(unavailable['replay'], result['replay'])

        self.assertEqual(session_store.serializable(session), before)
        self.assertEqual(checkpoint.read_bytes(), saved)
        self.model.assert_not_called()

    def test_archive_review_source_index_is_bound_to_the_session_archive(self):
        from backend import afsim_history, session_store
        from gentactix import historical_reviews

        address_by_version = {}
        battle = '抗日战争-缅北滇西反攻总览-1943.10至1945.03'
        for version in ('1.1.2', '1.1.0'):
            created = self.client.post('/api/sessions', json={
                'scenario': '补充出处索引', 'battle': battle, 'product_mode': 'analysis',
                'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': version,
            })
            self.assertEqual(created.status_code, 200, created.text)
            sid = created.json()['session_id']
            self.addCleanup(self.main._SESSIONS.pop, sid, None)
            address = '/api/sessions/' + sid
            initialized = self.client.post(address + '/init')
            self.assertEqual(initialized.status_code, 200, initialized.text)
            replay = initialized.json()['war_state']['history_replay']
            address_by_version[version] = (address, replay['dataset_hash'], sid)

        address, digest, sid = address_by_version['1.1.2']
        old_address, old_digest, _ = address_by_version['1.1.0']
        lookup = '/history-review-sources'
        checkpoint = session_store.directory() / (sid + '.json')
        before = checkpoint.read_bytes()
        session = self.main._SESSIONS[sid]
        baseline = session_store.serializable(session)

        with (patch.object(session_store, '_write_checkpoint', side_effect=AssertionError('查找不得写存档')),
              patch.object(afsim_history, 'execute', side_effect=AssertionError('查找不得执行仿真'))):
            response = self.client.get(address + lookup, params={'dataset_hash': digest})
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertTrue(result['readonly'])
            self.assertEqual(result['session_id'], sid)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertEqual(result['dataset_hash'], digest)
            self.assertEqual(result['archive_identity'],
                             self.client.get(address).json()['archive_identity'])
            self.assertEqual([item['cursor'] for item in result['entries']], [3, 5])
            for entry in result['entries']:
                preview = self.client.get(address + '/history-events/' + str(entry['cursor']),
                                          params={'dataset_hash': digest}).json()
                terms = [source[key] for source in preview['archive_review']['supplementary_evidence']
                         for key in ('id', 'title', 'locator', 'scope')]
                self.assertEqual(entry['terms'], list(dict.fromkeys(terms)))
                self.assertIn('AJ19_CMH_REGULAR_CONVOYS', entry['terms'])
            stale = self.client.get(address + lookup, params={'dataset_hash': old_digest})
            self.assertEqual(stale.status_code, 409)
            old = self.client.get(old_address + lookup, params={'dataset_hash': old_digest})
            self.assertEqual(old.status_code, 200, old.text)
            self.assertEqual(old.json()['dataset_hash'], old_digest)
            self.assertNotEqual(old.json()['entries'], result['entries'])
            with patch.object(historical_reviews, 'read_profile', side_effect=ValueError('bad register')):
                unavailable = self.client.get(address + lookup, params={'dataset_hash': digest}).json()
            self.assertEqual(unavailable, {'readonly': True, 'dataset_hash': digest, 'session_id': sid,
                                           'entries': [], 'archive_review_unavailable': True,
                                           'archive_identity': result['archive_identity']})

        self.assertEqual(session_store.serializable(session), baseline)
        self.assertEqual(checkpoint.read_bytes(), before)
        self.model.assert_not_called()

    def test_parent_source_reviews_api_and_native_details_share_the_pinned_notes(self):
        from backend import afsim_history, session_store
        from backend.main import _native_tool_dispatch
        from gentactix import historical_reviews

        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        sessions = {}
        for version in ('1.5.1', '1.5.2'):
            created = self.client.post('/api/sessions', json={
                'scenario': '直属名单出处复核', 'battle': battle, 'product_mode': 'analysis',
                'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': version,
            })
            self.assertEqual(created.status_code, 200, created.text)
            sid = created.json()['session_id']
            self.addCleanup(self.main._SESSIONS.pop, sid, None)
            address = '/api/sessions/' + sid
            self.assertEqual(self.client.post(address + '/init').status_code, 200)
            sessions[version] = (sid, self.main._SESSIONS[sid])

        sid, session = sessions['1.5.2']
        old_sid, old_session = sessions['1.5.1']
        before = session_store.serializable(session)
        checkpoint = session_store.directory() / (sid + '.json')
        raw = checkpoint.read_bytes()
        route = f'/api/sessions/{sid}/history-parent-reviews'
        digest = session['war_state']['history_replay']['dataset_hash']
        old_digest = old_session['war_state']['history_replay']['dataset_hash']
        identity = 're.red.front2'

        def observation(detail, selected=identity):
            result = _native_tool_dispatch({'session': session}, {'tool': 'get_afsim_observation',
                'args': {'ids': [selected], 'limit': 1, 'detail': detail}})
            self.assertTrue(result['ok'], result.get('error'))
            return result['history_replay']

        with (patch.object(session_store, 'save', side_effect=AssertionError('只读查阅不得写存档')),
              patch.object(afsim_history, 'execute', side_effect=AssertionError('只读查阅不得执行仿真'))):
            response = self.client.get(route, params={'dataset_hash': digest})
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            self.assertTrue(data['readonly'])
            self.assertEqual(data['session_id'], sid)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertEqual(data['dataset_hash'], digest)
            self.assertEqual(data['definition_hash'], session['war_state']['historical_initial']['definition_hash'])
            self.assertEqual(len(data['entries']), 11)
            self.assertEqual(data['review_state_by_parent'][identity], 'scope_reviewed')
            self.assertEqual(data['entries'][identity]['source_id'], 'PLA_LIUPAN')
            self.assertEqual(self.client.get(route, params={'dataset_hash': old_digest}).status_code, 409)
            old = self.client.get(f'/api/sessions/{old_sid}/history-parent-reviews',
                                  params={'dataset_hash': old_digest})
            self.assertEqual(old.status_code, 200, old.text)
            self.assertEqual(old.json()['session_id'], old_sid)
            self.assertEqual(old.json()['entries'], {})
            self.assertIn('unreviewed', old.json()['review_state_by_parent'].values())
            self.assertEqual(set(old.json()['review_state_by_parent'].values()), {'unreviewed'})
            compact = observation(False)
            self.assertNotIn('source_scope_review', compact['units'][0]['subordinate_coverage'])
            self.assertNotIn('source_review_state', compact['units'][0]['subordinate_coverage'])
            detail = observation(True)['units'][0]['subordinate_coverage']
            self.assertEqual(detail['source_scope_review'], data['entries'][identity])
            self.assertEqual(detail['source_review_state'], data['review_state_by_parent'][identity])
            self.assertTrue(detail['unlisted_membership_unknown'])
            self.assertEqual(detail['registered_direct_children'], [])
            army = 're.red.army4'
            army_detail = observation(True, army)['units'][0]['subordinate_coverage']
            self.assertEqual(army_detail['source_scope_review'], data['entries'][army])
            self.assertTrue(army_detail['unlisted_membership_unknown'])
            self.assertEqual([child['id'] for child in army_detail['registered_direct_children']],
                             ['re.red.army4.division10'])
            registry = json.loads(historical_reviews.PARENT_REVIEW_PATH.read_bytes())
            registry['profiles']['LM15-reunion']['1.5.1'] = []
            corrupted_copy = Path(self.root.name) / 'sibling-review-corrupt.json'
            corrupted_copy.write_text(json.dumps(registry), encoding='utf-8')
            with patch.object(historical_reviews, 'PARENT_REVIEW_PATH', corrupted_copy):
                self.assertEqual(self.client.get(route, params={'dataset_hash': digest}).json(), data)
                broken = self.client.get(f'/api/sessions/{old_sid}/history-parent-reviews',
                                         params={'dataset_hash': old_digest})
                self.assertEqual(broken.status_code, 200, broken.text)
                self.assertTrue(broken.json()['parent_review_unavailable'])
                self.assertFalse(broken.json()['entries'])
            with patch.object(historical_reviews, 'read_parent_source_reviews', side_effect=ValueError('无效登记')):
                unavailable = self.client.get(route, params={'dataset_hash': digest}).json()
                self.assertTrue(unavailable['parent_review_unavailable'])
                self.assertEqual(unavailable['entries'], {})
                self.assertNotIn('review_state_by_parent', unavailable)
                fallback = observation(True)
                self.assertTrue(fallback['parent_review_unavailable'])
                self.assertEqual(fallback['units'][0]['subordinate_coverage'],
                                 {k: v for k, v in detail.items() if k not in ('source_scope_review', 'source_review_state')})
        self.assertEqual(session_store.serializable(session), before)
        self.assertEqual(checkpoint.read_bytes(), raw)
        self.model.assert_not_called()

    def test_organization_crosschecks_keep_source_uncertainty_and_archival_scope(self):
        from backend import session_store
        from backend.main import _native_tool_dispatch
        from gentactix import historical_initial, history_replay

        cases = (
            ('LM01-xiangjiang', '1.7.3', '1.7.4', 'lm.red.cmc', 'partial', set(),
             {'XJ_CMC_OCTOBER_ORGANIZATION_BA-2024', 'XJ_CMC_OCTOBER_ARCHIVE_NOTICE-2016'}),
            ('LM13-jinsha1936', '1.5.1', '1.5.2', 'lm.red.command26', 'partial', set(),
             {'JS36_WOODHUANG_HUNAN_ARCHIVES', 'JS36_WOODHUANG_LONGMARCH_CH3',
              'JS36_XIANGXI_JULY5_ORGANIZATION'}),
            ('LM07-baozuo', '1.3.2', '1.3.3', 'lm.red.army30', 'unknown', set(),
             {'BZ_1935_RED_HISTORY_PORTAL_264', 'BZ_CHENG_RECOLLECTION_SELECTED'}),
            ('LM10-jialing', '1.3.4', '1.3.5', 'jl.red.div88', 'partial', {'JL_MOD_NANCHONG'},
             {'JL_CNR_JIANG_2016_CORPS30', 'JL_LI_XIANNIAN_LATER_88TH'}),
        )
        catalog = {entry['profile_id']: entry['battle'] for entry in historical_initial.catalog()}
        for profile, old, new, parent, status, prior_refs, added_refs in cases:
            for version in (old, new):
                with self.subTest(profile=profile, version=version):
                    battle = catalog[profile]
                    pinned = history_replay.pin(battle, version=version)
                    original = copy.deepcopy(pinned)
                    created = self.client.post('/api/sessions', json={
                        'scenario': '编制范围史料对读', 'battle': battle, 'product_mode': 'analysis',
                        'simulation_mode': 'replay', 'history_source_only': True,
                        'historical_source_version': version,
                    })
                    self.assertEqual(created.status_code, 200, created.text)
                    sid = created.json()['session_id']
                    self.addCleanup(self.main._SESSIONS.pop, sid, None)
                    address = '/api/sessions/' + sid
                    self.assertEqual(self.client.post(address + '/init').status_code, 200)
                    session = self.main._SESSIONS[sid]
                    checkpoint = session_store.directory() / (sid + '.json')
                    raw = checkpoint.read_bytes()
                    digest = session['war_state']['history_replay']['dataset_hash']
                    with patch.object(session_store, 'save', side_effect=AssertionError('只读查阅不得写存档')):
                        response = self.client.get(address + '/history-parent-reviews', params={'dataset_hash': digest})
                        self.assertEqual(response.status_code, 200, response.text)
                        data = response.json()
                        self.assertEqual(data['definition_hash'], pinned['initial']['definition_hash'])
                        note = data['entries'][parent]
                        self.assertTrue(note['source_uncertain'])
                        self.assertEqual(data['review_state_by_parent'][parent], 'source_uncertain')
                        refs = note.get('supplementary_evidence', [])
                        self.assertEqual({r['source_id'] for r in refs if r.get('external')},
                                         prior_refs | (added_refs if version == new else set()))
                        self.assertFalse({r['source_id'] for r in refs if r.get('external')}
                                         & pinned['initial']['definition']['sources'].keys())
                        result = _native_tool_dispatch({'session': session}, {'tool': 'get_afsim_observation',
                            'args': {'ids': [parent], 'limit': 1, 'detail': True}})
                        self.assertTrue(result['ok'], result.get('error'))
                        detail = result['history_replay']['units'][0]['subordinate_coverage']
                        self.assertEqual(detail['source_scope_review'], note)
                        self.assertTrue(detail['unlisted_membership_unknown'])
                        self.assertEqual(detail['status'], status)
                    self.assertEqual(checkpoint.read_bytes(), raw)
                    self.assertEqual(history_replay.pin(battle, version=version), original)
        self.model.assert_not_called()

    def test_yongping_parent_review_does_not_extend_frozen_coverage_or_older_editions(self):
        from gentactix import historical_initial, historical_reviews, history_replay

        battle = next(entry['battle'] for entry in historical_initial.catalog()
                      if entry['profile_id'] == 'LM09-red25')
        parent = 'r25.red.corps15'
        for version in ('1.6.6', '1.6.7'):
            with self.subTest(version=version):
                initial = history_replay.pin(battle, version=version)['initial']
                definition = initial['definition']
                coverage = historical_initial.direct_children_coverage(definition['units'])
                notes = historical_reviews.parent_source_reviews(definition, coverage=coverage)
                states = historical_reviews.parent_review_states(coverage, notes)
                self.assertEqual(states[parent], 'scope_reviewed' if version == '1.6.7' else 'unreviewed')
                self.assertEqual(coverage[parent]['coverage_status'], 'partial')
                self.assertTrue(coverage[parent]['unlisted_membership_unknown'])
                self.assertEqual({child['id'] for child in coverage[parent]['registered_direct_children']},
                                 {'r25.red.div75', 'r25.red.div78', 'r25.red.div81'})
                self.assertEqual(initial['definition_hash'], historical_initial.digest(definition))
                if version == '1.6.7':
                    self.assertEqual(notes[parent]['source_id'], 'LM_RED25_CHEN')
                    self.assertIn('不能分摊', notes[parent]['finding'])
                else:
                    self.assertNotIn(parent, notes)

    def test_assisted_replay_links_only_verified_tools_to_readonly_previews(self):
        from backend import session_store
        from gentactix import history_replay

        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        session = self.main._SESSIONS[self.sid]
        world = copy.deepcopy(session['war_state'])
        expected = history_replay.frame_for_session(session, 1)['history_replay']
        args = {'kind': 'events', 'limit': 1}
        first = history_replay.event_observation(world, args)
        second = history_replay.event_observation(world, first['next_args'])

        def read_archive(*_args, observer, **_kwargs):
            cases = [
                (first['next_args'], second),
                (first['next_args'], second),
                (args, {**first, 'dataset_hash': '0' * 64}),
                (args, {**first, 'events': [{**first['events'][0], 'event': '改写的正文'}]}),
            ]
            events = []
            for index, (arguments, reply) in enumerate(cases):
                call_id = str(index)
                events.extend((
                    {'session_id': 'chat-qa', 'seq': index * 2, 'type': 'tool/call',
                     'name': 'retrieve_history', 'callId': call_id, 'arguments': arguments},
                    {'session_id': 'chat-qa', 'seq': index * 2 + 1, 'type': 'tool/result',
                     'message': {'toolCallId': call_id, 'content': [
                        {'type': 'text', 'text': json.dumps(reply, ensure_ascii=False)},
                     ]}},
                ))
            observer.runs.append({'events': events})
            return '', '史料回答。文本中的第 99 条不能生成链接。'

        with patch.object(self.h, 'ask_xuanji', side_effect=read_archive):
            answer = self.client.post(self.url + '/chat', json={'message': '查看第 2 条史料'})
        self.assertEqual(answer.status_code, 200, answer.text)
        message = answer.json()['chat_messages'][-1]
        self.assertEqual(message['archive_evidence'], {'dataset_hash': expected['dataset_hash'], 'cursors': [1]})
        self.assertEqual(session['war_state'], world)
        checkpoint = session_store.directory() / (self.sid + '.json')
        raw = checkpoint.read_bytes()

        with (patch.object(history_replay, 'dataset', side_effect=AssertionError('不得读取当前编辑资料')),
              patch.object(self.h, 'ask_xuanji', side_effect=AssertionError('预览不得调用模型')),
              patch.object(session_store, 'save', side_effect=AssertionError('预览不得写存档'))):
            viewing = self.client.get(self.url + '/history-events/1',
                                      params={'dataset_hash': expected['dataset_hash']})
        self.assertEqual(viewing.status_code, 200, viewing.text)
        self.assertEqual(viewing.json()['replay']['event'], expected['event'])
        self.assertEqual(viewing.json()['committed_cursor'], 0)
        self.assertEqual(session['war_state'], world)
        self.assertEqual(checkpoint.read_bytes(), raw)
        loaded, errors = session_store.load_all()
        self.assertFalse(errors)
        self.assertEqual(loaded[self.sid]['chat_messages'][-1]['archive_evidence'], message['archive_evidence'])

    def test_figure_only_chat_receipt_links_to_its_frozen_document(self):
        from backend import extensions, session_store
        from gentactix import history_replay

        battle = '抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31'
        created = self.client.post('/api/sessions', json={
            'scenario': '从统计回到出处', 'battle': battle, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'historical_source_version': '1.2.4', 'persist_roles': False,
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        address = '/api/sessions/' + sid
        self.assertEqual(self.client.post(address + '/init').status_code, 200)
        world = copy.deepcopy(self.main._SESSIONS[sid]['war_state'])
        args = {'kind': 'figures', 'query': 'panmunjom-sept28-proposals'}
        receipt = history_replay.figure_observation(world, args)
        figure, = receipt['figures']
        cursor = next(index for index, event in enumerate(world['history_replay']['source_snapshot']['events'])
                      if event.get('archive_entry_id') == figure['archive_entry_id'])
        unlinked_args = {'kind': 'figures', 'query': 'panmunjom-sept28-agreed-recess'}
        unlinked = history_replay.figure_observation(world, unlinked_args)
        inconsistent = [(args, {**receipt, 'figures': [{**figure, 'value': 0}]}, {}),
                        (args, {**receipt, 'dataset_hash': '0' * 64}, {}),
                        (unlinked_args, unlinked, {})]
        self.assertIsNone(history_replay.read_evidence_links(world, inconsistent))

        with patch.object(extensions, 'public_tool_results', return_value=[(args, receipt, {}), *inconsistent]):
            response = self.client.post(address + '/chat', json={'message': '查阅遣返备选方案数的关联文书'})
        self.assertEqual(response.status_code, 200, response.text)
        evidence = {'dataset_hash': receipt['dataset_hash'], 'cursors': [cursor]}
        self.assertEqual(response.json()['chat_messages'][-1]['archive_evidence'], evidence)
        saved, errors = session_store.load_all()
        self.assertFalse(errors)
        self.assertEqual(saved[sid]['chat_messages'][-1]['archive_evidence'], evidence)
        self.assertEqual(saved[sid]['war_state'], world)

    def test_source_only_flag_rejects_other_execution_modes(self):
        for change in ({'execution_backend': 'afsim'},
                       {'product_mode': 'historical', 'simulation_mode': 'open'}):
            request = {'scenario': '仅浏览史料', 'battle': self.main._SESSIONS[self.sid]['battle_choice'],
                       'product_mode': 'analysis', 'simulation_mode': 'replay',
                       'execution_backend': 'narrative', 'history_source_only': True, **change}
            with self.subTest(change=change):
                response = self.client.post('/api/sessions', json=request)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertIn('纯史料', response.json()['detail'])

    def test_archive_inventory_excludes_unsealed_and_corrupt_versions(self):
        from gentactix import historical_initial, history_replay

        battle = self.main._SESSIONS[self.sid]['battle_choice']
        profile = 'AJ07-wanjialing'
        good = history_replay.pin(battle, version='1.0.0')
        bad = history_replay.pin(battle, version='1.1.0')
        known = history_replay._read_frozen_registry()['profiles'][profile]
        baseline = next(row for row in historical_initial.catalog() if row['battle'] == battle)
        directory = Path(self.root.name)
        definitions, seals = directory / 'definitions', directory / 'seals'
        (definitions / profile).mkdir(parents=True)
        seals.mkdir()
        (definitions / 'index.json').write_text(json.dumps({'profiles': [
            {'battle': battle, 'id': profile, 'default_version': baseline['version']}]}), encoding='utf-8')
        pending = [{**good['initial']['definition'], 'version': version} for version in ('1.9.0', '1.10.0')]
        for record in (good['initial']['definition'], bad['initial']['definition'], *pending,
                       {**good['initial']['definition'], 'version': '99.0.0'}):
            path = definitions / profile / (record['version'] + '.json')
            path.write_text(json.dumps(record), encoding='utf-8')
        registered = {version: known[version] for version in ('1.0.0', '1.1.0')}
        for record in pending:
            registered[record['version']] = {'definition_hash': historical_initial.digest(record),
                                             'pack_hash': good['pack']['dataset_hash']}
        (seals / 'index.json').write_text(json.dumps({
            'format': history_replay.FROZEN_SOURCE_FORMAT,
            'profiles': {profile: registered},
        }), encoding='utf-8')
        for archive in (good, bad):
            pack = archive['pack']
            result = {**pack, 'scope': '损坏的封存包'} if archive is bad else pack
            (seals / (pack['dataset_hash'] + '.json')).write_text(json.dumps(result), encoding='utf-8')
        with (patch.object(historical_initial, 'DATA_ROOT', definitions),
              patch.object(history_replay, 'FROZEN_SOURCE_DIR', seals),
              patch.object(historical_initial, '_materialize', side_effect=AssertionError('不得构造单位态势'))):
            with (patch.object(history_replay, '_validate_pack', wraps=history_replay._validate_pack) as validate,
                  patch.object(historical_initial, 'catalog', wraps=historical_initial.catalog) as catalog,
                  patch.object(history_replay, '_validate_pinned_references',
                               wraps=history_replay._validate_pinned_references) as align):
                response = self.client.get('/api/history-archives', params={'battle': battle})
                self.assertEqual(response.status_code, 200, response.text)
                payload = response.json()
                self.assertEqual(sum(call.args[0]['dataset_hash'] == good['pack']['dataset_hash']
                                     for call in validate.call_args_list), 1)
                self.assertEqual(catalog.call_count, 1)
                self.assertEqual([call.args[1]['version'] for call in align.call_args_list],
                                 ['1.10.0', '1.9.0', '1.0.0'])
            # A subsequent listing must not serve a previously validated pack after its file changes.
            good_file = seals / (good['pack']['dataset_hash'] + '.json')
            good_file.write_text(json.dumps({**good['pack'], 'scope': '后续请求前损坏'}), encoding='utf-8')
            reread = self.client.get('/api/history-archives', params={'battle': battle})
            self.assertEqual(reread.status_code, 200, reread.text)
            self.assertEqual(reread.json()['versions'], [])
            self.assertEqual(reread.json()['unavailable_versions'], ['1.10.0', '1.9.0', '1.1.0', '1.0.0'])
            self.assertEqual(reread.json()['latest_registered_version'], '1.10.0')
        self.assertEqual([version['version'] for version in payload['versions']], ['1.10.0', '1.9.0', '1.0.0'])
        self.assertEqual(payload['unavailable_versions'], ['1.1.0'])
        self.assertEqual(payload['latest_registered_version'], '1.10.0')
        self.assertTrue(payload['versions'][-1]['default'])
        self.assertEqual(self.client.get('/api/history-archives', params={'battle': '未知档案'}).status_code, 404)

    def test_archive_comparison_explains_the_pinned_edition_without_changing_a_window(self):
        from backend import session_store
        from gentactix import campaign_windows, history_replay

        address = '/api/history-archives/comparison'
        cases = (
            ('抗日战争-万家岭战役-1938.09下旬至1938.10', 'WJL-oct6-10', '1.11.0',
             ['objective_bindings'], 'oct6_orders', set(), set()),
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', 'LM15-huining-oct9-10', '1.3.0',
             ['objective_bindings', 'phases'], 'huining_assembly',
             {'campaign_reference', 'second_front_formation', 'ganzi_assembly', 'jiangtaibao_meeting', 'xinglong_followup'},
             {'huining_assembly'}),
        )
        with patch.object(session_store, 'save', side_effect=AssertionError('版本对照不得写存档')):
            before = set(self.main._SESSIONS)
            for battle, identity, version, review_fields, unavailable, other_phases, changed_phases in cases:
                window = campaign_windows.pin(identity, version)
                bound = window['definition']['historical_initial']['version']
                latest = history_replay.sealed_version_inventory(battle)['versions'][0]['version']
                with self.subTest(battle=battle):
                    arguments = {'battle': battle, 'bound_version': bound, 'window_id': identity,
                                 'window_version': version}
                    response = self.client.get(address, params=arguments)
                    self.assertEqual(response.status_code, 200, response.text)
                    report = response.json()
                    self.assertEqual(report['bound_version'], bound)
                    self.assertEqual(report['latest_readable_version'], latest)
                    self.assertTrue(report['readonly'])
                    self.assertEqual(report['change_kind'], 'review_required')
                    self.assertEqual(report['review_fields'], review_fields)
                    phases = report['window_scope']
                    self.assertEqual((phases['window_id'], phases['window_version']), (identity, version))
                    self.assertEqual(phases['opening_phase_id'], window['definition']['start_phase_id'])
                    self.assertEqual([x['id'] for x in phases['declared_phases']], window['definition']['phase_ids'])
                    self.assertEqual({x['id']: x['status'] for x in phases['declared_phases']},
                                     {phase: 'changed' if phase in changed_phases else 'unchanged'
                                      for phase in window['definition']['phase_ids']})
                    self.assertEqual([x['phase_id'] for x in phases['objective_records']], window['definition']['phase_ids'])
                    for record in phases['objective_records']:
                        status = 'registered' if record['phase_id'] == 'oct7_attack' else 'not_registered'
                        latest_status = 'explicit_unavailable' if record['phase_id'] == unavailable else status
                        expected = {'phase_id': record['phase_id'], 'bound': status, 'latest': latest_status}
                        if latest_status == 'explicit_unavailable':
                            self.assertIn('不沿用', record.get('latest_reason', ''))
                            expected['latest_reason'] = record['latest_reason']
                        self.assertEqual(record, expected)
                    self.assertFalse(phases['phase_order_changed'])
                    self.assertEqual({x['id'] for x in phases['other_phase_differences']}, other_phases)
                    evidence = report['window_archive_evidence']
                    self.assertEqual(evidence['source_version'], bound)
                    self.assertEqual(evidence['status'], 'single_phase' if len(window['definition']['phase_ids']) == 1
                                     else 'review_boundaries')
                    archive = history_replay.pin(battle, version=bound)
                    self.assertEqual(evidence['source_pack_hash'], archive['pack']['dataset_hash'])
                    self.assertEqual([stage['phase_id'] for stage in evidence['stages']], window['definition']['phase_ids'])
                    pairs = list(zip(window['definition']['phase_ids'], window['definition']['phase_ids'][1:]))
                    self.assertEqual([(row['from_phase_id'], row['to_phase_id']) for row in evidence['boundaries']], pairs)
                    for boundary in evidence['boundaries']:
                        self.assertEqual(boundary['carryover_status'], 'not_established_by_archive')
                    for stage in evidence['stages']:
                        self.assertTrue(all(row['locator'] for row in stage['sources']))
                        for item in stage['bound_entries']:
                            original = archive['pack']['events'][item['entry_number'] - 1]
                            binding = original['historical_binding']
                            self.assertEqual(binding['phase_id'], stage['phase_id'])
                            self.assertEqual(binding['operation_id'], item['operation_id'])
                            self.assertEqual(item['date_label'], original['date_label'])
                            self.assertEqual(item['sources'], [{key: cite[key] for key in ('id', 'title', 'url', 'locator')}
                                                               for cite in history_replay.event_citations(original)])
                            self.assertFalse({'event', 'unit_ids', 'positions'} & item.keys())
                    wrong_base = self.client.get(address, params={**arguments, 'bound_version': latest})
                    self.assertEqual(wrong_base.status_code, 409)
                    incomplete = self.client.get(address, params={k:v for k,v in arguments.items()
                                                                    if k != 'window_version'})
                    self.assertEqual(incomplete.status_code, 409)
                    self.assertEqual(campaign_windows.pin(identity, version), window)
                    same = self.client.get(address, params={'battle': battle, 'bound_version': latest}).json()
                    self.assertEqual(same['change_kind'], 'same_version')
                    self.assertEqual(same['review_fields'], [])
                    self.assertNotIn('window_scope', same)
                    self.assertNotIn('window_archive_evidence', same)
                    missing = self.client.get(address, params={'battle': battle, 'bound_version': '99.0.0'})
                    self.assertEqual(missing.status_code, 409)
            self.assertEqual(set(self.main._SESSIONS), before)

    def test_latest_window_sources_are_reported_separately_and_never_grant_carryover(self):
        from backend import session_store
        from gentactix import campaign_windows, historical_boundaries, history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        identity, edition = 'WJL-oct6-10', '1.11.0'
        pinned = campaign_windows.pin(identity, edition)
        pattern = [
            ('oct6_orders', 'oct7_attack', 'later_archive_direct_reference'),
            ('oct7_attack', 'oct8_counterattacks', 'later_archive_direct_reference'),
            ('oct8_counterattacks', 'oct9_final_orders', 'later_archive_direct_reference'),
            ('oct9_final_orders', 'oct10_attacks', 'later_archive_direct_reference'),
        ]
        with patch.object(session_store, 'save', side_effect=AssertionError('不能保存会话')):
            res = self.client.get('/api/history-archives/comparison', params={
                'battle': battle, 'bound_version': '2.3.3', 'window_id': identity, 'window_version': edition,
            })
        self.assertEqual(res.status_code, 200, res.text)
        comparison = res.json()
        original = comparison['window_archive_evidence']
        latest = comparison['window_latest_archive_evidence']
        self.assertEqual(original['source_version'], '2.3.3')
        self.assertEqual([row['chronology_link_count'] for row in original['boundaries']], [0]*4)
        self.assertEqual(latest['source_version'], comparison['latest_readable_version'])
        archive = history_replay.pin(battle, version=latest['source_version'])
        self.assertEqual(latest['source_pack_hash'], archive['pack']['dataset_hash'])
        self.assertEqual([(row['from_phase_id'], row['to_phase_id'], row['status'])
                          for row in latest['boundaries']], pattern)
        shared = latest['boundaries'][2]
        self.assertEqual(shared['shared_document_count'], 1)
        self.assertEqual([[source['id'] for source in link['sources']]
                          for link in shared['direct_references']], [['WJL_GUO']])
        self.assertEqual(shared['reverse_references'], [])
        earlier = history_replay.pin(battle, version='2.3.23')
        earlier_row, = historical_boundaries.window_latest_archive_evidence(
            [shared], earlier['initial']['definition'], earlier['pack'],
            history_replay._archive_reference_index(earlier['pack'], earlier['initial']),
        )['boundaries']
        self.assertEqual(earlier_row['status'], 'later_archive_shared_context')
        self.assertEqual(earlier_row['direct_references'], [])
        self.assertEqual(earlier_row['carryover_status'], 'not_established_by_archive')
        context, = shared['shared_documents']
        self.assertEqual(set(context), {'document_id', 'entry_number', 'from_entries', 'to_entries', 'sources'})
        self.assertEqual(context['document_id'], 'wjl-wu1940-army74-oct8-oct9')
        early_context, = earlier_row['shared_documents']
        self.assertEqual(early_context['document_id'], context['document_id'])
        self.assertEqual(early_context['sources'], context['sources'])
        early_events = earlier['pack']['events']
        self.assertEqual(early_events[early_context['entry_number'] - 1]['archive_entry_id'], context['document_id'])
        self.assertEqual([[early_events[n - 1]['event_key'] for n in early_context[side]]
                          for side in ('from_entries', 'to_entries')], [['WJL-Oct8-zhanggu'], ['WJL-Oct9-orders']])
        document = archive['pack']['events'][context['entry_number'] - 1]
        self.assertEqual(document['archive_entry_id'], context['document_id'])
        self.assertEqual(context['sources'], [
            {key: source[key] for key in ('id', 'title', 'url', 'locator')}
            for source in history_replay.event_citations(document)
        ])
        self.assertEqual([source['id'] for source in context['sources']], ['WJL_WU1940_NLC74_CH2'])
        self.assertEqual([
            [archive['pack']['events'][number - 1]['event_key'] for number in context[side]]
            for side in ('from_entries', 'to_entries')
        ], [['WJL-Oct8-zhanggu'], ['WJL-Oct9-orders']])
        for row in latest['boundaries']:
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
            for link in row['direct_references']:
                self.assertIn('locator', link['sources'][0])
                for side, phase in (('from', 'from_phase_id'), ('to', 'to_phase_id')):
                    anchor = link[side]
                    self.assertEqual(set(anchor), {'entry_number', 'date_label'})
                    event = archive['pack']['events'][anchor['entry_number']-1]
                    self.assertEqual(event['historical_binding']['phase_id'], row[phase])
                    self.assertEqual(event['date_label'], anchor['date_label'])
        self.assertEqual(campaign_windows.pin(identity, edition), pinned)

    def test_config_shared_document_reads_only_the_compared_archive_address(self):
        from backend import afsim_history, session_store
        from gentactix import history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        window = {'window_id': 'WJL-oct6-10', 'window_version': '1.11.0'}
        report = self.client.get('/api/history-archives/comparison', params={
            **window, 'battle': battle, 'bound_version': '2.3.3',
        }).json()
        latest = report['window_latest_archive_evidence']
        doc, = [d for d in latest['boundaries'][2]['shared_documents']
                if d['document_id'] == 'wjl-wu1940-army74-oct8-oct9']
        pin = history_replay.pin(battle, version=latest['source_version'])
        event = pin['pack']['events'][doc['entry_number'] - 1]
        args = {**window, 'source_version': latest['source_version'], 'source_pack_hash': latest['source_pack_hash'],
                'document_id': doc['document_id']}
        url = '/api/history-archives/window-shared-document/'
        self.model.side_effect = AssertionError('文书查阅不得使用模型')
        with (patch.object(session_store, 'save', side_effect=AssertionError('文书查阅不得写存档')),
              patch.object(afsim_history, 'execute', side_effect=AssertionError('文书查阅不得使用仿真'))):
            sessions = set(self.main._SESSIONS)
            response = self.client.get(url + str(doc['entry_number']), params=args)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), {**args, 'readonly': True, 'battle': battle,
                             'entry_number': doc['entry_number'], 'date_label': event['date_label'], 'text': event['event']})
            for number, changes, expected in (
                (doc['entry_number'], {'source_version': '2.3.3'}, 409),
                (doc['entry_number'], {'source_pack_hash': '0'*64}, 409),
                (doc['entry_number'], {'document_id': 'wjl-not-in-this-window'}, 404),
                (doc['from_entries'][0], {}, 404), (0, {}, 422),
            ):
                with self.subTest(number=number, changes=changes):
                    rejected = self.client.get(url + str(number), params={**args, **changes})
                    self.assertEqual(rejected.status_code, expected, rejected.text)
                    self.assertNotIn('text', rejected.json())
            self.assertEqual(set(self.main._SESSIONS), sessions)

    def test_config_preview_reads_only_the_exact_window_archive_and_registered_rows(self):
        from backend import afsim_history, session_store
        from gentactix import history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        pinned = history_replay.pin(battle, version='2.3.3')
        newest = history_replay.sealed_version_inventory(battle)['versions'][0]['version']
        unbound = history_replay.pin(battle, version=newest)
        args = {'window_id': 'WJL-oct6-10', 'window_version': '1.11.0',
                'source_version': '2.3.3', 'source_pack_hash': pinned['pack']['dataset_hash']}
        address = '/api/history-archives/window-entry/'
        first = next((i, row) for i, row in enumerate(pinned['pack']['events'], 1)
                     if (row.get('historical_binding') or {}).get('phase_id') == 'oct6_orders')
        outside = next(i for i, row in enumerate(pinned['pack']['events'], 1) if not row.get('historical_binding'))
        self.model.side_effect = AssertionError('史料条目预览不得调用模型')
        with (patch.object(session_store, 'save', side_effect=AssertionError('史料条目预览不得写存档')),
              patch.object(afsim_history, 'execute', side_effect=AssertionError('史料条目预览不得调用引擎'))):
            before = set(self.main._SESSIONS)
            number, original = first
            result = self.client.get(address + str(number), params=args)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json(), {
                'readonly': True, 'battle': battle, 'source_version': '2.3.3',
                'source_pack_hash': pinned['pack']['dataset_hash'], 'window_id': args['window_id'],
                'window_version': args['window_version'], 'entry_number': number,
                'date_label': original['date_label'], 'text': original['event'],
            })
            for entry, overrides, expected in ((number, {'source_version': newest}, 409),
                (number, {'source_pack_hash': unbound['pack']['dataset_hash']}, 409),
                (outside, {}, 404), (1_000_000, {}, 404), (0, {}, 422)):
                with self.subTest(entry=entry, args=overrides):
                    rejected = self.client.get(address + str(entry), params={**args, **overrides})
                    self.assertEqual(rejected.status_code, expected, rejected.text)
                    self.assertNotIn('text', rejected.json())
            self.assertEqual(set(self.main._SESSIONS), before)
            self.model.assert_not_called()

    def test_archive_comparison_flags_identical_bad_goal_sources_without_disabling_replay(self):
        from gentactix import historical_initial, historical_operations, history_replay
        from gentactix.historical_version_review import archive_version_difference

        battle = '抗日战争-第二次长沙会战-1941.09.07至1941.10.09'
        profile = 'AJ09-changsha2'
        before, after = (historical_initial.definition(battle, version) for version in ('1.1.0', '1.2.0'))
        registry = json.loads(historical_operations.OBJECTIVE_BINDINGS_PATH.read_text(encoding='utf-8'))
        pins = registry['profiles'][profile]
        for value in (before, after):
            pin = pins[value['version']]
            reference = pin['phases']['dayun_sep7']['source_hashes']
            for key in reference:
                reference[key] = '0' * 64
        result = archive_version_difference(before, after, pins['1.1.0'], pins['1.2.0'])
        self.assertEqual(result['change_kind'], 'review_required')
        self.assertIn('objective_bindings', result['review_fields'])
        self.assertEqual(result['objective_binding_validation'], {'bound': 'missing_or_invalid',
                                                                   'latest': 'missing_or_invalid'})
        latest = history_replay.sealed_version_inventory(battle)['versions'][0]['version']
        pins[latest] = {'initial_definition_hash': '0' * 64, 'phases': {}}
        path = Path(self.root.name) / 'bad-objective-bindings.json'
        path.write_text(json.dumps(registry), encoding='utf-8')
        with patch.object(historical_operations, 'OBJECTIVE_BINDINGS_PATH', path):
            response = self.client.get('/api/history-archives/comparison', params={'battle': battle, 'bound_version': latest})
            self.assertEqual(response.status_code, 200, response.text)
            same = response.json()
            self.assertEqual(same['latest_readable_version'], latest)
            self.assertEqual(same['change_kind'], 'review_required')
            self.assertEqual(same['review_fields'], ['objective_bindings'])
            self.assertEqual(same['objective_binding_validation']['latest'], 'missing_or_invalid')
            catalog = self.client.get('/api/history-archives', params={'battle': battle}).json()
            self.assertEqual(catalog['versions'][0]['version'], latest)
            self.model.side_effect = AssertionError('封存史料查阅不应调用模型')
            created = self.client.post('/api/sessions', json={
                'scenario': '目标登记损坏不影响只读史料', 'battle': battle, 'product_mode': 'analysis',
                'simulation_mode': 'replay', 'historical_source_version': latest,
                'history_source_only': True, 'persist_roles': False,
            })
            self.assertEqual(created.status_code, 200, created.text)
            sid = created.json()['session_id']
            self.addCleanup(self.main._SESSIONS.pop, sid, None)
            opened = self.client.post(f'/api/sessions/{sid}/init')
            self.assertEqual(opened.status_code, 200, opened.text)
            fixed = history_replay.pin(battle, version=latest)
            self.assertEqual(opened.json()['war_state'], history_replay.frame_pinned(fixed, 0))
            self.model.assert_not_called()
        old = historical_initial.definition(battle, '1.0.0')
        documented_gap = archive_version_difference(old, old, pins['1.0.0'], pins['1.0.0'])
        self.assertEqual(documented_gap['objective_binding_validation'], {'bound': 'valid', 'latest': 'valid'})
        self.assertEqual(documented_gap['review_fields'], [])

    def test_archive_objective_coverage_is_visible_without_a_window_or_session(self):
        from backend import session_store
        from gentactix import historical_initial, history_replay

        catalog = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        seals = history_replay._read_frozen_registry()
        address = '/api/history-archives/comparison'
        before = set(self.main._SESSIONS)
        with patch.object(session_store, 'save', side_effect=AssertionError('只读出处对照不得写存档')):
            for profile, version, newer, phase_id, expected in (
                ('AJ09-changsha2', '1.0.0', '1.2.4', 'dayun_sep7', ('explicit_unavailable', 'registered')),
                ('KW05-fifth', '2.3.6', '2.3.7', 'iron_blockade', ('registered', 'not_registered')),
            ):
                editions = {key: seals['profiles'][profile][key] for key in (version, newer)}
                fixture = {**seals, 'profiles': {profile: editions}}
                with (self.subTest(profile=profile),
                      patch.object(history_replay, '_read_frozen_registry', return_value=fixture)):
                    response = self.client.get(address, params={'battle': catalog[profile], 'bound_version': version})
                    self.assertEqual(response.status_code, 200, response.text)
                    data = response.json()
                    self.assertTrue(data['readonly'])
                    self.assertNotIn('window_scope', data)
                    self.assertNotIn('window_archive_evidence', data)
                    target = next(row for row in data['archive_objective_records'] if row['phase_id'] == phase_id)
                    self.assertTrue(target['label'])
                    self.assertEqual((target['bound'], target['latest']), expected)
                    self.assertFalse({'guidance', 'objective_label', 'unit_ids'} & target.keys())
                    if expected[0] == 'explicit_unavailable':
                        self.assertIn('勘误', target['bound_reason'])
        self.assertEqual(set(self.main._SESSIONS), before)

    def test_archive_window_scope_detects_changed_removed_and_reordered_phases(self):
        from gentactix.historical_version_review import _window_objective_records, window_phase_difference

        old = {'phases': [{'id': key, 'label': key} for key in ('a', 'b', 'c', 'outside')]}
        new = {'phases': [{'id': 'b', 'label': 'b'}, {'id': 'a', 'label': 'renamed'},
                          {'id': 'outside', 'label': 'revised'}, {'id': 'added', 'label': 'added'},
                          {'id': 'ref', 'label': 'appendix', 'archive_only': True}]}
        window = {'id': 'window', 'version': '1.0.0',
                  'phase_ids': ['a', 'b', 'c'], 'start_phase_id': 'a'}
        result = window_phase_difference(window, old, new)
        self.assertTrue(result['phase_order_changed'])
        self.assertEqual([(x['id'], x['status']) for x in result['declared_phases']],
                         [('a', 'changed'), ('b', 'unchanged'), ('c', 'missing')])
        self.assertEqual([(x['id'], x['status']) for x in result['other_phase_differences']],
                         [('outside', 'changed'), ('added', 'added')])
        records = _window_objective_records(result['declared_phases'], {'older': {'phases': {'c': {}}}},
                                            {'bound': 'older', 'latest': 'newer'},
                                            {'bound': 'valid', 'latest': 'missing_or_invalid'})
        self.assertEqual(records[-1], {'phase_id': 'c', 'bound': 'registered', 'latest': 'phase_missing'})

    def test_window_objective_record_classifies_absence_unavailability_and_registry_failure(self):
        from gentactix import historical_operations as ops

        path = Path(self.root.name) / 'partial-objective-bindings.json'
        registry = json.loads(ops.OBJECTIVE_BINDINGS_PATH.read_bytes())
        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        response = self.client.get('/api/history-archives/comparison', params={'battle': battle, 'bound_version': '2.3.3'})
        latest = response.json()['latest_readable_version']
        pins = registry['profiles']['AJ07-wanjialing']
        del pins['2.3.3']['phases']['oct7_attack']
        pins['2.3.3']['phases']['oct8_counterattacks'] = {'unavailable_reason': '绑定版缺载原因回归'}
        pins[latest]['phases']['oct7_attack'] = {'unavailable_reason': '仅用于显式缺载回归'}
        path.write_text(json.dumps(registry), encoding='utf-8')
        args = {'battle': battle, 'window_id': 'WJL-oct6-10', 'window_version': '1.11.0', 'bound_version': '2.3.3'}

        def comparison():
            result = self.client.get('/api/history-archives/comparison', params=args)
            self.assertEqual(result.status_code, 200, result.text)
            body = result.json()
            records = body['window_scope']['objective_records']
            self.assertTrue(body['readonly'])
            self.assertEqual(body['window_archive_evidence']['source_version'], '2.3.3')
            for row in records:
                self.assertEqual(set(row), {'phase_id', 'bound', 'latest'} | {
                    f'{side}_reason' for side in ('bound', 'latest') if row[side] == 'explicit_unavailable'})
            return body['objective_binding_validation'], {r['phase_id']: r for r in records}

        with patch.object(ops, 'OBJECTIVE_BINDINGS_PATH', path):
            validation, records = comparison()
            self.assertEqual(validation, {'bound': 'valid', 'latest': 'valid'})
            row = records['oct7_attack']
            self.assertEqual((row['bound'], row['latest']), ('not_registered', 'explicit_unavailable'))
            self.assertEqual(row['latest_reason'], '仅用于显式缺载回归')
            self.assertEqual(records['oct8_counterattacks']['bound_reason'], '绑定版缺载原因回归')
            pins['2.3.3']['initial_definition_hash'] = '0' * 64
            path.write_text(json.dumps(registry), encoding='utf-8')
            validation, records = comparison()
            self.assertEqual(validation, {'bound': 'missing_or_invalid', 'latest': 'valid'})
            row = records['oct7_attack']
            self.assertEqual((row['bound'], row['latest']), ('registry_invalid', 'explicit_unavailable'))
            self.assertEqual(row['latest_reason'], '仅用于显式缺载回归')
            self.assertNotIn('bound_reason', records['oct8_counterattacks'])

    def test_objective_comparison_isolates_bad_phase_from_other_same_edition_records(self):
        from backend import session_store
        from gentactix import historical_operations as ops, history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        latest = history_replay.sealed_version_inventory(battle)['versions'][0]['version']
        registry = json.loads(ops.OBJECTIVE_BINDINGS_PATH.read_bytes())
        editions = registry['profiles']['AJ07-wanjialing']
        tested = editions['2.3.3']['phases']
        for key in tested['oct7_attack']['source_hashes']:
            tested['oct7_attack']['source_hashes'][key] = '0' * 64
        tested['oct8_counterattacks'] = {'unavailable_reason': '本测试版明确记载缺项'}
        path = Path(self.root.name) / 'one-bad-phase-objective-bindings.json'
        path.write_text(json.dumps(registry), encoding='utf-8')
        before = set(self.main._SESSIONS)
        cases = (
            ({}, 'archive_objective_records'),
            ({'window_id': 'WJL-oct6-10', 'window_version': '1.11.0'}, 'window_scope'),
        )
        with (patch.object(ops, 'OBJECTIVE_BINDINGS_PATH', path),
              patch.object(session_store, 'save', side_effect=AssertionError('不得写入对局'))):
            for query, section in cases:
                with self.subTest(section=section):
                    result = self.client.get('/api/history-archives/comparison',
                                             params={'battle': battle, 'bound_version': '2.3.3', **query})
                    self.assertEqual(result.status_code, 200, result.text)
                    body = result.json()
                    self.assertTrue(body['readonly'])
                    self.assertEqual(body['latest_readable_version'], latest)
                    self.assertEqual(body['objective_binding_validation'],
                                     {'bound': 'missing_or_invalid', 'latest': 'valid'})
                    self.assertIn('objective_bindings', body['review_fields'])
                    rows = body[section]
                    if query:
                        rows = rows['objective_records']
                    rows = {row['phase_id']: row for row in rows}
                    self.assertEqual(rows['oct7_attack']['bound'], 'registry_invalid')
                    self.assertEqual(rows['oct7_attack']['latest'], 'registered')
                    self.assertEqual(rows['oct8_counterattacks']['bound'], 'explicit_unavailable')
                    self.assertEqual(rows['oct8_counterattacks']['bound_reason'], '本测试版明确记载缺项')
                    self.assertEqual(rows['oct6_orders']['bound'], 'not_registered')
                    self.assertFalse({'guidance', 'objective_label', 'sources'} & rows['oct7_attack'].keys())
            # Keep a version-wide rejection for a wrong initial definition digest.
            editions['2.3.3']['initial_definition_hash'] = '0' * 64
            path.write_text(json.dumps(registry), encoding='utf-8')
            result = self.client.get('/api/history-archives/comparison',
                                     params={'battle': battle, 'bound_version': '2.3.3'})
            self.assertEqual(result.status_code, 200, result.text)
            rows = result.json()['archive_objective_records']
            self.assertTrue(all(r['bound'] in {'registry_invalid', 'phase_missing'} for r in rows))
            self.assertFalse(any('bound_reason' in r for r in rows))
            # Malformed corrections cannot leak text, even while a different
            # stage on that same edition still has a valid source registration.
            editions[latest]['phases']['oct6_orders'] = {
                'unavailable_reason': 'do not project this malformed correction', 'unexpected': True,
            }
            path.write_text(json.dumps(registry), encoding='utf-8')
            result = self.client.get('/api/history-archives/comparison',
                                     params={'battle': battle, 'bound_version': latest})
            self.assertEqual(result.status_code, 200, result.text)
            body = result.json()
            self.assertEqual(body['objective_binding_validation'],
                             {'bound': 'missing_or_invalid', 'latest': 'missing_or_invalid'})
            rows = {r['phase_id']: r for r in body['archive_objective_records']}
            self.assertEqual(rows['oct6_orders']['bound'], 'registry_invalid')
            self.assertNotIn('bound_reason', rows['oct6_orders'])
            self.assertEqual(rows['oct7_attack']['bound'], 'registered')
        self.assertEqual(set(self.main._SESSIONS), before)
        self.model.assert_not_called()

    def test_archive_order_mismatch_is_rejected_before_listing_or_persisting(self):
        from backend import session_store
        from gentactix import historical_initial, history_replay

        battle = '抗日战争-第二次长沙会战-1941.09.07至1941.10.09'
        profile = 'AJ09-changsha2'
        legacy = history_replay.pin(battle, version='1.1.0')
        ordered = history_replay.pin(battle, version='1.2.1')
        missing_order = copy.deepcopy(ordered['initial']['definition'])
        del missing_order['event_order']
        unexpected_order = {**legacy['initial']['definition'], 'version': '1.1.1',
                            'event_order': ordered['initial']['definition']['event_order']}
        definitions = Path(self.root.name) / 'definitions'
        seals = Path(self.root.name) / 'seals'
        (definitions / profile).mkdir(parents=True)
        seals.mkdir()

        def write(path, value):
            path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

        write(definitions / 'index.json', {'profiles': [
            {'battle': battle, 'id': profile, 'default_version': '1.1.0'}]})
        registered = {}
        for definition, pack in ((legacy['initial']['definition'], legacy['pack']),
                                 (missing_order, ordered['pack']), (unexpected_order, legacy['pack'])):
            historical_initial.validate_definition(definition)
            history_replay._validate_pack(pack)
            version = definition['version']
            write(definitions / profile / f'{version}.json', definition)
            write(seals / f"{pack['dataset_hash']}.json", pack)
            registered[version] = {'definition_hash': historical_initial.digest(definition),
                                   'pack_hash': pack['dataset_hash']}
        write(seals / 'index.json', {'format': history_replay.FROZEN_SOURCE_FORMAT,
                                    'profiles': {profile: registered}})
        request = {'battle': battle, 'scenario': '仅浏览史料', 'product_mode': 'analysis',
                   'simulation_mode': 'replay', 'history_source_only': True, 'persist_roles': False}
        with (patch.object(historical_initial, 'DATA_ROOT', definitions),
              patch.object(history_replay, 'FROZEN_SOURCE_DIR', seals)):
            response = self.client.get('/api/history-archives', params={'battle': battle})
            self.assertEqual(response.status_code, 200, response.text)
            catalog = response.json()
            self.assertEqual([row['version'] for row in catalog['versions']], ['1.1.0'])
            self.assertEqual(catalog['unavailable_versions'], ['1.2.1', '1.1.1'])
            self.assertEqual(catalog['latest_registered_version'], '1.2.1')
            route = '/api/history-archives/comparison'
            comparison = self.client.get(route, params={'battle': battle, 'bound_version': '1.1.0'})
            self.assertEqual(comparison.status_code, 200, comparison.text)
            self.assertEqual(comparison.json()['latest_readable_version'], '1.1.0')
            self.assertEqual(comparison.json()['unreadable_newer_versions'], ['1.2.1', '1.1.1'])
            mismatch = self.client.get(route, params={'battle': battle, 'bound_version': '1.2.1'})
            self.assertEqual(mismatch.status_code, 409, mismatch.text)
            with patch.object(session_store, 'save', wraps=session_store.save) as save:
                before = set(self.main._SESSIONS)
                for version in catalog['unavailable_versions']:
                    with self.subTest(version=version):
                        rejected = self.client.post('/api/sessions', json={**request, 'historical_source_version': version})
                        self.assertEqual(rejected.status_code, 422, rejected.text)
                        self.assertIn('来源事件排序与固定档案版本不一致', rejected.json()['detail'])
                self.assertEqual(set(self.main._SESSIONS), before)
                save.assert_not_called()
            accepted = self.client.post('/api/sessions', json={**request, 'historical_source_version': '1.1.0'})
            self.assertEqual(accepted.status_code, 200, accepted.text)
            sid = accepted.json()['session_id']
            self.addCleanup(self.main._SESSIONS.pop, sid, None)
            initial = self.client.post(f'/api/sessions/{sid}/init')
            self.assertEqual(initial.status_code, 200, initial.text)
            self.assertEqual(initial.json()['war_state'], history_replay.frame_pinned(legacy, 0))
            advanced = self.client.post(f'/api/sessions/{sid}/next', json={'expected_turn': 0})
            self.assertEqual(advanced.status_code, 200, advanced.text)
            restored, errors = session_store.load_all()
            self.assertEqual(errors, [])
            self.assertEqual(restored[sid]['war_state'], history_replay.frame_pinned(legacy, 1))

    def test_new_analysis_rejects_a_selected_version_missing_its_seal(self):
        from backend import session_store
        from gentactix import history_replay

        battle = self.main._SESSIONS[self.sid]['battle_choice']
        profile = 'AJ07-wanjialing'
        registry = history_replay._read_frozen_registry()
        del registry['profiles'][profile]['1.1.0']
        self.assertIn('1.0.0', registry['profiles'][profile])
        request = {
            'scenario': '检查缺少封存登记的版本', 'battle': battle,
            'product_mode': 'analysis', 'simulation_mode': 'replay',
            'historical_source_version': '1.1.0', 'persist_roles': False,
        }
        modes = (
            {'execution_backend': 'narrative', 'history_source_only': True},
            {'execution_backend': 'narrative'},
            {'execution_backend': 'afsim'},
        )
        with (patch.object(history_replay, '_read_frozen_registry', return_value=registry),
              patch.object(history_replay, '_author_pack', wraps=history_replay._author_pack) as author,
              patch.object(self.main, '_SESSIONS', {}),
              patch('tools.afsim.launch.status') as engine_status,
              patch.object(session_store, 'save', wraps=session_store.save) as save):
            for mode in modes:
                with self.subTest(mode=mode):
                    response = self.client.post('/api/sessions', json={**request, **mode})
                    self.assertEqual(response.status_code, 422, response.text)
                    self.assertIn(f'{profile}/1.1.0 缺少封存登记', response.json()['detail'])
            self.assertEqual(author.call_count, 0)
            self.assertEqual(save.call_count, 0)
            engine_status.assert_not_called()
            self.assertFalse(self.main._SESSIONS)

    def test_valid_saved_replay_restores_and_reads_without_an_archive_registry(self):
        from backend import session_store
        from gentactix import history_replay

        response = self.client.post('/api/sessions', json={
            'scenario': '检查既有存档的固定来源',
            'battle': self.main._SESSIONS[self.sid]['battle_choice'],
            'product_mode': 'analysis', 'simulation_mode': 'replay',
            'execution_backend': 'narrative', 'history_source_only': True,
            'historical_source_version': '1.0.0',
        })
        self.assertEqual(response.status_code, 200, response.text)
        sid = response.json()['session_id']
        self.addCleanup(self.main._SESSIONS.pop, sid, None)
        url = '/api/sessions/' + sid
        initialized = self.client.post(url + '/init')
        self.assertEqual(initialized.status_code, 200, initialized.text)
        session = self.main._SESSIONS.pop(sid)
        expected = history_replay.frame_for_session(session, 1)
        source_hash = expected['history_replay']['dataset_hash']
        checkpoint = session_store.directory() / (sid + '.json')
        raw = checkpoint.read_bytes()

        with (tempfile.TemporaryDirectory() as empty,
              patch.object(history_replay, 'FROZEN_SOURCE_DIR', Path(empty)),
              patch.object(history_replay, 'dataset', side_effect=AssertionError('不得读取实时史料'))):
            loaded, errors = session_store.load_all()
            self.assertFalse(errors)
            self.assertEqual(loaded[sid]['source_replay_snapshot'], session['source_replay_snapshot'])
            self.main._SESSIONS[sid] = loaded[sid]
            preview = self.client.get(url + '/history-events/1', params={'dataset_hash': source_hash})
            self.assertEqual(preview.status_code, 200, preview.text)
            self.assertEqual(preview.json()['replay']['event'], expected['history_replay']['event'])
            self.assertEqual(checkpoint.read_bytes(), raw)
            advanced = self.client.post(url + '/next', json={'expected_turn': 0})
            self.assertEqual(advanced.status_code, 200, advanced.text)
            self.assertEqual(self.main._SESSIONS[sid]['war_state'], expected)
        self.model.assert_not_called()

    def test_cancelled_narration_retains_original_frame_then_normal_retry_commits_once(self):
        self.main._SESSIONS[self.sid]['persist_roles'] = True
        self.assertEqual(self.client.post(self.url+'/init').status_code,200)
        s=self.main._SESSIONS[self.sid];before=copy.deepcopy(s['war_state'])
        active = self._committed_role(s, 'chat')
        def cancel(*args,**kwargs):
            s['cancel_requested']=True
            return SimpleNamespace(final_response='尚未提交的讲解',events=[])
        self.model.side_effect=cancel
        r=self.client.post(self.url+'/next',json={'expected_turn':0});self.assertEqual(r.status_code,409,r.text)
        self.assertEqual(r.json()['detail']['code'],'documentary_advance_cancelled')
        self.assertIn('讲解已取消',r.json()['detail']['message'])
        self.assertEqual(self.model.call_args.args[1], active)
        self.assertEqual(s['war_state'],before);self.assertEqual(s['turn_count'],0)
        self.model.side_effect=None;self.model.return_value=SimpleNamespace(final_response='按下一条来源事件继续讲解。',events=[])
        r=self.client.post(self.url+'/next',json={'expected_turn':0});self.assertEqual(r.status_code,200,r.text)
        self.assertNotEqual(self.model.call_args.args[1], active)
        self.assertEqual(self.model.call_args.args[1], self._committed_role(s, 'chat'))
        self.assertEqual(s['turn_count'],1);self.assertEqual(len(s['trajectory']),2)

    def test_native_abort_is_only_a_cancel_when_requested(self):
        self.assertEqual(self.client.post(self.url+'/init').status_code,200)
        session=self.main._SESSIONS[self.sid]
        saved=copy.deepcopy(session['history_commentary'])
        abort_message='harness 未完成（finish_reason=aborted），本次输出已拒收'
        self.model.side_effect=RuntimeError(abort_message)
        failure=self.client.post(self.url+'/next',json={'expected_turn':0})
        self.assertEqual(failure.status_code,502,failure.text)
        self.assertIn('finish_reason=aborted',failure.json()['detail'])

        def stop(*_args,**_kwargs):
            session['active_observer'].cancel_requested=True
            raise RuntimeError(abort_message)

        self.model.side_effect=stop
        response=self.client.post(self.url+'/next',json={'expected_turn':0})
        self.assertEqual(response.status_code,409,response.text)
        self.assertEqual(response.json()['detail'],{'code':'documentary_advance_cancelled',
            'message':'本次史料讲解已取消，原史料与讲解保留。'})
        self.assertEqual(session['turn_count'],0)
        self.assertEqual(session['history_commentary'],saved)
        self.assertEqual([row['cancelled'] for row in session['failed_operations'][-2:]],[False,True])

    def assert_source_call(self, world, role, role_id):
        call = self.model.call_args
        self.assertIn('只读历史回溯分析员', call.args[0])
        self.assertNotIn('依据最新态势', call.args[0])
        self.assertEqual(call.args[1], role_id)
        self.assertEqual(call.kwargs['role'], role)
        context = call.kwargs.get('native_context')
        self.assertIsNotNone(context, 'normal source operations must bind existing Native tools')
        self.assertEqual(context['session']['war_state'], world)
        self.assertEqual(context['session']['turn_count'], world['history_replay']['cursor'])
        self.assertNotIn('turn_preview', context)
        from backend import afsim_state
        observed = afsim_state.observation(copy.deepcopy(context['session']), {'limit': 1})
        self.assertEqual(observed['history_replay']['cursor'], world['history_replay']['cursor'])
        self.assertEqual(observed['history_replay']['dataset_hash'], world['history_replay']['dataset_hash'])
        self.assertTrue(all(not u['available'] and not u['actions'] for u in observed['units']))
        return context

    def test_normal_commentary_binds_target_frame_and_original_role(self):
        s = self.main._SESSIONS[self.sid]
        s['persist_roles'] = True
        for cursor, endpoint in ((0, '/init'), (1, '/next')):
            response = self.client.post(self.url + endpoint, json={} if not cursor else {'expected_turn': 0})
            self.assertEqual(response.status_code, 200, response.text)
            self.assert_source_call(s['war_state'], 'chat', self._committed_role(s, 'chat'))
            self.assertEqual(s['war_state']['history_replay']['cursor'], cursor)

    def test_source_chat_uses_history_prompt_and_same_role_for_both_executors(self):
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        s = self.main._SESSIONS[self.sid]
        s['persist_roles'] = True
        before = copy.deepcopy(s['war_state'])
        trajectory = copy.deepcopy(s['trajectory'])
        for engine in ('narrative', 'afsim'):
            with self.subTest(engine=engine):
                s['execution_backend'] = engine
                response = self.client.post(self.url + '/chat', json={'message': '核对当前史料节点，不改世界。'})
                self.assertEqual(response.status_code, 200, response.text)
                self.assert_source_call(before, 'chat', self._committed_role(s, 'chat'))
                self.assertEqual(s['war_state'], before)
                self.assertEqual(s['trajectory'], trajectory)

    def test_source_review_has_native_tools_and_preserves_strategist_role(self):
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        s = self.main._SESSIONS[self.sid]
        s['persist_roles'] = True
        before = copy.deepcopy(s['war_state'])
        for engine in ('narrative', 'afsim'):
            with self.subTest(engine=engine), patch.object(self.h, 'get_role_session'), \
                    patch.object(self.main, '_amnesia_prefix', return_value=''):
                s['execution_backend'] = engine
                response = self.client.post(self.url + '/review')
                self.assertEqual(response.status_code, 200, response.text)
                self.assert_source_call(before, 'strategist', self._committed_role(s, 'strategist'))
                self.assertEqual(s['war_state'], before)

    def test_reinitialize_uses_new_epoch_during_analysis_without_old_trajectory(self):
        s = self.main._SESSIONS[self.sid]
        s['persist_roles'] = True
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        self.assertEqual(self.client.post(self.url + '/next', json={'expected_turn': 0}).status_code, 200)
        previous_role = self.model.call_args.args[1]
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        context = self.assert_source_call(s['war_state'], 'chat', self._committed_role(s, 'chat'))
        self.assertEqual(context['session']['role_epoch'], 1)
        self.assertNotEqual(self.model.call_args.args[1], previous_role)
        self.assertEqual(context['session']['history'], [])
        self.assertEqual(context['session']['trajectory'], [])

    def test_documentary_restart_rejects_previous_window_even_at_same_cursor(self):
        from backend import session_store

        first = self.client.post(self.url + '/init').json()
        archive = first['archive_identity']
        binding = {'expected_turn':0, 'expected_archive_instance':archive['instance'],
                   'expected_dataset_hash':archive['dataset_hash']}
        prior_question = {**binding, 'message':'旧阅读轮次的问题。', 'question_request_id':'9' * 32}
        self.assertEqual(self.client.post(self.url + '/chat', json=prior_question).status_code, 200)
        path = session_store.directory() / (self.sid + '.json')
        original_bytes = path.read_bytes()
        with patch.object(session_store, '_save', side_effect=OSError('isolated restart publication failed')):
            failed = self.client.post(self.url + '/init', json=binding)
        self.assertEqual(failed.status_code, 502, failed.text)
        self.assertEqual(path.read_bytes(), original_bytes)
        unchanged = self.client.get(self.url).json()
        self.assertEqual(unchanged['archive_identity'], archive)
        self.assertEqual(len(unchanged['chat_messages']), 2)
        restart = self.client.post(self.url + '/init', json=binding)
        self.assertEqual(restart.status_code, 200, restart.text)
        after = restart.json()
        self.assertEqual(after['turn_count'], first['turn_count'])
        self.assertEqual(after['archive_identity']['dataset_hash'], archive['dataset_hash'])
        self.assertEqual(after['chat_messages'], [])
        before = path.read_bytes()
        calls = self.model.call_count

        for endpoint, payload in (('/chat', prior_question), ('/review', binding), ('/next', binding), ('/init', binding)):
            with self.subTest(endpoint=endpoint):
                refused = self.client.post(self.url + endpoint, json=payload)
                self.assertEqual(refused.status_code, 409, f'previous-window {endpoint} did not return 409')
                self.assertEqual(refused.json()['detail']['code'], 'archive_identity_changed')
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(self.model.call_count, calls)

        self.assertNotEqual(after['archive_identity']['instance'], archive['instance'])
        self.main._SESSIONS.pop(self.sid)
        cold = self.client.get(self.url).json()
        self.assertEqual(cold['archive_identity'], after['archive_identity'])
        fresh = {**prior_question, 'expected_archive_instance':cold['archive_identity']['instance'],
                 'message':'请核对重新打开的文书。', 'question_request_id':'8' * 32}
        sent = self.client.post(self.url + '/chat', json=fresh)
        self.assertEqual(sent.status_code, 200, sent.text)
        self.assertEqual(len(sent.json()['chat_messages']), 2)
        self.assertEqual(sent.json()['chat_messages'][0]['content'], fresh['message'])
        self.assertEqual(self.model.call_count, calls + 1)

    def test_source_context_cannot_read_another_frame(self):
        from backend import afsim_state
        from gentactix import history_replay
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        s = self.main._SESSIONS[self.sid]
        wrong = afsim_state.operation_context({**s, 'war_state': history_replay.frame_for_session(s, 1), 'turn_count': 1})
        self.model.reset_mock()
        for operation in ('chat', 'review'):
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, '目标帧'):
                if operation == 'chat':
                    self.h.ask_xuanji([], s['war_state'], [], '核对', native_context=wrong)
                else:
                    self.h.get_strategic_review([], s['war_state'], native_context=wrong)
        self.model.assert_not_called()

    def test_prompt_explains_tool_lookup_and_rejects_unattributed_directions(self):
        from gentactix import history_replay
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        world = self.main._SESSIONS[self.sid]['war_state']
        prompt = history_replay.analysis_prompt(world, '这个位置在南偏东、敌军东进吗？', tools_available=True)
        for text in ('get_afsim_observation', 'retrieve_history', '方位', '行军方向', '分析推断', '未载'):
            self.assertIn(text, prompt)
        self.assertNotIn('source_snapshot', prompt)
        self.assertLess(len(prompt), 16000)

    def test_legacy_runtime_does_not_claim_native_tools_are_available(self):
        from backend import afsim_state
        self.assertEqual(self.client.post(self.url + '/init').status_code, 200)
        s = self.main._SESSIONS[self.sid]
        with patch.object(self.h, 'NATIVE_RUNTIME', False):
            self.h.ask_xuanji([], s['war_state'], [], '只读核对', native_context=afsim_state.operation_context(s))
        self.assertNotIn('本轮已提供只读工具', self.model.call_args.args[0])


class SourceToolPolicyTests(unittest.TestCase):
    def test_archive_definition_accepts_an_explicitly_undated_document(self):
        from gentactix import historical_initial, history_replay

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        pinned = history_replay.pin(battle, version='1.4.4')['initial']
        definition = copy.deepcopy(pinned['definition'])
        definition['event_order'] = history_replay.ORDER_VERSION
        source = next(iter(definition['sources']))
        entry = {'id': 'undated-test', 'date': None, 'description': '测试文书未载成稿日期。',
                 'evidence': [{'source_id': source, 'locator': '测试文书说明'}]}
        definition['archive_entries'].append(entry)
        historical_initial.validate_definition(definition)
        frame = history_replay._archive_event(entry, definition['sources'])
        self.assertIsNone(frame['date'])
        self.assertIsNone(history_replay.event_day_bounds(frame['date_label']))
        self.assertEqual(frame['precision'], '日期未定')
        entry['date'] = '1935-1-1'
        with self.assertRaisesRegex(ValueError, '文书史料日期'):
            historical_initial.validate_definition(definition)

    def test_undated_manuscript_and_dated_meeting_remain_distinct(self):
        from gentactix import history_replay

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        old = history_replay.pin(battle, version='1.4.4')['pack']['events']
        archive = history_replay.pin(battle, version='1.4.5')
        frames = archive['pack']['events']
        self.assertEqual(history_replay._sort_dated_events(old),
                         [event for event in frames if event.get('archive_entry_id') != 'zunyi-transmission-outline'])
        cursor = next(index for index, event in enumerate(frames)
                      if event.get('archive_entry_id') == 'zunyi-transmission-outline')
        world = history_replay.frame_pinned(archive, cursor)
        self.assertEqual(world['current_time'], '日期未定')
        result, = history_replay.document_observation(world, {'query': 'zunyi-transmission-outline'})['documents']
        self.assertEqual(result['entry_number'], cursor + 1)
        self.assertEqual(result['precision'], '日期未定')
        context, = result['related_context']
        self.assertEqual(context['date_label'], '1935-01-15至1935-01-17 · 前置；会议期间')
        self.assertEqual(frames[context['cursor']], old[0])
        self.assertTrue(all(source['locator'] for source in result['sources']))

    def test_month_only_archive_document_keeps_its_precision(self):
        from gentactix import historical_initial, history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        definition = copy.deepcopy(historical_initial.definition(battle, '1.6.7'))
        source = next(iter(definition['sources']))
        entry = {'id': 'month-only-test', 'date': '1945-12', 'description': '报告仅知成文月份。',
                 'evidence': [{'source_id': source, 'locator': '题录所载月份'}]}
        definition['archive_entries'].append(entry)
        historical_initial.validate_definition(definition)
        frame = history_replay._archive_event(entry, definition['sources'])
        self.assertEqual((frame['date'], frame['date_label'], frame['precision']),
                         ('1945-12', '1945年12月', '月'))
        self.assertIsNone(history_replay.event_day_bounds(frame['date_label']))
        self.assertEqual(history_replay._sort_dated_events([
            frame, {'date_label': '1945-10-03 · 未载钟点'},
        ])[-1], frame)
        entry['time'] = '17:00'
        with self.assertRaisesRegex(ValueError, '文书史料钟点'):
            historical_initial.validate_definition(definition)
        del entry['time']
        entry['date'] = '1945-13'
        with self.assertRaisesRegex(ValueError, '文书史料日期'):
            historical_initial.validate_definition(definition)

    def test_xiangxi_exhibit_items_keep_independent_catalog_records(self):
        from gentactix import history_replay

        battle = '抗日战争-湘西会战-1945.04.09至1945.06.07'
        old = history_replay.pin(battle, version='1.1.2')['pack']['events']
        archive = history_replay.pin(battle, version='1.1.3')
        events = archive['pack']['events']
        self.assertEqual(next(event for event in old if event['date'] == '1945-04-24')['sources'][0]['id'], 'A32')
        april, june = [index for index, event in enumerate(events) if event.get('archive_entry_id')]
        april_record = history_replay.preview_pinned(archive, april)['replay']
        june_record = history_replay.preview_pinned(archive, june)['replay']
        source, = history_replay.event_citations(april_record['event'])
        self.assertIn('第5项', source['locator'])
        self.assertTrue(source['url'].endswith('/content_67071.htm'))
        self.assertIn('第8项', june_record['event']['sources'][0]['locator'])
        self.assertEqual(april_record['related_documents'][0]['cursor'], june)
        self.assertEqual(june_record['related_documents'][0]['cursor'], april)
        self.assertIn(old[-1], events)

    def test_zhaxi_date_variants_remain_separate_sourced_documents(self):
        from gentactix import history_replay

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        old = history_replay.pin(battle, version='1.4.6')
        new = history_replay.pin(battle, version='1.4.7')
        events = new['pack']['events']
        review, publication = 'zhaxi-feb7-review-chronology', 'zhaxi-feb8-outline-publication'
        self.assertEqual([event for event in events if event.get('archive_entry_id') not in
                          (review, publication)], old['pack']['events'])
        world = history_replay.frame_pinned(new, 0)
        adoption, = history_replay.document_observation(world, {'query': 'zhaxi-resolution-adoption-account'})['documents']
        earlier, = history_replay.document_observation(world, {'query': review})['documents']
        issuance, = history_replay.document_observation(world, {'query': publication})['documents']
        self.assertEqual([row['date_label'][:10] for row in (earlier, adoption, issuance)],
                         ['1935-02-07', '1935-02-08', '1935-02-08'])
        self.assertTrue(all(row['precision'] == '日' for row in (earlier, adoption, issuance)))
        self.assertIn('审查通过', earlier['event'])
        self.assertIn('发布', issuance['event'])
        self.assertEqual({item['id'] for item in earlier['related_documents']},
                         {'zhaxi-resolution-adoption-account', publication})
        self.assertEqual(earlier['document_places'][0]['name'], '庄子上')
        self.assertNotIn('position', earlier['document_places'][0])

    def test_xiangxi_commendation_public_images_preserve_source_scope(self):
        from gentactix import history_replay

        battle = '抗日战争-湘西会战-1945.04.09至1945.06.07'
        old = history_replay.pin(battle, version='1.1.4')
        new = history_replay.pin(battle, version='1.1.5')
        identity = 'xiangxi-june7-commendation'
        for archive in (old, new):
            events = archive['pack']['events']
            cursor = next(index for index, event in enumerate(events) if event.get('archive_entry_id') == identity)
            world = history_replay.frame_pinned(archive, cursor)
            self.assertEqual(world['current_time'], '1945-06-07 · 未载钟点')
            self.assertEqual(world['history_replay']['event_binding_status']['binding'], 'archive_document')
            self.assertFalse(world['history_replay']['event_binding_status']['live_deployment'])
            hit, = history_replay.document_observation(world, {'query': identity})['documents']
            sources = hit['sources']
            self.assertEqual(sources[0]['id'], 'AJ18_SAAC_JUNE7')
            if archive is old:
                self.assertEqual(len(sources), 1)
                self.assertIn('正文仍待核', hit['related_context'][0]['note'])
            else:
                self.assertEqual([source['id'] for source in sources[1:]],
                                 ['AJ18_SAAC_JUNE7_IMAGE1', 'AJ18_SAAC_JUNE7_IMAGE2'])
                self.assertIn('日期栏', sources[1]['locator'])
                self.assertIn('传令嘉奖', sources[2]['locator'])
                self.assertTrue(all(source['url'].endswith('.jpg') for source in sources[1:]))
                self.assertIn('公开影像', hit['related_context'][0]['note'])
                self.assertFalse(any(source['original_archive_examined'] for source in sources[1:]))

    def test_public_facsimile_review_is_preserved_in_readonly_citations(self):
        from gentactix import historical_initial, history_replay

        battle = '抗日战争-湘西会战-1945.04.09至1945.06.07'
        identity = 'xiangxi-june7-commendation'
        old = history_replay.pin(battle, version='1.1.5')
        new = history_replay.pin(battle, version='1.1.6')
        older = history_replay.frame_pinned(old, 0)
        current = history_replay.frame_pinned(new, 0)
        for lookup, key in ((history_replay.document_observation, 'documents'),
                            (history_replay.event_observation, 'events')):
            prior, = lookup(older, {'query': identity})[key]
            hit, = lookup(current, {'query': identity})[key]
            self.assertFalse(any('facsimile_review' in source for source in prior['sources']))
            self.assertNotIn('facsimile_review', hit['sources'][0])
            self.assertIn('日期栏', hit['sources'][1]['facsimile_review'])
            self.assertIn('嘉奖', hit['sources'][2]['facsimile_review'])
            self.assertFalse(any(source['original_archive_examined'] for source in hit['sources']))
        for value in (' ', False, {}):
            definition = copy.deepcopy(new['initial']['definition'])
            definition['sources']['AJ18_SAAC_JUNE7_IMAGE1']['facsimile_review'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, '影像已核读范围'):
                historical_initial.validate_definition(definition)

    def test_native_archive_search_preserves_source_specific_limitations(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        cases = (
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', '1.5.2',
             'documents', 'hadapu-diary-sept1', 'hadapu_diary_archive'),
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', '1.5.2',
             'events', 'hadapu-diary-sept1', None),
            ('抗日战争-武汉会战-1938.06至1938.10', '1.6.3',
             'figures', 'wh-hankou-police-reported-remaining', None),
        )
        for battle, version, kind, identity, phase_id in cases:
            with self.subTest(kind=kind):
                archive = history_replay.pin(battle, version=version)
                world = history_replay.frame_pinned(archive, 0)
                session = {'war_state': world, 'product_mode': 'analysis', 'simulation_mode': 'replay'}
                original = copy.deepcopy(session)
                args = {'kind': kind, 'query': identity}
                if phase_id:
                    args['phase_id'] = phase_id
                reply = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})
                self.assertTrue(reply['ok'] and reply['readonly'])
                item, = reply[kind]
                source_rows = archive['pack']['figures' if kind == 'figures' else 'events']
                event = source_rows[item['entry_number'] - 1]
                expected = {ref['id']: ref['limitations'] for ref in history_replay.event_citations(event)
                            if 'limitations' in ref}
                self.assertTrue(expected)
                self.assertEqual({ref['id']: ref['limitations'] for ref in item['sources'] if 'limitations' in ref},
                                 expected)
                self.assertEqual(session, original)

    def test_archive_search_finds_terms_in_citation_scope_and_scan_review(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        cases = (
            ('抗日战争-武汉会战-1938.06至1938.10', '1.6.4', 'documents',
             '实施、入住及后续名册另核', 'wh-refugee-zone-proposal-aug01', 'limitations'),
            ('抗日战争-武汉会战-1938.06至1938.10', '1.6.4', 'figures',
             '实施、入住及后续名册另核', 'wh-refugee-committee-named-members', 'limitations'),
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', '1.5.2', 'events',
             '篇名、 所列期间', 'hadapu-diary-sept1', 'facsimile_review'),
        )
        for battle, version, kind, query, identity, field in cases:
            with self.subTest(kind=kind):
                archive = history_replay.pin(battle, version=version)
                world = history_replay.frame_pinned(archive, 0)
                session = {'war_state': world, 'product_mode': 'analysis', 'simulation_mode': 'replay'}
                start = copy.deepcopy(session)
                reply = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history',
                                                                    'args': {'kind': kind, 'query': query}})
                self.assertTrue(reply['ok'] and reply['readonly'])
                self.assertEqual(reply['total'], 1)
                hit, = reply[kind]
                self.assertEqual(hit.get('id') or hit.get('archive_entry_id'), identity)
                self.assertTrue(any(query.replace(' ', '') in source.get(field, '') for source in hit['sources']))
                self.assertEqual(session, start)

    def test_citation_query_requires_a_fresh_page_after_search_contract_changes(self):
        from gentactix import history_replay

        battle = '红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12'
        pinned = history_replay.pin(battle, version='1.4.2')
        world = history_replay.frame_pinned(pinned, 0)
        query = '所见为公开刊本影像'
        first = history_replay.document_observation(world, {'query': query, 'limit': 1})
        self.assertEqual(first['total'], 3)
        second = history_replay.document_observation(world, first['next_args'])
        self.assertNotEqual(first['documents'][0]['id'], second['documents'][0]['id'])
        old_view = history_replay._digest({'dataset_hash': first['dataset_hash'], 'query': query, 'limit': 1,
                                           'search_version': 'document-figures-1'})
        with self.assertRaisesRegex(ValueError, '检索条件已变化'):
            history_replay.document_observation(world, {**first['next_args'], 'view_version': old_view})
        unfiltered_view = history_replay._digest({'dataset_hash': first['dataset_hash'], 'query': '', 'limit': 1,
                                                  'search_version': 'document-figures-1'})
        self.assertEqual(history_replay.document_observation(world, {'limit': 1})['view_version'], unfiltered_view)

    def test_archive_receipt_links_require_the_frozen_citations(self):
        from gentactix import history_replay

        cases = (
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', '1.5.2',
             'documents', 'hadapu-diary-sept1', 'limitations'),
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', '1.5.2',
             'events', 'hadapu-diary-sept1', 'locator'),
            ('抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31', '1.2.4',
             'figures', 'panmunjom-sept28-proposals', 'title'),
        )
        for battle, version, kind, identity, field in cases:
            with self.subTest(kind=kind):
                archive = history_replay.pin(battle, version=version)
                world = history_replay.frame_pinned(archive, 0)
                args = {'kind': kind, 'query': identity}
                lookup = getattr(history_replay, kind.rstrip('s') + '_observation')
                reply = lookup(world, args)
                item, = reply[kind]
                self.assertIn(field, item['sources'][0])
                original = copy.deepcopy(reply)
                self.assertTrue(history_replay.read_evidence_links(world, [(args, reply, {})]))
                other = copy.deepcopy(reply)
                other[kind][0]['sources'][0][field] = '不同的出处说明'
                omitted = copy.deepcopy(reply)
                del omitted[kind][0]['sources']
                for label, invalid in (('changed', other), ('omitted', omitted),
                                       ('unsuccessful', {**reply, 'ok': False}),
                                       ('not_readonly', {**reply, 'readonly': False})):
                    with self.subTest(invalid=label):
                        self.assertIsNone(history_replay.read_evidence_links(world, [(args, invalid, {})]))
                self.assertEqual(reply, original)

    def test_narrative_document_links_preserve_both_dated_entries(self):
        from gentactix import history_replay

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        old = history_replay.pin(battle, version='1.4.3')
        new = history_replay.pin(battle, version='1.4.4')
        self.assertEqual(old['pack'], new['pack'])
        narrative = history_replay.preview_pinned(new, 0)['replay']
        record, = narrative['related_documents']
        self.assertEqual(record['id'], 'zhaxi-resolution-adoption-account')
        self.assertEqual(narrative['event_binding_status']['binding'], 'event_unbound')
        self.assertFalse(narrative['event_binding_status']['live_deployment'])
        self.assertNotIn('related_documents', history_replay.preview_pinned(old, 0)['replay'])
        document = history_replay.preview_pinned(new, record['cursor'])['replay']
        context, = document['related_context']
        self.assertEqual(context['cursor'], 0)
        self.assertEqual(context['date_label'], narrative['event']['date_label'])
        self.assertEqual({source['id'] for source in context['sources']}, {'LM_ZUNYI_PROVENANCE'})
        self.assertEqual(len({source['locator'] for source in context['sources']}), 2)
        world = history_replay.frame_pinned(new, 0)
        saved = copy.deepcopy(world)
        origin, = history_replay.event_observation(world, {'query': '指定张闻天起草决议'})['events']
        self.assertEqual(origin['related_documents'], [record])
        hit, = history_replay.document_observation(world, {'query': record['id']})['documents']
        self.assertEqual(hit['related_context'], [context])
        self.assertEqual(world, saved)

    def test_narrative_document_links_require_the_original_excerpt_and_shared_source(self):
        from gentactix import historical_initial, history_replay

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        snapshot = history_replay.pin(battle, version='1.4.4')['initial']
        for field, value, message in (
                ('event_digest', '0' * 64, '缺少原叙述或同版文书'),
                ('source_id', 'LM_YN_ZHAXI', '缺少唯一且可定位的固定出处')):
            with self.subTest(field=field):
                definition = copy.deepcopy(snapshot['definition'])
                definition['archive_context_links'][0][field] = value
                historical_initial.validate_definition(definition)
                with self.assertRaisesRegex(ValueError, message):
                    history_replay._author_pack(battle, {**snapshot, 'definition': definition})

    def test_bound_original_excerpt_can_keep_its_same_source_document_context(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        pinned = replay.pin(battle, version='2.3.4')
        initial = copy.deepcopy(pinned['initial'])
        definition = initial['definition']
        context = definition['archive_context_links'][1]
        evidence = [{'source_id': context['source_id'], 'locator': '专题导言第二段'}]
        original = pinned['pack']['events'][1]
        self.assertEqual(replay._digest(original), context['event_digest'])
        operation_id = 'WJL-archive-fixture'
        definition['phases'].append({
            'id': 'archive_fixture', 'archive_only': True,
            'label': '原叙述与文书查阅合同验证', 'scope': '只读史料查阅',
            'date': {'label': '1938年10月', 'precision': 'month', 'evidence': evidence},
            'evidence': evidence,
            'operations': [{
                'id': operation_id, 'kind': 'combat',
                'date': {'label': '1938年10月初', 'precision': 'period'},
                'unit_ids': ['ww2.cn.army32'], 'places': [], 'description': '白水街方向的原条目。',
                'evidence': evidence, 'limitations': '精确日期缺载。',
                'replay_event_digest': context['event_digest'],
            }],
        })
        result = replay._author_pack(battle, initial)
        event = result['events'][1]
        self.assertEqual(event['event_key'], operation_id)
        self.assertEqual({k: v for k, v in event.items() if k not in ('event_key', 'historical_binding')}, original)
        related = replay._validate_pinned_references(result, initial)
        document, = related[1]['related_documents']
        self.assertEqual(document['id'], context['document_id'])
        self.assertIn(1, [row['cursor'] for row in related[document['cursor']]['related_context']])

        altered = copy.deepcopy(result)
        altered['events'][1]['date_label'] = '1938-10-01'
        with self.assertRaisesRegex(ValueError, '与原回放条目不一致'):
            replay._validate_pinned_references(altered, initial)

    def test_existing_stage_document_context_requires_exact_frozen_event(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        pinned = replay.pin(battle, version='2.3.6')
        initial = copy.deepcopy(pinned['initial'])
        original = pinned['pack']['events']
        cursor, = [i for i, event in enumerate(original) if event.get('event_key') == 'WJL-Oct6-orders']
        initial['definition']['archive_context_links'].append({
            'event_digest': replay._digest(original[cursor]),
            'document_id': 'wjl-xue-telegram-oct6-catalog',
            'source_id': 'A_WJL_GUO',
            'document_source_id': 'WJL_SAAC_XUE_1006',
            'relation': 'comparison',
            'note': '电报题录与同日命令各按出处查阅。',
        })
        pack = replay._author_pack(battle, initial)
        self.assertEqual(pack['events'], original)
        related = replay._validate_pinned_references(pack, initial)
        document, = related[cursor]['related_documents']
        self.assertEqual(document['id'], 'wjl-xue-telegram-oct6-catalog')
        self.assertEqual(document['relation'], 'comparison')
        self.assertEqual(related[document['cursor']]['related_context'][0]['cursor'], cursor)

        altered = copy.deepcopy(pack)
        altered['events'][cursor]['date_label'] = '1938-10-07'
        with self.assertRaisesRegex(ValueError, '缺少原叙述或同版文书'):
            replay._validate_pinned_references(altered, initial)

    def test_wanjialing_reports_keep_document_coverage_separate_from_event_dates(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('2.3.6', '2.3.7'))
        before, after = (archive['initial']['definition'] for archive in (old, new))
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertTrue(after['phases'][-1]['archive_only'])
        cases = (
            ('WJL-Oct6-redeployment', 'wjl-army74-oct3-6-map', '日期未定', '10月3日至6日', ['万家岭']),
            ('WJL-Oct10-66', 'wjl-army66-oct7-12-report', '日期未定', '10月7日至12日', ['万家岭']),
            ('WJL-Oct9-orders', 'wjl-xue-telegram-oct9', '1938-10-09 · 未载钟点', '按题录登记', ['德安', '白水街']),
        )
        events = new['pack']['events']
        new_ids = {row[1] for row in cases}
        self.assertEqual([e for e in events if e.get('archive_entry_id') not in new_ids], old['pack']['events'])
        for event_id, identity, date, coverage, places in cases:
            with self.subTest(document=identity):
                cursor, = [i for i, e in enumerate(events) if e.get('event_key') == event_id]
                origin = replay.preview_pinned(new, cursor)['replay']
                link, = origin['related_documents']
                self.assertEqual((link['id'], link['relation']), (identity, 'comparison'))
                document = replay.preview_pinned(new, link['cursor'])['replay']
                self.assertEqual(document['event']['date_label'], date)
                self.assertIn(coverage, document['event']['event'])
                self.assertFalse(document['event_binding_status']['live_deployment'])
                self.assertEqual([row['name'] for row in document['document_places']], places)
                self.assertIn(cursor, [row['cursor'] for row in document['related_context']])
                images = [row for row in document['event']['sources'] if row.get('facsimile_review')]
                self.assertEqual(len(images), 1)
                self.assertFalse(images[0]['original_archive_examined'])

    def test_wanjialing_october_8_and_9_compiled_accounts_remain_read_only(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('2.3.20', '2.3.21'))
        original, current = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'archive_phase_links', 'archive_figures'):
            self.assertEqual(original[key], current[key])
        cases = {
            'WJL-Oct8-hills': 'wjl-wu1940-army66-oct8-oct9',
            'WJL-Oct8-zhanggu': 'wjl-wu1940-army74-oct8-oct9',
            'WJL-Oct9-orders': 'wjl-wu1940-army74-oct8-oct9',
        }
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [
            event for event in frames if event.get('archive_entry_id') not in cases.values()
        ])
        for key, identity in cases.items():
            cursor, = [i for i, frame in enumerate(frames) if frame.get('event_key') == key]
            origin = replay.preview_pinned(new, cursor)['replay']
            link, = [doc for doc in origin['related_documents'] if doc['id'] == identity]
            self.assertEqual(link['relation'], 'comparison')
            document = replay.preview_pinned(new, link['cursor'])['replay']
            self.assertEqual(document['event']['date_label'], '日期未定')
            self.assertEqual([d['bounds'] for d in document['document_reported_dates']],
                             [['1938-10-08'] * 2, ['1938-10-09'] * 2])
            self.assertIn(cursor, [context['cursor'] for context in document['related_context']])
            self.assertFalse(document['event_binding_status']['live_deployment'])

    def test_wanjialing_glyph_gap_and_bibliographic_lead_do_not_resolve_number(self):
        from gentactix import historical_initial, history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (replay.pin(battle, version=version) for version in ('2.3.12', '2.3.13'))
        prior, updated = (edition['initial']['definition'] for edition in (old, new))
        for field in ('units', 'phases', 'coverage', 'archive_phase_links'):
            self.assertEqual(prior[field], updated[field], field)
        gap = 'wjl-guo119-missing-glyph-audit'
        lead = 'wjl-zhang1978-page320-finding-aid'
        cases = {gap: (['1938-10-07', '1938-10-07'], '留白'), lead: (None, '未见第320页正文')}
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                               if e.get('archive_entry_id') not in cases])
        before, world = (replay.frame_pinned(edition, 0) for edition in (old, new))
        snapshot = copy.deepcopy(world)
        notes = replay.parent_review_index(new, world['history_replay']['dataset_hash'])
        old_notes = replay.parent_review_index(old, before['history_replay']['dataset_hash'])
        self.assertEqual(notes['review_state_by_parent'], old_notes['review_state_by_parent'])
        for identity in ('ww2.cn.army66', 'ww2.cn.division161'):
            self.assertEqual(notes['review_state_by_parent'][identity], 'source_uncertain')
            self.assertTrue(historical_initial.direct_children_coverage(updated['units'])[identity]
                            ['unlisted_membership_unknown'])
            self.assertTrue({gap, lead} <= {item.get('archive_document_id') for item in
                                             notes['entries'][identity]['supplementary_evidence']})
        for identity, (bounds, marker) in cases.items():
            with self.subTest(document=identity):
                query = {'query': identity, 'limit': 1}
                self.assertEqual(replay.document_observation(before, query)['total'], 0)
                document, = replay.document_observation(world, query)['documents']
                date, = document['document_reported_dates']
                self.assertEqual(date['bounds'], bounds)
                self.assertIn(marker, document['event'])
                frame = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
                self.assertFalse(frame['event_binding_status']['live_deployment'])
                self.assertNotIn('source_operation', frame)
                self.assertTrue(document['related_documents'])
        self.assertEqual(world, snapshot)

    def test_wanjialing_affiliation_witnesses_are_fixed_context_not_1938_membership(self):
        from gentactix import historical_initial, historical_reviews, history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        before, after = (replay.pin(battle, version=version) for version in ('2.3.11', '2.3.12'))
        prior, newer = (entry['initial']['definition'] for entry in (before, after))
        for key in ('units', 'phases', 'coverage', 'archive_phase_links'):
            self.assertEqual(prior[key], newer[key], key)
        cases = {
            'wjl-sichuan-29-formation-scope': (['1938-03-01', '1938-03-31'],
                'wjl-army66-designation-reading', {'ww2.cn.army66', 'ww2.cn.division161'}),
            'wjl-changsha-1941-affiliation-comparison': (['1941-12-11', '1941-12-20'],
                'wjl-wuhan-roster-chart-table3', {'ww2.cn.army72', 'ww2.cn.army78'}),
        }
        self.assertEqual(before['pack']['figures'], after['pack']['figures'])
        self.assertEqual(before['pack']['events'], [event for event in after['pack']['events']
                                                  if event.get('archive_entry_id') not in cases])
        world = replay.frame_pinned(after, 0)
        old_world = replay.frame_pinned(before, 0)
        saved = copy.deepcopy(world)
        old_notes = historical_reviews.parent_source_reviews(prior)
        notes = replay.parent_review_index(after, world['history_replay']['dataset_hash'])
        coverage = historical_initial.direct_children_coverage(newer['units'])
        self.assertEqual(historical_reviews.parent_review_states(coverage, old_notes),
                         notes['review_state_by_parent'])
        for identity, (bounds, related, parents) in cases.items():
            with self.subTest(document=identity):
                query = {'query': identity, 'phase_id': 'campaign_reference', 'limit': 1}
                self.assertEqual(replay.document_observation(old_world, query)['total'], 0)
                document, = replay.document_observation(world, query)['documents']
                self.assertEqual(document['document_reported_dates'][0]['bounds'], bounds)
                frame = replay.preview_pinned(after, document['entry_number'] - 1)['replay']
                self.assertFalse(frame['event_binding_status']['live_deployment'])
                self.assertNotIn('source_operation', frame)
                self.assertEqual(document['related_documents'][0]['id'], related)
                self.assertEqual({parent for parent, note in notes['entries'].items()
                                  if any(ref.get('archive_document_id') == identity
                                         for ref in note.get('supplementary_evidence', []))}, parents)
                for parent in parents:
                    self.assertEqual(notes['review_state_by_parent'][parent], 'source_uncertain')
                    self.assertTrue(coverage[parent]['unlisted_membership_unknown'])
                    self.assertNotIn(identity, {ref.get('archive_document_id')
                                               for ref in old_notes[parent].get('supplementary_evidence', [])})
        self.assertEqual(saved, world)

    def test_iron_medical_table_keeps_own_losses_and_reporting_period(self):
        from gentactix import historical_initial, history_replay as replay

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'KW05-fifth')
        old, new = (replay.pin(battle, version=version) for version in ('2.3.9', '2.3.10'))
        before, after = (archive['initial']['definition'] for archive in (old, new))
        for key in ('units', 'phases', 'coverage', 'event_order', 'archive_measurement_figures'):
            self.assertEqual(before[key], after[key], key)
        identity = 'kw05-reister-table22-piledriver'
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events'] if e.get('archive_entry_id') != identity])
        prior, world = (replay.frame_pinned(record, 0) for record in (old, new))
        saved = copy.deepcopy(world)
        query = {'query': identity, 'limit': 8}
        self.assertEqual(replay.document_observation(prior, query)['total'], 0)
        document, = replay.document_observation(world, query)['documents']
        self.assertIsNone(new['pack']['events'][document['entry_number'] - 1]['date'])
        self.assertEqual(document['document_reported_dates'][0]['bounds'], ['1951-06-03', '1951-06-12'])
        projection = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
        self.assertFalse(projection['event_binding_status']['live_losses'])
        self.assertNotIn('source_operation', projection)
        figures = replay.figure_observation(world, query)['figures']
        self.assertEqual({row['id']: row['value'] for row in figures}, {
            'kw05-reister-piledriver-total': 2018, 'kw05-reister-piledriver-kia': 231,
            'kw05-reister-piledriver-cro': 379, 'kw05-reister-piledriver-adm': 1408,
        })
        self.assertTrue(all(row['side'] == '美陆军军医统计所报己方' and '四个师' in row['scope'] for row in figures))
        self.assertTrue(all('measurement_period' not in row for row in figures))
        self.assertTrue({'kw05-rmrb-19510622-reported-window', 'kw05-iron-s2246-area-scope'} <=
                        {row['id'] for row in document['related_documents']})
        self.assertEqual(world, saved)

    def test_iron_period_newspapers_keep_their_reporting_scopes_separate(self):
        from gentactix import historical_initial, history_replay as replay

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'KW05-fifth')
        old, new = (replay.pin(battle, version=version) for version in ('2.3.8', '2.3.9'))
        may, june = 'kw05-rmrb-19510526-reported-window', 'kw05-rmrb-19510622-reported-window'
        before, after = (archive['initial']['definition'] for archive in (old, new))
        for key in ('units', 'phases', 'coverage', 'event_order', 'archive_measurement_figures'):
            self.assertEqual(before[key], after[key], key)
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                               if e.get('archive_entry_id') not in {may, june}])
        prior, world = (replay.frame_pinned(record, 0) for record in (old, new))
        saved = copy.deepcopy(world)
        for identity, date, bounds, count in (
            (may, '1951-05-26', [['1951-04-22', '1951-05-21']], 4),
            (june, '1951-06-22', [['1951-05-22', '1951-06-10'],
                                  ['1951-06-06', '1951-06-08'], ['1951-06-10', '1951-06-10']], 3),
        ):
            query = {'query': identity, 'limit': 8}
            self.assertEqual(replay.document_observation(prior, query)['total'], 0)
            document, = replay.document_observation(world, query)['documents']
            self.assertEqual([p['bounds'] for p in document['document_reported_dates']], bounds)
            self.assertEqual(new['pack']['events'][document['entry_number'] - 1]['date'], date)
            self.assertEqual(document['related_figure_count'], count)
            self.assertTrue(document['related_documents'])
            self.assertFalse(document.get('measurement_periods'))
            preview = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
            self.assertFalse(preview['event_binding_status']['live_losses'])
            self.assertNotIn('source_operation', preview)
        a = replay.figure_observation(world, {'query': may, 'limit': 8})['figures']
        b = replay.figure_observation(world, {'query': june, 'limit': 8})['figures']
        self.assertEqual(sorted(f['value'] for f in a), [142, 9887, 36273, 46302])
        self.assertEqual(sorted(f['value'] for f in b), [1100, 22000, 36000])
        self.assertEqual(next(f['qualifier'] for f in b if f['value'] == 1100), '人以上')
        self.assertEqual(next(f['qualifier'] for f in b if f['value'] == 36000), '余人')
        self.assertTrue(all('同期电讯' in f['note'] for f in a + b))
        self.assertEqual(world, saved)

    def test_wanjialing_returns_show_documentary_counts_without_strength_binding(self):
        from backend.main import _native_tool_dispatch
        from gentactix import historical_initial, history_replay as replay

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ07-wanjialing')
        old, new = (replay.pin(battle, version=version) for version in ('2.3.19', '2.3.20'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        allowed = {'version', 'archive_figures', 'archive_figure_links'}
        self.assertEqual({k: v for k, v in before.items() if k not in allowed},
                         {k: v for k, v in after.items() if k not in allowed})
        self.assertEqual(old['pack']['events'], new['pack']['events'])
        self.assertEqual(old['pack']['figures'], new['pack']['figures'][:-6])
        previous, world = (replay.frame_pinned(edition, 0) for edition in (old, new))
        state = copy.deepcopy(world)
        document_id = 'wjl-jacar-106-personnel-returns'
        figure_ids = set()
        for day, label, page, officers, enlisted in (
            ('1938-09-30', '0930', 3, 384, 10441),
            ('1938-10-10', '1010', 5, 317, 6830),
            ('1938-10-20', '1020', 7, 308, 6098),
        ):
            for staff, caption, value in (('officers', '将校', officers), ('enlisted', '下士官兵', enlisted)):
                identity = f'wjl-jacar-{label}-reported-{staff}'
                figure_ids.add(identity)
                query = {'query': identity}
                self.assertEqual(replay.figure_observation(previous, query)['total'], 0)
                figure, = replay.figure_observation(world, query)['figures']
                self.assertEqual(figure['value'], value)
                self.assertEqual(figure['archive_entry_id'], document_id)
                self.assertIn(day, figure['scope'])
                self.assertIn(caption, figure['metric'])
                self.assertIn('配属', figure['scope'])
                self.assertIn('不是伤亡', figure['note'])
                self.assertIn(f'第{page}页', figure['sources'][0]['locator'])
                self.assertNotIn('measurement_period', figure)
        document, = replay.document_observation(world, {'query': document_id, 'limit': 8})['documents']
        self.assertEqual({figure['figure_id'] for figure in document['related_figures']}, figure_ids)
        self.assertNotIn('measurement_periods', document)
        framing = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
        self.assertFalse(framing['event_binding_status']['live_deployment'])
        self.assertNotIn('source_operation', framing)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world, 'use_rag': False}
        with patch.object(replay, 'dataset', side_effect=AssertionError('不能读取当前编辑资料')):
            native = _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'figures', 'query': document_id, 'limit': 8},
            })
        self.assertTrue(native['ok'] and native['readonly'])
        self.assertEqual(native['figures'], replay.figure_observation(world, {'query': document_id, 'limit': 8})['figures'])
        self.assertEqual(world, state)

    def test_wanjialing_personnel_return_does_not_make_transmittal_date_a_count_date(self):
        from gentactix import historical_initial, history_replay as replay

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ07-wanjialing')
        old, new = (replay.pin(battle, version=version) for version in ('2.3.18', '2.3.19'))
        rosters = 'wjl-jacar-106-personnel-returns'
        memoir = 'wjl-xue-memoir-two-date-scopes'
        before, after = (row['initial']['definition'] for row in (old, new))
        for field in ('units', 'phases', 'coverage', 'event_order', 'archive_measurement_figures'):
            self.assertEqual(before[field], after[field], field)
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                               if e.get('archive_entry_id') not in {rosters, memoir}])
        prior, world = (replay.frame_pinned(row, 0) for row in (old, new))
        saved = copy.deepcopy(world)
        for state, date, role, found in (
            (prior, '1938-10-31', 'entry', False), (world, '1938-10-31', 'entry', True),
            (world, '1938-10-31', 'reported', False),
            *((world, date, 'reported', True) for date in ('1938-09-30', '1938-10-10', '1938-10-20')),
        ):
            query = {'query': date, 'date_role': role, 'limit': 8}
            identities = set()
            while query is not None:
                result = replay.document_observation(state, query)
                identities.update(entry['id'] for entry in result['documents'])
                query = result['next_args']
            self.assertEqual(rosters in identities, found, (date, role))
        for identity, days in ((rosters, ('1938-09-30', '1938-10-10', '1938-10-20')),
                               (memoir, ('1938-10-09', '1938-10-10'))):
            document, = replay.document_observation(world, {'query': identity})['documents']
            self.assertEqual([date['bounds'] for date in document['document_reported_dates']], [[d, d] for d in days])
            self.assertTrue(document['related_documents'])
            self.assertFalse(document.get('related_figures'))
            frame = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
            self.assertFalse(frame['event_binding_status']['live_deployment'])
            self.assertNotIn('source_operation', frame)
        reviews = [replay.parent_review_index(row, state['history_replay']['dataset_hash'])
                   for row, state in ((old, prior), (new, world))]
        self.assertEqual(reviews[0]['review_state_by_parent'], reviews[1]['review_state_by_parent'])
        note = reviews[1]['entries']['ww2.cn.army66']
        self.assertTrue(note['source_uncertain'])
        self.assertIn(memoir, {ref['archive_document_id'] for ref in note['supplementary_evidence']})
        self.assertEqual(world, saved)

    def test_xiangjiang_period_orders_distinguish_numbered_groups_from_regular_roster(self):
        from gentactix import historical_initial, history_replay as replay

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'LM01-xiangjiang')
        old, new = (replay.pin(battle, version=version) for version in ('1.7.4', '1.7.5'))
        docs = {
            'xj-nov25-zhu-organizational-order': ('1934-11-25', '不是行政直属'),
            'xj-dec1-zhu-command-scope': ('1934-12-01', '临时直接指挥'),
        }
        before, after = (edition['initial']['definition'] for edition in (old, new))
        allowed = {'version', 'archive_entries', 'archive_document_links', 'sources'}
        self.assertEqual({k: v for k, v in before.items() if k not in allowed},
                         {k: v for k, v in after.items() if k not in allowed})
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                               if e.get('archive_entry_id') not in docs])
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        prior, world = (replay.frame_pinned(edition, 0) for edition in (old, new))
        saved = copy.deepcopy(world)
        reviews = [replay.parent_review_index(edition, state['history_replay']['dataset_hash'])
                   for edition, state in ((old, prior), (new, world))]
        parent = 'lm.red.cmc'
        self.assertEqual(reviews[0]['review_state_by_parent'], reviews[1]['review_state_by_parent'])
        self.assertEqual(reviews[1]['review_state_by_parent'][parent], 'source_uncertain')
        old_refs, refs = (result['entries'][parent]['supplementary_evidence'] for result in reviews)
        self.assertEqual(old_refs, [ref for ref in refs if ref.get('external')])
        self.assertEqual(set(docs), {ref['archive_document_id'] for ref in refs if not ref.get('external')})
        for identity, (date, excerpt) in docs.items():
            with self.subTest(document=identity):
                query = {'query': identity, 'limit': 2}
                self.assertEqual(replay.document_observation(prior, query)['total'], 0)
                document, = replay.document_observation(world, query)['documents']
                self.assertEqual(new['pack']['events'][document['entry_number'] - 1]['date'], date)
                self.assertIn(excerpt, document['event'])
                self.assertTrue(document['related_documents'])
                self.assertFalse(document.get('document_reported_dates'))
                frame = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
                self.assertFalse(frame['event_binding_status']['live_deployment'])
                self.assertNotIn('source_operation', frame)
        self.assertEqual(world, saved)

    def test_pingxingguan_dated_logistics_tables_do_not_set_battle_roster(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '抗日战争-平型关伏击战-1937.09.25'
        old, new = (replay.pin(battle, version=v) for v in ('1.1.4', '1.1.5'))
        earlier, later = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'archive_measurement_figures'):
            self.assertEqual(earlier[key], later[key])
        dates = {'pingxingguan-jacar-logistics-aug29': '1937-08-29',
                 'pingxingguan-jacar-logistics-sep21': '1937-09-21'}
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [e for e in frames if e.get('archive_entry_id') not in dates])
        for identity, date in dates.items():
            cursor, = [i for i, frame in enumerate(frames) if frame.get('archive_entry_id') == identity]
            view = replay.preview_pinned(new, cursor)['replay']
            self.assertEqual(view['event']['date_label'], '日期未定')
            reported, = view['document_reported_dates']
            self.assertEqual(reported['bounds'], [date, date])
            self.assertFalse(view['event_binding_status']['live_deployment'])
            self.assertNotIn('historical_binding', view['event'])
        note = historical_reviews.parent_source_reviews(later)['ww2.jp.north_china']
        self.assertTrue(note['source_uncertain'])
        self.assertTrue(set(dates) <= {ref.get('archive_document_id') for ref in note['supplementary_evidence']})

    def test_chishui_crossing_order_preserves_telegrams_and_fixed_phase_frames(self):
        from gentactix import history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        old, new = (replay.pin(battle, version=v) for v in ('1.4.9', '1.4.11'))
        earlier, later = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'coverage', 'event_order'):
            self.assertEqual(earlier[key], later[key])
        identity = 'chishui-feb16-plan-change-telegram'
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [e for e in frames if e.get('archive_entry_id') != identity])
        cursor, = [i for i, frame in enumerate(frames) if frame.get('archive_entry_id') == identity]
        old_frame = replay.preview_pinned(old, 0)['replay']
        self.assertNotIn(identity, {ref['id'] for ref in old_frame.get('related_documents', ())})
        doc = replay.preview_pinned(new, cursor)['replay']
        self.assertEqual(doc['event']['date_label'], '1935-02-16 · 12:00')
        self.assertEqual(doc['event']['precision'], '钟点')
        self.assertIn('十六日十二时', doc['event']['event'])
        dated, = doc['document_reported_dates']
        self.assertEqual(dated['bounds'], ['1935-01-28', '1935-01-28'])
        self.assertFalse(doc['event_binding_status']['live_deployment'])
        self.assertNotIn('historical_binding', doc['event'])
        refs = replay._validate_pinned_references(new['pack'], new['initial'])
        pairs = audit.catalog_stage_boundary_rows(new, refs)
        ordered = [r for r in pairs if r['chronology_links']]
        self.assertEqual([(r['from']['phase_id'], r['to']['phase_id']) for r in ordered],
                         [('crossing_one', 'crossing_two'), ('crossing_two', 'crossing_three'),
                          ('crossing_three', 'crossing_four')])
        for before, after in ((r['from']['bound_entries'][0], r['to']['bound_entries'][0]) for r in ordered):
            prev = replay.preview_pinned(new, before['entry_number'] - 1)['replay']
            nxt = replay.preview_pinned(new, after['entry_number'] - 1)['replay']
            self.assertIn(('later', after['operation_id']), {(x['phase']['relation'], x['id'])
                          for x in prev['related_phase_events']})
            self.assertIn(('earlier', before['operation_id']), {(x['phase']['relation'], x['id'])
                          for x in nxt['related_phase_events']})
        self.assertTrue(all(r['carryover_status'] == 'not_established_by_archive' for r in ordered))

    def test_chishui_january_order_is_pinned_without_promoting_time_or_carryover(self):
        from gentactix import history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        old, new = (replay.pin(battle, version=v) for v in ('1.4.11', '1.4.12'))
        old_d, new_d = (p['initial']['definition'] for p in (old, new))
        skip = {'version', 'archive_phase_links', 'sources', 'phases'}
        self.assertEqual({k: v for k, v in old_d.items() if k not in skip},
                         {k: v for k, v in new_d.items() if k not in skip})
        ids = ('LM03-CS-tucheng-contact-Jan28', 'LM03-CS-crossing-one-Jan29')
        expected_sources = {'CS_STUDY_JAN28_29', 'CS_GZ_JAN28_29'}
        self.assertEqual(new_d['archive_phase_links'][:-1], old_d['archive_phase_links'])
        self.assertEqual(set(new_d['sources']) - set(old_d['sources']), expected_sources)
        self.assertEqual({**new_d['sources'], **old_d['sources']}, new_d['sources'])
        phases = copy.deepcopy(new_d['phases'])
        for phase in phases:
            for op in phase.get('operations', []):
                added = {x['source_id'] for x in op['evidence']} & expected_sources
                self.assertEqual(added, expected_sources if op['id'] in ids else set())
                op['evidence'] = [x for x in op['evidence'] if x['source_id'] not in expected_sources]
        self.assertEqual(phases, old_d['phases'])
        self.assertEqual([{**f, 'sources': [s for s in f['sources'] if s['id'] not in expected_sources]}
                          for f in new['pack']['events']], old['pack']['events'])
        for pin, count in ((old, 0), (new, 1)):
            refs = replay._validate_pinned_references(pin['pack'], pin['initial'])
            row, = [r for r in audit.catalog_stage_boundary_rows(pin, refs)
                    if (r['from']['phase_id'], r['to']['phase_id']) == ('tucheng_jan28', 'crossing_one')]
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
            self.assertEqual(len(row['chronology_links']), count)
            for index, (bound, other) in enumerate(zip(ids, ids[::-1])):
                cursor, = [i for i, frame in enumerate(pin['pack']['events']) if frame.get('event_key') == bound]
                preview = replay.preview_pinned(pin, cursor)['replay']
                self.assertEqual(preview['event']['precision'], '日')
                linked = [r for r in preview.get('related_phase_events', []) if r['id'] == other]
                self.assertEqual(len(linked), count)
                if linked:
                    self.assertEqual(linked[0]['phase']['relation'], ('later', 'earlier')[index])
                    self.assertEqual({s['id'] for s in linked[0]['sources']}, expected_sources)

    def test_jialing_langzhong_and_jianmen_order_does_not_merge_their_scope(self):
        from gentactix import historical_initial, history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id']=='LM10-jialing')
        old, new = (replay.pin(battle, version=version) for version in ('1.3.5', '1.3.6'))
        before, after = (p['initial']['definition'] for p in (old,new))
        ignored = {'version', 'archive_phase_links'}
        self.assertEqual({k:v for k,v in before.items() if k not in ignored},
                         {k:v for k,v in after.items() if k not in ignored})
        self.assertEqual(new['pack'], old['pack'])
        self.assertEqual(after['archive_phase_links'][:-1], before['archive_phase_links'])
        addresses = ('LM10-JIALING-langzhong-0331','LM10-JIALING-jianmen-0402-dawn')
        for pin, count in ((old,0), (new,1)):
            refs = replay._validate_pinned_references(pin['pack'], pin['initial'])
            rows = audit.catalog_stage_boundary_rows(pin, refs)
            target, = [row for row in rows if row['from']['phase_id']=='jianxikou_langzhong']
            self.assertEqual(target['to']['phase_id'], 'jianmen_apr2')
            self.assertEqual(target['carryover_status'], 'not_established_by_archive')
            self.assertEqual(len(target['chronology_links']), count)
            for i, identity in enumerate(addresses):
                cursor, = [i for i,e in enumerate(pin['pack']['events']) if e.get('event_key')==identity]
                view = replay.preview_pinned(pin,cursor)['replay']
                edges = [row for row in view.get('related_phase_events',[]) if row['id']==addresses[1-i]]
                self.assertEqual(len(edges), count)
                if edges:
                    self.assertEqual(edges[0]['phase']['relation'], ('later','earlier')[i])
                    self.assertEqual([s['id'] for s in edges[0]['sources']], ['JL_PEOPLE2025'])
                    self.assertIn('两地不能互代',edges[0]['note'])
            parallel = [row for row in rows if row['from']['phase_id'] in ('tazishan_opening','yuankou_opening')]
            self.assertEqual(len(parallel), 2)
            self.assertTrue(all(not r['chronology_links'] for r in parallel))

    def test_xuzhou_city_and_lanling_archives_keep_distinct_historical_scope(self):
        from gentactix import historical_initial, history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id']=='AJ04-xuzhou')
        earlier, later = (replay.pin(battle, version=v) for v in ('1.3.6','1.3.7'))
        identity = 'XZ_SD_MEMORIAL_MAR_APR'
        endpoints = ('AJ04-XUZHOU-taierzhuang-opening-Mar24-28','XZ-Lanling-Apr01')
        new = copy.deepcopy(later['initial']['definition'])
        old = earlier['initial']['definition']
        new['version'] = old['version']
        new.pop('archive_phase_links')
        new['sources'].pop(identity)
        for stage in new['phases']:
            for op in stage.get('operations', []):
                added = [r for r in op['evidence'] if r['source_id'] == identity]
                self.assertEqual(len(added), int(op['id'] in endpoints))
                op['evidence'] = [r for r in op['evidence'] if r['source_id'] != identity]
        self.assertEqual(new, old)
        self.assertEqual([{**e,'sources':[r for r in e['sources'] if r['id'] != identity]}
                          for e in later['pack']['events']], earlier['pack']['events'])
        for archive, expected in ((earlier,0),(later,1)):
            refs = replay._validate_pinned_references(archive['pack'],archive['initial'])
            rows = audit.catalog_stage_boundary_rows(archive,refs)
            pair, = [r for r in rows if r['from']['phase_id']=='taierzhuang_opening']
            self.assertEqual(pair['to']['phase_id'],'taierzhuang')
            self.assertEqual(pair['carryover_status'],'not_established_by_archive')
            self.assertEqual(len(pair['chronology_links']),expected)
            for i,key in enumerate(endpoints):
                cursor, = [n for n,e in enumerate(archive['pack']['events']) if e.get('event_key')==key]
                view=replay.preview_pinned(archive,cursor)['replay']
                edges=[e for e in view.get('related_phase_events',[]) if e['id']==endpoints[1-i]]
                self.assertEqual(len(edges),expected)
                if edges:
                    self.assertEqual(edges[0]['phase']['relation'],('later','earlier')[i])
                    self.assertEqual([x['id'] for x in edges[0]['sources']],[identity])
                    self.assertIn('不是城内守军接替',edges[0]['note'])

    def test_first_campaign_dates_keep_unsan_clock_accounts_separate(self):
        from gentactix import historical_initial, history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id']=='KW01-first')
        old, new = (replay.pin(battle, version=v) for v in ('1.2.5','1.2.6'))
        ids=('KW01-LSD-contact-Oct25-1020','KW01-UNSAN-ground-attack-Nov1-1700')
        source='KW1_EVENT_CHRONICLE'
        before=old['initial']['definition']
        after=copy.deepcopy(new['initial']['definition'])
        after['version']=before['version']
        after.pop('archive_phase_links')
        after['sources'].pop(source)
        for phase in after['phases']:
            for op in phase.get('operations',[]):
                if op['id'] in ids:
                    op['evidence']=[r for r in op['evidence'] if r['source_id']!=source]
                if op['id']==ids[1]:
                    variant,=op.pop('date_variants')
                    self.assertEqual(variant['label'],'1950-11-01 16时')
                    self.assertEqual(variant['evidence'][0]['source_id'],'KW1_OOB')
        self.assertEqual(after,before)
        self.assertEqual([{**row,'sources':[s for s in row['sources'] if s['id']!=source]}
                          for row in new['pack']['events']],old['pack']['events'])
        for archive,count in ((old,0),(new,1)):
            refs=replay._validate_pinned_references(archive['pack'],archive['initial'])
            pair,=[r for r in audit.catalog_stage_boundary_rows(archive,refs)
                   if (r['from']['phase_id'],r['to']['phase_id'])==('liangshuidong_opening','unsan_evening')]
            self.assertEqual(pair['carryover_status'],'not_established_by_archive')
            self.assertEqual(len(pair['chronology_links']),count)
            for i,bound in enumerate(ids):
                cursor,=[n for n,e in enumerate(archive['pack']['events']) if e.get('event_key')==bound]
                view=replay.preview_pinned(archive,cursor)['replay']
                self.assertEqual(sum(p['id']==ids[1-i] for p in view.get('related_phase_events',[])), count)
                if i==1:
                    self.assertIn('17',view['event']['date_label'])
                    variants=view['source_operation'].get('date_variants',[])
                    self.assertEqual(len(variants),count)
                    if variants: self.assertEqual(variants[0]['label'],'1950-11-01 16时')

    def test_fifth_campaign_separates_snow_iron_sequence_from_handover(self):
        from gentactix import historical_initial, history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id']=='KW05-fifth')
        old, new = (replay.pin(battle, version=v) for v in ('2.3.10','2.3.11'))
        ids=('KW05-Imjin-Hill235-Apr25','KW05-Iron-deployment-May30')
        source='KW5_IRON_CPC2025'
        before=old['initial']['definition']
        after=copy.deepcopy(new['initial']['definition'])
        after['version']=before['version']
        after.pop('archive_phase_links')
        for phase in after['phases']:
            for op in phase.get('operations',[]):
                if op['id'] in ids:
                    op['evidence']=[r for r in op['evidence'] if r['source_id']!=source]
        self.assertEqual(after,before)
        self.assertEqual([{**e,'sources':[r for r in e['sources'] if r['id']!=source]}
                          if e.get('event_key') in ids else e for e in new['pack']['events']],old['pack']['events'])
        for archive,count in ((old,0),(new,1)):
            refs=replay._validate_pinned_references(archive['pack'],archive['initial'])
            pair,=[r for r in audit.catalog_stage_boundary_rows(archive,refs)
                   if (r['from']['phase_id'],r['to']['phase_id'])==('gloster_final_morning','iron_blockade')]
            self.assertEqual(pair['carryover_status'],'not_established_by_archive')
            self.assertEqual(len(pair['chronology_links']),count)
            for i,bound in enumerate(ids):
                cursor,=[n for n,e in enumerate(archive['pack']['events']) if e.get('event_key')==bound]
                view=replay.preview_pinned(archive,cursor)['replay']
                edges=[p for p in view.get('related_phase_events',[]) if p['id']==ids[1-i]]
                self.assertEqual(len(edges), count)
                if edges:
                    self.assertEqual([s['id'] for s in edges[0]['sources']],[source])
                    self.assertIn('两个截面',edges[0]['note'])
            order,=[e for e in archive['pack']['events'] if e.get('event_key')=='KW05-Iron-order-May28-17']
            self.assertEqual(order,next(e for e in old['pack']['events'] if e.get('event_key')==order['event_key']))

    def test_wanjialing_october_8_9_published_order_is_archive_only(self):
        from gentactix import history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('2.3.23', '2.3.24'))
        old_d, new_d = (p['initial']['definition'] for p in (old, new))
        excluded = {'version', 'archive_phase_links'}
        self.assertEqual({k: v for k, v in old_d.items() if k not in excluded},
                         {k: v for k, v in new_d.items() if k not in excluded})
        self.assertEqual(old['pack'], new['pack'])
        edges = [audit.catalog_chronology_rows(p, replay._validate_pinned_references(
            p['pack'], p['initial'])) for p in (old, new)]
        self.assertTrue(all(edge in edges[1] for edge in edges[0]))
        added, = [edge for edge in edges[1] if edge not in edges[0]]
        before, after = 'WJL-Oct8-japanese-situation', 'WJL-Oct9-orders'
        self.assertEqual((added['from']['operation_id'], added['to']['operation_id']), (before, after))
        self.assertEqual(added['catalog_relation'], 'neighbor_forward')
        self.assertEqual(added['carryover_status'], 'not_established_by_archive')
        source, = added['sources']
        self.assertEqual(source['id'], 'WJL_GUO')
        self.assertIn('第119页', source['locator'])
        self.assertIn('第120页', source['locator'])
        for endpoint, relation, other in (('from', 'later', after), ('to', 'earlier', before)):
            cursor = added[endpoint]['entry_number'] - 1
            prior = replay.preview_pinned(old, cursor)['replay']
            current = replay.preview_pinned(new, cursor)['replay']
            self.assertEqual(prior['event'], current['event'])
            self.assertNotIn(other, {row['id'] for row in prior.get('related_phase_events', ())})
            link, = [row for row in current['related_phase_events'] if row['id'] == other]
            self.assertEqual(link['phase']['relation'], relation)
            self.assertIn('不证明', link['note'])

    def test_wanjialing_october_2_local_note_is_not_the_second_day_order(self):
        from gentactix import history_replay as replay
        from tools.qa import history_window_boundary_audit as audit

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('2.3.25', '2.3.26'))
        before, after = (pin['initial']['definition'] for pin in (old, new))
        fields = {'version', 'archive_entries', 'archive_document_reported_dates', 'archive_context_links', 'archive_phase_links'}
        self.assertEqual({k: v for k, v in before.items() if k not in fields},
                         {k: v for k, v in after.items() if k not in fields})
        identity = 'wjl-wu1940-div90-oct2-local-reading'
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events'] if e.get('archive_entry_id') != identity])
        indices = {e.get('event_key') or e.get('archive_entry_id'): i for i, e in enumerate(new['pack']['events'])}
        page = replay.preview_pinned(new, indices[identity])['replay']
        self.assertIsNone(page['event']['date'])
        self.assertNotIn('historical_binding', page['event'])
        self.assertFalse(page['event_binding_status']['live_deployment'])
        reported, = page['document_reported_dates']
        self.assertEqual(reported['bounds'], ['1938-10-02'] * 2)
        keys = ('WJL-WU1940-Oct1-control', 'WJL-Oct2-east-order', 'WJL-Oct2-west-order', 'WJL-WU1940-Oct3-attack')
        for key in keys:
            view = replay.preview_pinned(new, indices[key])['replay']
            note, = [r for r in view['related_documents'] if r['id'] == identity]
            self.assertEqual(note['cursor'], indices[identity])
        refs = replay._validate_pinned_references(new['pack'], new['initial'])
        pair, = [r for r in audit.catalog_chronology_rows(new, refs)
                 if r['from']['operation_id'] == keys[0] and r['to']['operation_id'] == keys[-1]]
        self.assertEqual(pair['catalog_relation'], 'non_neighbor')
        self.assertEqual(pair['carryover_status'], 'not_established_by_archive')
        neighbors = [r for r in audit.catalog_stage_boundary_rows(new, refs)
                     if 'oct2_encirclement' in (r['from']['phase_id'], r['to']['phase_id'])]
        self.assertEqual(len(neighbors), 2)
        self.assertTrue(all(not row['chronology_links'] for row in neighbors))

    def test_koyangdae_un_report_does_not_move_first_night_or_supply_roster(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31'
        old, new = (replay.pin(battle, version=v) for v in ('1.2.7', '1.2.8'))
        old_d, new_d = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'coverage', 'event_order', 'archive_figures'):
            self.assertEqual(old_d[key], new_d[key])
        un, case = 'kw7-kelly-un-s2897', 'kw7-kelly-dpaa-sep24-case'
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [e for e in frames if e.get('archive_entry_id') not in {un, case}])
        event_index, = [i for i, e in enumerate(frames) if e.get('event_key') == 'KW07-KOYANGDAE-assault-Sep18-2005']
        event = replay.preview_pinned(new, event_index)['replay']
        self.assertEqual(event['event']['date_label'], '1952-09-18 20时05分至23时55分')
        self.assertIn((un, 'comparison'), {(a['id'], a.get('relation')) for a in event['related_documents']})
        for identity, ranges in ((un, [['1952-09-16','1952-09-30'], ['1952-09-17','1952-09-18']]),
                                 (case, [['1952-09-19','1952-09-19'], ['1952-09-24','1952-09-24']])):
            index, = [i for i, e in enumerate(frames) if e.get('archive_entry_id') == identity]
            view = replay.preview_pinned(new, index)['replay']
            self.assertEqual([d['bounds'] for d in view['document_reported_dates']], ranges)
            self.assertFalse(view['event_binding_status']['live_deployment'])
            self.assertNotIn('historical_binding', view['event'])
        reviews = historical_reviews.parent_source_reviews(new_d)
        for parent in ('kw.cn.regiment348', 'kw.us.division3'):
            self.assertTrue(reviews[parent]['source_uncertain'])

    def test_wanjialing_army66_body_page_does_not_complete_october7_roster(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('2.3.22', '2.3.23'))
        old_d, new_d = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'coverage', 'event_order', 'archive_measurement_figures'):
            self.assertEqual(old_d[key], new_d[key])
        doc_id = 'wjl-army66-report-own-side-summary-reading'
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events'] if e.get('archive_entry_id') != doc_id])
        cursor, = [i for i, e in enumerate(new['pack']['events']) if e.get('archive_entry_id') == doc_id]
        record = replay.preview_pinned(new, cursor)['replay']
        self.assertIn('第159师和第160师', record['event']['event'])
        self.assertEqual(record['event']['date_label'], '日期未定')
        dated, = record['document_reported_dates']
        self.assertEqual(dated['bounds'], ['1938-10-07', '1938-10-12'])
        self.assertIn('不是单日出勤', dated['scope'])
        self.assertFalse(record['event_binding_status']['live_deployment'])
        self.assertNotIn('historical_binding', record['event'])
        self.assertTrue({'wjl-army66-oct7-12-report', 'wjl-army66-designation-reading'} <=
                        {link['id'] for link in record['related_documents']})
        for parent in ('ww2.cn.army66', 'ww2.cn.division161'):
            review = historical_reviews.parent_source_reviews(new_d)[parent]
            self.assertTrue(review['source_uncertain'])
            self.assertIn(doc_id, {r.get('archive_document_id') for r in review['supplementary_evidence']})

    def test_wanjialing_new_divisions_published_plan_does_not_resolve_administrative_roster(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('2.3.21', '2.3.22'))
        older, newer = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'coverage', 'event_order', 'archive_measurement_figures'):
            self.assertEqual(older[key], newer[key])
        identity = 'wjl-wu1940-new13-new15-oct5-plan'
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [e for e in frames if e.get('archive_entry_id') != identity])
        cursor, = [i for i, e in enumerate(frames) if e.get('archive_entry_id') == identity]
        view = replay.preview_pinned(new, cursor)['replay']
        self.assertIn('新十三師（附新十五師一旅）', view['event']['event'])
        self.assertEqual(view['event']['date_label'], '日期未定')
        dated, = view['document_reported_dates']
        self.assertEqual((dated['kind'], dated['bounds']), ('planned', ['1938-10-05', '1938-10-05']))
        self.assertFalse(view['event_binding_status']['live_deployment'])
        self.assertNotIn('historical_binding', view['event'])
        self.assertEqual({r['id'] for r in view['related_documents']},
                         {'wjl-third30-formation-roster-reading', 'wjl-new13-new15-later-reorganization-reading'})
        for parent in ('ww2.cn.army72', 'ww2.cn.army78'):
            review = historical_reviews.parent_source_reviews(newer)[parent]
            self.assertTrue(review['source_uncertain'])
            self.assertIn(identity, {r.get('archive_document_id') for r in review['supplementary_evidence']})

    def test_pingxingguan_company_number_variants_preserve_each_document_scope(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '抗日战争-平型关伏击战-1937.09.25'
        old, new = (replay.pin(battle, version=v) for v in ('1.1.5', '1.1.6'))
        earlier, later = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'coverage', 'event_order', 'archive_measurement_figures'):
            self.assertEqual(earlier[key], later[key])
        docs = {
            'pingxingguan-jacar-logistics-sep27-note': (['1937-09-27', '1937-09-27'], '不将栏目日期当成战死发生日'),
            'pingxingguan-jacar-logistics-sep22-28-summary': (['1937-09-22', '1937-09-28'], '第八十二、第八十七'),
        }
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [e for e in frames if e.get('archive_entry_id') not in docs])
        for identity, (bounds, text) in docs.items():
            with self.subTest(document=identity):
                cursor, = [i for i, frame in enumerate(frames) if frame.get('archive_entry_id') == identity]
                view = replay.preview_pinned(new, cursor)['replay']
                self.assertIn(text, view['event']['event'])
                self.assertEqual(view['event']['date_label'], '日期未定')
                reported, = view['document_reported_dates']
                self.assertEqual(reported['bounds'], bounds)
                self.assertFalse(view['event_binding_status']['live_deployment'])
                self.assertNotIn('historical_binding', view['event'])
        note = historical_reviews.parent_source_reviews(later)['ww2.jp.north_china']
        self.assertTrue(note['source_uncertain'])
        self.assertTrue(set(docs) <= {r.get('archive_document_id') for r in note['supplementary_evidence']})
        world = replay.frame_pinned(new, 0)
        older, = replay.document_observation(world, {'query': 'pingxingguan-jacar-logistics-sep21', 'limit': 1})['documents']
        self.assertIn('第二、第三十四', older['event'])
        self.assertIn('第八十七', older['event'])
        self.assertEqual(set(docs) & {r['id'] for r in older['related_documents']},
                         {'pingxingguan-jacar-logistics-sep22-28-summary'})

    def test_pingxingguan_later_logistics_return_does_not_backdate_membership(self):
        from gentactix import historical_initial, history_replay as replay

        battle = '抗日战争-平型关伏击战-1937.09.25'
        old, new = (replay.pin(battle, version=edition) for edition in ('1.1.3', '1.1.4'))
        for field in ('units', 'phases', 'coverage', 'event_order', 'archive_measurement_figures'):
            self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field], field)
        docs = {
            'pingxingguan-shinjo-report-identity': ('1937-09-25', '成文日期是论文作者推定'),
            'pingxingguan-october-logistics-return': ('1937-10-10', '不倒填9月25日'),
            'pingxingguan-21-regimental-press-scope': ('1937-09-25', '刊日与所报道日期不同'),
        }
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                               if e.get('archive_entry_id') not in docs])
        parent = 'ww2.jp.north_china'
        prior, world = (replay.frame_pinned(snapshot, 0) for snapshot in (old, new))
        saved = copy.deepcopy(world)
        old_reviews, reviews = (replay.parent_review_index(edition, state['history_replay']['dataset_hash'])
                                for edition, state in ((old, prior), (new, world)))
        self.assertEqual(old_reviews['review_state_by_parent'], reviews['review_state_by_parent'])
        self.assertEqual(reviews['review_state_by_parent'][parent], 'source_uncertain')
        self.assertEqual({note['archive_document_id'] for note in
                          reviews['entries'][parent]['supplementary_evidence'] if 'archive_document_id' in note},
                         set(docs))
        for identity, (day, text) in docs.items():
            with self.subTest(document=identity):
                query = {'query': identity, 'limit': 1}
                self.assertEqual(replay.document_observation(prior, query)['total'], 0)
                document, = replay.document_observation(world, query)['documents']
                date, = document['document_reported_dates']
                self.assertEqual(date['bounds'], [day, day])
                self.assertIn(text, document['event'])
                frame = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
                self.assertFalse(frame['event_binding_status']['live_deployment'])
                self.assertNotIn('source_operation', frame)
                self.assertTrue(document['related_documents'])
        self.assertEqual(world, saved)

    def test_jizhong_sakamoto_plan_and_staff_register_do_not_resolve_parent(self):
        from gentactix import historical_initial, history_replay as replay

        battle = '抗日战争-冀中五一反扫荡-1942.05.01至1942.06.20'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.3', '1.1.4'))
        before, after = (entry['initial']['definition'] for entry in (old, new))
        for field in ('units', 'phases', 'coverage', 'event_order', 'archive_figures'):
            self.assertEqual(before[field], after[field], field)
        cases = {
            'jizhong-sakamoto-plan-reading': ('planned', None, '第二十六师团'),
            'jizhong-sakamoto-first-period-reading': ('reported', ['1942-05-01', '1942-05-03'], '不据中译括注'),
            'jizhong-sakamoto-third-period-staff': ('reported', ['1942-05-16', '1942-06-10'], '不是配属有效期'),
        }
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        self.assertEqual(old['pack']['events'], [event for event in new['pack']['events']
                                               if event.get('archive_entry_id') not in cases])
        old_world, world = (replay.frame_pinned(edition, 0) for edition in (old, new))
        snapshot = copy.deepcopy(world)
        parent = 'ww2.jp.division26'
        old_notes, notes = (replay.parent_review_index(edition, state['history_replay']['dataset_hash'])
                            for edition, state in ((old, old_world), (new, world)))
        self.assertEqual(old_notes['review_state_by_parent'], notes['review_state_by_parent'])
        self.assertEqual(notes['review_state_by_parent'][parent], 'source_uncertain')
        self.assertTrue(historical_initial.direct_children_coverage(after['units'])[parent]
                        ['unlisted_membership_unknown'])
        self.assertEqual({row['archive_document_id'] for row in notes['entries'][parent]['supplementary_evidence']},
                         set(cases))
        for identity, (kind, bounds, note) in cases.items():
            with self.subTest(document=identity):
                query = {'query': identity, 'limit': 1}
                self.assertEqual(replay.document_observation(old_world, query)['total'], 0)
                document, = replay.document_observation(world, query)['documents']
                date_note, = document['document_reported_dates']
                self.assertEqual((date_note['kind'], date_note['bounds']), (kind, bounds))
                frame = replay.preview_pinned(new, document['entry_number'] - 1)['replay']
                self.assertIn(note, document['event'])
                self.assertFalse(frame['event_binding_status']['live_deployment'])
                self.assertNotIn('source_operation', frame)
                self.assertGreaterEqual(len(document['related_documents']), 1)
        self.assertEqual(world, snapshot)

    def test_wanjialing_roster_comparison_does_not_backdate_reorganization(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        earlier, edition = (replay.pin(battle, version=version) for version in ('2.3.8', '2.3.9'))
        original, current = (entry['initial']['definition'] for entry in (earlier, edition))
        for key in ('units', 'phases', 'archive_phase_links', 'archive_measurement_figures'):
            self.assertEqual(original[key], current[key], key)
        initial = replay.frame_pinned(edition, 0)
        old = replay.frame_pinned(earlier, 0)
        saved = copy.deepcopy(initial)
        digest = initial['history_replay']['dataset_hash']
        reviews = replay.parent_review_index(edition, digest)['entries']
        checks = {
            'wjl-third30-formation-roster-reading': ('ww2.cn.army72', None, '1938年5月'),
            'wjl-new13-new15-later-reorganization-reading': ('ww2.cn.army78', None, '1939年初'),
            'wjl-army66-designation-reading': ('ww2.cn.army66', ['1938-10-07', '1938-10-07'], '未有凭证'),
        }
        self.assertEqual(earlier['pack']['events'], [
            event for event in edition['pack']['events'] if event.get('archive_entry_id') not in checks])
        for document_id, (parent, bounds, scope) in checks.items():
            with self.subTest(document_id=document_id):
                args = {'kind': 'documents', 'query': document_id, 'phase_id': 'campaign_reference'}
                self.assertEqual(replay.document_observation(old, args)['total'], 0)
                document, = replay.document_observation(initial, args)['documents']
                self.assertEqual(document['id'], document_id)
                dated, = document['document_reported_dates']
                self.assertEqual(dated['bounds'], bounds)
                self.assertIn(scope, dated['scope'])
                self.assertEqual(document['phase_ids'], ['campaign_reference'])
                self.assertNotIn('document_archive_phases', document)
                self.assertEqual(document['document_reference_phases'][0]['phase_id'], 'campaign_reference')
                preview = replay.preview_pinned(edition, document['entry_number'] - 1)['replay']
                self.assertNotIn('source_operation', preview)
                self.assertFalse(preview['event_binding_status']['live_deployment'])
                self.assertTrue(reviews[parent]['source_uncertain'])
                self.assertIn(document_id, [source.get('archive_document_id')
                                           for source in reviews[parent]['supplementary_evidence']])
        notes = []
        for pinned in (earlier, edition):
            for cursor, event in enumerate(pinned['pack']['events']):
                if event.get('event_key') != 'WJL-Oct10-66':
                    continue
                operation = replay.preview_pinned(pinned, cursor)['replay']['source_operation']
                result = replay.phase_date_review_context(pinned['pack'], pinned['initial'], operation)
                notes.append(result['phase_date_review'])
        self.assertEqual(len(notes), 2)
        self.assertEqual(notes[0], notes[1])
        self.assertEqual(initial, saved)

    def test_wuhan_roster_chart_is_a_local_readonly_reference_in_both_archives(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        cases = (
            ('抗日战争-武汉会战-1938.06至1938.10', '1.6.14', '1.6.15', 'wh-wuhan-roster-chart-table3'),
            ('抗日战争-万家岭战役-1938.09下旬至1938.10', '2.3.9', '2.3.10', 'wjl-wuhan-roster-chart-table3'),
        )
        for battle, prior, version, document_id in cases:
            with self.subTest(battle=battle):
                old, new = (replay.pin(battle, version=v) for v in (prior, version))
                a, b = (edition['initial']['definition'] for edition in (old, new))
                self.assertEqual(a['units'], b['units'])
                self.assertEqual(a['phases'], b['phases'])
                events = new['pack']['events']
                self.assertEqual(old['pack']['events'], [e for e in events if e.get('archive_entry_id') != document_id])
                self.assertEqual(old['pack']['figures'], new['pack']['figures'])
                old_frame, world = (replay.frame_pinned(edition, 0) for edition in (old, new))
                self.assertEqual(replay.document_observation(old_frame, {'query': document_id})['total'], 0)
                session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world}
                saved = copy.deepcopy(session)
                reply = _native_tool_dispatch({'session': session}, {
                    'tool': 'retrieve_history', 'args': {'kind': 'documents', 'query': document_id},
                })
                self.assertTrue(reply['ok'] and reply['readonly'])
                hit, = reply['documents']
                self.assertEqual(hit['id'], document_id)
                dated, = hit['document_reported_dates']
                self.assertIsNone(dated['bounds'])
                self.assertIn('起始日未载', dated['scope'])
                self.assertFalse(dated['sources'][0]['original_archive_examined'])
                event = replay.preview_pinned(new, hit['entry_number'] - 1)['replay']
                self.assertNotIn('source_operation', event)
                self.assertFalse(event['event_binding_status']['live_deployment'])
                self.assertFalse(event['event_binding_status']['live_losses'])
                notes = replay.parent_review_index(new, reply['dataset_hash'])['entries']
                for parent in ('ww2.cn.army66', 'ww2.cn.army72', 'ww2.cn.army78'):
                    self.assertIn(document_id, [s.get('archive_document_id')
                                              for s in notes[parent]['supplementary_evidence']])
                self.assertEqual(saved, session)

    def test_same_page_context_preserves_each_source_identity_and_date(self):
        from gentactix import historical_initial, history_replay

        cases = (
            ('红军长征-四渡赤水-1935.01.19至1935.03.22', '1.4.5', '1.4.6', '1935-02-05',
             'zhaxi-resolution-adoption-account', '1935-02-08', ['LM_YN_ZHAXI', 'LM_YN_ZHAXI']),
            ('抗日战争-湘西会战-1945.04.09至1945.06.07', '1.1.3', '1.1.4', '1945-06-07',
             'xiangxi-june7-commendation', '1945-06-07', ['A32', 'AJ18_SAAC_JUNE7']),
        )
        for battle, older, newer, from_date, document, to_date, ids in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version=older)
                new = history_replay.pin(battle, version=newer)
                self.assertEqual(new['pack'], old['pack'])
                for key in ('units', 'phases'):
                    self.assertEqual(new['initial']['definition'][key], old['initial']['definition'][key])
                cursor = next(i for i, event in enumerate(new['pack']['events'])
                              if not event.get('archive_entry_id') and event['date_label'].startswith(from_date))
                self.assertNotIn('related_documents', history_replay.preview_pinned(old, cursor)['replay'])
                world = history_replay.frame_pinned(new, cursor)
                frame = world['history_replay']
                link, = frame['related_documents']
                self.assertEqual(link['id'], document)
                self.assertTrue(link['date_label'].startswith(to_date))
                self.assertEqual([source['id'] for source in link['sources']], ids)
                self.assertEqual(len({source['url'] for source in link['sources']}), 1)
                self.assertEqual(len({source['locator'] for source in link['sources']}), 2)
                self.assertFalse(frame['event_binding_status']['live_deployment'])
                hit, = history_replay.document_observation(world, {'query': document})['documents']
                self.assertEqual([r['cursor'] for r in hit['related_context'] if r['cursor'] == cursor], [cursor])

                comparison = copy.deepcopy(new['initial']['definition'])
                digest = history_replay._digest(new['pack']['events'][cursor])
                reference = next(row for row in comparison['archive_context_links']
                                 if row['event_digest'] == digest and row['document_id'] == document)
                reference.update(relation='comparison', document_source_id=reference.get('document_source_id', ids[1]))
                historical_initial.validate_definition(comparison)
                with self.assertRaisesRegex(ValueError, '不同出处对读须使用两个出处地址'):
                    history_replay._author_pack(battle, {**new['initial'], 'definition': comparison})

                if ids[0] != ids[1]:
                    definition = copy.deepcopy(new['initial']['definition'])
                    definition['archive_context_links'][0]['source_id'] = 'A31'
                    historical_initial.validate_definition(definition)
                    with self.assertRaisesRegex(ValueError, '同一出处地址'):
                        history_replay._author_pack(battle, {**new['initial'], 'definition': definition})

    def test_document_places_are_searchable_without_creating_unit_coordinates(self):
        from gentactix import history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        old = history_replay.pin(battle, version='1.6.3')
        archive = history_replay.pin(battle, version='1.6.4')
        self.assertEqual(old['pack'], archive['pack'])
        cursor = next(i for i, event in enumerate(archive['pack']['events'])
                      if event.get('archive_entry_id') == 'tokyo-bay-instrument')
        old_frame = history_replay.preview_pinned(old, cursor)['replay']
        self.assertNotIn('document_places', old_frame)
        frame = history_replay.preview_pinned(archive, cursor)['replay']
        self.assertEqual([place['name'] for place in frame['document_places']], ['东京湾', '美国军舰密苏里号'])
        status = frame['event_binding_status']
        self.assertEqual(status['geography_reference'], 'named_reference')
        self.assertEqual(status['catalog_anchor_references'], [])
        self.assertFalse(status['live_deployment'])
        self.assertNotIn('source_operation', frame)
        world = history_replay.frame_pinned(archive, cursor)
        self.assertEqual(history_replay.observation(world)['document_places'], frame['document_places'])
        saved = copy.deepcopy(world)
        for lookup, field in ((history_replay.document_observation, 'documents'),
                              (history_replay.event_observation, 'events')):
            result, = lookup(world, {'query': '盟国投降书的签署会场'})[field]
            self.assertEqual(result['document_places'], frame['document_places'])
            for place in result['document_places']:
                self.assertEqual(set(place), {'name', 'scope', 'sources'})
                self.assertTrue(all(ref.get('locator') and ref.get('url') for ref in place['sources']))
        self.assertEqual(world, saved)

    def test_named_document_organizations_remain_separate_from_rosters(self):
        from gentactix import historical_initial as hi, history_replay as replay

        cases = {
            'AJ06-wuhan': ('1.6.4', '1.6.5', {'wh-refugee-zone-proposal-aug01': 2,
                        'wh-office-transfer-notice-oct20': 2, 'wh-hankou-civil-report-oct25': 1}),
            'AJ20-reception': ('1.6.6', '1.6.7', {'zhijiang-consultation': 2,
                                                   'shanghai-civil-committee-filing-0919': 1}),
            'KW09-summer1953': ('1.4.6', '1.4.7', {'armistice-signing': 2}),
        }
        names = {row['profile_id']: row['battle'] for row in hi.catalog()}
        for profile, (previous, version, documents) in cases.items():
            with self.subTest(profile=profile):
                old = replay.pin(names[profile], version=previous)
                new = replay.pin(names[profile], version=version)
                self.assertEqual(old['pack'], new['pack'])
                for field in ('units', 'phases'):
                    self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])
                checked = set()
                for cursor, event in enumerate(new['pack']['events']):
                    identity = event.get('archive_entry_id')
                    if identity not in documents:
                        continue
                    checked.add(identity)
                    previous_frame = replay.preview_pinned(old, cursor)['replay']
                    self.assertTrue(all('unit_mentions' not in place for place in previous_frame['document_places']))
                    current = replay.preview_pinned(new, cursor)['replay']
                    self.assertEqual(current['event'], event)
                    self.assertFalse(current['event_binding_status']['live_deployment'])
                    mentions = [row for place in current['document_places'] for row in place.get('unit_mentions', [])]
                    self.assertEqual(len(mentions), documents[identity])
                    self.assertTrue(all(row['kind'] == 'organization' and 'roster_unit_id' not in row for row in mentions))
                    self.assertTrue(all(source['locator'] and source['url'] for row in mentions for source in row['sources']))
                    world = replay.frame_pinned(new, cursor)
                    result = replay.document_observation(world, {'query': mentions[0]['name']})
                    self.assertIn(identity, {row['id'] for row in result['documents']})
                self.assertEqual(checked, set(documents))
                invalid = copy.deepcopy(new['initial']['definition'])
                first = invalid['archive_document_places'][next(iter(documents))][0]['unit_mentions'][0]
                first['roster_unit_id'] = invalid['units'][0]['id']
                with self.assertRaisesRegex(ValueError, '机构不得绑定'):
                    hi.validate_definition(invalid)

    def test_telegram_images_add_page_evidence_without_converting_document_dates(self):
        from gentactix import historical_initial, history_replay as replay

        battles = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        for profile, before, after, documents in (
            ('AJ05-taierzhuang', '1.1.3', '1.1.4', {
                'tez-march27-telegram': ('1938-03-27', '廿七日廿四時', '临沂方向'),
                'tez-march31-telegram': ('1938-03-31', '4月1日到件', '铜山'),
            }),
            ('AJ04-xuzhou', '1.3.4', '1.3.5', {
                'xz-mar31-31st-division-telegram': ('1938-03-31', '4月1日到件', '铜山'),
            }),
        ):
            with self.subTest(profile=profile):
                old, new = (replay.pin(battles[profile], version=v) for v in (before, after))
                self.assertEqual(old['initial']['definition']['units'], new['initial']['definition']['units'])
                self.assertEqual(old['initial']['definition']['phases'], new['initial']['definition']['phases'])
                self.assertEqual(len(old['pack']['events']), len(new['pack']['events']))
                for identity, (date, text, place_name) in documents.items():
                    matches = [i for i, event in enumerate(new['pack']['events'])
                               if event.get('archive_entry_id') == identity]
                    self.assertEqual(len(matches), 1)
                    cursor = matches[0]
                    prior = replay.preview_pinned(old, cursor)['replay']
                    preview = replay.preview_pinned(new, cursor)['replay']
                    self.assertEqual(prior['event']['archive_entry_id'], identity)
                    self.assertFalse(any(ref.get('facsimile_review') for ref in prior['event']['sources']))
                    self.assertEqual(preview['event']['date'], date)
                    self.assertEqual(preview['event']['precision'], '日')
                    self.assertIn(text, preview['event']['event'])
                    self.assertIn(place_name, [row['name'] for row in preview['document_places']])
                    self.assertFalse(preview['event_binding_status']['live_deployment'])
                    world = replay.frame_pinned(new, 0)
                    result, = replay.document_observation(world, {'query': identity})['documents']
                    self.assertEqual(result['date_label'], date + ' · 未载钟点')
                    self.assertEqual(len(result['sources']), 2)
                    self.assertEqual(len({ref['url'] for ref in result['sources']}), 2)
                    self.assertTrue(all(ref['facsimile_review'] and not ref['original_archive_examined']
                                        for ref in result['sources']))

    def test_taierzhuang_and_xuzhou_show_their_own_date_scopes(self):
        from gentactix import historical_initial, history_replay as replay

        cases = (
            ('AJ05-taierzhuang', '1.1.2', '1.1.3', 7, '1938-03-31 · 当日',
             'tez-retro-march31-april3', 'tez-march31-telegram', '1938-03-31', '第31师'),
            ('AJ04-xuzhou', '1.3.3', '1.3.4', 5, '1938年5月 · 月内',
             'xz-may-city-and-withdrawal-study', 'xz-debated-campaign-periods', None, '6月6日'),
        )
        battles = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        for profile, previous, version, count, date, expected, other, other_date, other_text in cases:
            with self.subTest(profile=profile):
                old, current = (replay.pin(battles[profile], version=v) for v in (previous, version))
                before, after = (r['initial']['definition'] for r in (old, current))
                self.assertEqual(after['units'], before['units'])
                self.assertEqual(after['phases'][:-1], before['phases'])
                self.assertTrue(after['phases'][-1]['archive_only'])
                events = current['pack']['events']
                documents = {e['archive_entry_id']: i for i, e in enumerate(events) if 'archive_entry_id' in e}
                self.assertEqual(len(after['archive_context_links']), count)
                text_cursor, = [i for i, e in enumerate(events)
                                if e['date_label'] == date and 'archive_entry_id' not in e]
                shown = replay.preview_pinned(current, text_cursor)['replay']
                context, = shown['related_documents']
                self.assertEqual(context['id'], expected)
                self.assertEqual(context['cursor'], documents[expected])
                self.assertFalse(shown['event_binding_status']['live_deployment'])
                other_event = events[documents[other]]
                self.assertEqual(other_event['date'], other_date)
                self.assertIn(other_text, other_event['event'])
                for link in after['archive_context_links']:
                    self.assertIn(link['document_id'], documents)

    def test_changsha_archives_preserve_campaign_and_document_date_scopes(self):
        from gentactix import historical_initial, history_replay as replay

        battles = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        cases = (
            ('AJ08-changsha1', '1.2.2', '1.2.3', '1939年10月 · 上中旬', {
                'cs1-hunan-preface-periods': ('2015-03-05', '8日恢复态势'),
                'cs1-saac-chart-and-recovery': (None, '10月中旬'),
                'cs1-pingjiang-telegram-oct6': ('1939-10-06', '日期为电报题录日'),
            }),
            ('AJ09-changsha2', '1.2.1', '1.2.2', '1941年9月下旬 · 旬', {
                'cs2-hunan-preface-periods': ('2015-03-05', '9日恢复战前态势'),
                'cs2-jacar-operation-scope': (None, '第一次长沙作战'),
            }),
            ('AJ10-changsha3', '1.1.1', '1.1.2', '1941年12月下旬 · 旬', {
                'cs3-hunan-preface-periods': ('2015-03-05', '16日退过新墙河'),
                'cs3-xinhua-river-and-city-periods': ('2025-08-13', '1942年1月初长沙'),
                'cs3-hornbeck-changsha-retrospective-feb16': ('1942-02-16', '日期为备忘录署日'),
            }),
        )
        for profile, previous, version, anchor, documents in cases:
            with self.subTest(profile=profile):
                old, new = (replay.pin(battles[profile], version=v) for v in (previous, version))
                before, after = (r['initial']['definition'] for r in (old, new))
                self.assertEqual(after['units'], before['units'])
                self.assertEqual(after['phases'][:-1], before['phases'])
                self.assertTrue(after['phases'][-1]['archive_only'])
                events = new['pack']['events']
                self.assertEqual([e for e in events if e.get('archive_entry_id') not in documents],
                                 old['pack']['events'])
                self.assertEqual(len({link['event_digest'] for link in after['archive_context_links']}), 4)
                cursor, = [i for i, event in enumerate(events) if event['date_label'] == anchor]
                shown = replay.preview_pinned(new, cursor)['replay']
                self.assertEqual([link['id'] for link in shown['related_documents']], list(documents)[:2])
                self.assertFalse(shown['event_binding_status']['live_deployment'])
                world = replay.frame_pinned(new, cursor)
                for identity, (date, phrase) in documents.items():
                    event, = [e for e in events if e.get('archive_entry_id') == identity]
                    record, = replay.document_observation(world, {'query': identity})['documents']
                    self.assertEqual(event['date'], date)
                    self.assertEqual(record['date_label'], event['date_label'])
                    self.assertIn(phrase, record['event'])
                    self.assertTrue(all(ref['url'] and ref['locator'] for ref in record['sources']))

    def test_changping_source_variants_keep_surrender_wording_and_date_precision(self):
        from gentactix import history_replay as replay

        old, archive = (replay.pin('长平之战', version=version) for version in ('1.2.1', '1.2.2'))
        before, after = (row['initial']['definition'] for row in (old, archive))
        events = archive['pack']['events']
        self.assertEqual([row for row in events if 'archive_entry_id' not in row], old['pack']['events'])
        self.assertEqual(archive['pack']['figures'], old['pack']['figures'])
        self.assertEqual(before['units'], after['units'])
        self.assertEqual(before['phases'], after['phases'][:-1])
        self.assertTrue(after['phases'][-1]['archive_only'])
        for number in range(1, 12):
            label = f'公元前260年决战阶段 · 相对顺序{number}'
            cursor, = [i for i, event in enumerate(events) if event['date_label'] == label]
            old_frame = replay.preview_pinned(old, cursor)['replay']
            frame = replay.preview_pinned(archive, cursor)['replay']
            self.assertNotIn('related_documents', old_frame)
            self.assertTrue(frame['related_documents'])
            self.assertFalse(frame['event_binding_status']['live_deployment'])
        ending = replay.preview_pinned(archive, 9)['replay']
        docs = {row['id']: row for row in ending['related_documents']}
        self.assertEqual(set(docs), {'cp-shiji73-september-account', 'cp-shiji81-hunger-and-loss-account',
                                     'cp-shiji43-year-and-surrender-variants'})
        self.assertEqual(docs['cp-shiji43-year-and-surrender-variants']['relation'], 'comparison')
        records = {row['archive_entry_id']: row for row in events if 'archive_entry_id' in row}
        self.assertTrue(all(row['date'] is None for row in records.values()))
        world = replay.frame_pinned(archive, 0)
        record, = replay.document_observation(world, {'query': 'cp-shiji43-year-and-surrender-variants'})['documents']
        for reading in ('七（年）［月］', '七年', '赵括以军降', '赵括先战死'):
            self.assertIn(reading, record['event'])
        self.assertEqual(record['date_label'], '日期未定')
        self.assertIn(9, {item['cursor'] for item in record['related_context']})
        self.assertEqual({item['id'] for item in record['sources']}, {'CP_SHIJI_43', 'CP_SHIJI_43_UNAMENDED'})

    def test_wumeng_local_chronology_distinguishes_advance_party_main_force_and_meeting(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '红军长征-乌蒙山回旋战-1936.02.27至1936.03.28'
        old, new = (replay.pin(battle, version=v) for v in ('1.3.0', '1.3.1'))
        before, after = (item['initial']['definition'] for item in (old, new))
        events = new['pack']['events']
        self.assertEqual([e for e in events if 'archive_entry_id' not in e], old['pack']['events'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertTrue(after['phases'][-1]['archive_only'])
        reviews = [historical_reviews.read_phase_date_reviews(item['initial']) for item in (old, new)]
        self.assertTrue(reviews[0])
        self.assertEqual(list(reviews[0].values()), list(reviews[1].values()))

        frames = [(i, event) for i, event in enumerate(events) if 'archive_entry_id' not in event
                  and 'event_key' not in event]
        self.assertEqual(len(frames), 8)
        for cursor, _ in frames:
            self.assertTrue(replay.preview_pinned(new, cursor)['replay']['related_documents'])
        cases = (
            ('1936-03-28 · 截至当日', 'wm-lps-advance-and-main-arrivals', '3月27日红二军团先头部队'),
            ('1936-03-29 · 未载钟点', 'wm-mct-separate-arrival-days', '29日进至亦资孔的红六军团'),
            ('1936-03-30 · 后续事件，未载钟点', 'wm-lps-panxian-meeting-and-later-departure', '4月1日开始后续战略转移'),
        )
        for label, identity, phrase in cases:
            with self.subTest(identity=identity):
                cursor, = [i for i, event in frames if event['date_label'] == label]
                frame = replay.preview_pinned(new, cursor)['replay']
                relation, = [ref for ref in frame['related_documents'] if ref['id'] == identity]
                doc = replay.preview_pinned(new, relation['cursor'])['replay']
                self.assertIn(phrase, doc['event']['event'])
                self.assertIn(cursor, [row['cursor'] for row in doc['related_context']])
                self.assertFalse(doc['event_binding_status']['live_deployment'])
        arrivals = replay.document_observation(replay.frame_pinned(new, 0), {
            'query': 'wm-lps-advance-and-main-arrivals'})['documents']
        self.assertEqual(len(arrivals), 1)
        self.assertEqual(arrivals[0]['date_label'], '日期未定')
        self.assertIn('印刷第49页（PDF第51页）', arrivals[0]['sources'][0]['locator'])
        places = {row['name']: row for row in arrivals[0]['document_places']}
        advance, = places['土城狗场']['unit_mentions']
        self.assertEqual(advance['roster_unit_id'], 'wm.red.corps2')

    def test_hundred_regiments_keeps_order_time_and_retrospective_periods_distinct(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-百团大战-1940.08.20至1941.01.24'
        old, new = (replay.pin(battle, version=v) for v in ('1.1.2', '1.1.3'))
        before, after = (r['initial']['definition'] for r in (old, new))
        events = new['pack']['events']
        self.assertEqual([e for e in events if 'archive_entry_id' not in e], old['pack']['events'])
        self.assertEqual(new['pack']['figures'], old['pack']['figures'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertTrue(after['phases'][-1]['archive_only'])
        cases = (
            ('1940-08-08 · 当日', 'bt-august8-action-order', '1940-08-08', '8月20日夜'),
            ('1940-08-20 · 夜', 'bt-august26-naming-circular', '1940-08-26', '8月20日夜'),
            ('1940-09-20 · 当日', 'bt-september16-second-stage-document', '1940-09-16', '9月20日至10月5日'),
            ('1940-10-06 · 当日', 'bt-october19-plan-telegram', '1940-10-19', '10月6日'),
            ('1940-12-05 · 当日', 'bt-museum-january24-overview', None, '1941年1月24日'),
            ('1941-01-24 · 当日', 'bt-january26-district-report-title', '1941-01-26', '1月24日'),
        )
        for label, identity, date, phrase in cases:
            with self.subTest(document=identity):
                cursor, = [i for i, e in enumerate(events) if e['date_label'] == label]
                frame = replay.preview_pinned(new, cursor)['replay']
                link, = [ref for ref in frame['related_documents'] if ref['id'] == identity]
                record = replay.preview_pinned(new, link['cursor'])['replay']
                self.assertEqual(record['event']['date'], date)
                self.assertIn(phrase, record['event']['event'])
                self.assertFalse(record['event_binding_status']['live_deployment'])
                self.assertIn(cursor, [ref['cursor'] for ref in record['related_context']])
        world = replay.frame_pinned(new, 0)
        prep, = replay.document_observation(world, {'query': 'bt-july22-preparatory-order'})['documents']
        image, = [ref for ref in prep['sources'] if ref.get('facsimile_review')]
        self.assertIn('题签', image['facsimile_review'])
        self.assertFalse(image['original_archive_examined'])
        draft, = replay.document_observation(world, {'query': 'bt-august22-naming-telegram-draft'})['documents']
        self.assertEqual(draft['date_label'], '1940-08-22 · 未载钟点')
        self.assertIn('bt-august26-naming-circular', {ref['id'] for ref in draft['related_documents']})

    def test_wujiang_keeps_memoir_report_and_publication_scopes_separate(self):
        from gentactix import history_replay as replay

        battle = '红军长征-强渡乌江-1935.01.01至1935.01.06'
        old, new = (replay.pin(battle, version=v) for v in ('1.1.5', '1.1.6'))
        before, after = (r['initial']['definition'] for r in (old, new))
        events = new['pack']['events']
        added = set(after['phases'][-1]['archive_document_ids'])
        self.assertTrue(after['phases'][-1]['archive_only'])
        self.assertEqual([e for e in events if e.get('archive_entry_id') not in added], old['pack']['events'])
        self.assertEqual(new['pack']['figures'], old['pack']['figures'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])

        january_first = [i for i, e in enumerate(events)
                         if e['date_label'] == '1935-01-01 · 未载钟点' and 'archive_entry_id' not in e]
        decision, local = [replay.preview_pinned(new, i)['replay']['related_documents'] for i in january_first]
        self.assertEqual([r['id'] for r in decision], ['wujiang-houchang-resolution-jan1-print'])
        self.assertEqual([r['id'] for r in local], ['wujiang-huilong-account', 'wujiang-study-times-local-and-whole'])

        world = replay.frame_pinned(new, 0)
        cases = (
            ('wujiang-xinhua-jiangjiehe-jan2-context', '2019-07-10', ('毛振华', '18人', '组织范围')),
            ('wujiang-liu-jiangjiehe-jan2-context', None, ('毛正华', '五名到达对岸者', '约9时')),
            ('wujiang-redstar-jan15-publication-scope', '1935-01-15', ('1月6日', '第3版', '头版', '待报纸影印核对')),
        )
        for identity, date, phrases in cases:
            with self.subTest(document=identity):
                record, = replay.document_observation(world, {'query': identity})['documents']
                frame = replay.preview_pinned(new, record['entry_number'] - 1)['replay']
                self.assertEqual(frame['event']['date'], date)
                self.assertTrue(all(phrase in record['event'] for phrase in phrases))
                self.assertTrue(record['related_context'])
                self.assertTrue(all(ref['locator'] and ref['url'] for ref in record['sources']))
                self.assertFalse(frame['event_binding_status']['live_deployment'])

    def test_taiyuan_sources_separate_event_dates_from_report_dates(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-太原会战-1937.09至1937.11'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.3', '1.1.4'))
        old_definition, definition = (record['initial']['definition'] for record in (old, new))
        appendix = definition['phases'][-1]
        events = new['pack']['events']
        document_ids = set(appendix['archive_document_ids'])
        original_events = [event for event in events if event.get('archive_entry_id') not in document_ids]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(original_events, old['pack']['events'])
        self.assertEqual(new['pack']['figures'], old['pack']['figures'])
        self.assertEqual(definition['units'], old_definition['units'])
        self.assertEqual(definition['phases'][:-1], old_definition['phases'])

        expected = (
            ('1937-09-25 · 当日', 'taiyuan-pingxingguan-sep25-catalog', '1937-09-25', '各环节的钟点'),
            ('1937年10月 · 月内', 'taiyuan-yanmen-oct20-transmission', '1937-10-20', '10月18日'),
            ('1937-10-13 · 当日', 'taiyuan-xinkou-oct13-catalog-overview', None, '独立撰写日期未载'),
            ('1937-10-26 · 当日', 'taiyuan-niangziguan-xinkou-retrospective', '2015-06-29', '撤退命令日'),
            ('1937-11-07 · 当日', 'taiyuan-nov7-retrospective-scope', '2025-07-23', '11月8日夜间'),
            ('1937-11-08 · 夜', 'taiyuan-nov8-lockhart-report', '1937-11-08', '当天中午'),
            ('1937-11-08 · 夜', 'taiyuan-nov14-after-fall-catalog', '1937-11-14', '已经发生的背景'),
        )
        for label, identity, date, phrase in expected:
            with self.subTest(document=identity):
                origin, = (index for index, event in enumerate(events) if event['date_label'] == label)
                cursor, = (index for index, event in enumerate(events) if event.get('archive_entry_id') == identity)
                preview = replay.preview_pinned(new, origin)['replay']
                self.assertIn(identity, [row['id'] for row in preview['related_documents']])
                record = replay.preview_pinned(new, cursor)['replay']
                self.assertEqual(record['event']['date'], date)
                self.assertIn(phrase, record['event']['event'])
                self.assertIn(origin, [row['cursor'] for row in record['related_context']])
                self.assertFalse(record['event_binding_status']['live_deployment'])

    def test_hengyang_dates_and_losses_keep_their_source_scopes(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-衡阳保卫战-1944.06至1944.08.08'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.2', '1.1.3'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        appendix = after['phases'][-1]
        events = new['pack']['events']
        document_ids = set(appendix['archive_document_ids'])
        self.assertTrue(appendix['archive_only'])
        self.assertEqual([event for event in events if event.get('archive_entry_id') not in document_ids],
                         old['pack']['events'])
        self.assertEqual(new['pack']['figures'][:len(old['pack']['figures'])], old['pack']['figures'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])

        def document(identity):
            cursor, = (i for i, event in enumerate(events) if event.get('archive_entry_id') == identity)
            view = replay.preview_pinned(new, cursor)
            self.assertFalse(view['replay']['event_binding_status']['live_deployment'])
            self.assertNotIn('source_operation', view['replay'])
            return view

        cases = (
            ('hengyang-saac-overview-scope', None, ('6月21日', '48昼夜')),
            ('hengyang-wenshi-june22-scope', '2015-07-08', ('6月22日', '48天')),
            ('hengyang-study-june23-47-days', '2023-04', ('6月23日', '47日')),
            ('hengyang-city-june23-commemoration', '2024-06-25', ('2024年试鸣时刻',)),
            ('hengyang-jul20-relief-forwarding', '1944-07-20', ('7月15日', '实际接收数量')),
            ('hengyang-cmh-aug8-fall-date', None, ('8月8日', '日级节点')),
            ('hengyang-ten-army-nov-report-signature', '1944-11', ('孙鸣玉', '日号空白')),
        )
        for identity, date, phrases in cases:
            with self.subTest(document=identity):
                frame = document(identity)['replay']
                self.assertEqual(frame['event']['date'], date)
                self.assertTrue(all(phrase in frame['event']['event'] for phrase in phrases))
                self.assertTrue(frame['related_context'])
                self.assertTrue(all(row['url'] and row['locator'] for row in frame['event']['sources']))

        signed = document('hengyang-ten-army-nov-report-signature')['replay']['event']['sources']
        self.assertEqual(len(signed), 2)
        self.assertTrue(all(row.get('facsimile_review') and not row['original_archive_examined'] for row in signed))
        figures = {row['id']: row for row in new['pack']['figures'] if 'id' in row}
        world = replay.frame_pinned(new, 0)
        cutoff, = replay.document_observation(world, {'query': 'hengyang-cmh-jul20-loss-cutoff'})['documents']
        scopes = {row['figure_id']: figures[row['figure_id']] for row in cutoff['related_figures']}
        self.assertEqual({key: row['value'] for key, row in scopes.items()}, {
            'hy-cmh-jp-dead-jul20': 3860, 'hy-cmh-jp-wounded-jul20': 8327, 'hy-cmh-jp-sick-jul20': 7099,
        })
        self.assertTrue(all('截至1944年7月20日' in row['scope'] for row in scopes.values()))

    def test_jizhong_archive_preserves_date_and_victim_count_scopes(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-冀中五一反扫荡-1942.05.01至1942.06.20'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.2', '1.1.3'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        events = new['pack']['events']
        appendix = after['phases'][-1]
        document_ids = set(appendix['archive_document_ids'])
        self.assertTrue(appendix['archive_only'])
        self.assertEqual([event for event in events if event.get('archive_entry_id') not in document_ids],
                         old['pack']['events'])
        self.assertEqual(new['pack']['figures'][:len(old['pack']['figures'])], old['pack']['figures'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])

        expected = (
            ('1942-05-01 · 当日', 'jizhong-study-may1-june20', '5月1日至6月20日'),
            ('1942-05-01 · 当日', 'jizhong-party-chronicle-may-june', '日、伪军合计'),
            ('1942-05-29 · 当日', 'jizhong-may29-june1-transfer-account', '5月29日的转移记述'),
            ('1942-06-01 · 夜', 'jizhong-may29-june1-transfer-account', '6月1日夜'),
            ('1942-06-12 · 当日', 'jizhong-zhangshi-june12-day-scope', '日级节点'),
            ('1942-06-12 · 当日', 'jizhong-zhangshi-june12-retrospective-time', '原始时刻记录待核'),
            ('1942-06-20 · 当日', 'jizhong-family-may1-july1-scope', '5月1日至7月1日'),
        )
        for label, identity, phrase in expected:
            with self.subTest(label=label, document=identity):
                origin, = (i for i, event in enumerate(events) if event['date_label'] == label)
                view = replay.preview_pinned(new, origin)['replay']
                cited, = (row for row in view['related_documents'] if row['id'] == identity)
                document = replay.preview_pinned(new, cited['cursor'])['replay']['event']
                self.assertEqual(document['archive_entry_id'], identity)
                self.assertIn(phrase, document['event'])

        world = replay.frame_pinned(new, 0)
        witnesses, = replay.document_observation(world, {'query': 'jizhong-beituan-may27-survivor-account'})['documents']
        counter, = witnesses['related_figures']
        self.assertEqual(counter['figure_id'], 'jz-beituan-victims-may27')
        figure, = (row for row in new['pack']['figures'] if row.get('id') == counter['figure_id'])
        self.assertEqual(figure['value'], 800)
        self.assertIn('村民与受伤军人', figure['scope'])
        statement, = (i for i, row in enumerate(events)
                      if row.get('archive_entry_id') == 'jizhong-beituan-june26-statement-citation')
        view = replay.preview_pinned(new, statement)['replay']
        self.assertEqual(view['event']['date'], '1942-06-26')
        self.assertIn('5月27日事发日期', view['event']['event'])
        self.assertEqual([row['id'] for row in view['related_documents']], [witnesses['id']])
        self.assertFalse(view['event_binding_status']['live_deployment'])

    def test_jialing_preserves_publication_dates_and_statistical_scopes(self):
        from gentactix import history_replay as replay

        battle = '红军长征-嘉陵江战役-1935.03.28至1935.04.21'
        old, new = (replay.pin(battle, version=version) for version in ('1.3.2', '1.3.3'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        events = new['pack']['events']
        appendix = after['phases'][-1]
        document_ids = set(appendix['archive_document_ids'])
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in document_ids],
                         old['pack']['events'])
        self.assertEqual(new['pack']['figures'][:len(old['pack']['figures'])], old['pack']['figures'])

        expected = (
            ('1935-03-28 · 晚间', 'jialing-red-star-issue14-facsimile', '1935-04-10', '正文可辨3月28日'),
            ('1935-04-02 · 11时', 'jialing-xu-memoir-first-period', '1986-09', '4月2日剑门关'),
            ('1935-04-10 · 未载钟点', 'jialing-fujiang-april10-retrospective', '2023-03-20', '4月10日一段'),
            ('1935-04-14至1935-04-15 · 多日', 'jialing-jiangyou-april14-15-retrospective',
             '2023-03-20', '江油以南'),
            ('1935-04-21 · 截至当日', 'jialing-xu-memoir-april21-summary', '1986-09', '全役口径'),
        )
        for label, identity, date, phrase in expected:
            with self.subTest(label=label, document=identity):
                origin, = (i for i, event in enumerate(events)
                           if event['date_label'] == label and 'archive_entry_id' not in event)
                view = replay.preview_pinned(new, origin)['replay']
                cited, = (row for row in view['related_documents'] if row['id'] == identity)
                document = replay.preview_pinned(new, cited['cursor'])['replay']['event']
                self.assertEqual(document['archive_entry_id'], identity)
                self.assertEqual(document['date'], date)
                self.assertIn(phrase, document['event'])

        world = replay.frame_pinned(new, 0)
        figures = {row['id']: row for row in new['pack']['figures'] if 'id' in row}
        for identity, values in (
            ('jialing-red-star-issue14-facsimile', {'jl-red-star-title-counties': 3}),
            ('jialing-jiangyou-april14-15-retrospective', {'jl-jiangyou-prisoners-retrospective': 3000}),
            ('jialing-xu-memoir-april21-summary', {'jl-xu-memoir-days': 24, 'jl-xu-memoir-towns': 9,
                                                  'jl-xu-memoir-opponent-reported-total': 10000}),
        ):
            record, = (row for row in replay.document_observation(world, {'query': identity})['documents']
                       if row['id'] == identity)
            self.assertEqual({link['figure_id']: figures[link['figure_id']]['value']
                              for link in record['related_figures']}, values)
        clipping = after['sources']['JL_RED_STAR_14_CLIPPING']
        self.assertIn('核读公开局部影像', clipping['facsimile_review'])
        self.assertFalse(clipping['original_archive_examined'])

    def test_ichigo_separates_guangxi_and_dushan_dates_in_latest_archive(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-豫湘桂战役总览-1944.04至1944.12'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.1', '1.1.2'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        new_events = new['pack']['events']
        november = '1944年11月 · 月内'
        old_november, = (row for row in old['pack']['events'] if row['date_label'] == november)
        current_november, = (row for row in new_events if row['date_label'] == november)
        self.assertIn('部分日军推进至独山', old_november['event'])
        self.assertIn('后续记载见12月条目', current_november['event'])
        self.assertNotIn('部分日军推进至独山', current_november['event'])
        self.assertEqual({**old_november, 'event': current_november['event']}, current_november)
        self.assertEqual([row for row in old['pack']['events'] if row['date_label'] != november],
                         [row for row in new_events if row['date_label'] != november
                          and row.get('archive_entry_id') not in appendix['archive_document_ids']])
        self.assertEqual(new['pack']['figures'][:len(old['pack']['figures'])], old['pack']['figures'])

        county = 'ichigo-dushan-county-and-seat-date'
        for label in (november, '1944年12月 · 月内'):
            with self.subTest(label=label):
                cursor, = (i for i, row in enumerate(new_events) if row['date_label'] == label)
                records = replay.preview_pinned(new, cursor)['replay']['related_documents']
                record, = (row for row in records if row['id'] == county)
                county_replay = replay.preview_pinned(new, record['cursor'])['replay']
                self.assertIn('11月30日进入县境与12月2日县城失陷', county_replay['event']['event'])
                self.assertIn(cursor, [row['cursor'] for row in county_replay['related_context']])

        bound, = (i for i, row in enumerate(new_events)
                  if row.get('event_key') == 'AJ12-HENGYANG-opening-Jun28-0600')
        view = replay.preview_pinned(new, bound)['replay']
        self.assertIn('ichigo-hunan-preface-changheng-scope', [row['id'] for row in view['related_documents']])
        self.assertFalse(view['event_binding_status']['live_deployment'])
        world = replay.frame_pinned(new, 0)
        diplomatic, = replay.document_observation(world, {'query': 'ichigo-dec9-chungking-diplomatic-evacuation'})['documents']
        self.assertEqual([row['figure_id'] for row in diplomatic['related_figures']],
                         ['ichigo-kunming-british-awaiting-transport-dec9'])
        figure, = (row for row in new['pack']['figures'] if row.get('id') == diplomatic['related_figures'][0]['figure_id'])
        self.assertEqual((figure['side'], figure['value']), ('英国侨民', 60))
        self.assertIn('在昆明待赴印度者', figure['scope'])

    def test_fourth_campaign_separates_citation_dates_and_population(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '抗美援朝-第四次战役-1951.01.25至1951.04.21'
        old, new = (replay.pin(battle, version=version) for version in ('1.2.3', '1.2.4'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        events = new['pack']['events']
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in appendix['archive_document_ids']],
                         replay._sort_dated_events(old['pack']['events']))

        award = 'kw4-go49-chipyong-citation'
        for label in ('1951-02-13至02-15', '1951-02-14 18时至24时'):
            with self.subTest(label=label):
                cursor, = (i for i, event in enumerate(events) if event['date_label'] == label)
                view = replay.preview_pinned(new, cursor)['replay']
                related, = (row for row in view['related_documents'] if row['id'] == award)
                cited = replay.preview_pinned(new, related['cursor'])['replay']
                self.assertEqual(cited['event']['date'], '1951-07-11')
                self.assertIn('2月13日至15日', cited['event']['event'])
                self.assertIn(cursor, [row['cursor'] for row in cited['related_context']])
                self.assertEqual({row['roster_unit_id'] for row in cited['document_places'][0]['unit_mentions']}, {
                    'kw.us.infantry_regiment23', 'kw.fr.battalion', 'kw.us.artillery37',
                })
                self.assertFalse(cited['event_binding_status']['live_deployment'])

        parent = 'kw.us.division2'
        previous_notes = historical_reviews.parent_source_reviews(before)[parent]['supplementary_evidence']
        current_notes = historical_reviews.parent_source_reviews(after)[parent]['supplementary_evidence']
        old_note, = (row for row in previous_notes if row['source_id'] == 'KW4_US_GO49')
        new_note, = (row for row in current_notes if row['source_id'] == 'KW4_US_GO49')
        self.assertTrue(old_note['external'])
        self.assertEqual(new_note['archive_document_id'], award)
        self.assertEqual(new_note['url'], old_note['url'])

        figure, = (row for row in new['pack']['figures'] if row.get('id') == 'seoul-population-apr8')
        original, = (row for row in old['pack']['figures'] if row.get('id') == figure['id'])
        self.assertEqual(figure, {**original, 'archive_entry_id': 'kw4-seoul-museum-april8-population'})
        self.assertEqual(figure['value'], 327705)

    def test_kunlun_archive_separates_map_coverage_and_telegram_dates(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-桂南会战与昆仑关攻坚-1939.11至1940.01'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.2', '1.1.3'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        events = new['pack']['events']
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in appendix['archive_document_ids']],
                         old['pack']['events'])

        examples = (
            ('1939-12-17 · 晚', 'kunlun-honor1-dec17-26-map', '1939-12-27', '12月17至26日'),
            ('1939-12-18 · 当日', 'kunlun-xu-dec19-telegram', '1939-12-19', '正文首段报告12月18日'),
            ('1939-12-04 · 当日', 'kunlun-du-dec31-telegram', '1939-12-31', '追溯至12月3日'),
            ('1939-12-31 · 当日', 'kunlun-du-dec31-telegram', '1939-12-31', '本日11时30分'),
            ('1939-12-31 · 当日', 'kunlun-bai-jan24-nanning-summary', '1940-01-24', '南宁战役较广时段'),
        )
        for label, identity, date, phrase in examples:
            with self.subTest(label=label, document=identity):
                cursor, = (i for i, row in enumerate(events) if row['date_label'] == label
                           and 'archive_entry_id' not in row)
                source = replay.preview_pinned(new, cursor)['replay']
                row, = (row for row in source['related_documents'] if row['id'] == identity)
                reading = replay.preview_pinned(new, row['cursor'])['replay']
                self.assertEqual(reading['event']['date'], date)
                self.assertIn(phrase, reading['event']['event'])
                self.assertIn(cursor, [item['cursor'] for item in reading['related_context']])
                self.assertFalse(reading['event_binding_status']['live_deployment'])

        operation, = (i for i, row in enumerate(events) if row.get('event_key') == 'AJ11-KUNLUN-counterattack-Dec18-0600')
        view = replay.preview_pinned(new, operation)['replay']
        self.assertEqual({row['id'] for row in view['related_documents']}, {
            'kunlun-honor1-dec17-26-map', 'kunlun-xu-dec19-telegram',
        })
        world = replay.frame_pinned(new, 0)
        record, = (row for row in replay.document_observation(world, {'query': 'kunlun-honor1-dec17-26-map'})['documents']
                   if row['id'] == 'kunlun-honor1-dec17-26-map')
        subjects = {row['name']: row.get('roster_unit_id') for row in record['document_places'][0]['unit_mentions']}
        self.assertEqual(subjects, {'荣誉第1师': 'ww2.cn.honor_division1', '第5军': None})
        self.assertFalse(after['sources']['KL_SAAC_HONOR_MAP']['original_archive_examined'])

    def test_behind_lines_1944_separates_speech_directives_and_regional_figures(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-敌后局部反攻总览-1944'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.2', '1.1.3'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(new['pack']['figures'][:len(old['pack']['figures'])], old['pack']['figures'])
        label = '1944-04-12 · 当日'
        events = new['pack']['events']
        previous, = (row for row in old['pack']['events'] if row['date_label'] == label
                     and 'archive_entry_id' not in row)
        cursor, = (i for i, row in enumerate(events) if row['date_label'] == label
                   and 'archive_entry_id' not in row)
        self.assertIn('中共中央强调', previous['event'])
        self.assertIn('毛泽东4月12日', events[cursor]['event'])
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in appendix['archive_document_ids']],
                         [({**row, 'event': events[cursor]['event']} if row == previous else row)
                          for row in old['pack']['events']])

        def assert_document(start, identity, date, phrase):
            view = replay.preview_pinned(new, start)['replay']
            link, = (row for row in view['related_documents'] if row['id'] == identity)
            document = replay.preview_pinned(new, link['cursor'])['replay']
            self.assertEqual(document['event']['date'], date)
            self.assertIn(phrase, document['event']['event'])
            self.assertIn(start, [row['cursor'] for row in document['related_context']])
            self.assertFalse(document['event_binding_status']['live_deployment'])

        assert_document(cursor, 'counter1944-april12-speech-edition', '1944-04-12', '5月20日两次讲话')
        assert_document(cursor, 'counter1944-june5-city-work-directive', '1944-06-05', '刊本第299页')
        september, = (i for i, row in enumerate(events) if row['date_label'] == '1944-09-04 · 当日'
                      and 'archive_entry_id' not in row)
        assert_document(september, 'counter1944-september4-city-office-directive', '1944-09-04', '刊本第486页')
        bound, = (i for i, row in enumerate(events) if row.get('event_key') == 'AJ16-COUNTER1944-local-window-110')
        assert_document(bound, 'counter1944-gaoyang-april19-may4-coverage', '2024-08-05', '4月19日至5月4日')

        world = replay.frame_pinned(new, 0)
        record, = (row for row in replay.document_observation(world, {'query': 'counter1944-gaoyang-april19-may4-coverage'})['documents']
                   if row['id'] == 'counter1944-gaoyang-april19-may4-coverage')
        figures = {row['id']: row for row in new['pack']['figures'] if 'id' in row}
        self.assertEqual({row['figure_id']: figures[row['figure_id']]['value'] for row in record['related_figures']}, {
            'bl-gaoyang-sites-jiangsu': 14, 'bl-gaoyang-japanese-reinforcement-losses': 144,
        })
        self.assertIn('日军增援部队', figures['bl-gaoyang-japanese-reinforcement-losses']['scope'])

    def test_chishui_distinguishes_document_dates_and_completed_crossings(self):
        from gentactix import history_replay as replay

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        old, new = (replay.pin(battle, version=version) for version in ('1.4.7', '1.4.8'))
        before, after = (edition['initial']['definition'] for edition in (old, new))
        events = new['pack']['events']
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(new['pack']['figures'], old['pack']['figures'])
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in appendix['archive_document_ids']],
                         old['pack']['events'])

        examples = (
            ('1935-01-20 · 未载钟点', 'chishui-jan20-yangtze-plan-edition', '1935-01-20', '北渡长江'),
            ('1935-01-29 · 未载钟点', 'chishui-jan29-first-crossing-telegram', '1935-01-29', '29日3时'),
            ('1935-02-18 · 渡河过程的一日节点', 'chishui-feb15-second-crossing-telegram', '1935-02-15', '2月18至21日'),
            ('1935-03-04 · 未载钟点', 'chishui-mar4-front-headquarters-order', '1935-03-04', '当日18时'),
            ('1935年3月中旬 · 原文仅到旬', 'chishui-gouba-march12-research', None, '3月12日苟坝会议'),
            ('1935-03-16 · 未载钟点', 'chishui-mar16-third-crossing-telegram', '1935-03-16', '16日和17日'),
            ('1935-03-21至1935-03-22 · 21日晚起', 'chishui-mar20-fourth-crossing-telegram', '1935-03-20', '21日及22日'),
            ('1935-03-22 · 15时；S06叙述的完成窗口', 'chishui-march22-1500-retrospective', None, '主力四渡赤水'),
        )
        for label, identity, date, phrase in examples:
            with self.subTest(label=label, document=identity):
                cursor, = (i for i, row in enumerate(events) if row['date_label'] == label
                           and 'archive_entry_id' not in row)
                source = replay.preview_pinned(new, cursor)['replay']
                link, = (row for row in source['related_documents'] if row['id'] == identity)
                reading = replay.preview_pinned(new, link['cursor'])['replay']
                self.assertEqual(reading['event'].get('date'), date)
                self.assertIn(phrase, reading['event']['event'])
                self.assertIn(cursor, [row['cursor'] for row in reading['related_context']])
                self.assertFalse(reading['event_binding_status']['live_deployment'])

        world = replay.frame_pinned(new, 0)
        record, = (row for row in replay.document_observation(world, {'query': 'chishui-mar4-front-headquarters-order'})['documents']
                   if row['id'] == 'chishui-mar4-front-headquarters-order')
        source, = record['sources']
        self.assertIn('印页124（PDF第144页）', source['locator'])
        self.assertFalse(source['original_archive_examined'])
        self.assertIn('签署行', source['facsimile_review'])

    def test_baizhang_separates_campaign_period_local_withdrawal_and_reported_losses(self):
        from gentactix import history_replay as replay

        battle = '红军长征-百丈关战役-1935.11'
        previous, current = (replay.pin(battle, version=edition) for edition in ('1.3.2', '1.3.3'))
        before, after = (edition['initial']['definition'] for edition in (previous, current))
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        events = current['pack']['events']
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in appendix['archive_document_ids']],
                         previous['pack']['events'])
        original_figures = previous['pack']['figures']
        self.assertEqual(current['pack']['figures'][:len(original_figures)], original_figures)

        examples = (
            ('1935-11-13 · 未载钟点；S18时间线', 'baizhang-xu-october-campaign-period', '1986-09', '10月24日'),
            ('1935-11-13 · 未载钟点；S18时间线', 'baizhang-nov13-opening-account', '2014-12-02', '14日'),
            ('1935-11-16 · 未载钟点；S18时间线', 'baizhang-nov16-town-account', '2006-09-21', '11月16日'),
            ('1935-11-19 · 拂晓；S18时间线', 'baizhang-xu-nov19-seven-days', '1986-09', '七天七夜'),
            ('1935-11-19至1935-11-25 · 另一统计范围；S11', 'baizhang-xu-nov19-seven-days', '1986-09', '七天七夜'),
            ('1935-11-21 · 撤出记载；S18', 'baizhang-nov21-local-withdrawal', '2025-12-01', '当日撤出百丈'),
            ('1935-11-19至1935-11-21', 'baizhang-november-regional-roster', '2025-12-01', '参战编制'),
        )
        for label, identity, date, phrase in examples:
            with self.subTest(label=label, document=identity):
                cursor, = (i for i, row in enumerate(events) if row['date_label'] == label
                           and 'archive_entry_id' not in row)
                original = replay.preview_pinned(current, cursor)['replay']
                link, = (row for row in original['related_documents'] if row['id'] == identity)
                reading = replay.preview_pinned(current, link['cursor'])['replay']
                self.assertIn(cursor, [row['cursor'] for row in reading['related_context']])
                self.assertEqual(reading['event']['date'], date)
                self.assertIn(phrase, reading['event']['event'])
                self.assertFalse(reading['event_binding_status']['live_deployment'])

        recorded = [(row['id'], row['value'], row['qualifier'])
                    for row in current['pack']['figures'][len(original_figures):]]
        self.assertEqual(recorded, [('BZ-XU-RED-CASUALTIES', 10000, '余人'),
                                    ('BZ-XU-OPPOSING-CASUALTIES', 15000, '人')])
        world = replay.frame_pinned(current, 0)
        memoir, = replay.document_observation(world, {'query': 'baizhang-xu-nov19-seven-days'})['documents']
        citation, = memoir['sources']
        self.assertIn('PDF第241页', citation['locator'])
        self.assertFalse(citation['original_archive_examined'])
        self.assertEqual({row['figure_id'] for row in memoir['related_figures']}, {row[0] for row in recorded})
        roster, = replay.document_observation(world, {'query': 'baizhang-november-regional-roster'})['documents']
        region, = roster['document_places']
        self.assertEqual({entry['roster_unit_id'] for entry in region['unit_mentions']},
                         {unit['id'] for unit in after['units']})

    def test_tianjiazhen_parent_reviews_point_to_frozen_finding_aids(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old, current = (replay.pin(battle, version=version) for version in ('1.6.10', '1.6.11'))
        before, after = (edition['initial']['definition'] for edition in (old, current))
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(current['pack']['figures'], old['pack']['figures'])
        events = current['pack']['events']
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in appendix['archive_document_ids']],
                         old['pack']['events'])
        old_world = replay.frame_pinned(old, 0)
        world = replay.frame_pinned(current, 0)
        self.assertIn('get_afsim_observation的ids数组',
                      replay.analysis_prompt(world, '请核对下级名单出处', tools_available=True))
        old_index, new_index = (replay.parent_review_index(edition, frame['history_replay']['dataset_hash'])['entries']
                                for edition, frame in ((old, old_world), (current, world)))
        army, corps = 'ww2.cn.army2', 'ww2.cn.corps11'
        session = {'id': 'tianjiazhen-roster-review', 'war_state': world, 'turn_count': 0,
                   'time_step': '30分钟', 'history': [], 'trajectory': []}
        checks = {
            army: ('wh-tianjia-division9-file-reference', '787/8188', None),
            corps: ('wh-tianjia-corps11-file-reference', '787/8187', '1938-09'),
        }
        for identity, (document_id, locator, date) in checks.items():
            with self.subTest(identity=identity):
                prior, note = old_index[identity], new_index[identity]
                self.assertEqual(note['finding'], prior['finding'])
                self.assertFalse(any(row.get('archive_document_id') == document_id
                                     for row in prior.get('supplementary_evidence', [])))
                source, = (row for row in note['supplementary_evidence']
                           if row.get('archive_document_id') == document_id)
                self.assertIn(locator, source['locator'])
                cursor, = (index for index, row in enumerate(events) if row.get('archive_entry_id') == document_id)
                frame = replay.preview_pinned(current, cursor)['replay']
                self.assertEqual(frame['event']['date'], date)
                self.assertFalse(frame['event_binding_status']['live_deployment'])
                result = _native_tool_dispatch({'session': session}, {
                    'tool': 'get_afsim_observation', 'args': {'ids': [identity], 'detail': True},
                })
                self.assertTrue(result['ok'], result)
                unit, = result['history_replay']['units']
                coverage = unit['subordinate_coverage']
                self.assertTrue(coverage['unlisted_membership_unknown'])
                self.assertEqual(coverage['source_scope_review'], note)
        conclusion, = (row for row in events if row.get('event_key') == 'WH-Tianjiazhen-Sep29-account')
        cursor = events.index(conclusion)
        links = replay.preview_pinned(current, cursor)['replay']['related_documents']
        entry, = (link for link in links if link['id'] == 'wh-tianjia-oct03-li-after-action-catalogue')
        filing = replay.preview_pinned(current, entry['cursor'])['replay']['event']
        self.assertEqual(filing['date'], '1938-10-03')
        self.assertFalse(filing['sources'][0]['original_archive_examined'])

    def test_zhongshan_sources_keep_sinking_site_and_display_site_distinct(self):
        from gentactix import historical_links, history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        previous, current = (replay.pin(battle, version=v) for v in ('1.6.9', '1.6.10'))
        self.assertEqual(previous['initial']['definition']['units'], current['initial']['definition']['units'])
        document_ids = ('wh-zhongshan-jinkou-oct24', 'wh-zhongshan-conservation-1997')
        events = current['pack']['events']
        self.assertEqual([e for e in events if e.get('archive_entry_id') not in document_ids],
                         previous['pack']['events'])
        phase_id = 'zhongshan_warship_archive'
        old_phases = previous['initial']['definition']['phases']
        self.assertEqual([p for p in current['initial']['definition']['phases'] if p['id'] != phase_id],
                         old_phases)
        cursors = [next(i for i, event in enumerate(events) if event.get('archive_entry_id') == identity)
                   for identity in document_ids]
        sinking, conservation = [replay.preview_pinned(current, cursor)['replay'] for cursor in cursors]
        self.assertEqual(sinking['event']['date'], '1938-10-24')
        self.assertEqual(conservation['event']['date'], '1997-01')
        place, = sinking['document_places']
        self.assertEqual(place['name'], '金口江面')
        mention, = place['unit_mentions']
        self.assertEqual(mention['name'], '中山舰')
        self.assertNotIn('roster_unit_id', mention)
        self.assertFalse(sinking['event_binding_status']['live_deployment'])
        self.assertEqual([p['name'] for p in conservation['document_places']], ['武昌', '金口陈列地'])
        narrative, = [i for i, event in enumerate(events)
                      if event['date_label'] == '1938-10-24 · 当日' and event['event'].startswith('中山舰')]
        related, = replay.preview_pinned(current, narrative)['replay']['related_documents']
        self.assertEqual((related['id'], related['cursor']), (document_ids[0], cursors[0]))
        world = replay.frame_pinned(current, 0)
        numbers = historical_links.observation({'war_state': world}, {'kind': 'measurements', 'phase_id': phase_id})
        measurement, = numbers['measurements']
        self.assertEqual(numbers['units'], [])
        self.assertEqual((measurement['quantity']['lower'], measurement['statistic']), (25, 'reported_fatalities'))
        figure, = replay.figure_observation(world, {'query': measurement['id']})['figures']
        self.assertEqual(figure['archive_entry_id'], document_ids[0])

    def test_hankou_civic_sources_distinguish_a_plan_an_account_and_published_reporting(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('1.6.20', '1.6.21'))
        excluded = {'version', 'sources', 'archive_entries', 'archive_document_links',
                    'archive_document_reported_dates', 'phases'}
        self.assertEqual(*({k: v for k, v in a['initial']['definition'].items() if k not in excluded}
                           for a in (old, new)))
        account, paper = 'wh-hankou-ristaino-civic-transition', 'wh-hankou-otago-oct26-dispatch'
        prior, revised = (a['initial']['definition']['phases'] for a in (old, new))
        self.assertEqual(prior, [
            {**phase, 'archive_document_ids': phase['archive_document_ids'][:-2]}
            if phase['id'] == 'hankou_relief_followup_archive' else phase for phase in revised])
        appendix, = [phase for phase in revised if phase['id'] == 'hankou_relief_followup_archive']
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(appendix['archive_document_ids'][-2:], [account, paper])
        events = new['pack']['events']
        self.assertEqual(old['pack']['events'],
                         [e for e in events if e.get('archive_entry_id') not in {account, paper}])

        def view(identity):
            cursor, = [i for i, e in enumerate(events) if e.get('archive_entry_id') == identity]
            return replay.preview_pinned(new, cursor)['replay']

        planned = view('wh-hankou-civil-report-oct25')
        later = view(account)
        printed = view(paper)
        proposal, = planned['document_reported_dates']
        self.assertEqual(proposal['kind'], 'planned')
        self.assertIn(account, {row['id'] for row in planned['related_documents']})
        self.assertEqual(later['event']['date_label'], '日期未定')
        self.assertEqual([row['bounds'] for row in later['document_reported_dates']],
                         [['1938-10-25', '1938-10-25'], None])
        self.assertEqual(printed['event']['date'], '1938-10-27')
        self.assertEqual([row['bounds'] for row in printed['document_reported_dates']],
                         [['1938-10-26', '1938-10-26']])
        for result in (later, printed):
            self.assertFalse(result['event_binding_status']['live_deployment'])
            self.assertNotIn('historical_binding', result['event'])
        world = replay.frame_pinned(new, 0)
        for day, role, target in (('1938-10-25', 'reported', account),
                                   ('1938-10-26', 'reported', paper),
                                   ('1938-10-27', 'entry', paper)):
            result = replay.document_observation(world, {
                'query': day, 'date_role': role, 'limit': 8, 'phase_id': 'hankou_relief_followup_archive',
            })
            ids = {row['id'] for row in result['documents']}
            self.assertIn(target, ids)
            if role == 'reported' and target == account:
                self.assertNotIn(paper, ids)

    def test_zhongshan_reported_dates_separate_sinking_preservation_and_opening(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old, new = (replay.pin(battle, version=v) for v in ('1.6.19', '1.6.20'))
        self.assertEqual(old['pack'], new['pack'])
        exclude = {'version', 'archive_document_reported_dates'}
        self.assertEqual(*({k: v for k, v in row['initial']['definition'].items() if k not in exclude}
                           for row in (old, new)))
        history, preservation = 'wh-zhongshan-jinkou-oct24', 'wh-zhongshan-conservation-1997'
        expected = {
            history: [['1938-10-24', '1938-10-24']],
            preservation: [['1997-01-01', '1997-01-31'], ['1999-11-01', '1999-11-30'],
                           ['2008-05-15', '2008-05-25'], ['2011-09-26', '2011-09-26']],
        }
        for identity, ranges in expected.items():
            cursor, = [i for i, event in enumerate(new['pack']['events'])
                       if event.get('archive_entry_id') == identity]
            before, after = (replay.preview_pinned(row, cursor)['replay'] for row in (old, new))
            self.assertEqual(before['event'], after['event'])
            self.assertEqual([d['bounds'] for d in after['document_reported_dates']], ranges)
            self.assertTrue(all(d['kind'] == 'reported' and d['sources'][0]['locator']
                                for d in after['document_reported_dates']))
            self.assertFalse(after['event_binding_status']['live_deployment'])
        for date, target in (('1938-10-24', history), ('1999-11-05', preservation),
                             ('2011-09-26', preservation)):
            hits = []
            for archive in (old, new):
                world = replay.frame_pinned(archive, 0)
                page = replay.document_observation(world, {
                    'query': date, 'date_role': 'reported', 'phase_id': 'zhongshan_warship_archive',
                })
                hits.append({row['id'] for row in page['documents']})
            self.assertNotIn(target, hits[0])
            self.assertIn(target, hits[1])

    def test_document_filing_dates_agree_in_preview_timeline_and_native_readers(self):
        from gentactix import history_replay as replay

        cases = (
            ('抗日战争-台儿庄战役-1938.03.23至1938.04.07', '1.1.4',
             'tez-retro-march23-27', 'tez_dated_accounts_archive', '2025-08-05 · 未载钟点',
             '1938-03-23至1938-04-12', 'disjoint', 'after_phase'),
            ('红军长征-百丈关战役-1935.11', '1.3.3',
             'baizhang-xu-nov19-seven-days', 'baizhang_period_documents', '1986年9月',
             '1935年10月24日至11月下旬及后出回顾', 'incomparable', None),
        )
        for battle, edition, identity, phase_id, date_label, phase_date, relation, order in cases:
            with self.subTest(document=identity):
                archive = replay.pin(battle, version=edition)
                cursor, = (index for index, item in enumerate(archive['pack']['events'])
                           if item.get('archive_entry_id') == identity)
                preview = replay.preview_pinned(archive, cursor)
                contexts = preview['timeline']['document_phase_dates']
                record, = (item for item in contexts if item['phase_id'] == phase_id)
                self.assertEqual(record['phase_date'], phase_date)
                self.assertEqual(record['document_date'], date_label)
                self.assertEqual(record['relation'], relation)
                self.assertEqual(record.get('disjoint_order'), order)
                self.assertFalse(preview['replay']['event_binding_status']['live_deployment'])
                self.assertTrue(record['phase_scope'])
                self.assertTrue(record['phase_date_sources'])
                self.assertTrue(all(source['url'] and source['locator'] for source in record['phase_date_sources']))
                world = replay.frame_pinned(archive, cursor)
                self.assertNotIn('document_phase_dates', world['history_replay'])
                self.assertEqual(replay.timeline_context(world), preview['timeline'])
                document, = replay.document_observation(world, {'query': identity, 'phase_id': phase_id})['documents']
                self.assertEqual(document['document_phase_dates'], contexts)
                event, = replay.event_observation(world, {'query': identity})['events']
                self.assertEqual(event['document_phase_dates'], contexts)
                narrative = next(index for index, item in enumerate(archive['pack']['events'])
                                 if not item.get('archive_entry_id'))
                self.assertNotIn('document_phase_dates', replay.preview_pinned(archive, narrative)['timeline'])

    def test_linked_statistics_explain_the_phase_and_period_separately(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        archive = replay.pin(battle, version='2.3.3')
        identity = 'wjl-guo-period-statistics'
        cursor = next(i for i, event in enumerate(archive['pack']['events']) if event.get('archive_entry_id') == identity)
        preview = replay.preview_pinned(archive, cursor)
        self.assertNotIn('measurement_periods', preview['replay'])
        self.assertEqual(preview['replay']['event']['date_label'], '日期未定')
        contexts = {row['measurement_id']: row for row in preview['measurement_periods']}
        self.assertEqual(set(contexts), {'WJL-M-66-participants', 'WJL-M-66-casualties',
                                        'WJL-M-74-participants', 'WJL-M-74-losses'})
        self.assertEqual(contexts['WJL-M-66-participants']['phase']['date_label'], '1938-10-12')
        self.assertEqual(contexts['WJL-M-66-participants']['period']['label'], '1938-10-07至1938-10-12')
        self.assertEqual(contexts['WJL-M-66-participants']['relation'], 'partial_overlap')
        self.assertEqual(contexts['WJL-M-74-losses']['phase']['date_label'], '1938-10-16至1938-10-17')
        self.assertEqual(contexts['WJL-M-74-losses']['period']['label'], '1938-09-30至1938-10-15')
        self.assertEqual(contexts['WJL-M-74-losses']['relation'], 'disjoint')
        self.assertEqual(contexts['WJL-M-74-losses']['disjoint_order'], 'before_phase')
        world = replay.frame_pinned(archive, cursor)
        self.assertNotIn('measurement_periods', world['history_replay'])
        docs, = replay.document_observation(world, {'query': identity, 'limit': 4})['documents']
        self.assertEqual(docs['measurement_periods'], preview['measurement_periods'])
        self.assertNotIn('document_phase_dates', docs)
        first, = replay.document_observation(world, {'query': identity, 'limit': 1})['documents']
        self.assertEqual(first, docs)
        self.assertEqual([row['measurement_id'] for row in first['measurement_periods']],
                         [row['figure_id'] for row in first['related_figures']])
        statistic, = replay.figure_observation(world, {'query': 'WJL-M-74-losses'})['figures']
        self.assertEqual(statistic['measurement_period'], contexts['WJL-M-74-losses'])

    def test_archival_event_search_finds_document_by_attached_figure(self):
        from gentactix import history_replay

        battle = '抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31'
        world = history_replay.frame_pinned(history_replay.pin(battle, version='1.2.4'), 0)
        old_world = history_replay.frame_pinned(history_replay.pin(battle, version='1.2.2'), 0)
        baseline = copy.deepcopy(world)
        for query in ('panmunjom-sept28-proposals', '9月28日提出的追加备选方案数'):
            with self.subTest(query=query):
                result, = history_replay.event_observation(world, {'query': query})['events']
                self.assertEqual(result['archive_entry_id'], 'panmunjom-recess-1952-10-08')
                self.assertFalse(result['event_binding_status']['live_deployment'])
                self.assertEqual(history_replay.event_observation(old_world, {'query': query})['total'], 0)
        first = history_replay.event_observation(world, {'limit': 1})
        old_token = history_replay._digest({'kind': 'events', 'dataset_hash': first['dataset_hash'],
                                            'limit': 1, 'query': ''})
        with self.assertRaisesRegex(ValueError, '请从第一页读取'):
            history_replay.event_observation(world, {**first['next_args'], 'view_version': old_token})
        self.assertEqual(history_replay.event_observation(world, first['next_args'])['events'][0]['entry_number'], 2)
        self.assertEqual(world, baseline)

    def test_native_event_search_finds_operation_citation_in_bound_version(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay',
                   'war_state': replay.frame_pinned(replay.pin(battle, version='2.3.5'), 0)}
        query = '国家档案局万家岭专题导言第二段，10月初第32军等部、日军第27师团一部与白水街的记载'
        args = {'kind': 'events', 'query': query, 'limit': 1}
        before = copy.deepcopy(session)
        result = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})
        row, = result['events']
        self.assertTrue(result['ok'] and result['readonly'])
        self.assertEqual(row['source_operation_id'], 'WJL-Baishuijie-early-Oct-account')
        self.assertIn('白水街', row['places'])
        self.assertNotIn(query, [source.get('locator') for source in row['sources']])
        self.assertIn(query, [source['locator'] for source in row['operation_sources']])
        self.assertFalse(row['event_binding_status']['live_deployment'])
        self.assertEqual(session, before)

        identity = {'kind': 'events', 'dataset_hash': result['dataset_hash'], 'query': replay._archive_search_text(query),
                    'limit': 1, 'search_version': 'citation-evidence-1'}
        with self.assertRaisesRegex(ValueError, '请从第一页读取'):
            replay.event_observation(session['war_state'], {**args, 'view_version': replay._digest(identity)})
        old = replay.frame_pinned(replay.pin(battle, version='2.3.4'), 0)
        self.assertEqual(replay.event_observation(old, args)['total'], 0)

    def test_native_event_search_indexes_frozen_transition_terms_and_rejects_old_pages(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay
        from verify_reunion_scopes import BATTLE

        current = replay.frame_pinned(replay.pin(BATTLE, version='1.5.6'), 0)
        old = replay.frame_pinned(replay.pin(BATTLE, version='1.5.5'), 0)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': current}
        saved = copy.deepcopy(session)
        for query in ('编制改编', 'reorganization', 'LM15-Jul5-front2-reorganization',
                      '各部实际报到', '正文7月5日段，改编命令转录及其后说明'):
            with self.subTest(query=query):
                args = {'kind': 'events', 'query': query, 'limit': 1, 'unit_id': 're.red.corps2'}
                result = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})
                row, = result['events']
                self.assertTrue(result['ok'] and result['readonly'])
                self.assertEqual(row['source_operation_id'], 'LM15-Jul5-organization')
                self.assertEqual(row['transitions'][0]['kind'], 'reorganization')
                self.assertFalse(row['event_binding_status']['live_deployment'])
                self.assertEqual(replay.event_observation(old, args)['total'], 0)
                other_unit = {**args, 'unit_id': 're.red.front1'}
                self.assertEqual(replay.event_observation(current, other_unit)['total'], 0)

        args = {'kind': 'events', 'query': 'LM15_GANZI_XIANGXI', 'limit': 1}
        first = replay.event_observation(current, args)
        second = replay.event_observation(current, first['next_args'])
        third = replay.event_observation(current, second['next_args'])
        results = first['events'] + second['events'] + third['events']
        self.assertEqual(first['total'], 3)
        self.assertEqual(len({row['entry_number'] for row in results}), 3)
        self.assertIsNone(third['next_args'])
        self.assertEqual(sum(bool(row.get('transitions')) for row in results), 1)
        prev_key = {'kind': 'events', 'dataset_hash': first['dataset_hash'], 'limit': 1,
                    'query': replay._archive_search_text(args['query']), 'search_version': 'operation-citations-1'}
        with self.assertRaisesRegex(ValueError, '请从第一页读取'):
            replay.event_observation(current, {**first['next_args'], 'view_version': replay._digest(prev_key)})
        self.assertEqual(session, saved)

    def test_native_event_search_reports_only_direct_unit_transitions(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        battle = '红军长征-红二十五军长征-1934.11.16至1935.09.16'
        operation = 'LM09-RED25-yongping-formation-reference-0918'
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay',
                   'war_state': replay.frame_pinned(replay.pin(battle, version='1.6.6'), 0)}
        saved = copy.deepcopy(session)

        def invoke(**args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'events', 'query': operation, **args},
            })

        for unit, side in (('r25.red.army25', 'from'), ('r25.red.div75', 'to'), ('r25.red.corps15', None)):
            with self.subTest(unit=unit):
                result = invoke(unit_id=unit)
                self.assertTrue(result['ok'] and result['readonly'], result)
                event, = result['events']
                self.assertEqual(event['entry_number'], 14)
                self.assertEqual(event['source_operation_id'], operation)
                self.assertEqual(len(event['transitions']), 3)
                if side:
                    direct, = event['unit_transitions']
                    expected, = [row for row in event['transitions'] if row['id'] == 'yongping-army25-division75']
                    self.assertTrue(expected['sources'])
                    self.assertEqual(direct, {**expected, 'unit_side': side})
                else:
                    self.assertEqual(event['unit_transitions'], [])
        self.assertNotIn('unit_transitions', invoke()['events'][0])
        self.assertEqual(session, saved)
        session['war_state'] = replay.frame_pinned(replay.pin(battle, version='1.6.5'), 0)
        self.assertFalse(invoke(unit_id='r25.red.div75')['ok'])
        self.assertEqual(invoke(unit_id='r25.red.army25')['total'], 0)

    def test_native_event_search_filters_exact_roster_identity(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay',
                   'war_state': replay.frame_pinned(replay.pin(battle, version='2.3.5'), 0)}
        before = copy.deepcopy(session)

        def invoke(**args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'events', **args},
            })

        unit = 'ww2.cn.army32'
        first = invoke(unit_id=unit, limit=1)
        self.assertTrue(first['ok'] and first['readonly'], first)
        self.assertEqual(first['total'], 2)
        self.assertEqual(first['events'][0]['source_operation_id'], 'WJL-Baishuijie-early-Oct-account')
        self.assertEqual(first['next_args']['unit_id'], unit)
        second = invoke(**first['next_args'])
        self.assertEqual(second['events'][0]['archive_entry_id'], 'wjl-saac-opening-overview')
        self.assertIsNone(second['next_args'])
        self.assertFalse(invoke(**{**first['next_args'], 'unit_id': 'ww2.jp.division27'})['ok'])
        self.assertFalse(invoke(unit_id='第32军')['ok'])
        self.assertFalse(invoke(unit_id=None)['ok'])

        scoped = invoke(unit_id=unit, query='WJL-Baishuijie-early-Oct-account')
        self.assertEqual(scoped['total'], 1)
        self.assertEqual(scoped['unfiltered_args']['unit_id'], unit)
        self.assertEqual(invoke(**scoped['unfiltered_args'])['total'], 2)
        self.assertEqual(invoke(unit_id='ww2.cn.army66', query='WJL-Baishuijie-early-Oct-account')['total'], 0)
        self.assertEqual(session, before)

        old = replay.frame_pinned(replay.pin(battle, version='2.3.4'), 0)
        prior = replay.event_observation(old, {'unit_id': unit})
        self.assertEqual([event['archive_entry_id'] for event in prior['events']], ['wjl-saac-opening-overview'])

    def test_archival_event_search_projects_only_returned_frames(self):
        from gentactix import historical_links, history_replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        world = history_replay.frame_pinned(history_replay.pin(battle, version='1.6.3'), 0)
        for query in ('', '第90师', 'ww2.cn.division90'):
            with (self.subTest(query=query),
                  patch.object(historical_links, 'frame_binding', wraps=historical_links.frame_binding) as binding):
                first = history_replay.event_observation(world, {'query': query, 'limit': 1})
                self.assertGreater(first['total'], 1)
                self.assertEqual(binding.call_count, 1)
                second = history_replay.event_observation(world, first['next_args'])
                self.assertEqual(binding.call_count, 2)
                self.assertGreater(second['events'][0]['entry_number'], first['events'][0]['entry_number'])

    def test_native_archive_events_attach_reviews_without_changing_frozen_search(self):
        from backend.main import _native_tool_dispatch
        from gentactix import historical_initial, historical_reviews, history_replay

        battle = '红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12'
        archive = history_replay.pin(battle, version='1.4.2')
        world = history_replay.frame_pinned(archive, 0)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world}
        before = copy.deepcopy(session)

        def invoke(args):
            return _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})

        args = {'kind': 'events', 'query': '1935-07', 'limit': 1}
        first = invoke(args)
        self.assertTrue(first['ok'])
        second = invoke(first['next_args'])
        self.assertTrue(second['ok'])
        reviewed, = second['events']
        self.assertEqual(reviewed['date_label'], '1935-07-21 · 未载钟点')
        self.assertEqual(reviewed['event_binding_status']['binding'], 'event_unbound')
        review = reviewed['archive_review']
        cursor = reviewed['entry_number'] - 1
        self.assertEqual(review['event_digest'], historical_initial.digest(archive['pack']['events'][cursor]))
        self.assertEqual(review['evidence'], reviewed['sources'])
        self.assertEqual([source['id'] for source in review['supplementary_evidence']],
                         ['LM06_LUHUA_PERIOD_12371'])
        self.assertIn('21日至22日', review['reason'])
        receipts = [(args, first, {}), (first['next_args'], second, {})]
        self.assertEqual(history_replay.read_evidence_links(world, receipts), {
            'dataset_hash': world['history_replay']['dataset_hash'],
            'cursors': [first['events'][0]['entry_number'] - 1, cursor],
        })
        self.assertIn('archive_review', history_replay.analysis_prompt(world, '会议日期', tools_available=True))
        with patch.object(historical_reviews, 'read_profile', side_effect=ValueError('错误的复核登记')):
            unavailable = invoke(first['next_args'])
        self.assertTrue(unavailable['ok'])
        self.assertTrue(unavailable['archive_review_unavailable'])
        self.assertEqual(unavailable['events'], [{k: v for k, v in reviewed.items() if k != 'archive_review'}])
        self.assertEqual(unavailable['view_version'], second['view_version'])
        self.assertEqual(invoke({'kind': 'events', 'query': '会议结束或任命生效钟点未载'})['total'], 0)
        self.assertEqual(session, before)

    def test_native_archive_event_search_finds_review_citations_and_rejects_stale_pages(self):
        from backend.main import _native_tool_dispatch
        from gentactix import historical_reviews, history_replay

        battle = '红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12'
        world = history_replay.frame_pinned(history_replay.pin(battle, version='1.4.2'), 0)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world}
        before = copy.deepcopy(session)
        profile = world['historical_initial']['profile_id']
        reviews = historical_reviews.read_profile(profile)
        source_id = 'LM06_LUHUA_PERIOD_12371'
        digest, = [digest for digest, note in reviews.items()
                   if any(source['id'] == source_id for source in note.get('supplementary_evidence', []))]
        source, = reviews[digest]['supplementary_evidence']

        def invoke(args):
            return _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})

        for query in (source['id'].lower(), source['title'], source['locator'], source['scope']):
            with self.subTest(query=query):
                first = invoke({'kind': 'events', 'query': query})
                hit, = first['events']
                self.assertEqual(hit['archive_review']['event_digest'], digest)
                self.assertEqual(hit['archive_review']['supplementary_evidence'], [source])
                self.assertEqual(hit['event_binding_status']['binding'], 'event_unbound')
                self.assertEqual(history_replay.read_evidence_links(world, [({'kind': 'events'}, first, {})]),
                                 {'dataset_hash': first['dataset_hash'], 'cursors': [hit['entry_number'] - 1]})

        scoped = invoke({'kind': 'events', 'query': source_id, 'unit_id': 'mg.red.army1'})
        self.assertTrue(scoped['ok'])
        self.assertEqual(scoped['total'], 0)

        changed = copy.deepcopy(reviews)
        changed[digest]['supplementary_evidence'][0]['locator'] = '1935-06-29'
        args = {'kind': 'events', 'query': '1935-06-29', 'limit': 1}
        frozen = invoke(args)
        self.assertEqual(frozen['total'], 1)
        with patch.object(historical_reviews, 'read_profile', return_value=changed):
            extended = invoke(args)
            self.assertEqual(extended['total'], 2)
            self.assertEqual(extended['events'], frozen['events'])
            second = invoke(extended['next_args'])
            self.assertEqual(second['events'][0]['archive_review']['event_digest'], digest)
        rejected = invoke(extended['next_args'])
        self.assertFalse(rejected['ok'])
        self.assertIn('从第一页', rejected['error'])
        with patch.object(historical_reviews, 'read_profile', side_effect=ValueError('复核暂不可读')):
            self.assertEqual(invoke(args)['events'], [
                {k: v for k, v in hit.items() if k != 'archive_review'} for hit in frozen['events']
            ])
            unavailable = invoke({'kind': 'events', 'query': source_id})
            self.assertTrue(unavailable['archive_review_unavailable'])
            self.assertEqual(unavailable['total'], 0)
        unrelated = copy.deepcopy(reviews)
        unrelated[digest]['source_ids'] = ['unrelated-citation']
        with patch.object(historical_reviews, 'read_profile', return_value=unrelated):
            unavailable = invoke({'kind': 'events', 'query': source_id})
            self.assertTrue(unavailable['archive_review_unavailable'])
            self.assertEqual(unavailable['total'], 0)
        self.assertEqual(session, before)

    def test_native_review_source_search_pages_two_frozen_entries_from_one_publication(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '抗日战争-缅北滇西反攻总览-1943.10至1945.03'
        world = history_replay.frame_pinned(history_replay.pin(battle, version='1.1.2'), 0)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world}
        before = copy.deepcopy(session)
        context = {'session': session}
        query = {'kind': 'events', 'query': 'AJ19_CMH_REGULAR_CONVOYS', 'limit': 1}
        receipts = []
        for day in ('1945年3月 · 月内', '1945-01-27 · 当日'):
            page = _native_tool_dispatch(context, {'tool': 'retrieve_history', 'args': query})
            self.assertTrue(page['ok'] and page['readonly'])
            self.assertEqual(page['total'], 2)
            hit, = page['events']
            self.assertEqual(hit['date_label'], day)
            self.assertEqual(hit['event_binding_status']['binding'], 'event_unbound')
            receipts.append((query, page, {}))
            query = page['next_args']
        self.assertIsNone(query)
        self.assertEqual(history_replay.read_evidence_links(world, receipts), {
            'dataset_hash': world['history_replay']['dataset_hash'], 'cursors': [3, 5],
        })
        self.assertEqual(session, before)

    def test_document_place_validation_requires_same_document_evidence(self):
        from gentactix import historical_initial, history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        snapshot = history_replay.pin(battle, version='1.6.4')['initial']
        definition = copy.deepcopy(snapshot['definition'])
        reference = definition['archive_document_places']['tokyo-bay-instrument'][0]
        reference['coordinates'] = [0, 0]
        with self.assertRaisesRegex(ValueError, '只登记名称、范围和出处'):
            historical_initial.validate_definition(definition)
        reference.pop('coordinates')
        reference['source_ids'] = ['AJ20_SAAC_ZHIJIANG']
        historical_initial.validate_definition(definition)
        with self.assertRaisesRegex(ValueError, '唯一且可定位的固定出处'):
            history_replay._author_pack(battle, {**snapshot, 'definition': definition})

        battle = '抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27'
        archive = history_replay.pin(battle, version='1.4.4')
        cursor = next(i for i, event in enumerate(archive['pack']['events'])
                      if event.get('archive_entry_id') == 'armistice-entry-into-effect')
        record = history_replay.preview_pinned(archive, cursor)['replay']
        self.assertTrue(record['related_documents'])
        self.assertNotIn('document_places', record)
        self.assertEqual(record['event_binding_status']['geography_reference'], 'none')

    def test_related_documents_use_pinned_cursors_and_source_locations(self):
        from gentactix import history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        old = history_replay.pin(battle, version='1.6.2')
        new = history_replay.pin(battle, version='1.6.3')
        self.assertEqual(old['pack'], new['pack'])
        cursors = {event['archive_entry_id']: cursor for cursor, event in enumerate(new['pack']['events'])
                   if 'archive_entry_id' in event}
        first, second = cursors['guangzhou-ceremony'], cursors['shantou-ceremony']
        for origin, target in ((first, second), (second, first)):
            with self.subTest(origin=origin):
                self.assertNotIn('related_documents', history_replay.preview_pinned(old, origin)['replay'])
                record = history_replay.preview_pinned(new, origin)['replay']
                related, = record['related_documents']
                self.assertEqual(related['cursor'], target)
                self.assertEqual(related['id'], new['pack']['events'][target]['archive_entry_id'])
                self.assertEqual(related['date_label'], new['pack']['events'][target]['date_label'])
                self.assertTrue(all(ref.get('locator') and ref.get('url') for ref in related['sources']))
                world = history_replay.frame_pinned(new, 0)
                saved = copy.deepcopy(world)
                for lookup, field in ((history_replay.document_observation, 'documents'),
                                      (history_replay.event_observation, 'events')):
                    answer = lookup(world, {'query': record['event']['archive_entry_id']})
                    hit, = answer[field]
                    self.assertEqual(hit['related_documents'], [related])
                self.assertEqual(world, saved)

    def test_document_links_reject_unknown_endpoints_duplicates_and_missing_citations(self):
        from gentactix import historical_initial, history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        snapshot = history_replay.pin(battle, version='1.6.3')['initial']
        base = snapshot['definition']
        wrong_endpoint = copy.deepcopy(base)
        wrong_endpoint['archive_document_links'][0]['document_ids'][1] = 'unknown-document'
        with self.assertRaisesRegex(ValueError, '同版两个不同条目'):
            historical_initial.validate_definition(wrong_endpoint)
        duplicate = copy.deepcopy(base)
        reverse = copy.deepcopy(duplicate['archive_document_links'][0])
        reverse['document_ids'].reverse()
        duplicate['archive_document_links'].append(reverse)
        with self.assertRaisesRegex(ValueError, '只能登记一次关系'):
            historical_initial.validate_definition(duplicate)
        unresolved = copy.deepcopy(base)
        unresolved['archive_document_links'][0]['evidence'][0]['source_id'] = 'unknown-source'
        historical_initial.validate_definition(unresolved)
        with self.assertRaisesRegex(ValueError, '缺少唯一且可定位的固定出处'):
            history_replay._author_pack(battle, {**snapshot, 'definition': unresolved})

    def test_registered_versions_create_new_replays_without_the_editable_corpus(self):
        from gentactix import historical_initial, history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        first = history_replay.pin(battle, version='1.3.0')
        previous = history_replay.pin(battle, version='1.4.0')
        version = historical_initial.versions(battle)[-1]['version']
        latest = history_replay.pin(battle, version=version)
        self.assertNotEqual(first['pack']['dataset_hash'], latest['pack']['dataset_hash'])
        with patch.object(history_replay, 'dataset', side_effect=AssertionError('读取可编辑资料目录')):
            self.assertEqual(history_replay.pin(battle, version='1.3.0'), first)
            self.assertEqual(history_replay.pin(battle, version='1.4.0'), previous)
            self.assertEqual(history_replay.pin(battle, version=version), latest)
        with (patch.object(history_replay, '_read_frozen_registry', return_value={
                'format': history_replay.FROZEN_SOURCE_FORMAT, 'profiles': {}}),
              patch.object(history_replay, '_author_pack', side_effect=AssertionError('缺少登记时不得重编')) as author):
            with self.assertRaisesRegex(ValueError, '缺少封存登记'):
                history_replay.pin(battle, version=version)
            author.assert_not_called()

    def test_registered_source_pack_missing_corrupt_or_misbound_rejects_fallback(self):
        from gentactix import history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        snapshot = history_replay.pin(battle, version='1.4.0')
        source = snapshot['pack']
        with tempfile.TemporaryDirectory() as target, patch.object(
                history_replay, 'FROZEN_SOURCE_DIR', Path(target)), patch.object(
                    history_replay, 'dataset', side_effect=AssertionError('不得回退到实时资料')):
            directory = Path(target)
            index = directory / 'index.json'
            record = {'definition_hash': snapshot['initial']['definition_hash'],
                      'pack_hash': source['dataset_hash']}
            registry = {'format': history_replay.FROZEN_SOURCE_FORMAT,
                        'profiles': {'AJ20-reception': {'1.4.0': record}}}
            with self.assertRaisesRegex(ValueError, '封存索引缺失'):
                history_replay.pin(battle, version='1.4.0')
            index.write_text(json.dumps(registry), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '封存包缺失'):
                history_replay.pin(battle, version='1.4.0')
            path = directory / (source['dataset_hash'] + '.json')
            path.write_text(json.dumps(dict(source, outcome='被改写的内容')), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '来源包摘要不一致'):
                history_replay.pin(battle, version='1.4.0')
            record['definition_hash'] = '0' * 64
            index.write_text(json.dumps(registry), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '该版本初态摘要不一致'):
                history_replay.pin(battle, version='1.4.0')

    def test_document_references_preserve_source_precision(self):
        from gentactix import history_replay

        cases = (
            ('红军长征-强渡乌江-1935.01.01至1935.01.06', '1.1.2', '1.1.3',
             'houchang-reporting-decision-account', '猴场', '1934-12-31至1935-01-01',
             '时段', 'LM_GZ_MEETINGS'),
            ('红军长征-四渡赤水-1935.01.19至1935.03.22', '1.4.0', '1.4.1',
             'zhaxi-resolution-adoption-account', '大河滩', '1935-02-08',
             '日', 'LM_YN_ZHAXI'),
            ('红军长征-中央红军巧渡金沙江-1935.05.03至1935.05.09', '1.3.0', '1.3.1',
             'jinsha-april29-directive-account', '鲁口哨', '1935-04-29',
             '日', 'JS35_YN2025'),
            ('抗日战争-全面反攻与受降总览-1945.08至1945.09', '1.6.1', '1.6.2',
             'august-10-11-reception-notices-account', '朱德连续发布', '1945-08-10至1945-08-11',
             '日期范围', 'A34'),
        )
        for battle, old_version, new_version, identity, query, day, precision, source_id in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version=old_version)
                new = history_replay.pin(battle, version=new_version)
                labeled = [event for event in new['pack']['events'] if event.get('archive_entry_id') == identity]
                self.assertEqual(len(labeled), 1)
                self.assertEqual(labeled[0]['date'], day)
                self.assertEqual(labeled[0]['precision'], precision)
                entries = copy.deepcopy(new['pack']['events'])
                registered, = [event for event in entries if event.get('archive_entry_id') == identity]
                registered.pop('archive_entry_id')
                self.assertEqual(entries, old['pack']['events'])
                self.assertEqual(new['pack']['figures'], old['pack']['figures'])
                for field in ('units', 'phases'):
                    self.assertEqual(new['initial']['definition'][field], old['initial']['definition'][field])
                old_world = history_replay.frame_pinned(old, 0)
                self.assertEqual(history_replay.document_observation(old_world, {'query': query})['total'], 0)
                world = history_replay.frame_pinned(new, 0)
                documents = history_replay.document_observation(world, {'query': query})['documents']
                self.assertEqual([entry['id'] for entry in documents], [identity])
                receipt = history_replay.preview_pinned(new, documents[0]['entry_number'] - 1)['replay']
                self.assertEqual(receipt['event_binding_status']['binding'], 'archive_document')
                self.assertFalse(receipt['event_binding_status']['live_deployment'])
                self.assertNotIn('source_operation', receipt)
                reference = next(ref for ref in documents[0]['sources'] if ref['id'] == source_id)
                self.assertTrue(reference['url'] and reference['locator'])
                self.assertIs(reference['original_archive_examined'], False)
                stored = next(ref for ref in labeled[0]['sources'] if ref['id'] == source_id)
                self.assertEqual(reference.get('evidence_type'), stored.get('evidence_type'))
                self.assertEqual(reference.get('evidence_kind'), stored.get('evidence_kind'))

    def test_inserting_an_archive_document_still_requires_date_ordering(self):
        from gentactix import historical_initial, history_replay

        battle = '红军长征-强渡乌江-1935.01.01至1935.01.06'
        definition = copy.deepcopy(history_replay.pin(battle, version='1.1.2')['initial']['definition'])
        self.assertNotIn('event_order', definition)
        definition['archive_entries'] = [{
            'id': 'houchang-document-fixture', 'date': '1935-01-01',
            'description': '测试新增文书条目。', 'evidence': [{
                'source_id': next(iter(definition['sources'])), 'locator': '测试出处位置',
            }],
        }]
        with self.assertRaisesRegex(ValueError, '文书史料需要按来源日期分组'):
            historical_initial.validate_definition(definition)

    def test_existing_documents_keep_dates_text_and_citations_in_new_versions(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        cases = (
            ('抗日战争-全面反攻与受降总览-1945.08至1945.09', '1.3.0', '1.4.0',
             ['rescript-broadcast', 'tokyo-bay-instrument', 'nanjing-surrender']),
            ('抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27', '1.2.0', '1.3.0',
             ['pow-repatriation-agreement', 'rhee-statement-on-prisoner-release',
              'armistice-signing', 'armistice-entry-into-effect']),
        )
        for battle, old_version, new_version, expected in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version=old_version)
                new = history_replay.pin(battle, version=new_version)
                entries = []
                for index, (earlier, current) in enumerate(zip(old['pack']['events'], new['pack']['events'], strict=True)):
                    entry_id = current.get('archive_entry_id')
                    if not entry_id or earlier.get('archive_entry_id'):
                        self.assertEqual(current, earlier)
                        continue
                    entries.append(entry_id)
                    self.assertEqual({key: value for key, value in current.items()
                                      if key != 'archive_entry_id'}, earlier)
                    view = history_replay.preview_pinned(new, index)['replay']
                    self.assertEqual(view['event_binding_status']['binding'], 'archive_document')
                    self.assertFalse(view['event_binding_status']['live_deployment'])
                self.assertEqual(entries, expected)

        world = history_replay.frame_pinned(new, 0)
        before = copy.deepcopy(world)
        result = _native_tool_dispatch({'session': {'war_state': world}}, {
            'tool': 'retrieve_history', 'args': {'kind': 'documents', 'query': '第 63 款'},
        })
        self.assertTrue(result['ok'], result)
        record, = result['documents']
        self.assertEqual(record['id'], 'armistice-entry-into-effect')
        self.assertEqual(record['date_label'], '1953-07-27 22时')
        self.assertIn('小时', record['precision'])
        self.assertTrue(all(ref['locator'] and ref['url'] for ref in record['sources']))
        self.assertEqual(world, before)

    def test_panmunjom_recess_is_a_document_with_its_own_date_and_scope(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31'
        old = history_replay.pin(battle, version='1.1.0')
        new = history_replay.pin(battle, version='1.2.0')
        for field in ('units', 'phases'):
            self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])
        entries = new['pack']['events']
        recess, = [entry for entry in entries if entry.get('archive_entry_id') == 'panmunjom-recess-1952-10-08']
        opening = next(entry for entry in entries if entry['date_label'] == '1952-09-18起')
        self.assertLess(entries.index(opening), entries.index(recess))
        self.assertEqual(recess['date_label'], '1952-10-08')
        view = history_replay.preview_pinned(new, entries.index(recess))['replay']
        self.assertEqual(view['event_binding_status']['binding'], 'archive_document')
        self.assertFalse(view['event_binding_status']['live_deployment'])
        world = history_replay.frame_pinned(new, 0)
        before = copy.deepcopy(world)
        result = _native_tool_dispatch({'session': {'war_state': world}}, {
            'tool': 'retrieve_history', 'args': {'kind': 'documents', 'query': '无限期休会'},
        })
        self.assertTrue(result['ok'], result)
        document, = result['documents']
        self.assertEqual(document['id'], recess['archive_entry_id'])
        self.assertTrue(document['sources'][0]['url'].endswith('/d286'))
        self.assertFalse(document['sources'][0]['original_archive_examined'])
        self.assertEqual(world, before)

    def test_jialing_newspaper_separates_publication_from_same_day_event(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '红军长征-嘉陵江战役-1935.03.28至1935.04.21'
        old = history_replay.pin(battle, version='1.1.0')
        new = history_replay.pin(battle, version='1.2.0')
        for field in ('units', 'phases'):
            self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])

        def entries(archive):
            return [row for row in archive['pack']['events']
                    if not (row.get('event_key') or row.get('archive_entry_id'))]

        self.assertEqual(len(entries(old)), 7)
        for earlier, current in zip(entries(old), entries(new), strict=True):
            self.assertEqual({k: v for k, v in current.items() if k != 'source_locator'},
                             {k: v for k, v in earlier.items() if k != 'source_locator'})
            prior_citation, = history_replay.event_citations(earlier)
            citation, = history_replay.event_citations(current)
            self.assertFalse(prior_citation.get('locator'))
            self.assertIn('第4版', citation['locator'])

        events = new['pack']['events']
        same_day = [(i, row) for i, row in enumerate(events) if row['date_label'].startswith('1935-04-10')]
        (field_index, field_record), (report_index, report_record) = same_day
        self.assertNotIn('archive_entry_id', field_record)
        self.assertEqual(report_record['archive_entry_id'], 'red-star-issue-14-jialing-report')
        self.assertEqual((field_record['precision'], report_record['precision']), ('日', '日'))
        self.assertLess(field_index, report_index)
        self.assertTrue(events[-1]['date_label'].startswith('1935-04-21'))

        world = history_replay.frame_pinned(new, field_index)
        session = {'war_state': world, 'turn_count': field_index, 'use_rag': True}
        saved = copy.deepcopy(session)
        result = _native_tool_dispatch({'session': session}, {
            'tool': 'retrieve_history', 'args': {'kind': 'documents', 'query': '第14期'},
        })
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['readonly'])
        report, = result['documents']
        self.assertEqual(report['id'], report_record['archive_entry_id'])
        self.assertTrue(report['sources'][0]['locator'])
        self.assertEqual(report['sources'][0]['evidence_kind'], 'archive_publication')
        self.assertFalse(report['sources'][0]['original_archive_examined'])
        self.assertEqual(session, saved)
        self.assertEqual(history_replay.document_observation(history_replay.frame_pinned(old, 0),
                                                             {'query': '第14期'})['documents'], [])

    def test_jinsha_replays_keep_document_and_completion_scopes_separate(self):
        from gentactix import history_replay

        central = '红军长征-中央红军巧渡金沙江-1935.05.03至1935.05.09'
        later = '红军长征-红二六军团抢渡金沙江-1936.04.25至1936.04.28'
        packs = {}
        for battle in (central, later):
            old = history_replay.pin(battle, version='1.1.0')
            new = history_replay.pin(battle, version='1.2.0')
            packs[battle] = new
            for field in ('units', 'phases'):
                self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])
            self.assertTrue(all(cite.get('url') and cite.get('locator')
                                for event in new['pack']['events']
                                for cite in history_replay.event_citations(event)))
            saved_operations = [event for event in old['pack']['events'] if event.get('event_key')]
            self.assertEqual([event for event in new['pack']['events'] if event.get('event_key')], saved_operations)

        central_world = history_replay.frame_pinned(packs[central], 0)
        before = copy.deepcopy(central_world)
        plan, progress = history_replay.document_observation(central_world, {})['documents']
        self.assertEqual((plan['id'], progress['id']),
                         ('jinsha1935-may2-plan-dispatch', 'jinsha1935-may5-progress-dispatch'))
        self.assertTrue(plan['date_label'].startswith('1935-05-02'))
        self.assertTrue(progress['date_label'].startswith('1935-05-05'))
        self.assertIn('渡毕对象为军委纵队', progress['event'])
        self.assertEqual(central_world, before)
        central_events = packs[central]['pack']['events']
        self.assertTrue(central_events[-1]['date_label'].startswith('1935-05-09'))
        self.assertNotIn('archive_entry_id', central_events[-1])

        later_frames = packs[later]['pack']['events']
        main, rear = later_frames[-2:]
        self.assertTrue(main['date_label'].startswith('1936-04-27'))
        self.assertIn('主力', main['event'])
        self.assertTrue(rear['date_label'].startswith('1936-04-28'))
        self.assertIn('后卫', rear['event'])
        self.assertEqual(main['variant_group'], rear['variant_group'])
        later_world = history_replay.frame_pinned(packs[later], 0)
        self.assertEqual(history_replay.document_observation(later_world, {})['documents'], [])

    def test_iron_archive_corrects_geography_and_separates_the_three_date_scopes(self):
        from gentactix import history_replay as replay

        battle = '抗美援朝-第五次战役-1951.04.22至1951.06.10'
        old = replay.pin(battle, version='2.3.3')
        new = replay.pin(battle, version='2.3.4')
        self.assertEqual(new['initial']['definition']['units'], old['initial']['definition']['units'])
        entering = 'KW05-Iron-new-line-Jun11'
        redeploying = 'KW05-Iron-withdraw-Jun12'

        def operation_frames(archive):
            events = archive['pack']['events']
            return {
                key: replay.preview_pinned(archive, next(i for i, event in enumerate(events)
                                                        if event.get('event_key') == key))['replay']
                for key in (entering, redeploying)
            }

        before = operation_frames(old)
        after = operation_frames(new)
        self.assertIn('铁原以南', before[entering]['event']['event'])
        self.assertIn('铁原北部', after[entering]['event']['event'])
        self.assertEqual([place['name'] for place in after[entering]['source_operation']['places']],
                         ['铁原城区', '铁原北部'])
        self.assertEqual(after[redeploying]['source_operation']['unit_ids'], ['kw.cn.corps63'])
        for frame in after.values():
            self.assertTrue(all(place['position'] is None for place in frame['source_operation']['places']))
            self.assertFalse(frame['event_binding_status']['live_deployment'])
        world = replay.frame_pinned(new, 0)
        sources = replay.document_observation(world, {'phase_id': 'iron_dates_archive', 'limit': 8})
        docs = {entry['id']: entry for entry in sources['documents']}
        self.assertEqual(docs['kw05-fifth-conclusion-scope']['date_label'], '1951-06-10 · 未载钟点')
        self.assertEqual(docs['kw05-iron-us-occupation-jun11']['date_label'], '1951-06-11 · 未载钟点')
        patrol = docs['kw05-iron-us-patrol-jun12']
        self.assertEqual(patrol['date_label'], '1951-06-12 · 未载钟点')
        self.assertTrue(all('roster_unit_id' not in mention for mention in patrol['document_places'][0]['unit_mentions']))
        self.assertNotEqual(after[redeploying]['event']['date_label'], patrol['date_label'])
        self.assertEqual(patrol['related_documents'][0]['id'], 'kw05-iron-us-occupation-jun11')

    def test_wuhan_relief_followup_keeps_reported_handover_and_publication_dates_distinct(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        current = replay.pin(battle, version='1.6.12')
        prior = replay.pin(battle, version='1.6.11')
        self.assertEqual(current['initial']['definition']['units'], prior['initial']['definition']['units'])
        self.assertEqual(current['initial']['definition']['phases'][:-1], prior['initial']['definition']['phases'])
        world = replay.frame_pinned(current, 0)
        old_world = replay.frame_pinned(prior, 0)
        saved = copy.deepcopy(world)
        records = {
            'wh-hankou-refugee-press-oct26': ('1938-10-26 · 未载钟点', 'within_phase', 'WH_PBH_OCT26', '10月25日'),
            'wh-hankou-refugee-report-oct27': ('1938-10-27 · 10:00', 'within_phase', 'WH_FRUS_341', '26日夜间'),
            'wh-hankou-refugee-committee-iln989': ('1938-11-26 · 未载钟点', 'disjoint', 'WH_ILN_1126', '10月26日'),
            'wh-hankou-water-report-iln988': ('1938-11-26 · 未载钟点', 'disjoint', 'WH_ILN_1126', '启供日期未载'),
        }
        for identity, (date, relation, source, precision_text) in records.items():
            with self.subTest(document=identity):
                args = {'query': identity, 'phase_id': 'hankou_relief_followup_archive'}
                row, = replay.document_observation(world, args)['documents']
                context, = row['document_phase_dates']
                self.assertEqual((context['document_date'], context['relation']), (date, relation))
                if relation == 'disjoint':
                    self.assertGreater(replay.archival_day_bounds(context['document_date'])[0],
                                       replay.archival_day_bounds(context['phase_date'])[-1])
                self.assertEqual({entry['id'] for entry in row['sources']}, {source})
                preview = replay.preview_pinned(current, row['entry_number'] - 1)['replay']
                self.assertIn(precision_text, preview['event']['event'])
                self.assertFalse(preview['event_binding_status']['live_deployment'])
                self.assertNotIn('source_operation', preview)

        original, = replay.document_observation(world, {'query': 'wh-hankou-civil-report-oct25'})['documents']
        published = {row['id'] for row in original['related_documents']}
        self.assertIn('wh-hankou-refugee-press-oct26', published)
        self.assertEqual(replay.document_observation(old_world, {'query': 'wh-hankou-refugee-press-oct26'})['total'], 0)
        result = replay.document_observation(world, {'query': '难民区委员会',
                                                    'phase_id': 'hankou_relief_followup_archive'})
        subjects = [m for row in result['documents'] for place in row['document_places']
                    for m in place.get('unit_mentions', ())]
        self.assertTrue(subjects)
        self.assertTrue(all(m['kind'] == 'organization' and 'roster_unit_id' not in m for m in subjects))
        self.assertEqual(world, saved)

    def test_wuhan_late_relief_sources_distinguish_policing_from_the_committee_plan(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old, new = (replay.pin(battle, version=version) for version in ('1.6.15', '1.6.16'))
        prior, current = (pin['initial']['definition'] for pin in (old, new))
        self.assertEqual(current['units'], prior['units'])
        self.assertEqual(current['phases'][:-1], prior['phases'])
        stage = current['phases'][-1]
        self.assertTrue(stage['archive_only'])
        self.assertNotIn('operations', stage)
        self.assertEqual(historical_reviews.parent_source_reviews(prior), historical_reviews.parent_source_reviews(current))
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        new_ids = {'wh-hankow-aug04-diplomatic-assistance', 'wh-hankow-oct26-relief-uncertainty',
                   'wh-hankow-oct29-policing-and-refugees', 'wh-hankow-nov07-relief-press'}
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events'] if e.get('archive_entry_id') not in new_ids])
        world = replay.frame_pinned(new, 0)
        saved = copy.deepcopy(world)
        report = replay.document_observation(world, {'phase_id': stage['id']})
        self.assertEqual({r['id'] for r in report['documents']}, new_ids - {'wh-hankow-aug04-diplomatic-assistance'})
        rows = {k: replay.document_observation(world, {'query': k})['documents'][0] for k in new_ids}
        policing = rows['wh-hankow-oct29-policing-and-refugees']
        self.assertTrue(policing['date_label'].startswith('1938-10-29 · 15:00'))
        self.assertEqual([r['bounds'] for r in policing['document_reported_dates']], [['1938-10-29'] * 2] * 2)
        self.assertIn('原英租界', policing['document_reported_dates'][0]['scope'])
        self.assertIn('11时', policing['document_reported_dates'][0]['scope'])
        self.assertIn('不知何时完成', policing['document_reported_dates'][1]['scope'])
        self.assertIsNone(rows['wh-hankow-nov07-relief-press']['document_reported_dates'][0]['bounds'])
        self.assertTrue(rows['wh-hankow-nov07-relief-press']['date_label'].startswith('1938-11-07'))
        plan, = replay.document_observation(world, {'query': 'wh-hankou-civil-report-oct25'})['documents']
        self.assertEqual(plan['document_reported_dates'][0]['kind'], 'planned')
        link, = [r for r in plan['related_documents'] if r['id'] == policing['id']]
        self.assertIn('不是同一事项', link['note'])
        self.assertEqual(world, saved)

    def test_wuhan_document_reported_dates_stay_bound_to_each_witness(self):
        from gentactix import historical_initial as hi, history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old, current = (replay.pin(battle, version=version) for version in ('1.6.12', '1.6.13'))
        self.assertEqual(current['pack'], old['pack'])
        self.assertEqual(current['initial']['definition']['phases'], old['initial']['definition']['phases'])
        world = replay.frame_pinned(current, 0)
        before = copy.deepcopy(world)
        expected = {
            'wh-hankou-civil-report-oct25': [('planned', ['1938-10-25'] * 2)],
            'wh-hankou-refugee-press-oct26': [('reported', None)],
            'wh-hankou-refugee-report-oct27': [('reported', ['1938-10-26'] * 2)],
            'wh-hankou-refugee-committee-iln989': [('reported', ['1938-10-26'] * 2), ('reported', None)],
            'wh-hankou-water-report-iln988': [('reported', None)],
        }
        for identity, dates in expected.items():
            with self.subTest(document=identity):
                document, = replay.document_observation(world, {'query': identity})['documents']
                cursor = document['entry_number'] - 1
                self.assertEqual([(row['kind'], row['bounds']) for row in document['document_reported_dates']], dates)
                preview = replay.preview_pinned(current, cursor)['replay']
                self.assertEqual(preview['document_reported_dates'], document['document_reported_dates'])
                frame = replay.frame_pinned(current, cursor)
                observed = replay.observation(frame, limit=1)
                self.assertEqual(observed['document_reported_dates'], document['document_reported_dates'])
                event, = replay.event_observation(world, {'query': identity})['events']
                self.assertEqual(event['document_reported_dates'], document['document_reported_dates'])
                self.assertNotIn('document_reported_dates', replay.preview_pinned(old, cursor)['replay'])
                for record in document['document_reported_dates']:
                    self.assertTrue(all(ref['url'] and ref['locator'] for ref in record['sources']))
                self.assertEqual(replay.preview_pinned(old, cursor)['replay']['event'], preview['event'])

        phase = 'hankou_relief_followup_archive'
        query = {'query': '1938-10-26', 'phase_id': phase, 'limit': 1}
        page = replay.document_observation(world, query)
        self.assertEqual(page['total'], 3)
        self.assertEqual(page['documents'][0]['id'], 'wh-hankou-refugee-press-oct26')
        second = replay.document_observation(world, page['next_args'])
        self.assertEqual(second['documents'][0]['id'], 'wh-hankou-refugee-report-oct27')
        second['documents'][0]['document_reported_dates'][0]['bounds'].clear()
        old_world = replay.frame_pinned(old, 0)
        with self.assertRaisesRegex(ValueError, '请从第一页读取|新查询'):
            replay.document_observation(old_world, page['next_args'])
        self.assertEqual(world, before)

        original = current['initial']['definition']
        field = 'archive_document_reported_dates'
        bad = copy.deepcopy(original)
        bad[field]['document-from-another-version'] = bad[field]['wh-hankou-civil-report-oct25']
        with self.assertRaisesRegex(ValueError, '本版文书'):
            hi.validate_definition(bad)
        bad = copy.deepcopy(original)
        bad[field]['wh-hankou-refugee-report-oct27'][0]['bounds'] = ['1938-10-26', '1938-10-25']
        with self.assertRaisesRegex(ValueError, '起止日期'):
            hi.validate_definition(bad)
        bad = copy.deepcopy(original)
        bad[field]['wh-hankou-refugee-report-oct27'][0]['evidence'][0]['source_id'] = 'WH_ILN_1126'
        initial = {**current['initial'], 'definition': bad, 'definition_hash': hi.digest(bad)}
        with self.assertRaisesRegex(ValueError, '固定出处'):
            replay._validate_pinned_references(current['pack'], initial)

    def test_archive_day_search_matches_reported_ranges_and_identifies_the_basis(self):
        from gentactix import history_replay as replay

        battle = '红军长征-嘉陵江战役-1935.03.28至1935.04.21'
        old, new = (replay.pin(battle, version=version) for version in ('1.3.3', '1.3.4'))
        self.assertEqual(old['pack'], new['pack'])
        old_world, world = (replay.frame_pinned(archive, 0) for archive in (old, new))
        saved = copy.deepcopy(world)
        chronology = 'jialing-xu-chronicle-dates'
        for lookup, field, key in ((replay.document_observation, 'documents', 'id'),
                                   (replay.event_observation, 'events', 'archive_entry_id')):
            with self.subTest(field=field):
                result = lookup(world, {'query': '1935-04-03', 'limit': 8})[field]
                row, = [row for row in result if row.get(key) == chronology]
                self.assertTrue(row['reported_date_match'])
                self.assertEqual(row['document_reported_dates'][0]['bounds'], ['1935-03-28', '1935-04-21'])
                for query in ('1935-03-27', '1935-04-22', '1935-02-30'):
                    self.assertNotIn(chronology, [row.get(key) for row in lookup(world, {'query': query})[field]])
                self.assertNotIn(chronology, [row.get(key) for row in lookup(old_world, {'query': '1935-04-03'})[field]])
                publications = lookup(world, {'query': '2006-09-21'})[field]
                self.assertNotIn('reported_date_match', next(row for row in publications if row.get(key) == chronology))
        first = replay.document_observation(world, {'query': '1935-03-28', 'limit': 1})
        second = replay.document_observation(world, first['next_args'])
        self.assertTrue(first['documents'][0]['reported_date_match'])
        self.assertTrue(second['documents'][0]['reported_date_match'])
        former_token = replay._digest({'dataset_hash': first['dataset_hash'], 'query': '1935-03-28',
                                       'limit': 1, 'search_version': 'citation-evidence-1'})
        with self.assertRaisesRegex(ValueError, '从第一页|新查询'):
            replay.document_observation(world, {**first['next_args'], 'view_version': former_token})
        self.assertEqual(world, saved)

    def test_wuhan_july_records_distinguish_command_planning_and_reported_activity(self):
        from gentactix import historical_initial, history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old = replay.pin(battle, version='1.6.7')
        new = replay.pin(battle, version='1.6.8')
        old_def, new_def = (snapshot['initial']['definition'] for snapshot in (old, new))
        phase = 'wuhan_july_archive'
        self.assertEqual(new_def['units'], old_def['units'])
        self.assertEqual([row for row in new_def['phases'] if row['id'] != phase], old_def['phases'])
        expected = {
            'WH-Jul04-army-chart': ('1938-07-04', 'command', {'ww2.jp.army2', 'ww2.jp.army11'},
                                   'reference', set()),
            'WH-Jul19-jiujiang-order': ('1938-07-19', 'command', {'ww2.jp.army11', 'ww2.jp.division106'},
                                       'reference', {'九江方向'}),
            'WH-Jul27-dean-account': ('1938-07-27', 'movement', {'ww2.jp.division106'},
                                      'elements', {'德安方向'}),
        }
        rows = new['pack']['events']
        self.assertEqual([row for row in rows if row.get('event_key') not in expected], old['pack']['events'])
        world = replay.frame_pinned(new, 0)
        for identity, (day, kind, unit_ids, extent, places) in expected.items():
            with self.subTest(identity=identity):
                cursor, = [i for i, row in enumerate(rows) if row.get('event_key') == identity]
                record = replay.preview_pinned(new, cursor)['replay']
                operation = record['source_operation']
                self.assertEqual(operation['phase_id'], phase)
                self.assertEqual(operation['date'], {'label': day, 'precision': 'day'})
                self.assertEqual(operation['kind'], kind)
                self.assertEqual(set(operation['unit_scopes']), unit_ids)
                self.assertEqual({scope['extent'] for scope in operation['unit_scopes'].values()}, {extent})
                self.assertEqual({place['name'] for place in operation['places']}, places)
                self.assertTrue(all(place['position'] is None for place in operation['places']))
                self.assertFalse(record['event_binding_status']['live_deployment'])
                result, = replay.event_observation(world, {'query': identity})['events']
                self.assertEqual({unit['id'] for unit in result['units']}, unit_ids)

        archive_initial = historical_initial.initial(battle, phase, version='1.6.8')
        with self.assertRaisesRegex(ValueError, '史料附录'):
            historical_initial.require_computable_phase(archive_initial['historical_initial'])

    def test_wuhan_tianjiazhen_dated_history_does_not_change_initial_roster_or_window(self):
        from gentactix import historical_initial, history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old = replay.pin(battle, version='1.6.6')
        new = replay.pin(battle, version='1.6.7')
        old_def, new_def = (snapshot['initial']['definition'] for snapshot in (old, new))
        self.assertEqual(new_def['units'], old_def['units'])
        self.assertEqual([phase for phase in old_def['phases'] if not phase.get('archive_only')],
                         [phase for phase in new_def['phases'] if not phase.get('archive_only')])
        appended = {
            'WH-Tianjiazhen-Sep15-account': '1938-09-15',
            'WH-Tianjiazhen-Sep18-command': '1938-09-18',
            'WH-Tianjiazhen-Sep26-command': '1938-09-26',
            'WH-Tianjiazhen-Sep29-account': '1938-09-29',
        }
        archive_frames = new['pack']['events']
        self.assertEqual([row for row in archive_frames if row.get('event_key') not in appended],
                         old['pack']['events'])
        for identity, day in appended.items():
            cursor, = [i for i, row in enumerate(archive_frames) if row.get('event_key') == identity]
            record = replay.preview_pinned(new, cursor)['replay']
            operation = record['source_operation']
            self.assertEqual(operation['phase_id'], 'tianjiazhen_archive')
            self.assertEqual(operation['date'], {'label': day, 'precision': 'day'})
            self.assertTrue(all(place['position'] is None for place in operation['places']))
            self.assertFalse(record['event_binding_status']['live_deployment'])

        command = replay.event_observation(replay.frame_pinned(new, 0), {'query': 'WH-Tianjiazhen-Sep26-command'})
        units = command['events'][0]['units']
        self.assertEqual({unit['id'] for unit in units}, {'ww2.cn.army2', 'ww2.cn.division57'})
        self.assertTrue(all('仅关联参考' in unit['evidence_scope'] for unit in units))
        archive_initial = historical_initial.initial(battle, 'tianjiazhen_archive', version='1.6.7')
        with self.assertRaisesRegex(ValueError, '史料附录'):
            historical_initial.require_computable_phase(archive_initial['historical_initial'])

    def test_wuhan_tianjiazhen_appendix_keeps_fronts_and_time_scopes_separate(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        old = replay.pin(battle, version='1.6.5')
        new = replay.pin(battle, version='1.6.6')
        old_def, new_def = (snapshot['initial']['definition'] for snapshot in (old, new))
        self.assertEqual(new_def['units'], old_def['units'])
        appendix, = [phase for phase in new_def['phases'] if phase['id'] == 'tianjiazhen_archive']
        self.assertTrue(appendix['archive_only'])
        self.assertEqual([phase for phase in new_def['phases'] if phase != appendix], old_def['phases'])

        opening, overview, tianjiazhen = ('wuhan-saac-opening-overview', 'wuhan-xinhua-two-fronts',
                                         'wuhan-tianjiazhen-period-study')
        rows = new['pack']['events']
        self.assertEqual([row for row in rows if row.get('archive_entry_id') not in {opening, overview, tianjiazhen}],
                         old['pack']['events'])
        archived = {row['archive_entry_id']: i for i, row in enumerate(rows) if row.get('archive_entry_id')}
        timeline = replay.preview_pinned(new, archived[overview])['replay']
        self.assertEqual(len(timeline['related_context']), 2)
        self.assertEqual(timeline['related_documents'][0]['id'], tianjiazhen)
        self.assertEqual({row['name'] for row in timeline['document_places']}, {'田家镇', '万家岭'})
        self.assertFalse(timeline['event_binding_status']['live_deployment'])
        study = replay.preview_pinned(new, archived[tianjiazhen])['replay']['event']
        self.assertIn('9月15日', study['event'])
        self.assertIn('9月17日至29日', study['event'])
        self.assertIsNone(study['date'])
        world = replay.frame_pinned(new, 0)
        result = replay.document_observation(world, {'phase_id': appendix['id'], 'query': 'ww2.cn.division57'})
        record, = result['documents']
        self.assertEqual(record['id'], tianjiazhen)
        linked = record['document_places'][0]['unit_mentions']
        self.assertEqual({entry['roster_unit_id'] for entry in linked},
                         {'ww2.cn.army2', 'ww2.cn.division9', 'ww2.cn.division57', 'ww2.jp.division6'})

    def test_archival_unit_statistics_keep_named_population_and_source_dates(self):
        from backend import agent_tools
        from gentactix import historical_initial as hi, history_replay as replay

        cases = (
            ('LM05-dadu', 'luding_counts_archive', 'dd.red.reg4',
             [('LM05-M-luding-first', 'reported_participants', 'eq', 21, '1935-05-29'),
              ('LM05-M-luding-group', 'reported_group_size', 'eq', 22, '1935-05-29')]),
            ('LM11-baizhang', 'baizhang_team_archive', 'bz.red.div93',
             [('LM11-M-traffic-team', 'reported_group_size', 'gt', 50, '1935年11月；确切统计期间未载'),
              ('LM11-M-traffic-fatalities', 'reported_fatalities', 'eq', 17, '1935年11月；确切统计期间未载'),
              ('LM11-M-traffic-wounded', 'reported_wounded', 'gt', 20, '1935年11月；确切统计期间未载')]),
        )
        names = {row['profile_id']: row['battle'] for row in hi.catalog()}
        for profile, phase, unit, values in cases:
            with self.subTest(profile=profile):
                battle = names[profile]
                old, new = (replay.pin(battle, version=v) for v in ('1.3.1', '1.3.2'))
                old_def, new_def = (archive['initial']['definition'] for archive in (old, new))
                self.assertEqual(old_def['units'], new_def['units'])
                self.assertEqual(old_def['phases'], [row for row in new_def['phases'] if row['id'] != phase])
                archive = hi.initial(battle, phase, version='1.3.2')['historical_initial']
                with self.assertRaisesRegex(ValueError, '史料附录'):
                    hi.require_computable_phase(archive)
                world = replay.frame_pinned(new, 0)
                figures = {r['id']: r for r in new['pack']['figures'] if r.get('id')}
                result = agent_tools.exec_retrieve_history({'war_state': world}, {
                    'kind': 'measurements', 'across_phases': True, 'unit_id': unit, 'limit': 8,
                })
                rows = result['measurements']
                self.assertEqual([(r['id'], r['statistic'], r['quantity']['relation'],
                                   r['quantity']['lower'], r['date']['label']) for r in rows], values)
                for row in rows:
                    self.assertEqual(row['archive_phase']['id'], phase)
                    self.assertEqual(figures[row['id']]['archive_entry_id'], row['archive_document_id'])
                    document, = replay.document_observation(world, {'query': row['archive_document_id']})['documents']
                    self.assertIn(row['id'], {r['figure_id'] for r in document['related_figures']})
                if profile == 'LM05-dadu':
                    self.assertEqual(len({row['archive_document_id'] for row in rows}), 2)
                    self.assertIn('唐进新', figures['LM05-M-luding-group']['source_locator']['S10'])
                    self.assertIn('杨光海', next(r for r in old['pack']['figures'] if r['value'] == 22)['source_locator']['S10'])

    def test_parallel_sector_context_is_shared_without_creating_a_phase_sequence(self):
        from gentactix import history_replay as replay
        from tools.qa.history_window_boundary_audit import catalog_stage_boundary_rows

        cases = (
            ('抗美援朝-第二次战役-1950.11.07至1950.12.24', '1.2.5', '1.2.6',
             'kw02-separate-theaters-chronology', 'samsori_blocking', 'chosin_east_nov30',
             'KW02-SAMSORI-blocking-Nov29', 'KW02-CHOSIN-xinxing-Nov30-evening'),
            ('抗日战争-武汉会战-1938.06至1938.10', '1.6.16', '1.6.17',
             'wuhan-saac-parallel-regions', 'northern_sep17_18', 'oct1_6_div90_local',
             'WH-N17-plain', 'WH-WU1940-Oct1-order'),
        )
        for battle, previous, edition, document, first_phase, second_phase, first, second in cases:
            with self.subTest(battle=battle):
                old, new = (replay.pin(battle, version=v) for v in (previous, edition))
                self.assertEqual(old['initial']['definition']['units'], new['initial']['definition']['units'])
                self.assertEqual(old['initial']['definition']['phases'], new['initial']['definition']['phases'])
                before, after = (pin['pack']['events'] for pin in (old, new))
                existing = any(e.get('archive_entry_id') == document for e in before)
                self.assertEqual(before, [e for e in after if existing or e.get('archive_entry_id') != document])
                refs = replay._validate_pinned_references(new['pack'], new['initial'])
                row, = [r for r in catalog_stage_boundary_rows(new, refs)
                        if (r['from']['phase_id'], r['to']['phase_id']) == (first_phase, second_phase)]
                shared, = [d for d in row['shared_context_documents'] if d['document_id'] == document]
                self.assertEqual(row['chronology_links'], [])
                self.assertEqual(row['carryover_status'], 'not_established_by_archive')
                self.assertEqual(row['evidence_scope'], 'both_have_frames')
                excerpt = replay.preview_pinned(new, shared['entry_number']-1)['replay']
                ids = {after[r['cursor']].get('event_key') for r in excerpt['related_context']}
                self.assertTrue({first, second} <= ids)
                for key in (first, second):
                    old_index = next(i for i, e in enumerate(before) if e.get('event_key') == key)
                    new_index = after.index(before[old_index])
                    original = replay.preview_pinned(old, old_index)['replay']
                    linked = replay.preview_pinned(new, new_index)['replay']
                    self.assertEqual(original['event'], linked['event'])
                    self.assertNotIn(document, {d['id'] for d in original.get('related_documents', [])})
                    self.assertIn(document, {d['id'] for d in linked['related_documents']})

    def test_reunion_shared_citations_link_three_distinct_chronology_pairs(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        old, new = (replay.pin(battle, version=version) for version in ('1.5.9', '1.5.10'))
        self.assertEqual(old['pack'], new['pack'])
        self.assertEqual(old['initial']['definition']['units'], new['initial']['definition']['units'])
        expected = [('LM15-Jul2-celebration', 'LM15-Jul5-organization', 'LM15_XIANGXI_CHRONOLOGY'),
                    ('LM15-Oct10-huining-celebration', 'LM15-Oct22-jiangtai-meeting', 'XINHUA_REUNION'),
                    ('LM15-Oct22-jiangtai-meeting', 'LM15-Oct23-xinglong-meeting', 'XINHUA_REUNION')]
        addresses = {e['event_key']: i for i, e in enumerate(new['pack']['events']) if e.get('historical_binding')}
        world = replay.frame_pinned(new, 0)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world}
        frozen = copy.deepcopy(session)
        for earlier, later, source in expected:
            for origin, target, relation in ((earlier, later, 'later'), (later, earlier, 'earlier')):
                before = replay.preview_pinned(old, addresses[origin])['replay']
                after = replay.preview_pinned(new, addresses[origin])['replay']
                self.assertEqual(before['event'], after['event'])
                self.assertFalse(before.get('related_phase_events'))
                edge, = [row for row in after['related_phase_events'] if row['id'] == target]
                self.assertEqual(edge['phase']['relation'], relation)
                self.assertEqual(edge['cursor'], addresses[target])
                self.assertEqual([row['id'] for row in edge['sources']], [source])
                self.assertTrue(edge['sources'][0]['locator'])
                result = _native_tool_dispatch({'session': session}, {
                    'tool': 'retrieve_history', 'args': {'kind': 'events', 'query': origin},
                })
                self.assertTrue(result['ok'] and result['readonly'])
                record, = [row for row in result['events'] if row.get('event_key') == origin]
                self.assertIn(edge, record['related_phase_events'])
        self.assertEqual(frozen, session)

    def test_luding_issue_186_distinguishes_printed_and_attributed_dates(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        battle = '红军长征-强渡大渡河与飞夺泸定桥-1935.05.24至1935.05.29'
        old, new = (replay.pin(battle, version=revision) for revision in ('1.3.3', '1.3.4'))
        witnesses = {
            'luding-186-printed-imprint': [['1935-05-03'] * 2, None],
            'luding-186-jiefangribao-date': [['1935-05-30'] * 2],
            'luding-186-reprint-attribution': [['1935-06-03'] * 2],
        }
        for key in ('units', 'phases', 'coverage', 'archive_measurement_figures', 'archive_reference_documents'):
            self.assertEqual(new['initial']['definition'][key], old['initial']['definition'][key])
        original, updated = (p['pack']['events'] for p in (old, new))
        self.assertEqual(original, [e for e in updated if e.get('archive_entry_id') not in witnesses])
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        archive = 'luding-wartime-186'
        cursor = next(i for i, e in enumerate(original) if e.get('archive_entry_id') == archive)
        new_cursor = updated.index(original[cursor])
        before = replay.preview_pinned(old, cursor)['replay']
        after = replay.preview_pinned(new, new_cursor)['replay']
        self.assertEqual(before['event'], after['event'])
        self.assertNotIn('document_reported_dates', before)
        self.assertEqual([r['bounds'] for r in after['document_reported_dates']], [None])
        self.assertIn('未单列所述事项日期', after['document_reported_dates'][0]['scope'])
        links = {r['id']: r for r in after['related_documents'] if r['id'] in witnesses}
        self.assertEqual(set(links), set(witnesses))
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': replay.frame_pinned(new, 0)}
        saved = copy.deepcopy(session)
        for identity, expected in witnesses.items():
            row = replay.preview_pinned(new, links[identity]['cursor'])['replay']
            self.assertFalse(row['event_binding_status']['live_deployment'])
            self.assertIn(archive, {link['id'] for link in row['related_documents']})
            self.assertEqual([d['bounds'] for d in row['document_reported_dates']], expected)
            reply = _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'documents', 'query': identity},
            })
            self.assertTrue(reply['ok'] and reply['readonly'])
            doc, = reply['documents']
            self.assertEqual(doc['document_reported_dates'], row['document_reported_dates'])
        self.assertEqual(session, saved)

    def test_burma_road_documents_keep_departure_accounts_and_ceremonies_distinct(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay as replay

        battle = '抗日战争-缅北滇西反攻总览-1943.10至1945.03'
        old, new = (replay.pin(battle, version=version) for version in ('1.1.3', '1.1.4'))
        for field in ('units', 'phases', 'coverage', 'archive_reference_documents'):
            self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])
        original, frames = (pin['pack']['events'] for pin in (old, new))
        known = {
            'burma-road-guangming-ceremonies': ['1945-01-27', '1945-01-28', '1945-01-28', '1945-02-04'],
            'burma-road-langdon-feb12': ['1945-01-11', '1945-02-04'],
            'burma-road-engineers-history': ['1945-01-12'],
            'burma-road-transport-history': ['1945-01-22', '1945-02-01', '1945-02-04'],
        }
        self.assertEqual(original, [e for e in frames if e.get('archive_entry_id') not in known])
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': replay.frame_pinned(new, 0)}
        saved = copy.deepcopy(session)
        for cursor, expected in ((3, set(known)), (6, {'burma-road-guangming-ceremonies'})):
            before = replay.preview_pinned(old, cursor)['replay']
            after = replay.preview_pinned(new, frames.index(original[cursor]))['replay']
            self.assertEqual(after['event'], before['event'])
            self.assertFalse(set(known) & {r['id'] for r in before.get('related_documents', [])})
            self.assertEqual(expected, set(known) & {r['id'] for r in after['related_documents']})
            self.assertFalse(after['event_binding_status']['live_deployment'])
            for row in after['related_documents']:
                if row['id'] not in known:
                    continue
                doc = replay.preview_pinned(new, row['cursor'])['replay']
                self.assertFalse(doc['event_binding_status']['live_deployment'])
                self.assertEqual([r['bounds'] for r in doc['document_reported_dates']],
                                 [[day] * 2 for day in known[row['id']]])
                self.assertIn(frames.index(original[cursor]), {r['cursor'] for r in doc['related_context']})
                if row['id'] == 'burma-road-langdon-feb12':
                    self.assertTrue(doc['event']['date_label'].startswith('1945-02-12'))
                if cursor == 3:
                    reply = _native_tool_dispatch({'session': session}, {
                        'tool': 'retrieve_history', 'args': {'kind': 'documents', 'query': row['id']},
                    })
                    self.assertTrue(reply['ok'] and reply['readonly'])
                    observed, = reply['documents']
                    self.assertEqual(observed['document_reported_dates'], doc['document_reported_dates'])
        self.assertEqual(session, saved)

    def test_shanghai_timeline_displays_new_witnesses_without_replacing_sealed_accounts(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-淞沪会战-1937.08.13至1937.11.12'
        previous, latest = (replay.pin(battle, version=version) for version in ('1.1.6', '1.1.7'))
        for key in ('units', 'phases', 'coverage'):
            self.assertEqual(previous['initial']['definition'][key], latest['initial']['definition'][key])
        original, appended = (pin['pack']['events'] for pin in (previous, latest))
        records = {
            3: {'sh-aug14-self-defence-declaration-facsimile': [['1937-08-14'] * 2]},
            5: {'sh-sihang-xinhua-recollection': [['1937-10-26'] * 2, ['1937-10-27'] * 2],
                'sh-sihang-local-gazette-recollection': [['1937-10-26'] * 2, ['1937-10-27'] * 2]},
            8: {'sh-jinshan-memorial-date': [['1937-11-05'] * 2]},
        }
        ids = {identity for row in records.values() for identity in row}
        self.assertEqual(original, [event for event in appended if event.get('archive_entry_id') not in ids])
        self.assertEqual(previous['pack']['figures'], latest['pack']['figures'])
        for cursor, expected in records.items():
            old = replay.preview_pinned(previous, cursor)['replay']
            self.assertFalse(ids & {r['id'] for r in old.get('related_documents', [])})
            new = replay.preview_pinned(latest, appended.index(original[cursor]))['replay']
            self.assertEqual(new['event'], old['event'])
            for relation in new['related_documents']:
                if relation['id'] not in expected:
                    continue
                document = replay.preview_pinned(latest, relation['cursor'])['replay']
                self.assertFalse(document['event_binding_status']['live_deployment'])
                self.assertEqual([r['bounds'] for r in document['document_reported_dates']], expected[relation['id']])
            self.assertEqual(set(expected), {r['id'] for r in new['related_documents']} & ids)

    def test_wanjialing_october_close_distinguishes_reception_report_and_period_end(self):
        from gentactix import historical_reviews, history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old, new = (history_replay.pin(battle, version=version) for version in ('2.3.10', '2.3.11'))
        before, after = (pin['initial']['definition'] for pin in (old, new))
        for key in ('units', 'phases', 'coverage', 'archive_phase_links'):
            self.assertEqual(before[key], after[key])
        self.assertEqual(historical_reviews.parent_source_reviews(before), historical_reviews.parent_source_reviews(after))
        self.assertEqual(old['pack']['figures'], new['pack']['figures'])
        editorial = 'wjl-xinhua-oct11-editorial'
        reception = 'wjl-xinhua-oct11-public-reception'
        overview = 'wjl-sinica-oct10-scope'
        review_ids = {editorial, reception, overview}
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [e for e in frames if e.get('archive_entry_id') not in review_ids])

        def preview(identity):
            cursor = next(i for i, e in enumerate(frames)
                          if identity in (e.get('archive_entry_id'), e.get('event_key')))
            return history_replay.preview_pinned(new, cursor)['replay']

        paper = preview(editorial)
        public = preview(reception)
        later = preview(overview)
        self.assertTrue(paper['event']['date_label'].startswith('1938-10-11'))
        self.assertTrue(public['event']['date_label'].startswith('1938-10-11'))
        self.assertEqual(paper['event']['sources'][0]['id'], public['event']['sources'][0]['id'])
        self.assertIn('第1版', paper['event']['sources'][0]['locator'])
        self.assertIn('第3版', public['event']['sources'][0]['locator'])
        self.assertEqual(paper['document_reported_dates'][0]['bounds'], ['1938-10-10', '1938-10-10'])
        self.assertIsNone(public['document_reported_dates'][0]['bounds'])
        self.assertEqual(later['document_reported_dates'][0]['bounds'], ['1938-10-10', '1938-10-10'])
        tail = preview('WJL-Oct10-residual')
        self.assertEqual({d['id'] for d in tail['related_documents']} & review_ids, {editorial, overview})
        self.assertIn('wjl-xue-telegram-oct12', {d['id'] for d in later['related_documents']})
        self.assertTrue(all(not row['event_binding_status']['live_deployment'] for row in (paper, public, later)))

    def test_wanjialing_baishuijie_preserves_the_original_period_and_document(self):
        from gentactix import historical_initial as hi, history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old = replay.pin(battle, version='2.3.4')
        new = replay.pin(battle, version='2.3.5')
        phase_id = 'baishuijie_archive'
        operation_id = 'WJL-Baishuijie-early-Oct-account'
        prior, current = (archive['initial']['definition'] for archive in (old, new))
        self.assertEqual(current['units'], prior['units'])
        self.assertEqual([p for p in current['phases'] if p['id'] != phase_id], prior['phases'])

        events = new['pack']['events']
        cursor, = [i for i, row in enumerate(events) if row.get('event_key') == operation_id]
        self.assertEqual(len(events), len(old['pack']['events']))
        self.assertEqual(events[:cursor] + events[cursor + 1:],
                         old['pack']['events'][:cursor] + old['pack']['events'][cursor + 1:])
        original = {k: v for k, v in events[cursor].items() if k not in ('event_key', 'historical_binding')}
        self.assertEqual(original, old['pack']['events'][cursor])
        record = replay.preview_pinned(new, cursor)['replay']
        operation = record['source_operation']
        self.assertEqual(operation['date'], {'label': '1938年10月初', 'precision': 'period'})
        self.assertEqual(operation['phase_id'], phase_id)
        self.assertEqual({identity: row['extent'] for identity, row in operation['unit_scopes'].items()},
                         {'ww2.cn.army32': 'elements', 'ww2.jp.division27': 'elements'})
        place, = operation['places']
        self.assertEqual(place['name'], '白水街')
        self.assertIsNone(place['position'])
        self.assertFalse(record['event_binding_status']['live_deployment'])
        self.assertIsNone(replay.archival_day_bounds(operation['date']['label']))
        document, = record['related_documents']
        self.assertEqual(document['id'], 'wjl-saac-opening-overview')
        self.assertIn(cursor, [row['cursor'] for row in replay.preview_pinned(new, document['cursor'])['replay']['related_context']])

        world = replay.frame_pinned(new, 0)
        hit, = replay.event_observation(world, {'query': operation_id})['events']
        self.assertEqual(hit['date_label'], original['date_label'])
        self.assertEqual({u['id'] for u in hit['units']}, {'ww2.cn.army32', 'ww2.jp.division27'})
        before = replay.event_observation(replay.frame_pinned(old, 0), {'query': 'WJL-Oct10-66'})
        after = replay.event_observation(world, {'query': 'WJL-Oct10-66'})
        self.assertEqual(after['events'][0]['phase_date_review'], before['events'][0]['phase_date_review'])
        with self.assertRaisesRegex(ValueError, '史料附录'):
            hi.require_computable_phase(hi.initial(battle, phase_id, version='2.3.5')['historical_initial'])

    def test_wanjialing_late_september_associates_only_documented_units_and_region(self):
        from gentactix import historical_initial as hi, history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old = replay.pin(battle, version='2.3.5')
        new = replay.pin(battle, version='2.3.6')
        previous, definition = (archive['initial']['definition'] for archive in (old, new))
        self.assertEqual(definition['units'], previous['units'])
        self.assertEqual(definition['phases'][:-1], previous['phases'])
        events = new['pack']['events']
        cursor, = [i for i, row in enumerate(events) if row.get('event_key') == 'WJL-Sep-late-overview']
        self.assertEqual(events[:cursor] + events[cursor + 1:],
                         old['pack']['events'][:cursor] + old['pack']['events'][cursor + 1:])
        self.assertEqual({k: value for k, value in events[cursor].items()
                          if k not in ('event_key', 'historical_binding')}, old['pack']['events'][cursor])
        record = replay.preview_pinned(new, cursor)['replay']
        operation = record['source_operation']
        self.assertEqual(operation['date'], {'label': '1938年9月下旬', 'precision': 'period'})
        self.assertIsNone(replay.archival_day_bounds(operation['date']['label']))
        self.assertEqual({identity: item['extent'] for identity, item in operation['unit_scopes'].items()},
                         dict.fromkeys(('ww2.jp.division106', 'ww2.cn.army4', 'ww2.cn.army66', 'ww2.cn.army74'),
                                       'elements'))
        self.assertEqual([(place['name'], place['position']) for place in operation['places']], [('万家岭', None)])
        self.assertFalse(record['event_binding_status']['live_deployment'])
        self.assertEqual(record['related_documents'][0]['id'], 'wjl-saac-opening-overview')
        successor, = record['related_phase_events']
        self.assertEqual(successor['id'], 'WJL-Baishuijie-early-Oct-account')
        self.assertEqual(successor['date_label'], '1938年10月初 · 旬')
        inverse, = replay.preview_pinned(new, successor['cursor'])['replay']['related_phase_events']
        self.assertEqual(inverse['cursor'], cursor)
        damaged = copy.deepcopy(new['pack'])
        damaged['events'][successor['cursor']]['date_label'] = '1938年9月末 · 旬'
        with self.assertRaisesRegex(ValueError, '前后日期须由固定条目明确区分'):
            replay._add_archive_phase_references(damaged, definition, {})
        with self.assertRaisesRegex(ValueError, '史料附录'):
            hi.require_computable_phase(hi.initial(battle, operation['phase_id'], version='2.3.6')['historical_initial'])

    def test_wanjialing_opening_archive_keeps_subjects_and_report_periods_separate(self):
        from gentactix import history_replay as replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        old = replay.pin(battle, version='2.3.3')
        new = replay.pin(battle, version='2.3.4')
        for field in ('phases', 'units'):
            self.assertEqual(new['initial']['definition'][field], old['initial']['definition'][field])
        overview, dispatch, report = ('wjl-saac-opening-overview', 'wjl-xue-telegram-sep27',
                                      'wjl-corps29-report-cover')
        events = new['pack']['events']
        added = {overview, dispatch, report}
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in added], old['pack']['events'])
        indexed = {row['archive_entry_id']: i for i, row in enumerate(events) if row.get('archive_entry_id')}
        record = replay.preview_pinned(new, indexed[overview])['replay']
        self.assertEqual({row['id'] for row in record['related_documents']}, {dispatch, report})
        self.assertEqual(len(record['related_context']), 2)
        for edge in record['related_context']:
            narrative = replay.preview_pinned(new, edge['cursor'])['replay']
            self.assertNotIn('source_operation', narrative)
            self.assertEqual(narrative['related_documents'][0]['id'], overview)
        archived_report = replay.preview_pinned(new, indexed[report])['replay']
        self.assertIsNone(archived_report['event']['date'])
        self.assertEqual({row['name'] for row in archived_report['document_places']}, {'白水街', '万家岭', '甘木关'})
        self.assertNotIn('unit_mentions', archived_report['document_places'][0])
        self.assertEqual(events[indexed[dispatch]]['date'], '1938-09-27')
        self.assertIn('9月28日', events[indexed[dispatch]]['event'])
        world = replay.frame_pinned(new, 0)
        docs = replay.document_observation(world, {'query': 'ww2.cn.army32'})['documents']
        reading, = [row for row in docs if row['id'] == overview]
        white_street = next(row for row in reading['document_places'] if row['name'] == '白水街')
        self.assertEqual({unit['roster_unit_id'] for unit in white_street['unit_mentions']},
                         {'ww2.cn.army32', 'ww2.jp.division27'})
        self.assertFalse(record['event_binding_status']['live_deployment'])
        prior = replay.event_observation(replay.frame_pinned(old, 0), {'query': 'WJL-Oct10-66'})
        current = replay.event_observation(world, {'query': 'WJL-Oct10-66'})
        self.assertEqual(current['events'][0]['phase_date_review'], prior['events'][0]['phase_date_review'])

    def test_red2_6_editorial_labels_do_not_backdate_the_july_organization(self):
        from gentactix import historical_reviews, history_replay as replay

        battle = '红军长征-红二六军团抢渡金沙江-1936.04.25至1936.04.28'
        old, new = (replay.pin(battle, version=v) for v in ('1.5.2', '1.5.3'))
        original, current = (p['initial']['definition'] for p in (old, new))
        for key in ('units', 'phases', 'archive_measurement_figures'):
            self.assertEqual(original[key], current[key])
        dates = {
            'lm13-red2-report-outline': '1936年11月',
            'lm13-red2-july5-organization': '1936-07-05 · 未载钟点',
            'lm13-ren-july6-telegram': '1936-07-06 · 未载钟点',
        }
        frames = new['pack']['events']
        self.assertEqual(old['pack']['events'], [e for e in frames if e.get('archive_entry_id') not in dates])
        for identity, date in dates.items():
            cursor, = [i for i, e in enumerate(frames) if e.get('archive_entry_id') == identity]
            view = replay.preview_pinned(new, cursor)['replay']
            self.assertEqual(view['event']['date_label'], date)
            self.assertFalse(view['event_binding_status']['live_deployment'])
            self.assertNotIn('historical_binding', view['event'])
            self.assertFalse(view['event']['sources'][0]['original_archive_examined'])
            if identity == 'lm13-ren-july6-telegram':
                reported, = view['document_reported_dates']
                self.assertEqual(reported['bounds'], ['1936-07-01'] * 2)
                self.assertEqual(reported['source_date_label'], '本月一日')
        review = historical_reviews.parent_source_reviews(current)['lm.red.command26']
        self.assertTrue(review['source_uncertain'])
        self.assertEqual({e['archive_document_id'] for e in review['supplementary_evidence']
                          if 'archive_document_id' in e}, set(dates))

    def test_jinsha_document_chain_keeps_instruction_plan_and_report_distinct(self):
        from gentactix import historical_initial, historical_reviews, history_replay

        battle = '红军长征-中央红军巧渡金沙江-1935.05.03至1935.05.09'
        old = history_replay.pin(battle, version='1.3.2')
        new = history_replay.pin(battle, version='1.3.3')
        definition = new['initial']['definition']
        for field in ('units', 'phases'):
            self.assertEqual(definition[field], old['initial']['definition'][field])
        self.assertEqual(historical_reviews.parent_source_reviews(definition),
                         historical_reviews.parent_source_reviews(old['initial']['definition']))
        old_frames = old['pack']['events']
        events = new['pack']['events']
        added = {'jinsha1935-april29-published-directive', 'jinsha1935-april30-political-circular'}
        self.assertEqual([event for event in events if event.get('archive_entry_id') not in added], old_frames)
        indexed = {event['archive_entry_id']: i for i, event in enumerate(events) if event.get('archive_entry_id')}
        aliases = ('jinsha-april29-directive-account', 'jinsha1935-april29-published-directive',
                   'jinsha1935-april30-political-circular')
        _, directive_id, circular_id = aliases
        account = history_replay.preview_pinned(new, indexed[aliases[0]])['replay']
        directive = history_replay.preview_pinned(new, indexed[directive_id])['replay']
        circular = history_replay.preview_pinned(new, indexed[circular_id])['replay']
        self.assertTrue(directive['event']['date_label'].startswith('1935-04-29'))
        self.assertTrue(circular['event']['date_label'].startswith('1935-04-30'))
        self.assertIn('第145—147页', directive['event']['sources'][0]['locator'])
        self.assertIn('第148—150页', circular['event']['sources'][0]['locator'])
        self.assertEqual({row['id'] for row in directive['related_documents']}, {aliases[0], circular_id})
        self.assertEqual(len(account['related_context']), 3)
        for context in account['related_context']:
            cursor = context['cursor']
            frame = history_replay.preview_pinned(new, cursor)['replay']
            self.assertEqual(historical_initial.digest(frame['event']), context['id'])
            self.assertEqual(frame['related_documents'][0]['id'], aliases[0])
            self.assertFalse(frame['event_binding_status']['live_deployment'])
        world = history_replay.frame_pinned(new, 0)
        documents = history_replay.document_observation(world, {'query': 'jinsha1935-may5-progress-dispatch'})
        progress, = documents['documents']
        self.assertIn('渡毕对象为军委纵队', progress['event'])
        self.assertEqual(progress['related_documents'][0]['id'], 'jinsha1935-may2-plan-dispatch')
        self.assertFalse(world['historical_initial']['definition']['coverage']['strength_complete'])

    def test_long_march_chronology_witnesses_keep_original_frames_and_ranges(self):
        from backend.main import _native_tool_dispatch
        from gentactix import historical_reviews, history_replay

        cases = (
            ('红军长征-中央红军巧渡金沙江-1935.05.03至1935.05.09', '1.3.4', '1.3.5', (
                (2, 'jinsha1935-kedu-april30-retrospective', [['1935-04-29', '1935-04-29'],
                                                            ['1935-04-30', '1935-04-30']]),
            )),
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', '1.5.8', '1.5.9', (
                (8, 'reunion-mintao-account-period', [['1936-08-05', '1936-09-07']]),
            )),
            ('红军长征-红二十五军长征-1934.11.16至1935.09.16', '1.6.6', '1.6.7', (
                (8, 'red25-fengyukou-meeting-departure', [['1935-07-15', '1935-07-15'],
                                                         ['1935-07-16', '1935-07-16']]),
                (9, 'red25-wuhuanxian-memorial', [['1935-08-21', '1935-08-21']]),
            )),
        )
        for battle, prior, edition, witnesses in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version=prior)
                new = history_replay.pin(battle, version=edition)
                original, current = (p['initial']['definition'] for p in (old, new))
                for field in ('units', 'phases', 'coverage'):
                    self.assertEqual(original[field], current[field])
                original_notes = historical_reviews.parent_source_reviews(original)
                current_notes = historical_reviews.parent_source_reviews(current)
                if (current['id'], edition) == ('LM09-red25', '1.6.7'):
                    # The later editorial addendum is not part of the frozen chronology.
                    parent = 'r25.red.corps15'
                    self.assertNotIn(parent, original_notes)
                    self.assertEqual(current_notes.pop(parent)['source_id'], 'LM_RED25_CHEN')
                self.assertEqual(original_notes, current_notes)
                self.assertEqual(old['pack']['figures'], new['pack']['figures'])
                added = {identity for _, identity, _ in witnesses}
                old_frames, new_frames = (p['pack']['events'] for p in (old, new))
                self.assertEqual(old_frames, [e for e in new_frames if e.get('archive_entry_id') not in added])
                session = {'product_mode': 'analysis', 'simulation_mode': 'replay',
                           'war_state': history_replay.frame_pinned(new, 0), 'use_rag': True}
                saved = copy.deepcopy(session)
                for cursor, identity, expected in witnesses:
                    event = old_frames[cursor]
                    new_cursor = new_frames.index(event)
                    history = history_replay.preview_pinned(new, new_cursor)['replay']
                    self.assertFalse(history['event_binding_status']['live_deployment'])
                    old_history = history_replay.preview_pinned(old, cursor)['replay']
                    self.assertNotIn(identity, {d['id'] for d in old_history.get('related_documents', [])})
                    link, = [d for d in history['related_documents'] if d['id'] == identity]
                    self.assertEqual(link['relation'], 'comparison')
                    self.assertNotEqual(link['sources'][0]['url'], link['sources'][1]['url'])
                    document = history_replay.preview_pinned(new, link['cursor'])['replay']
                    self.assertEqual([r['bounds'] for r in document['document_reported_dates']], expected)
                    self.assertEqual(document['related_context'][0]['cursor'], new_cursor)
                    observed = _native_tool_dispatch({'session': session}, {
                        'tool': 'retrieve_history', 'args': {'kind': 'documents', 'query': identity},
                    })
                    self.assertTrue(observed['ok'])
                    result, = observed['documents']
                    self.assertEqual(result['id'], identity)
                    self.assertEqual(result['document_reported_dates'], document['document_reported_dates'])
                self.assertEqual(session, saved)

    def test_baizhang_zhiluo_replay_keeps_overlapping_dates_and_later_report(self):
        from gentactix import history_replay

        baizhang = '红军长征-百丈关战役-1935.11'
        zhiluo = '红军长征-直罗镇战役-1935.11.20至1935.11.24'
        archives = {}
        for battle in (baizhang, zhiluo):
            old = history_replay.pin(battle, version='1.1.0')
            new = history_replay.pin(battle, version='1.2.0')
            archives[battle] = new
            for field in ('units', 'phases'):
                self.assertEqual(new['initial']['definition'][field], old['initial']['definition'][field])
            self.assertEqual([e for e in new['pack']['events'] if e.get('event_key')],
                             [e for e in old['pack']['events'] if e.get('event_key')])
            for event in new['pack']['events']:
                self.assertTrue(all(ref.get('url') and ref.get('locator')
                                    for ref in history_replay.event_citations(event)))

        district, withdrawal = (e for e in archives[baizhang]['pack']['events']
                                if e.get('variant_group') == 'baizhang_end')
        self.assertEqual(history_replay.event_day_bounds(district['date_label']), ['1935-11-19', '1935-11-25'])
        self.assertTrue(withdrawal['date_label'].startswith('1935-11-21'))
        self.assertIn('黑竹关前锋部队', withdrawal['event'])
        self.assertIn('仍守住', withdrawal['event'])

        zhiluo_archive = archives[zhiluo]
        campaign_scope, town_end = (e for e in zhiluo_archive['pack']['events']
                                    if e.get('variant_group') == 'zhiluo_end_scope')
        self.assertEqual(history_replay.event_day_bounds(campaign_scope['date_label']), ['1935-11-21', '1935-11-26'])
        self.assertEqual(history_replay.event_day_bounds(town_end['date_label']), ['1935-11-23', '1935-11-24'])
        world = history_replay.frame_pinned(zhiluo_archive, 0)
        snapshot = copy.deepcopy(world)
        result, = history_replay.document_observation(world, {'query': '直罗战役'})['documents']
        self.assertEqual(result['id'], 'zhiluo-postbattle-report-nov30')
        self.assertTrue(result['date_label'].startswith('1935-11-30'))
        self.assertFalse(result['sources'][0]['original_archive_examined'])
        self.assertEqual(world, snapshot)

    def test_march_documents_keep_personal_and_publication_scope(self):
        from gentactix import history_replay

        cases = (
            ('红军长征-红二十五军长征-1934.11.16至1935.09.16', '1934-12-10',
             'red25-what-is-red-army-flyer', '文书落款', 'RED25_FLYER_YUNXI'),
            ('红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22', '1936-07-23',
             'zhang-ziyi-grassland-diary-july23', '亲历记录', 'LM15_ZHANGZIYI_DIARY'),
        )
        for battle, day, entry_id, expected_scope, source_id in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version='1.2.0')
                new = history_replay.pin(battle, version='1.3.0')
                for field in ('units', 'phases'):
                    self.assertEqual(new['initial']['definition'][field], old['initial']['definition'][field])
                old_operations = [e for e in old['pack']['events'] if e.get('event_key')]
                self.assertEqual([e for e in new['pack']['events'] if e.get('event_key')], old_operations)
                world = history_replay.frame_pinned(new, 0)
                saved = copy.deepcopy(world)
                result, = history_replay.document_observation(world, {})['documents']
                self.assertEqual(result['id'], entry_id)
                self.assertEqual(result['date_label'], day + ' · 未载钟点')
                self.assertIn(expected_scope, result['event'])
                cite, = result['sources']
                self.assertEqual(cite['id'], source_id)
                self.assertFalse(cite['original_archive_examined'])
                self.assertTrue(cite['locator'])
                self.assertEqual(world, saved)
                self.assertEqual(history_replay.document_observation(history_replay.frame_pinned(old, 0), {})['documents'], [])

                events = new['pack']['events']
                if entry_id == 'red25-what-is-red-army-flyer':
                    meeting, flyer = (e for e in events if e['date_label'].startswith(day))
                    self.assertEqual(meeting['precision'], '时段')
                    self.assertNotIn('archive_entry_id', meeting)
                    self.assertEqual(flyer['archive_entry_id'], entry_id)
                    self.assertIn('遭遇的具体钟点仍待核', next(e['event'] for e in events
                                                                if e['date_label'].startswith('1934-11-26 · ')))
                else:
                    district = next(e for e in events if e['date_label'].startswith('1936-08-05至1936-09-07'))
                    arrival = next(e for e in events if e['date_label'].startswith('1936-09-01'))
                    self.assertIn('地区综述', district['event'])
                    self.assertIn('红二军先头部队', arrival['event'])
                    self.assertNotIn('archive_entry_id', arrival)

    def test_dadu_dispatch_and_baozuo_dates_are_independent_source_records(self):
        from gentactix import history_replay

        dadu = '红军长征-强渡大渡河与飞夺泸定桥-1935.05.24至1935.05.29'
        baozuo = '红军长征-包座战役-1935.08.29至1935.09.01'
        for battle in (dadu, baozuo):
            previous = history_replay.pin(battle, version='1.1.0')
            revised = history_replay.pin(battle, version='1.2.0')
            for field in ('units', 'phases'):
                self.assertEqual(previous['initial']['definition'][field], revised['initial']['definition'][field])

        archive = history_replay.pin(dadu, version='1.2.0')
        visit, dispatch = (e for e in archive['pack']['events'] if e['date_label'].startswith('1935-05-26'))
        self.assertEqual(visit['precision'], '时段')
        self.assertNotIn('archive_entry_id', visit)
        self.assertEqual(dispatch['archive_entry_id'], 'dadu-may26-luding-dispatch')
        world = history_replay.frame_pinned(archive, 0)
        before = copy.deepcopy(world)
        cited, = history_replay.document_observation(world, {'query': '电报日期'})['documents']
        self.assertEqual(cited['date_label'], '1935-05-26 · 未载钟点')
        self.assertFalse(cited['sources'][0]['original_archive_examined'])
        self.assertEqual(world, before)

        events = history_replay.pin(baozuo, version='1.2.0')['pack']['events']
        order, = (e for e in events if e.get('variant_group') == 'baozuo_reinforcement_date')
        self.assertIn('25日', order['event'])
        self.assertIn('24日深夜', order['event'])
        end = [e for e in events if e.get('variant_group') == 'baozuo_end']
        self.assertEqual(len(end), 2)
        self.assertTrue(end[0]['date_label'].startswith('1935-08-31'))
        self.assertTrue(end[1]['date_label'].startswith('1935-09-01'))

    def test_baozuo_dates_keep_retrospective_and_dispatch_scopes(self):
        from gentactix import history_replay as replay

        battle = '红军长征-包座战役-1935.08.29至1935.09.01'
        previous = replay.pin(battle, version='1.3.1')
        current = replay.pin(battle, version='1.3.2')
        before, after = (edition['initial']['definition'] for edition in (previous, current))
        appendix = after['phases'][-1]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        self.assertEqual(current['pack']['figures'], previous['pack']['figures'])
        events = current['pack']['events']
        additions = set(appendix['archive_document_ids'])
        originals = [event for event in events if event.get('archive_entry_id') not in additions]
        self.assertCountEqual(
            [replay._digest(event) for event in originals],
            [replay._digest(event) for event in previous['pack']['events']],
        )

        expected = (
            ('baozuo-orders-local-retrospective', '2025-03-12', '24日深夜', 2),
            ('baozuo-aug29-museum-day-scope', '2021-05-19', '日级综述', 1),
            ('baozuo-aug30-biography-reported-arrival', '2006-09-21', '不能核定该道命令', 1),
            ('baozuo-aug31-local-time-wording', '2025-03-12', '原始计时记录待核', 1),
            ('baozuo-dajin-temple-local-closure', '2025-03-12', '达金寺', 1),
            ('baozuo-xu-chronology-date-range', '2006-09-21', '8月29日至31日', 1),
            ('baozuo-sep1-selected-telegram', '1935-09-01', '发报时刻与战斗收束时刻分别查核', 1),
            ('baozuo-sep7-eruotang-commemoration', '2025-03-12', '未附捷报原件', 0),
        )
        for identity, date, phrase, origin_count in expected:
            with self.subTest(document=identity):
                cursor, = (index for index, event in enumerate(events) if event.get('archive_entry_id') == identity)
                document = replay.preview_pinned(current, cursor)['replay']
                self.assertEqual(document['event']['date'], date)
                self.assertIn(phrase, document['event']['event'])
                self.assertFalse(document['event_binding_status']['live_deployment'])
                origins = document.get('related_context', [])
                self.assertEqual(len(origins), origin_count)
                for origin in origins:
                    related = replay.preview_pinned(current, origin['cursor'])['replay']['related_documents']
                    self.assertIn(identity, [reference['id'] for reference in related])
                if not origin_count:
                    self.assertEqual([row['id'] for row in document['related_documents']],
                                     ['baozuo-sep1-selected-telegram'])

    def test_document_label_rejects_changed_or_ambiguous_original_event(self):
        from gentactix import history_replay

        battle = '抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27'
        archive = history_replay.pin(battle, version='1.3.0')
        for duplicate in (False, True):
            source = history_replay.dataset(battle)
            original = next(event for event in source['events'] if event['date_label'] == '1953-07-27 22时')
            if duplicate:
                source['events'].append(copy.deepcopy(original))
                expected = '唯一命中'
            else:
                original['sources'][0]['locator'] = '改写出处'
                expected = '来源摘要已变化'
            with patch.object(history_replay, 'dataset', return_value=source):
                with self.assertRaisesRegex(ValueError, expected):
                    history_replay._author_pack(battle, archive['initial'])
                record = history_replay.preview_pinned(archive, len(archive['pack']['events']) - 1)['replay']
                self.assertEqual(record['event']['archive_entry_id'], 'armistice-entry-into-effect')

    def test_native_document_search_is_version_bound_and_never_advances_replay(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        archive = history_replay.pin(battle, version='1.3.0')
        old_archive = history_replay.pin(battle, version='1.2.0')
        world = history_replay.frame_pinned(archive, 0)
        session = {'war_state': world, 'turn_count': 0, 'use_rag': True}
        before = copy.deepcopy(session)

        def fetch(**args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'documents', **args},
            })

        with (patch.object(history_replay, 'dataset', side_effect=AssertionError('读取实时资料')),
              patch('backend.agent_tools.rag.search', side_effect=AssertionError('越过固定档案检索'))):
            first = fetch(query='接受 田中久一投降', limit=1)
            self.assertTrue(first['ok'], first)
            self.assertTrue(first['readonly'])
            self.assertEqual((first['total'], first['unfiltered_total']), (2, 5))
            self.assertEqual(first['dataset_hash'], world['history_replay']['dataset_hash'])
            self.assertEqual(first['documents'][0]['id'], 'guangzhou-ceremony')
            next_args = {key: value for key, value in first['next_args'].items() if key != 'kind'}
            second = fetch(**next_args)
            self.assertTrue(second['ok'], second)
            self.assertEqual(second['documents'][0]['id'], 'shantou-ceremony')
            self.assertIn('第11项', second['documents'][0]['sources'][0]['locator'])
            self.assertIsNone(second['next_args'])
            self.assertEqual(fetch(query='ＡＪ２０＿ＳＡＡＣ＿ＺＨＩＪＩＡＮＧ')['documents'][0]['id'],
                             'zhijiang-consultation')
            self.assertEqual(fetch(query='援军的位置')['documents'], [])
            self.assertEqual(session, before)

        for args in ({'offset': 1}, {**next_args, 'query': '芷江'},
                     {**next_args, 'limit': 3}, {'offset': True}, {'phase_id': 'reference'}):
            with self.subTest(args=args):
                self.assertFalse(fetch(**args)['ok'])
        session['war_state'] = history_replay.frame_pinned(archive, 1)
        self.assertEqual(fetch(**next_args), second)
        session['war_state'] = history_replay.frame_pinned(old_archive, 0)
        self.assertFalse(fetch(**next_args)['ok'])
        self.assertEqual(fetch()['documents'], [])
        session['war_state'] = {}
        self.assertFalse(fetch()['ok'])

    def test_native_document_search_rejects_detached_archive_digest(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        archive = history_replay.pin('抗日战争-全面反攻与受降总览-1945.08至1945.09', version='1.3.0')
        world = history_replay.frame_pinned(archive, 0)
        world['history_replay']['dataset_hash'] = '0' * 64
        result = _native_tool_dispatch({'session': {'war_state': world}}, {
            'tool': 'retrieve_history', 'args': {'kind': 'documents'},
        })
        self.assertFalse(result['ok'])
        self.assertIn('摘要不一致', result['error'])

    def test_native_document_search_matches_fixed_phase_index_and_binds_paging(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        archive = history_replay.pin(battle, version='1.6.6')
        world = history_replay.frame_pinned(archive, 0)
        session = {'war_state': world, 'turn_count': 0, 'use_rag': True}
        original = copy.deepcopy(session)

        def fetch(**args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'documents', **args},
            })

        with (patch.object(history_replay, 'dataset', side_effect=AssertionError('读取实时档案')),
              patch('backend.agent_tools.rag.search', side_effect=AssertionError('越过固定档案检索'))):
            first = fetch(phase_id='regional_reception_documents', limit=3)
            self.assertTrue(first['ok'], first)
            self.assertEqual((first['total'], first['unfiltered_total']), (8, 8))
            self.assertEqual(first['phase_id'], 'regional_reception_documents')
            pages = [first]
            for _ in range(2):
                continuation = pages[-1]['next_args']
                self.assertIsNotNone(continuation)
                self.assertEqual(continuation['phase_id'], first['phase_id'])
                pages.append(fetch(**continuation))
            self.assertIsNone(pages[-1]['next_args'])
            self.assertTrue(all(row['ok'] and row['view_version'] == first['view_version'] for row in pages))
            observed = [document['id'] for page in pages for document in page['documents']]
            regional = next(phase for phase in archive['initial']['definition']['phases']
                            if phase['id'] == first['phase_id'])
            self.assertCountEqual(observed, regional['archive_document_ids'])
            self.assertEqual({phase['id']: phase['document_count'] for phase in first['document_phases']},
                             {'surrender_documents': 9, 'regional_reception_documents': 8})
            matched = fetch(phase_id=first['phase_id'], query='上海', limit=8)
            self.assertGreater(matched['total'], 0)
            self.assertLess(matched['total'], matched['unfiltered_total'])
            self.assertTrue({row['id'] for row in matched['documents']} <= set(observed))
            self.assertEqual(session, original)

        continuation = first['next_args']
        without_phase = {key: value for key, value in continuation.items() if key != 'phase_id'}
        wrong_first_page = fetch(**{**continuation, 'phase_id': 'surrender_documents', 'offset': 0})
        self.assertFalse(wrong_first_page['ok'])
        self.assertIn('只有继续相同查询才原样使用next_args', wrong_first_page['error'])
        for args in (without_phase, {**continuation, 'phase_id': 'surrender_documents'},
                     {**continuation, 'query': '上海'}, {'phase_id': 'reference'}, {'phase_id': None}):
            with self.subTest(args=args):
                self.assertFalse(fetch(**args)['ok'])
        session['war_state'] = history_replay.frame_pinned(archive, 1)
        self.assertEqual(fetch(**continuation), pages[1])
        session['war_state'] = history_replay.frame_pinned(history_replay.pin(battle, version='1.6.5'), 0)
        self.assertFalse(fetch(**continuation)['ok'])
        self.assertNotIn('document_phases', fetch())

    def test_native_document_search_filters_exact_frozen_unit_with_stable_paging(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        archive = history_replay.pin(battle, version='2.3.7')
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay',
                   'war_state': history_replay.frame_pinned(archive, 0), 'use_rag': True}
        saved = copy.deepcopy(session)
        unit = 'ww2.cn.army66'
        prompt = history_replay.analysis_prompt(session['war_state'], '有哪些文书？', tools_available=True)
        self.assertIn('按单位查文书时传unit_id', prompt)

        def fetch(**args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'documents', **args},
            })

        with (patch.object(history_replay, 'dataset', side_effect=AssertionError('读取当前资料库')),
              patch('backend.agent_tools.rag.search', side_effect=AssertionError('调用实时检索'))):
            first = fetch(unit_id=unit, limit=1)
            self.assertTrue(first['ok'] and first['readonly'], first)
            self.assertEqual((first['total'], first['unfiltered_total']), (2, 2))
            continuation = first['next_args']
            self.assertEqual(continuation['unit_id'], unit)
            second = fetch(**continuation)
            self.assertIsNone(second['next_args'])
            self.assertCountEqual([page['documents'][0]['id'] for page in (first, second)],
                                  ['wjl-army66-oct7-12-report', 'wjl-saac-opening-overview'])
            for page in (first, second):
                document, = page['documents']
                self.assertTrue(any(unit == mention.get('roster_unit_id')
                                    for place in document['document_places'] for mention in place['unit_mentions']))
                self.assertTrue(all(citation['locator'] for citation in document['sources']))
            phase_result = fetch(unit_id=unit, phase_id='wanjialing_oct3_12_documentary_range', limit=1)
            report, = phase_result['documents']
            self.assertEqual(report['id'], 'wjl-army66-oct7-12-report')
            self.assertEqual((phase_result['total'], phase_result['unfiltered_total']), (1, 1))
            missed = fetch(unit_id=unit, query='wjl-army74-oct3-6-map')
            self.assertEqual((missed['total'], missed['unfiltered_total']), (0, 2))
            self.assertFalse(fetch(unit_id='ww2.cn.army')['ok'])
            self.assertFalse(fetch(unit_id=None)['ok'])
            self.assertFalse(fetch(**{**continuation, 'unit_id': 'ww2.cn.army74'})['ok'])
            self.assertFalse(fetch(**{k: v for k, v in continuation.items() if k != 'unit_id'})['ok'])
            self.assertFalse(fetch(**{**continuation, 'phase_id': 'wanjialing_oct3_12_documentary_range'})['ok'])
            self.assertEqual(session, saved)

        session['war_state'] = history_replay.frame_pinned(archive, 2)
        self.assertEqual(fetch(**continuation), second)
        previous = history_replay.pin(battle, version='2.3.6')
        session['war_state'] = history_replay.frame_pinned(previous, 0)
        self.assertFalse(fetch(**continuation)['ok'])
        old_documents = fetch(unit_id=unit)
        self.assertTrue(old_documents['ok'])
        self.assertEqual([row['id'] for row in old_documents['documents']], ['wjl-saac-opening-overview'])

    def test_native_document_phase_lookup_deduplicates_shared_statistical_documents(self):
        from gentactix import history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        world = history_replay.frame_pinned(history_replay.pin(battle, version='2.3.3'), 0)
        for phase in ('oct12_redeployment', 'oct17_withdrawal'):
            result = history_replay.document_observation(world, {'phase_id': phase})
            row, = result['documents']
            self.assertEqual(row['id'], 'wjl-guo-period-statistics')
            self.assertEqual(set(row['phase_ids']), {'oct12_redeployment', 'oct17_withdrawal'})
            self.assertEqual(result['unfiltered_total'], 1)
            self.assertIsNone(result['next_args'])

    def test_native_event_search_reads_other_entries_without_moving_replay(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '红军长征-四渡赤水-1935.01.19至1935.03.22'
        archive = history_replay.pin(battle, version='1.4.1')
        world = history_replay.frame_pinned(archive, 0)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world, 'use_rag': True}
        before = copy.deepcopy(session)

        def fetch(**args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'events', **args},
            })

        with (patch.object(history_replay, 'dataset', side_effect=AssertionError('读取实时资料')),
              patch('backend.agent_tools.rag.search', side_effect=AssertionError('越过固定档案检索'))):
            first = fetch(limit=1)
            self.assertTrue(first['ok'] and first['readonly'], first)
            self.assertEqual(first['total'], len(archive['pack']['events']))
            self.assertEqual(first['dataset_hash'], world['history_replay']['dataset_hash'])
            self.assertEqual(first['events'][0]['entry_number'], 1)
            second = fetch(**first['next_args'])
            self.assertEqual(second['events'][0]['entry_number'], 2)
            late, = fetch(query='１９３５－０２－０５')['events']
            self.assertEqual(late['entry_number'], 5)
            self.assertEqual(late['date_label'], '1935-02-05 · 未载钟点')
            self.assertEqual(late['precision'], '日')
            self.assertEqual(late['event_binding_status']['binding'], 'event_unbound')
            self.assertEqual(late['units'], [])
            self.assertTrue(any(ref.get('locator') for ref in late['sources']))
            self.assertFalse(late['event_binding_status']['live_deployment'])
            document, = fetch(query='zhaxi-resolution-adoption-account')['events']
            self.assertEqual(document['event_binding_status']['binding'], 'archive_document')
            operation, = fetch(query='LM03-CS-tucheng-contact-Jan28')['events']
            self.assertEqual(operation['event_binding_status']['binding'], 'operation_bound')
            self.assertEqual(operation['source_operation_id'], 'LM03-CS-tucheng-contact-Jan28')
            self.assertTrue(operation['units'])
            self.assertTrue(operation['places'])
            self.assertEqual(fetch(query='未收录词语')['events'], [])
            self.assertEqual(session, before)

        self.assertFalse(fetch(offset=1)['ok'])
        self.assertFalse(fetch(**{**first['next_args'], 'query': '会议'})['ok'])
        self.assertFalse(fetch(**{**first['next_args'], 'limit': 2})['ok'])
        self.assertFalse(fetch(**{**first['next_args'], 'kind': 'figures'})['ok'])
        session['war_state'] = history_replay.frame_pinned(archive, 1)
        self.assertEqual(fetch(**first['next_args']), second)
        session['war_state'] = history_replay.frame_pinned(history_replay.pin(battle, version='1.4.0'), 0)
        self.assertFalse(fetch(**first['next_args'])['ok'])
        session['war_state']['history_replay']['dataset_hash'] = '0' * 64
        self.assertFalse(fetch()['ok'])
        session.update(product_mode='historical', simulation_mode='open', war_state=world)
        self.assertFalse(fetch()['ok'])

    def test_native_figure_search_reads_pinned_scope_and_citations(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '红军长征-直罗镇战役-1935.11.20至1935.11.24'
        archive = history_replay.pin(battle, version='1.3.0')
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay',
                   'war_state': history_replay.frame_pinned(archive, 0), 'use_rag': False}
        before = copy.deepcopy(session)

        def fetch(**args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'retrieve_history', 'args': {'kind': 'figures', **args},
            })

        with (patch.object(history_replay, 'dataset', side_effect=AssertionError('读取实时资料')),
              patch('backend.agent_tools.rag.search', side_effect=AssertionError('越过固定档案检索'))):
            first = fetch(query='俘 获', limit=1)
            self.assertTrue(first['ok'] and first['readonly'], first)
            self.assertEqual((first['total'], first['unfiltered_total']), (2, 4))
            self.assertEqual(first['dataset_hash'], session['war_state']['history_replay']['dataset_hash'])
            figure, = first['figures']
            self.assertEqual((figure['value'], figure['qualifier']), (5300, '余人'))
            self.assertIn('S11', figure['scope'])
            self.assertIn('战果段', figure['sources'][0]['locator'])
            remainder = fetch(**first['next_args'])
            self.assertEqual(remainder['figures'][0]['value'], 5000)
            self.assertIsNone(remainder['next_args'])
            self.assertEqual(len(fetch(**first['unfiltered_args'])['figures']), 1)
            self.assertEqual(fetch(query='数值缺载')['total'], 2)
            normalized = fetch(query='Ｓ２０')['figures']
            self.assertTrue(normalized)
            self.assertEqual(normalized, fetch(query='s20')['figures'])
            self.assertEqual(session, before)

        self.assertFalse(fetch(offset=1)['ok'])
        self.assertFalse(fetch(**{**first['next_args'], 'limit': 2})['ok'])
        self.assertFalse(fetch(phase_id='campaign_reference')['ok'])
        session['war_state'] = history_replay.frame_pinned(archive, 1)
        self.assertEqual(fetch(**first['next_args']), remainder)
        session['war_state'] = history_replay.frame_pinned(history_replay.pin(battle, version='1.2.0'), 0)
        self.assertFalse(fetch(**first['next_args'])['ok'])
        session.update(product_mode='historical', simulation_mode='open')
        self.assertFalse(fetch()['ok'])

    def test_document_and_figure_queries_can_follow_exact_versioned_cross_references(self):
        from backend.agent_tools import exec_retrieve_history
        from gentactix import history_replay

        battle = '抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27'
        archive = history_replay.pin(battle, version='1.4.6')
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay',
                   'war_state': history_replay.frame_pinned(archive, 0)}
        snapshot = copy.deepcopy(session)
        response = exec_retrieve_history(session, {'kind': 'documents', 'query': '战俘遣返委员会规定席位'})
        document, = response['documents']
        self.assertEqual(document['id'], 'armistice-signing')
        self.assertEqual(document['related_figure_count'], 2)
        self.assertEqual([row['figure_id'] for row in document['related_figures']],
                         ['armistice-pow-repatriation-limit', 'armistice-pow-committee-seats'])
        abbreviated = exec_retrieve_history(session, {'kind': 'documents', 'query': document['id'], 'limit': 1})
        self.assertEqual(abbreviated['documents'][0]['related_figure_count'], 2)
        self.assertEqual(abbreviated['documents'], [document])
        self.assertIsNone(abbreviated['next_args'])
        # A one-document page must still carry every attached statistic,
        # even when the search matched the second figure.
        single = exec_retrieve_history(session, {'kind':'documents', 'query':'战俘遣返委员会规定席位', 'limit':1})
        self.assertEqual(single['documents'], [document])
        figures = exec_retrieve_history(session, {'kind': 'figures', 'query': document['id'], 'limit': 1})
        first, = figures['figures']
        self.assertEqual((first['id'], first['value']), (document['related_figures'][0]['figure_id'], 60))
        self.assertEqual(first['sources'][0]['evidence_kind'], 'archive_publication')
        next_page = exec_retrieve_history(session, figures['next_args'])
        self.assertEqual(next_page['figures'][0]['value'], 6)
        exact = exec_retrieve_history(session, {'kind': 'figures', 'query': next_page['figures'][0]['id']})
        self.assertEqual(exact['figures'], next_page['figures'])
        self.assertEqual(session, snapshot)

        old = history_replay.pin(battle, version='1.4.5')
        session['war_state'] = history_replay.frame_pinned(old, 0)
        legacy = exec_retrieve_history(session, {'kind': 'documents', 'query': 'armistice-signing'})
        self.assertNotIn('related_figures', legacy['documents'][0])
        self.assertFalse(exec_retrieve_history(session, figures['next_args'])['ok'])

    def test_figure_search_preserves_documented_zero_and_rejects_detached_digest(self):
        from backend.agent_tools import exec_retrieve_history
        from gentactix import history_replay

        archive = history_replay.pin('红军长征-强渡乌江-1935.01.01至1935.01.06', version='1.1.2')
        world = history_replay.frame_pinned(archive, 0)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world}
        result = exec_retrieve_history(session, {'kind': 'figures', 'query': '限定阶段'})
        row, = result['figures']
        self.assertEqual(row['value'], 0)
        self.assertIn('中流前', row['scope'])
        world['history_replay']['dataset_hash'] = '0' * 64
        self.assertFalse(exec_retrieve_history(session, {'kind': 'figures'})['ok'])

    def test_analysis_prompt_prioritizes_the_relevant_evidence_and_scopes_unknowns(self):
        from gentactix import history_replay

        archive = history_replay.pin('红军长征-强渡乌江-1935.01.01至1935.01.06', version='1.1.2')
        world = history_replay.frame_pinned(archive, 0)
        prompt = history_replay.analysis_prompt(world, '全战役伤亡是否有统计？', tools_available=True)
        self.assertIn('全档统计先查retrieve_history(kind="figures")', prompt)
        self.assertIn('按单位和阶段登记的数值查retrieve_history(kind="measurements")', prompt)
        self.assertIn('across_phases=true和unit_id，省略phase_id', prompt)
        self.assertIn('直接使用 observation.entry_number', prompt)
        self.assertIn('"entry_number": 1', prompt)
        self.assertIn('资料足以回答问题时停止检索', prompt)
        self.assertIn('全范围合计缺载时，首句直接说明缺载', prompt)
        self.assertIn('首句应为“全战役伤亡合计未载”', prompt)
        self.assertIn('不能由两个下界推断差值、差值区间或净增减方向', prompt)
        self.assertIn('区分条目数与出处数', prompt)
        self.assertIn('注释提到的异文不能写成单独收录的数字条目', prompt)

    def test_documentary_prompt_distinguishes_missing_entries_from_dated_evidence(self):
        from gentactix import history_replay
        from tools.qa.document_commentary_receipt import BATTLE, VERSION

        world = history_replay.frame_pinned(history_replay.pin(BATTLE, version=VERSION), 2)
        self.assertIn('1945-08-15', world['history_replay']['event']['date_label'])
        self.assertTrue(any('8 月 14 日' in source['title'] for source in world['history_replay']['event']['sources']))
        prompt = history_replay.analysis_prompt(world, '复核文书的颁布和广播日期。', tools_available=True)
        self.assertIn('相邻条目之间没有单独登记，不表示该期间没有史料记载', prompt)
        self.assertIn('正文、出处或补充复核明确记载的日期及事项应照引', prompt)
        self.assertIn('仅把缺乏依据的具体事项标为未知', prompt)
        self.assertNotIn('两份文书之间的空白保持未知', prompt)

    def test_archive_preview_still_checks_freeze_and_phase_integrity(self):
        from gentactix import history_replay

        archive = history_replay.pin('抗日战争-万家岭战役-1938.09下旬至1938.10', version='1.1.0')
        forged = copy.deepcopy(archive)
        forged['pack']['events'][0]['event'] = '修改已冻结的史料'
        with self.assertRaisesRegex(ValueError, '来源包摘要不一致'):
            history_replay.preview_pinned(forged, 0)
        forged = copy.deepcopy(archive)
        forged['initial']['phase_id'] = 'not-in-fixture'
        with self.assertRaisesRegex(ValueError, '未知历史初始阶段'):
            history_replay.preview_pinned(forged, 0)

    def test_native_history_observation_resolves_frozen_event_source_locators(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        archive = history_replay.pin(battle, version='1.2.0')
        cursor = next(i for i, event in enumerate(archive['pack']['events'])
                      if event.get('date') == '1945-09-09')
        world = history_replay.frame_pinned(archive, cursor)
        session = {'id': 'archived-citation', 'war_state': world, 'turn_count': cursor,
                   'time_step': '30分钟', 'history': [], 'trajectory': []}
        before = copy.deepcopy(session)
        with patch.object(history_replay, 'dataset', side_effect=AssertionError('已冻结的档案不读取新目录')):
            result = _native_tool_dispatch({'session': session}, {
                'tool': 'get_afsim_observation', 'args': {'limit': 1},
            })
        self.assertTrue(result['ok'], result)
        event = result['history_replay']['event']
        self.assertEqual(event['sources'][0]['id'], 'AJ20_SAAC_NANJING')
        self.assertEqual(event['sources'][0]['locator'], event['source_locator']['AJ20_SAAC_NANJING'])
        self.assertEqual(session, before)

    def test_source_reference_ids_resolve_without_duplicate_rows_or_fake_deployment(self):
        from backend import afsim_state
        from gentactix import history_replay
        world = history_replay.frame_pinned(history_replay.pin(
            '红军长征-湘江战役-1934.11.25至1934.12.01', version='1.2.0'), 8)
        session = {'id': 'source-id-compatibility', 'war_state': world, 'turn_count': 8,
                   'time_step': '30分钟', 'history': [], 'trajectory': []}
        before = copy.deepcopy(session)
        full = afsim_state.observation(copy.deepcopy(session), {'limit': 2})
        first, second = full['units']
        last = afsim_state.observation(session, {'limit': 16})['units'][-1]
        requested = [first['historical_unit_id'], first['id'], last['historical_unit_id'], 'unknown-source-id']
        args = {'ids': requested, 'limit': 1}
        for offset, expected in ((0, first), (1, last)):
            observed = afsim_state.observation(session, args)
            self.assertEqual(len(observed['units']), 1)
            self.assertEqual(observed['units'][0]['id'], expected['id'])
            self.assertEqual(observed['units'][0]['historical_unit_id'], expected['historical_unit_id'])
            self.assertEqual([u['historical_unit_id'] for u in observed['history_replay']['units']],
                             [expected['historical_unit_id']])
            self.assertEqual(observed['history_replay']['next_offset'], observed['next_offset'])
            self.assertEqual(observed['unknown_ids'], ['unknown-source-id'])
            self.assertEqual(observed['next_offset'], 1 if offset == 0 else None)
            self.assertIsNone(observed['units'][0]['position'])
            self.assertFalse(observed['units'][0]['available'])
            self.assertEqual(observed['units'][0]['actions'], [])
            args = observed['next_args']
        self.assertIsNone(args)
        self.assertEqual(session, before)

    def test_archival_roster_reports_declared_coverage_and_unknown_membership(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        cases = (
            ('抗日战争-万家岭战役-1938.09下旬至1938.10', '2.3.0',
             'ww2.jp.division106', 'partial', ['ww2.jp.regiment123'], True),
            ('抗日战争-万家岭战役-1938.09下旬至1938.10', '2.3.0',
             'ww2.cn.division90', 'unknown', [], True),
            ('抗日战争-全面反攻与受降总览-1945.08至1945.09', '1.6.0',
             'ww2.cn.pingbei_command', 'undeclared',
             ['ww2.cn.pingbei_regiment10', 'ww2.cn.pingbei_regiment40'], False),
        )
        for battle, version, unit_id, status, children, has_evidence in cases:
            with self.subTest(unit=unit_id):
                archive = history_replay.pin(battle, version=version)
                world = history_replay.frame_pinned(archive, 0)
                session = {'id': 'historical-coverage', 'war_state': world, 'turn_count': 0,
                           'time_step': '30分钟', 'history': [], 'trajectory': []}
                original = copy.deepcopy(session)

                def fetch(args):
                    return _native_tool_dispatch({'session': session}, {
                        'tool': 'get_afsim_observation', 'args': args,
                    })

                compact = fetch({'ids': [unit_id], 'limit': 1})
                coverage = compact['history_replay']['units'][0]['subordinate_coverage']
                self.assertEqual(coverage, {'status': status, 'registered_direct_child_count': len(children),
                                            'unlisted_membership_unknown': True})
                detail = fetch(compact['units'][0]['detail_query'])
                observed = detail['history_replay']['units'][0]['subordinate_coverage']
                self.assertEqual([unit['id'] for unit in observed['registered_direct_children']], children)
                self.assertEqual(bool(observed['evidence']), has_evidence)
                self.assertTrue(all(ref.get('locator') and ref.get('url') for ref in observed['evidence']))
                self.assertEqual(bool(observed['scope']), has_evidence)
                self.assertIsNone(detail['units'][0]['position'])
                self.assertEqual(detail['units'][0]['actions'], [])
                self.assertEqual(session, original)

    def test_archival_roster_presence_reads_only_the_phase_bound_to_the_frame(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '红军长征-红二十五军长征-1934.11.16至1935.09.16'
        archive = history_replay.pin(battle, version='1.6.2')
        query = {'ids': ['r25.red.army25', 'r25.red.reg224'], 'limit': 2}
        cases = (
            ('1935-09-15', None, ['unverified', 'unverified']),
            ('LM09-RED25-dushu-evening-breakout-1126', 'dushu_evening', ['outside_scope', 'reported_present']),
            ('LM09-RED25-yongping-reunion-0916', 'yongping_reunion', ['reported_present', 'outside_scope']),
        )
        for key, phase_id, statuses in cases:
            with self.subTest(frame=key):
                cursor = next(i for i, event in enumerate(archive['pack']['events'])
                              if event.get('event_key') == key or event.get('date') == key)
                world = history_replay.frame_pinned(archive, cursor)
                session = {'id': 'source-phase-presence', 'war_state': world, 'turn_count': cursor,
                           'time_step': '30分钟', 'history': [], 'trajectory': []}
                original = copy.deepcopy(session)
                compact = _native_tool_dispatch({'session': session}, {
                    'tool': 'get_afsim_observation', 'args': query,
                })
                replay = compact['history_replay']
                self.assertEqual(replay['roster_phase']['id'] if replay['roster_phase'] else None, phase_id)
                self.assertEqual({u['historical_unit_id']: u['historical_presence'] for u in replay['units']},
                                 dict(zip(query['ids'], statuses, strict=True)))
                self.assertTrue(all('historical_presence_evidence' not in u for u in replay['units']))
                outer = next(u for u in compact['units'] if u['historical_unit_id'] == query['ids'][0])
                detail = _native_tool_dispatch({'session': session}, {
                    'tool': 'get_afsim_observation', 'args': outer['detail_query'],
                })
                unit = detail['history_replay']['units'][0]
                self.assertEqual(unit['historical_presence'], statuses[0])
                sources = unit['historical_presence_evidence']
                self.assertEqual(bool(sources), phase_id is not None)
                self.assertTrue(all(item['locator'] and item['url'] for item in sources))
                self.assertTrue(unit['subordinate_coverage']['unlisted_membership_unknown'])
                self.assertIsNone(detail['units'][0]['position'])
                self.assertEqual(detail['units'][0]['actions'], [])
                self.assertEqual(session, original)

    def test_archival_presence_distinguishes_absent_record_from_declared_unknown(self):
        from backend.main import _native_tool_dispatch
        from gentactix import historical_initial, history_replay

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ06-wuhan')
        archive = history_replay.pin(battle, version='1.6.22')
        for phase, recorded in [('campaign_opening', False), ('oct1_6_div90_local', True)]:
            with self.subTest(phase=phase):
                cursor = next(i for i, event in enumerate(archive['pack']['events'])
                              if event.get('historical_binding', {}).get('phase_id') == phase)
                world = history_replay.frame_pinned(archive, cursor)
                session = {'id': 'archive-record', 'war_state': world, 'turn_count': cursor,
                           'time_step': '30分钟', 'history': [], 'trajectory': []}
                result = _native_tool_dispatch({'session': session}, {
                    'tool': 'get_afsim_observation',
                    'args': {'ids': ['ww2.jp.division3'], 'limit': 1, 'detail': True},
                })
                row, = result['history_replay']['units']
                self.assertEqual(row['historical_presence'], 'unverified')
                self.assertIs(row['historical_presence_recorded'], recorded)
                self.assertEqual(bool(row['historical_presence_evidence']), recorded)

    def test_archival_coverage_summary_keeps_scoped_declarations_with_no_named_children(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        archive = history_replay.pin(battle, version='1.5.0')
        world = history_replay.frame_pinned(archive, 0)
        session = {'id': 'coverage-register', 'war_state': world, 'turn_count': 0,
                   'time_step': '30分钟', 'history': [], 'trajectory': []}
        baseline = copy.deepcopy(session)
        response = _native_tool_dispatch({'session': session}, {
            'tool': 'get_afsim_observation',
            'args': {'ids': ['re.red.front2'], 'limit': 1, 'detail': True},
        })
        replay = response['history_replay']
        self.assertEqual(replay['registered_parent_coverage_counts']['partial'], 5)
        self.assertEqual(replay['parent_coverage_counts']['partial'], 11)
        coverage = replay['units'][0]['subordinate_coverage']
        self.assertEqual(coverage['status'], 'partial')
        self.assertEqual(coverage['registered_direct_children'], [])
        self.assertTrue(coverage['unlisted_membership_unknown'])
        self.assertTrue(coverage['scope'])
        self.assertTrue(all(item['locator'] for item in coverage['evidence']))
        self.assertEqual(session, baseline)

    def test_native_archive_roster_continuation_requires_same_frame_and_query(self):
        from backend.main import _native_tool_dispatch
        from gentactix import history_replay

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        archive = history_replay.pin(battle, version='1.1.0')
        first_world = history_replay.frame_pinned(archive, 4)
        next_world = history_replay.frame_pinned(archive, 7)
        other_archive = history_replay.pin(battle, version='1.2.0')
        other_world = history_replay.frame_pinned(other_archive, 4)
        session = {'id': 'archived-roster', 'war_state': first_world, 'turn_count': 4,
                   'time_step': '30分钟', 'history': [], 'trajectory': []}

        def fetch(args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'get_afsim_observation', 'args': args,
            })

        first = fetch({'limit': 2})
        continuation = first['next_args']
        self.assertEqual(continuation['offset'], 2)
        again = fetch(continuation)
        self.assertTrue(again['ok'], again)
        self.assertEqual(again['view_version'], first['view_version'])
        self.assertEqual(again['history_replay']['cursor'], 4)
        detail = first['units'][0]['detail_query']
        self.assertTrue(fetch(detail)['ok'])

        for bad_args in ({'offset': 2, 'limit': 2},
                         {**continuation, 'limit': 3},
                         {**continuation, 'ids': [first['units'][0]['id']]},
                         {**continuation, 'detail': True}):
            rejected = fetch(bad_args)
            self.assertFalse(rejected['ok'], rejected)
            self.assertIn('史料', rejected['error'])
        for world in (next_world, other_world):
            session['war_state'] = world
            self.assertFalse(fetch(continuation)['ok'])
            self.assertFalse(fetch(detail)['ok'])
            self.assertTrue(fetch({'limit': 2})['ok'])

        session['war_state'] = first_world
        stamp = history_replay.roster_view_version

        def switch_frame(record, query, *, review_revision=None):
            session['war_state'] = next_world
            session['turn_count'] = 7
            return stamp(record, query, review_revision=review_revision)

        with patch.object(history_replay, 'roster_view_version', side_effect=switch_frame):
            isolated = fetch(continuation)
        self.assertTrue(isolated['ok'], isolated)
        self.assertEqual(isolated['turn'], 4)
        self.assertEqual(isolated['history_replay']['cursor'], 4)
        self.assertEqual(isolated['units'], again['units'])

    def test_archival_parent_reviews_isolate_corrupt_editions_and_keep_unknown_coverage(self):
        from backend.main import _native_tool_dispatch
        from gentactix import historical_reviews, history_replay

        battle = '红军长征-红二六军团抢渡金沙江-1936.04.25至1936.04.28'
        profile, old_version, current_version = 'LM13-jinsha1936', '1.5.2', '1.5.3'
        identity = 'lm.red.command26'
        old, current = (history_replay.pin(battle, version=version)
                        for version in (old_version, current_version))
        world = history_replay.frame_pinned(current, 0)
        session = {'id': 'corrupt-edition-roster', 'war_state': world, 'turn_count': 0,
                   'time_step': '30分钟', 'history': [], 'trajectory': []}
        saved = copy.deepcopy(session)
        record = world['history_replay']
        old_hash = history_replay.frame_pinned(old, 0)['history_replay']['dataset_hash']
        data = json.loads(historical_reviews.PARENT_REVIEW_PATH.read_bytes())
        expected = history_replay.parent_review_index(current, record['dataset_hash'])

        def fetch(args):
            return _native_tool_dispatch({'session': session}, {'tool': 'get_afsim_observation', 'args': args})

        with tempfile.TemporaryDirectory() as root, patch.object(
                historical_reviews, 'PARENT_REVIEW_PATH', Path(root) / 'reviews.json'):
            def publish():
                historical_reviews.PARENT_REVIEW_PATH.write_text(json.dumps(data), encoding='utf-8')

            publish()
            initial = fetch({'limit': 1, 'detail': True})
            self.assertTrue(initial['ok'], initial)
            page = initial['next_args']
            self.assertTrue(page)
            data['profiles'][profile][old_version] = None
            data['profiles']['unrelated-bad-profile'] = []
            publish()
            self.assertEqual(history_replay.parent_review_index(current, record['dataset_hash']), expected)
            self.assertTrue(fetch(page)['ok'])
            row = fetch({'ids': [identity], 'limit': 1, 'detail': True})['history_replay']['units'][0]
            self.assertTrue(row['subordinate_coverage']['unlisted_membership_unknown'])
            self.assertEqual(row['subordinate_coverage']['source_scope_review'], expected['entries'][identity])
            broken = history_replay.parent_review_index(old, old_hash)
            self.assertTrue(broken['parent_review_unavailable'])
            self.assertFalse(broken['entries'])
            with self.assertRaisesRegex(ValueError, f'{profile}/{old_version}'):
                historical_reviews.read_parent_source_reviews()

            data['profiles'][profile][current_version] = []
            publish()
            self.assertFalse(fetch(page)['ok'])
            reopened = fetch({'ids': [identity], 'limit': 1, 'detail': True})['history_replay']
            self.assertTrue(reopened['parent_review_unavailable'])
            self.assertTrue(reopened['units'][0]['subordinate_coverage']['unlisted_membership_unknown'])
            self.assertNotIn('source_scope_review', reopened['units'][0]['subordinate_coverage'])
            self.assertEqual(session, saved)

    def test_archival_roster_continuation_rejects_changed_parent_review_snapshot(self):
        from backend.main import _native_tool_dispatch
        from gentactix import historical_reviews, history_replay

        profile, version, identity = 'LM13-jinsha1936', '1.5.3', 'lm.red.command26'
        battle = '红军长征-红二六军团抢渡金沙江-1936.04.25至1936.04.28'
        pinned = history_replay.pin(battle, version=version)
        session = {'id': 'review-bound-roster', 'war_state': history_replay.frame_pinned(pinned, 0),
                   'turn_count': 0, 'time_step': '30分钟', 'history': [], 'trajectory': []}
        saved = copy.deepcopy(session)
        registry = historical_reviews.read_parent_source_reviews()

        def fetch(args):
            return _native_tool_dispatch({'session': session}, {
                'tool': 'get_afsim_observation', 'args': args,
            })

        with patch.object(historical_reviews, 'read_parent_source_reviews',
                          side_effect=lambda **_: copy.deepcopy(registry)) as read_registry:
            selected = fetch({'ids': [identity], 'limit': 1})
            self.assertTrue(selected['ok'], selected)
            detail_query = selected['units'][0]['detail_query']
            result = fetch(detail_query)
            self.assertTrue(result['ok'], result)
            first = fetch({'limit': 1, 'detail': True})
            self.assertTrue(first['ok'], first)
            continuation = first['next_args']
            self.assertTrue(fetch(continuation)['ok'])

            registry[profile]['1.5.2']['parents'][identity]['finding'] += '（仅旧版复核文字变化）'
            self.assertTrue(fetch(continuation)['ok'])
            self.assertTrue(fetch(detail_query)['ok'])
            registry[profile][version]['parents'][identity]['finding'] += '（当前版补查）'
            for ticket in (continuation, detail_query):
                rejected = fetch(ticket)
                self.assertFalse(rejected['ok'], rejected)
                self.assertIn('重新读取第一页', rejected['error'])
            read_registry.reset_mock()
            revised = fetch({'ids': [identity], 'limit': 1, 'detail': True})
            self.assertTrue(revised['ok'], revised)
            details = revised['history_replay']['units'][0]['subordinate_coverage']['source_scope_review']
            self.assertTrue(details['finding'].endswith('（当前版补查）'))
            self.assertEqual(read_registry.call_count, 1)
            self.assertEqual(session, saved)

        with patch.object(historical_reviews, 'read_parent_source_reviews', side_effect=ValueError('登记暂不可读')):
            rejected = fetch(revised['units'][0]['detail_query'])
            self.assertFalse(rejected['ok'], rejected)
            available_archive = fetch({'ids': [identity], 'limit': 1, 'detail': True})
            self.assertTrue(available_archive['ok'], available_archive)
            self.assertTrue(available_archive['history_replay']['parent_review_unavailable'])
            self.assertEqual(session, saved)

    def test_open_world_still_requires_registered_ids(self):
        from backend import afsim_state
        session = {'id': 'open-id-contract', 'time_step': '30分钟', 'turn_count': 0,
            'war_state': {'current_time': '1938-09-17 00:00', 'red_units': [{
                'name': '教学编组', 'historical_unit_id': 'source.ref', 'type': '步兵',
                'hp': 100, 'lat': 31.7, 'lng': 115.7}], 'blue_units': []}}
        observed = afsim_state.observation(copy.deepcopy(session), {'ids': ['source.ref']})
        self.assertEqual(observed['units'], [])
        self.assertEqual(observed['unknown_ids'], ['source.ref'])

    def test_native_runtime_only_exposes_source_readers_and_keeps_world_unchanged(self):
        from backend import harness_engine as h, runtime_bridge, main, afsim_state
        from gentactix import history_replay
        world = history_replay.frame('红军长征-湘江战役-1934.11.25至1934.12.01', 0)
        for engine in ('narrative', 'afsim'):
            for role in ('chat', 'strategist'):
                with self.subTest(engine=engine, role=role):
                    session = {'id': 'readonly-source-test', 'war_state': copy.deepcopy(world),
                        'turn_count': 0, 'execution_backend': engine, 'product_mode': 'analysis',
                        'simulation_mode': 'replay', 'history': [], 'trajectory': []}
                    before = copy.deepcopy(session)
                    sid = 'readonly-source-test-' + engine + '-' + role
                    def fake_run(role_id, prompt, **kwargs):
                        policy = h._run_policies[role_id]
                        self.assertEqual(set(policy['allowed_tools']), {
                            'get_afsim_observation', 'get_afsim_changes', 'get_observation', 'retrieve_history'})
                        context = runtime_bridge._contexts[role_id]
                        result = main._native_tool_dispatch(context, {'tool': 'get_afsim_observation', 'args': {'limit': 1}})
                        self.assertEqual(result['history_replay']['cursor'], 0)
                        return SimpleNamespace(final_response='来源核对完成。', finish_reason='completed', events=[])
                    with patch.object(h, 'run_role', side_effect=fake_run):
                        h._run_brain('只读来源核对', sid, role=role, native_context=afsim_state.operation_context(session))
                    self.assertEqual(session, before)
                    self.assertNotIn(sid, runtime_bridge._contexts)
                    self.assertNotIn(sid, h._run_policies)

    def test_normal_analysis_keeps_existing_dry_run_tools(self):
        from backend import harness_engine as h
        for engine in (False, True):
            self.assertIn('evaluate_action', h.role_policy('chat', tools=True, external=engine)['allowed_tools'])


if __name__=='__main__':unittest.main()
