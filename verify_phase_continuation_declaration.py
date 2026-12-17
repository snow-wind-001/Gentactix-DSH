"""C2 declaration: runtime-reorg phase continuation is declared unsupported before submit.

Covers the 2026-12-17 decision: do not attempt full cross-phase inheritance of
the runtime regrouping allocation ledger yet; keep the fail-closed guard, but
declare the limitation through GET /phase-continuation and reject preview /
continue / candidate before target work with a clear 422 and no side effects.
All fixture strengths/positions/estimates are software QA inputs, not history.

Run with the wargame interpreter (FastAPI TestClient):
  PYTHONPATH=$PWD /home/spikebai/anaconda3/envs/wargame/bin/python \
    verify_phase_continuation_declaration.py
"""
import copy
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import formation_commit, main, phase_routes, scenario_builder, session_store
from backend import afsim_world
from gentactix import (
    commands, formation_conversion, force_organization, historical_operations,
    missions, phase_continuity,
)
from tools.qa.formation_ownership_fixture import historical_parent_world

TOKENS = ('编组拆合', '重编分配账', '暂不支持完整继承', '完整合回也暂不支持', '开放分支或新建阶段')
EXPECTED_KEYS = {'supported', 'regroup_present', 'regroup_transaction_count', 'reason', 'future_contract'}


def _isolated_env(root):
    return {
        'GENTACTIX_SESSION_DIR': str(root / 'sessions'),
        'GENTACTIX_TRACE_DIR': str(root / 'traces'),
        'GENTACTIX_ROLE_INDEX': str(root / 'roles.json'),
        'GENTACTIX_DSH_HOME': str(root / 'dsh-home'),
        'GENTACTIX_DSH_WORKSPACE': str(root / 'dsh-workspace'),
        'GENTACTIX_LLM_CONFIG': str(root / 'llm.enc'),
        'GENTACTIX_VAULT_KEY_FILE': str(root / 'vault.key'),
    }


class PhaseContinuationDeclarationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._fixture_temp = tempfile.TemporaryDirectory(prefix='c2-declaration-fixture-')
        cls.addClassCleanup(cls._fixture_temp.cleanup)
        root = Path(cls._fixture_temp.name)
        (root / 'sessions').mkdir(parents=True, exist_ok=True)
        (root / 'traces').mkdir(parents=True, exist_ok=True)
        fixture_env = patch.dict(os.environ, _isolated_env(root))
        fixture_env.start()
        try:
            world = historical_parent_world()
            cls.target = copy.deepcopy(world['mission']['definition']['historical_calculation'])
            cls.target['parameters']['clock']['start'] = world['current_time']
            cls.target_digest = missions.digest(historical_operations.from_binding(cls.target))
            cls.draft_id = cls.target_digest[:32]
            cls.draft_record = {
                'id': cls.draft_id,
                'kind': 'historical_operation',
                'execution_backend': 'narrative',
                'initial': copy.deepcopy(cls.target['initial']),
                'parameters': copy.deepcopy(cls.target['parameters']),
                'construction': {'source': 'dsh_native_skill'},
                'definition_hash': cls.target_digest,
            }

            cls.control = cls._completed(cls._session('QA C2 声明：无重编控制组'))
            session_store.validate(cls.control)

            split = cls._session('QA C2 声明：仅拆')
            parent_id = next(cid for cid, (_, unit) in commands.resolve_units(split).items()
                             if unit.get('historical_unit_id') == 'ww2.cn.army74')
            formation_commit.commit(split, cls._split_request(split, parent_id))
            session_store.validate(split)
            cls.split_source = cls._completed(copy.deepcopy(split))
            session_store.validate(cls.split_source)
            children = cls._runtime_children(split)
            assert len(children) == 3, children

            full = copy.deepcopy(split)
            formation_commit.commit(full, cls._merge_request(full, [cid for cid, _ in children], 'b' * 32))
            session_store.validate(full)
            cls.full_merge_source = cls._completed(copy.deepcopy(full))
            session_store.validate(cls.full_merge_source)

            partial = copy.deepcopy(split)
            formation_commit.commit(partial, cls._merge_request(partial, [children[0][0], children[1][0]], 'c' * 32))
            session_store.validate(partial)
            cls.partial_merge_source = cls._completed(copy.deepcopy(partial))
            session_store.validate(cls.partial_merge_source)
        finally:
            fixture_env.stop()

    @classmethod
    def _session(cls, name):
        world = historical_parent_world()
        session = main._new_session(name, '30分钟', False, world['mission']['definition']['battle'], False, False)
        session.update(
            war_state=world, turn_count=0, execution_backend='narrative', product_mode='historical',
            simulation_mode='open', mission_id=world['mission']['id'],
            historical_definition=world['mission']['definition'],
            battle_choice=world['mission']['definition']['battle'],
        )
        session['command_state'] = commands.replace_queue(
            session, [], control_team='red', director=True, no_fire=False,
            intent='QA C2 重编续接提前声明测试')
        session_store.validate(session)
        return session

    @staticmethod
    def _completed(session):
        world = session['war_state']
        world['mission'].update(turn=1, status='completed', winner=None,
                                reason='QA C2 提前声明测试：源阶段完成标记（非史实战果）')
        world['campaign']['turn'] = 1
        session['turn_count'] = 1
        session['mission_id'] = world['mission']['id']
        session['historical_definition'] = world['mission']['definition']
        return session

    @staticmethod
    def _split_request(session, parent_id):
        args = dict(kind='split', unit_ids=[parent_id], allocations=[
            {'id': 'd51', 'historical_unit_id': 'ww2.cn.division51', 'committed': 4000},
            {'id': 'd58', 'historical_unit_id': 'ww2.cn.division58', 'committed': 4000},
            {'id': 'rest', 'historical_unit_id': None, 'committed': 2000},
        ], assumption='QA拆兵：C2提前声明合同测试，非历史编制命令')
        preview = formation_conversion.observation(session, args)
        view = commands.view(session)
        return dict(**args, expected_turn=session['turn_count'], revision=view['revision'],
                    world_version=view['world_version'],
                    organization_revision=force_organization.state(session)['revision'],
                    view_version=preview['view_version'], commit_id='a' * 32)

    @staticmethod
    def _merge_request(session, unit_ids, commit_id):
        args = dict(kind='merge', unit_ids=unit_ids, assumption='QA合回：C2提前声明合同测试，非历史编制命令')
        preview = formation_conversion.observation(session, args)
        view = commands.view(session)
        return dict(**args, expected_turn=session['turn_count'], revision=view['revision'],
                    world_version=view['world_version'],
                    organization_revision=force_organization.state(session)['revision'],
                    view_version=preview['view_version'], commit_id=commit_id)

    @staticmethod
    def _runtime_children(session):
        rows = [(cid, unit) for cid, (entry, unit) in commands.resolve_units(session).items()
                if entry['team'] == 'red' and unit.get('runtime_allocation')]
        return sorted(rows, key=lambda row: row[1].get('calculation_unit_id') or '')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='c2-declaration-test-')
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        (root / 'sessions').mkdir(parents=True, exist_ok=True)
        (root / 'traces').mkdir(parents=True, exist_ok=True)
        self.env = patch.dict(os.environ, _isolated_env(root))
        self.env.start()
        self.addCleanup(self.env.stop)
        folder = scenario_builder.directory()
        folder.mkdir(parents=True, exist_ok=True)
        self.draft_path = folder / (self.draft_id + '.json')
        self.draft_path.write_text(json.dumps(self.draft_record, ensure_ascii=False), encoding='utf-8')
        self.sessions_dir = root / 'sessions'
        self.client = TestClient(main.app)

    def _save_source(self, session):
        session_store.save(session)
        path = self.sessions_dir / (session['id'] + '.json')
        return path, path.read_bytes()

    def _ledgers(self, world):
        return {(team, unit.get('calculation_unit_id') or unit['historical_unit_id']):
                (unit['personnel'], unit['equipment'], unit['logistics'])
                for team, unit in missions.units(world)}

    @staticmethod
    def _assert_declaration_tokens(test, message):
        for token in TOKENS:
            test.assertIn(token, message)
        test.assertRegex(message, '编组拆合|重编分配账')

    def test_status_helper_and_definition_messages_for_control_and_reorg_shapes(self):
        for world in (None, {}, {'formation_registry': None}, {'formation_registry': {}}):
            with self.subTest(world=world):
                status = phase_continuity.regroup_continuation_status(world)
                self.assertEqual(set(status), EXPECTED_KEYS)
                self.assertIs(status['supported'], True)
                self.assertIs(status['regroup_present'], False)
                self.assertEqual(status['regroup_transaction_count'], 0)
                self.assertEqual(status['reason'], '')
                self.assertIn('formation_registry', status['future_contract'])

        cases = (
            ('split-only', self.split_source, 1, 3),
            ('full-merge-back', self.full_merge_source, 2, 1),
            ('partial-merge', self.partial_merge_source, 2, 2),
        )
        for name, session, expected_transactions, expected_runtime_units in cases:
            with self.subTest(case=name):
                source = copy.deepcopy(session['war_state'])
                target = copy.deepcopy(self.target)
                runtime = [u for team, u in missions.units(source) if team == 'red' and u.get('runtime_allocation')]
                self.assertEqual(len(runtime), expected_runtime_units)
                status = phase_continuity.regroup_continuation_status(source)
                self.assertEqual(set(status), EXPECTED_KEYS)
                self.assertIs(status['supported'], False)
                self.assertIs(status['regroup_present'], True)
                self.assertEqual(status['regroup_transaction_count'], expected_transactions)
                self.assertEqual(len(source['formation_registry']['transactions']), expected_transactions)
                self._assert_declaration_tokens(self, status['reason'])
                self.assertIn('formation_registry', status['future_contract'])
                before_source, before_target = copy.deepcopy(source), copy.deepcopy(target)
                with self.assertRaises(ValueError) as caught:
                    phase_continuity.definition(phase_continuity.bind(source, target))
                message = str(caught.exception)
                self._assert_declaration_tokens(self, message)
                self.assertEqual(message, status['reason'])
                self.assertEqual(source, before_source)
                self.assertEqual(target, before_target)

        merged = [u for _, u in missions.units(self.full_merge_source['war_state'])
                  if u.get('runtime_allocation')]
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['name'], '第74军')
        self.assertEqual(merged[0]['historical_unit_id'], 'ww2.cn.army74')
        self.assertTrue(merged[0]['calculation_unit_id'].startswith('reorg::'))
        self.assertTrue(merged[0]['calculation_unit_id'].endswith('::merged'))
        partial_units = {u['name'] for _, u in missions.units(self.partial_merge_source['war_state'])
                         if u.get('runtime_allocation')}
        self.assertEqual(partial_units, {'第74军合并部（估计）', '第74军未分配余部（估计）'})

        source = copy.deepcopy(self.control['war_state'])
        before = copy.deepcopy(source)
        spec = phase_continuity.definition(phase_continuity.bind(source, copy.deepcopy(self.target)))
        self.assertEqual(source, before)
        handoff = spec['initial_state']['phase_handoff']
        self.assertEqual(len(handoff['carried']), len(list(missions.units(source))))
        self.assertEqual(handoff['entered'], [])
        self.assertEqual(handoff['exited'], [])
        child = missions.from_definition(spec)
        self.assertEqual(self._ledgers(child), self._ledgers(source))
        self.assertEqual(child['supply_nodes'], source['supply_nodes'])
        self.assertEqual(child['combined_arms']['depots'], source['combined_arms']['depots'])

    def test_get_listing_declares_support_by_registry_state(self):
        cases = (
            ('control', self.control, True, False, 0),
            ('split-only', self.split_source, False, True, 1),
            ('full-merge-back', self.full_merge_source, False, True, 2),
            ('partial-merge', self.partial_merge_source, False, True, 2),
        )
        for name, fixture_session, supported, present, transactions in cases:
            with self.subTest(case=name):
                session = copy.deepcopy(fixture_session)
                path, blob = self._save_source(session)
                draft_before = self.draft_path.read_bytes()
                before = copy.deepcopy(session)
                with patch.dict(main._SESSIONS, {session['id']: session}, clear=True):
                    response = self.client.get('/api/sessions/' + session['id'] + '/phase-continuation')
                self.assertEqual(response.status_code, 200, response.text)
                data = response.json()
                self.assertEqual(data['world_version'], missions.digest(session['war_state']))
                declaration = data['continuation']
                self.assertEqual(set(declaration), EXPECTED_KEYS)
                self.assertIs(declaration['supported'], supported)
                self.assertIs(declaration['regroup_present'], present)
                self.assertEqual(declaration['regroup_transaction_count'], transactions)
                if supported:
                    self.assertEqual(declaration['reason'], '')
                else:
                    self._assert_declaration_tokens(self, declaration['reason'])
                self.assertIn('formation_registry', declaration['future_contract'])
                self.assertEqual([row['id'] for row in data['items']], [self.draft_id])
                self.assertEqual(data['items'][0]['phase_id'], 'oct7_attack')
                self.assertEqual(data['items'][0]['start'], self.target['parameters']['clock']['start'])
                self.assertTrue(data['items'][0]['label'])
                self.assertEqual(session, before)
                self.assertEqual(path.read_bytes(), blob)
                self.assertEqual(self.draft_path.read_bytes(), draft_before)

    def _assert_reorg_rejected(self, session, expected_transactions):
        path, blob = self._save_source(session)
        draft_before = self.draft_path.read_bytes()
        before = copy.deepcopy(session)
        url = '/api/sessions/' + session['id'] + '/phase-continuation'
        body = {'draft_id': self.draft_id, 'world_version': missions.digest(session['war_state'])}
        revisions = {
            'organization_revision': force_organization.state(session)['revision'],
            'command_revision': commands.state(session)['revision'],
        }
        with patch.dict(main._SESSIONS, {session['id']: session}, clear=True):
            listing = self.client.get(url)
            self.assertEqual(listing.status_code, 200, listing.text)
            declaration = listing.json()['continuation']
            self.assertIs(declaration['supported'], False)
            self.assertIs(declaration['regroup_present'], True)
            self.assertEqual(declaration['regroup_transaction_count'], expected_transactions)
            self._assert_declaration_tokens(self, declaration['reason'])
            reason = declaration['reason']
            self.assertEqual(session, before)
            request = SimpleNamespace(draft_id=self.draft_id, world_version=body['world_version'],
                                      organization_revision=None, command_revision=None)
            with (patch.object(scenario_builder, 'load',
                               side_effect=AssertionError('unsupported must not read target draft')) as load,
                  patch.object(scenario_builder, '_load_world',
                               side_effect=AssertionError('unsupported must not load an engine')) as native,
                  patch.object(session_store, 'save',
                               side_effect=AssertionError('unsupported must not persist a child')) as save):
                with self.assertRaises(ValueError) as caught:
                    phase_routes._candidate(session, request)
                self.assertEqual(str(caught.exception), reason)
                self.assertEqual(session, before)
                preview = self.client.post(url + '/preview', json=body)
                self.assertEqual(preview.status_code, 422, preview.text)
                self.assertEqual(preview.json()['detail'], reason)
                self.assertEqual(session, before)
                self.assertEqual(path.read_bytes(), blob)
                self.assertEqual(self.draft_path.read_bytes(), draft_before)
                self.assertEqual([p.name for p in self.sessions_dir.glob('*.json')], [path.name])
                commit = self.client.post(url, json={**body, **revisions})
                self.assertEqual(commit.status_code, 422, commit.text)
                self.assertEqual(commit.json()['detail'], reason)
                self.assertEqual(session, before)
                self.assertEqual(path.read_bytes(), blob)
                self.assertEqual(self.draft_path.read_bytes(), draft_before)
                self.assertEqual([p.name for p in self.sessions_dir.glob('*.json')], [path.name])
                self.assertEqual(len(main._SESSIONS), 1)
                load.assert_not_called()
                native.assert_not_called()
                save.assert_not_called()
        self.assertEqual(session, before)
        self.assertEqual(path.read_bytes(), blob)
        self.assertEqual(self.draft_path.read_bytes(), draft_before)
        self.assertEqual([p.name for p in self.sessions_dir.glob('*.json')], [path.name])

    def test_preview_continue_and_candidate_reject_split_without_side_effects(self):
        source = self.split_source['war_state']
        self.assertEqual(len(source['formation_registry']['transactions']), 1)
        self.assertEqual(len([u for team, u in missions.units(source)
                              if team == 'red' and u.get('runtime_allocation')]), 3)
        self._assert_reorg_rejected(copy.deepcopy(self.split_source), 1)

    def test_preview_continue_and_candidate_reject_full_merge_back_without_side_effects(self):
        source = self.full_merge_source['war_state']
        self.assertEqual(len(source['formation_registry']['transactions']), 2)
        merged = [u for _, u in missions.units(source) if u.get('runtime_allocation')]
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['name'], '第74军')
        self.assertEqual(merged[0]['historical_unit_id'], 'ww2.cn.army74')
        self.assertEqual(merged[0]['calculation_unit_id'].split('::')[-1], 'merged')
        self._assert_reorg_rejected(copy.deepcopy(self.full_merge_source), 2)

    def test_preview_continue_and_candidate_reject_partial_merge_without_side_effects(self):
        source = self.partial_merge_source['war_state']
        self.assertEqual(len(source['formation_registry']['transactions']), 2)
        self.assertEqual(len([u for team, u in missions.units(source)
                              if team == 'red' and u.get('runtime_allocation')]), 2)
        self._assert_reorg_rejected(copy.deepcopy(self.partial_merge_source), 2)

    def test_control_without_registry_continues_through_same_endpoints(self):
        session = copy.deepcopy(self.control)
        path, blob = self._save_source(session)
        draft_before = self.draft_path.read_bytes()
        before = copy.deepcopy(session)
        url = '/api/sessions/' + session['id'] + '/phase-continuation'
        body = {'draft_id': self.draft_id, 'world_version': missions.digest(session['war_state'])}
        revisions = {
            'organization_revision': force_organization.state(session)['revision'],
            'command_revision': commands.state(session)['revision'],
        }
        with patch.dict(main._SESSIONS, {session['id']: session}, clear=True):
            listing = self.client.get(url)
            self.assertEqual(listing.status_code, 200, listing.text)
            declaration = listing.json()['continuation']
            self.assertIs(declaration['supported'], True)
            self.assertIs(declaration['regroup_present'], False)
            self.assertEqual(declaration['regroup_transaction_count'], 0)
            self.assertEqual(declaration['reason'], '')
            self.assertEqual([row['id'] for row in listing.json()['items']], [self.draft_id])
            self.assertEqual(session, before)

            preview = self.client.post(url + '/preview', json=body)
            self.assertEqual(preview.status_code, 200, preview.text)
            handoff = preview.json()['handoff']
            expected_carried = len(list(missions.units(session['war_state'])))
            self.assertEqual(len(handoff['carried']), expected_carried)
            self.assertEqual(handoff['entered'], [])
            self.assertEqual(handoff['exited'], [])
            self.assertEqual(session, before)
            self.assertEqual(path.read_bytes(), blob)
            self.assertEqual(self.draft_path.read_bytes(), draft_before)

            with (patch.object(afsim_world, 'compile_scene', return_value=None) as scene,
                  patch.object(scenario_builder, '_load_world', return_value=None) as load):
                created = self.client.post(url, json={**body, **revisions})
            self.assertEqual(created.status_code, 200, created.text)
            scene.assert_called_once()
            load.assert_called_once()
            child_id = created.json()['session_id']
            self.assertNotEqual(child_id, session['id'])
            child = main._SESSIONS[child_id]
            self.assertEqual(child['branch_origin']['session_id'], session['id'])
            self.assertEqual(child['turn_count'], 0)
            self.assertEqual(child['war_state']['current_time'], before['war_state']['current_time'])
            self.assertEqual(child['war_state']['mission']['status'], 'active')
            self.assertEqual(self._ledgers(child['war_state']), self._ledgers(before['war_state']))
            self.assertEqual(child['war_state']['supply_nodes'], before['war_state']['supply_nodes'])
            self.assertEqual(child['war_state']['combined_arms']['depots'],
                             before['war_state']['combined_arms']['depots'])
            self.assertNotIn('formation_registry', child['war_state'])
            self.assertEqual(session, before)
            self.assertEqual(path.read_bytes(), blob)
            self.assertEqual(self.draft_path.read_bytes(), draft_before)
            self.assertEqual(sorted(p.name for p in self.sessions_dir.glob('*.json')),
                             sorted([path.name, child_id + '.json']))
            restored, errors = session_store.load_all()
            self.assertEqual(errors, [])
            session_store.validate(restored[child_id])
            self.assertEqual(restored[child_id]['war_state'], child['war_state'])
            self.assertEqual(restored[child_id]['war_state']['phase_handoff'],
                             child['war_state']['phase_handoff'])


if __name__ == '__main__':
    unittest.main()
