"""HTTP lifecycle checks. Hold only a metadata lookup or a plain temporary JSON write."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from backend import main, scenario_builder as builder, scenario_checkpoints


PARENT = '1'*32
REQUESTS = {
    'scenarios/build': (builder.scenario_basis, 'exercise_seed', {'mission_id':'QA'}),
    'scenarios/validate': (builder, 'load', {'mission_id':'QA','parent_draft_id':PARENT,'configuration':{}}),
    'scenarios/from-historical': (builder, 'historical_draft_base', {'base_draft_id':PARENT}),
    'historical-scenarios/build': (builder, 'historical_basis', {'battle':'QA','phase_id':'QA'}),
    'historical-scenarios/resume': (scenario_checkpoints, 'read', {'assembly_id':PARENT}),
    'historical-scenarios/validate': (builder, 'load', {'parent_draft_id':PARENT,'parameters':{}}),
    'historical-scenarios/retry-load': (builder, 'load', {'configuration_id':PARENT}),
}
VALIDATE = 'scenarios/validate'


class DraftLifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.client = TestClient(main.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        for stub in (patch.object(builder,'directory',return_value=self.folder),
                     patch.object(builder.h,'_run_brain',side_effect=AssertionError('unexpected model call')),
                     patch.object(builder.afsim_world,'run_scene',side_effect=AssertionError('unexpected runtime'))):
            stub.start()
            self.addCleanup(stub.stop)

    def post(self, name, operation_id):
        return self.client.post('/api/'+name, json={**REQUESTS[name][2], 'operation_id':operation_id})

    def progress(self, identity):
        return self.client.get('/api/scenarios/operations/'+identity+'/progress').json()

    def cancel(self, identity):
        return self.client.post('/api/scenarios/operations/'+identity+'/cancel')

    @contextmanager
    def hold(self, name, callback=None):
        identity = uuid4().hex
        started, release = Event(), Event()

        def wait():
            started.set()
            if not release.wait(8):
                raise TimeoutError('test did not release the operation')

        def lookup(*args, **kwargs):
            wait()
            raise ValueError('fixture stopped at metadata lookup')

        module, attr, _ = REQUESTS[name]
        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(module,attr,side_effect=lookup if not callback else None,
                return_value={'id':PARENT,'mission_id':'QA','construction':{'source':'dsh_native_skill'}}), \
                patch.object(builder,'stage',side_effect=lambda *a,**kw:callback(wait)):
            pending = pool.submit(self.post,name,identity)
            try:
                self.assertTrue(started.wait(6), name)
                yield identity
            finally:
                release.set()
                self.reply = pending.result(timeout=5)
        self.assertFalse(self.progress(identity)['active'])
        self.assertNotIn(identity, builder._active)
        self.assertEqual(self.cancel(identity).status_code, 409)

    def test_progress_ids_match_request_during_initial_read(self):
        for name in REQUESTS:
            with self.subTest(name=name):
                with self.hold(name) as identity:
                    snapshot = self.progress(identity)
                    self.assertTrue(snapshot['active'])
                    self.assertEqual(snapshot['progress']['operation_id'], identity)
                    self.assertFalse(snapshot['cancel_requested'])
                    self.assertEqual(self.cancel(uuid4().hex).status_code,409)
                    self.assertFalse(self.progress(identity)['cancel_requested'])
                self.assertEqual(self.reply.status_code, 502 if name=='scenarios/build' else 422)

    def test_cancel_returns_conflict_and_does_not_replay_native_cancel(self):
        for name in REQUESTS:
            with self.subTest(name=name), patch.object(builder.h,'cancel_observer',wraps=builder.h.cancel_observer) as stop:
                with self.hold(name) as identity:
                    one = self.cancel(identity)
                    two = self.cancel(identity)
                    snapshot = self.progress(identity)
                self.assertEqual([one.status_code,two.status_code,self.reply.status_code],[200,200,409])
                self.assertTrue(snapshot['cancel_requested'])
                self.assertEqual(stop.call_count,1)
                self.assertIn('已取消',self.reply.text)
                self.assertNotIn('fixture stopped',self.reply.text)
                self.assertFalse(list(self.folder.iterdir()))

    def test_cancel_at_fsync_does_not_replace_existing_file(self):
        path = self.folder/(PARENT+'.json')
        path.write_text('{"saved":"original"}')
        def save(wait):
            with patch.object(builder.os,'fsync',side_effect=lambda fd:wait()):
                return builder._save_draft({'id':PARENT,'saved':'new'},None)
        with self.hold(VALIDATE,save) as identity:
            self.assertEqual(self.cancel(identity).status_code,200)
        self.assertEqual(json.loads(path.read_bytes()),{'saved':'original'})
        self.assertEqual(self.reply.status_code,409)
        self.assertEqual(list(self.folder.iterdir()),[path])

    def test_late_cancellation_cannot_claim_a_completed_write(self):
        def save(wait):
            receipt = builder._save_draft({'id':PARENT,'saved':'done'},None)
            wait()
            return receipt
        with self.hold(VALIDATE,save) as identity:
            late = self.cancel(identity)
        self.assertEqual(self.reply.status_code,200)
        self.assertEqual(late.status_code,409)
        self.assertIn('保存',late.text)
        self.assertEqual(builder.load(PARENT)['saved'],'done')

    def test_busy_and_late_results_do_not_change_the_next_request(self):
        def slow(wait):
            wait()
            return {'unexpected':'stale success'}
        with self.hold(VALIDATE,slow) as first:
            self.assertEqual(self.post(VALIDATE,first).status_code,409)
            self.assertEqual(self.cancel(first).status_code,200)
        self.assertEqual(self.reply.status_code,409)
        with self.hold(VALIDATE,slow) as second:
            self.assertEqual(self.cancel(first).status_code,409)
            self.assertFalse(self.progress(second)['cancel_requested'])
        self.assertEqual(self.reply.status_code,200)

    def test_storage_error_preserves_previous_file_and_does_not_expose_paths(self):
        path = self.folder/(PARENT+'.json')
        path.write_text('{"saved":"original"}')
        def save(wait):
            wait()
            with patch.object(builder.os,'replace',side_effect=OSError('private directory '+str(path))):
                return builder._save_draft({'id':PARENT,'saved':'new'},None)
        with self.hold(VALIDATE,save):
            pass
        self.assertEqual(self.reply.status_code,503)
        self.assertNotIn(str(self.folder),self.reply.text)
        self.assertIn('存储',self.reply.text)
        self.assertEqual(list(self.folder.iterdir()),[path])
        self.assertEqual(builder.load(PARENT)['saved'],'original')

    def test_cancel_preserves_durable_intermediate_receipt_only(self):
        def save(wait):
            builder._save_draft({'id':PARENT,'kind':'historical_configuration'},None)
            wait()
            return builder._save_draft({'id':'2'*32},None)

        with self.hold(VALIDATE,save) as identity:
            self.assertEqual(self.cancel(identity).status_code,200)
        self.assertEqual(self.reply.status_code,409)
        self.assertEqual(self.reply.json()['detail']['configuration_id'],PARENT)
        self.assertEqual(list(self.folder.iterdir()),[self.folder/(PARENT+'.json')])

    def test_no_false_rollback_after_completed_write_and_storage_error(self):
        def save(wait):
            wait()
            builder._save_draft({'id':PARENT,'saved':'done'},None)
            raise OSError('cannot link record')

        with self.hold(VALIDATE,save):
            pass
        self.assertEqual(self.reply.status_code,503)
        self.assertEqual(self.reply.json()['detail']['draft_id'],PARENT)
        self.assertEqual(builder.load(PARENT)['saved'],'done')

    def test_saved_partial_receipt_survives_cancel(self):
        from fastapi import HTTPException
        summary = dict(validated_actors=0,total_actors=0)
        error = RuntimeError('stopped')
        error.assembly_id, error.assembly_summary = PARENT, summary
        with self.assertRaises(HTTPException) as caught:
            with builder._draft_operation(uuid4().hex,'QA') as op:
                op.cancel_requested = True
                raise builder._assembly_failure(error,True)
        self.assertEqual(caught.exception.status_code,409)
        self.assertEqual(caught.exception.detail['assembly_progress'],summary)
        self.assertEqual(caught.exception.detail['assembly_id'],PARENT)
        self.assertIsNone(builder._current_draft.get())
