"""Use the saved model settings before generating new public archive commentary."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import harness_engine, llm_settings, main
from tools.qa.document_commentary_receipt import BATTLE, VERSION


class DocumentaryConfigFreshnessTests(unittest.TestCase):
    def use_patch(self, operation):
        installed = operation.start()
        self.addCleanup(operation.stop)
        return installed

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        h = harness_engine
        isolated = {
            'GENTACTIX_SESSION_DIR': str(self.root/'sessions'), 'GENTACTIX_TRACE_DIR': str(self.root/'traces'),
            'GENTACTIX_ROLE_INDEX': str(self.root/'roles.json'), 'GENTACTIX_NATIVE_RUNTIME': '0',
        }
        self.use_patch(patch.dict(os.environ, isolated))
        self.use_patch(patch.multiple(llm_settings, CONFIG_PATH=self.root/'model.enc', KEY_PATH=self.root/'vault.key',
                                         LOAD_ERROR=''))
        self.use_patch(patch.multiple(main, _SESSIONS={}, _MODEL_CONFIG_STAMP=None,
                                         _MODEL_CONFIG_REVISION=uuid4().hex))
        fields = ('LLM_BASE_URL','LLM_MODEL','LLM_API_KEY','LLM_MAX_TOKENS','CONTEXT_WINDOW','REQUEST_TIMEOUT_SECONDS',
                  'ROLE_POLICIES','RUNTIME_MAX_STEPS','RUNTIME_MAX_TOOL_CALLS','_LLM_LOAD_ERROR')
        local = {field:getattr(h,field) for field in fields}
        local.update(LLM_API_KEY='', NATIVE_RUNTIME=False, close_harness=lambda: None)
        self.use_patch(patch.multiple(h, **local))
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.models = []
        self.model_keys = []
        self.use_patch(patch.object(h, 'ask_xuanji', side_effect=self.commentary))
        self.use_patch(patch.object(h, 'get_strategic_review', side_effect=self.commentary))

    def commentary(self, _history, world, *_args, observer=None, **_kwargs):
        frame = world['history_replay']
        self.assertEqual(frame['battle'], BATTLE)
        self.models.append(harness_engine.LLM_MODEL)
        self.model_keys.append(harness_engine.LLM_API_KEY)
        observer.last_finish = 'completed'
        return '', '请对照封存文书的日期和标题。'

    def config(self, model):
        return dict(base_url='http://127.0.0.1:9/v1', model=model, api_key='placeholder-'+model, max_tokens=2048,
                    context_window=16384, timeout_seconds=60)

    def save_local(self, model):
        reply = self.client.put('/api/llm/config', json=self.config(model))
        self.expect_status(reply, 200)

    def save_from_peer(self, model):
        llm_settings.save(self.config(model))

    def open_document(self, **updates):
        launch = dict(scenario='公开文书讲解验收', battle=BATTLE, launch_id=uuid4().hex,
                      historical_source_version=VERSION, product_mode='analysis', simulation_mode='replay',
                      execution_backend='narrative', history_source_only=False, persist_roles=False)
        return self.client.post('/api/sessions/documentary-launch', json={**launch, **updates})

    def expect_status(self, reply, status):
        detail = reply.json().get('detail') if reply.is_error else None
        self.assertEqual(reply.status_code, status, detail)

    def test_new_documentary_work_uses_peer_update_without_opening_settings(self):
        self.save_local('first-fixture')
        self.save_from_peer('peer-first-fixture')
        opened = self.open_document()
        self.expect_status(opened, 200)
        archive = opened.json()
        url = '/api/sessions/'+archive['session_id']
        self.save_from_peer('peer-next-fixture')
        identity = archive['archive_identity']
        binding = dict(expected_archive_instance=identity['instance'], expected_dataset_hash=identity['dataset_hash'])
        next_frame = self.client.post(url+'/next', json={**binding,'expected_turn':0})
        self.expect_status(next_frame, 200)
        self.save_from_peer('peer-question-fixture')
        annotation_binding = dict(**binding, expected_turn=1)
        question = self.client.post(url+'/chat',json={**annotation_binding,
            'message':'请核对文书记录的日期。', 'question_request_id':uuid4().hex})
        self.expect_status(question, 200)
        self.save_from_peer('peer-review-fixture')
        review = self.client.post(url+'/review',json={**annotation_binding,'review_request_id':uuid4().hex})
        self.expect_status(review, 200)
        self.assertEqual(self.models, ['peer-first-fixture','peer-next-fixture','peer-question-fixture','peer-review-fixture'])
        self.assertEqual(self.model_keys, ['placeholder-'+name for name in self.models])

    def test_unreadable_peer_save_blocks_new_model_work_not_fixed_reading_or_saved_receipt(self):
        self.save_local('first-fixture')
        launch_id = uuid4().hex
        opened = self.open_document(launch_id=launch_id)
        self.expect_status(opened, 200)
        sid = opened.json()['session_id']
        path = self.root/'sessions'/f'{sid}.json'
        url = '/api/sessions/'+sid
        question = {'message':'请核对已存文书的日期。','question_request_id':uuid4().hex,'expected_turn':0}
        self.expect_status(self.client.post(url+'/chat', json=question), 200)
        checkpoint = path.read_bytes()
        llm_settings.CONFIG_PATH.write_bytes(b'unreadable test configuration')
        restored = self.open_document(launch_id=launch_id)
        self.expect_status(restored, 200)
        self.assertEqual(restored.json()['session_id'], sid)
        self.expect_status(self.client.get(url), 200)
        self.expect_status(self.client.post(url+'/chat', json=question), 200)
        self.expect_status(self.client.post(url+'/chat', json={**question,'question_request_id':uuid4().hex}), 503)
        self.assertEqual(path.read_bytes(), checkpoint)
        new_launch = self.open_document()
        self.expect_status(new_launch, 503)
        self.assertEqual(new_launch.json()['detail']['code'], 'documentary_launch_not_saved')
        self.assertIn('未调用模型', new_launch.text)
        self.assertEqual(list((self.root/'sessions').glob('*.json')), [path])
        fixed = self.client.post('/api/sessions/fixed-launch', json={'battle':BATTLE,'source_version':VERSION,
                                                                     'launch_id':uuid4().hex})
        self.expect_status(fixed, 200)
        self.assertEqual(self.models, ['first-fixture','first-fixture'])
        self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), b'unreadable test configuration')
        self.save_from_peer('repaired-fixture')
        self.expect_status(self.open_document(), 200)
        self.assertEqual(self.models[-1], 'repaired-fixture')

    def test_key_only_restore_unblocks_documentary_launch_without_opening_settings(self):
        self.save_local('key-restore-fixture')
        checkpoint = llm_settings.CONFIG_PATH.read_bytes()
        key = llm_settings.KEY_PATH
        hidden_key = key.with_name('parked-fixture-key')
        key.rename(hidden_key)
        self.expect_status(self.open_document(), 503)
        self.assertEqual(self.models, [])
        hidden_key.rename(key)
        self.assertTrue(self.client.get('/api/health').json()['model_config']['ready'])
        self.expect_status(self.open_document(), 200)
        self.assertEqual(self.models, ['key-restore-fixture'])
        self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), checkpoint)


if __name__ == '__main__':
    unittest.main()
