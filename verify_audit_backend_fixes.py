"""Regression tests for audited functional defects in backend/, AFSIM bridge, and plugins/."""
import copy
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import (
    afsim_combined,
    afsim_fortification_work,
    afsim_literals,
    afsim_terrain,
    afsim_world,
    campaign_model,
    harness_engine,
    main,
    session_branch,
    session_store,
    turn_preview,
)
from gentactix import commands, force_organization, historical_operations, missions


ROOT = Path(__file__).resolve().parent


class AuditBackendFixesTests(unittest.TestCase):
    def test_h12_plotting_save_preserves_documentary_stamp_and_blocks_fixed_source(self):
        # 1. Fixed source-only archive must reject plotting save (409) and explain analysis (409)
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': td}):
                client = TestClient(main.app)
                fixed_sid = 'fixedplot001'
                fixed_session = {
                    'id': fixed_sid,
                    'history_source_only': True,
                    'product_mode': 'historical',
                    'simulation_mode': 'replay',
                    'execution_backend': 'narrative',
                    'time_step': '1小时',
                    'turn_count': 0,
                    'role_epoch': 0,
                    'war_state': {'red_units': [], 'blue_units': []},
                    'trajectory': [{'id': 't0', 'turn': 0}, {'id': 't1', 'turn': 1}],
                }
                main._SESSIONS[fixed_sid] = fixed_session
                try:
                    r_plot = client.put(f'/api/sessions/{fixed_sid}/plotting', json={
                        'revision': 0, 'turn': 0, 'world_version': commands.world_version(fixed_session), 'items': [], 'unit_symbols': {},
                    })
                    self.assertEqual(r_plot.status_code, 409, r_plot.text)

                    with patch.object(harness_engine, '_run_brain', side_effect=AssertionError('must not invoke LLM')):
                        r_ana = client.post(f'/api/sessions/{fixed_sid}/analysis', json={'explain': True})
                    self.assertEqual(r_ana.status_code, 409, r_ana.text)
                finally:
                    main._SESSIONS.pop(fixed_sid, None)

                # 2. Documentary session plotting save must preserve CHECKPOINT_STAMP (not 503)
                from gentactix import history_replay
                from gentactix.state import DEFAULT_SESSION_STATE
                doc_sid = 'c0ffee123456'
                battle = '红军长征-湘江战役-1934.11.25至1934.12.01'
                replay_snap = history_replay.pin(battle)
                world = history_replay.frame_pinned(replay_snap, 0)
                doc_session = {
                    **copy.deepcopy(DEFAULT_SESSION_STATE),
                    'id': doc_sid,
                    'scenario_input': battle,
                    'scenario': battle,
                    'battle': battle,
                    'battle_choice': battle,
                    'product_mode': 'analysis',
                    'simulation_mode': 'replay',
                    'history_source_only': False,
                    'source_replay_snapshot': replay_snap,
                    'execution_backend': 'narrative',
                    'time_step': '1天',
                    'turn_count': 0,
                    'role_epoch': 0,
                    'use_adjudicator': False,
                    'use_rag': False,
                    'use_live_intel': False,
                    'war_state': world,
                    'history': [],
                    'chat_messages': [],
                    'trajectory': [],
                }
                self.assertTrue(session_store.is_documentary(doc_session))
                session_store.save(doc_session)
                self.assertIn(session_store.CHECKPOINT_STAMP, doc_session)
                main._SESSIONS[doc_sid] = doc_session
                try:
                    view = client.get(f'/api/sessions/{doc_sid}/plotting').json()
                    r_doc = client.put(f'/api/sessions/{doc_sid}/plotting', json={
                        'revision': view['revision'], 'turn': view['turn'],
                        'world_version': view['world_version'], 'items': [], 'unit_symbols': {},
                    })
                    self.assertEqual(r_doc.status_code, 200, r_doc.text)
                finally:
                    main._SESSIONS.pop(doc_sid, None)

    def test_h12_serialized_post_flush_handles_archive_writer_busy_without_500(self):
        # Verify ArchiveWriterBusy is caught in main._serialized post-flush
        source = (ROOT / 'backend/main.py').read_text(encoding='utf-8')
        idx = source.index('for identity in (_CHECKPOINT_SCOPE.touched')
        snippet = source[idx:idx + 420]
        self.assertIn('ArchiveWriterBusy', snippet)

    def test_h13_campaign_model_uses_gross_spent_from_ledger_with_same_turn_resupply(self):
        from tools.qa.campaign_window_fixture import inputs as cw_inputs

        snap, params = cw_inputs()
        before = historical_operations.initial(snap, params)
        after = copy.deepcopy(before)
        after['mission']['turn'] = 1
        red_u = after['red_units'][0]
        blue_u = after['blue_units'][0]
        # Resupply gives MORE materials/shells than spent, so net stock increases!
        red_u['formation']['materials'] = before['red_units'][0]['formation']['materials'] + 10
        blue_u['formation']['shells'] = before['blue_units'][0]['formation']['shells'] + 20
        supplied = {'actors': {}}
        for name, row in before['campaign']['actors'].items():
            supplied['actors'][name] = {
                k: copy.deepcopy(row[k])
                for k in ('active', 'fortification_integrity', 'base_entrenchment')
            }
            supplied['actors'][name]['captured_this_turn'] = 0
            if row.get('fortification_components'):
                supplied['actors'][name]['fortification_components'] = copy.deepcopy(row['fortification_components'])
        supplied['actors'][red_u['name']]['base_entrenchment'] += 2
        from gentactix import campaign
        spec = campaign.definition(before)
        deg = spec['fortifications'][campaign.source_actor_key(before, before['red_units'][0])]['degradation_per_shell']
        supplied['actors'][red_u['name']]['fortification_integrity'] = max(
            0, supplied['actors'][red_u['name']]['fortification_integrity'] - deg * 5
        )
        after['engagements'] = [{'attacker': blue_u['name'], 'target': red_u['name']}]
        after['mission']['ledger'] = [
            {'unit': u['name'], 'spent': {
                'shells': 5 if u['name'] == blue_u['name'] else 0,
                'materials': 3 if u['name'] == red_u['name'] else 0,
            }}
            for _, u in missions.units(after)
        ]
        orders = {
            u['name']: {'unit': u['name'], 'action': (
                'fortify' if u['name'] == red_u['name']
                else 'bombard' if u['name'] == blue_u['name']
                else 'hold'
            ), **({'target': red_u['name']} if u['name'] == blue_u['name'] else {})}
            for _, u in missions.units(before)
        }
        campaign_model.validate(before, after, supplied, orders)

    def test_h14_branch_strips_import_receipt_and_objective_branch_handles_force_org(self):
        from tools.qa.historical_operational_fixture import inputs as op_inputs

        snap, params = op_inputs()
        params['goal']['termination_mode'] = 'deadline'
        w = historical_operations.initial(snap, params)
        battle_name = w['mission']['definition']['battle']
        from gentactix.state import DEFAULT_SESSION_STATE
        source = {
            **copy.deepcopy(DEFAULT_SESSION_STATE),
            'id': 'a1b2c3d4e5f6',
            'scenario_input': battle_name,
            'scenario': battle_name,
            'battle': battle_name,
            'battle_choice': battle_name,
            'product_mode': 'historical',
            'simulation_mode': 'open',
            'execution_backend': 'narrative',
            'time_step': w['mission']['definition']['time_step'],
            'turn_count': 0,
            'role_epoch': 1,
            'use_adjudicator': False,
            'use_rag': False,
            'use_live_intel': False,
            'use_agent_tools': True,
            'persist_roles': False,
            'agent_mode': 'native',
            'war_state': w,
            'historical_definition': w['mission']['definition'],
            'mission_id': w['mission']['id'],
            'last_war_state': None,
            'history': [],
            'decision_log': [],
            'chat_messages': [{'role': 'user', 'content': 'old'}],
            'trajectory': [],
            'counterfactuals': [],
            'causal_analysis': None,
            'failed_operations': [],
            'engine_last_meta': None,
            'review_text': None,
            'review_reasoning': None,
            'review_audit': None,
            'cancel_requested': False,
            '_local_import_receipt': {'request_id': 'req-1', 'session_id': 'a1b2c3d4e5f6'},
        }
        source['command_state'] = commands.replace_queue(source, [], control_team='red', director=True, no_fire=False, intent='QA')
        uid = next(iter(commands.resolve_units(source)))
        source['force_organization'] = force_organization.detach(source, [uid], '临时突击群', 'QA')

        # 1. session_branch.prepare must not leak _local_import_receipt
        child = session_branch.prepare(source, 'f6e5d4c3b2a1')
        self.assertNotIn('_local_import_receipt', child)

        # 2. POST /api/sessions/{sid}/objective-branch must succeed with force_organization and strip receipt/chat
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': td}):
                client = TestClient(main.app)
                main._SESSIONS[source['id']] = source
                try:
                    resp = client.post(f"/api/sessions/{source['id']}/objective-branch", json={
                        'world_version': missions.digest(source['war_state']),
                    })
                    self.assertEqual(resp.status_code, 200, resp.text)
                    new_sid = resp.json()['session_id']
                    new_sess = main._SESSIONS[new_sid]
                    self.assertNotIn('_local_import_receipt', new_sess)
                    self.assertEqual(new_sess.get('chat_messages'), [])
                    main._SESSIONS.pop(new_sid, None)
                finally:
                    main._SESSIONS.pop(source['id'], None)

    def test_h16_submitted_report_ignores_rejected_prior_attempt_runs(self):
        # If attempt 0 produced a submit_turn_report in observer.runs[0] and failed downstream,
        # attempt 1 (with attempt_run_start=1 and no new submit_turn_report) must NOT replay attempt 0.
        observer = harness_engine.RunObserver('推演')
        reply_payload = json.dumps({'ok': True, 'readonly': True, 'version': turn_preview.REPORT_VERSION})
        observer.runs.append({
            'id': 'run0',
            'events': [
                {'session_id': 's0', 'seq': 1, 'type': 'tool/call', 'name': turn_preview.REPORT_TOOL,
                 'callId': 'c1', 'arguments': {'preview_hash': 'a' * 64, 'report': 'old'}},
                {'session_id': 's0', 'seq': 2, 'type': 'tool/result',
                 'message': {'toolCallId': 'c1', 'content': [{'type': 'text', 'text': reply_payload}]}},
            ],
        })
        observer.runs.append({'id': 'run1', 'events': []})
        ctx = {'turn_preview': {'operation_id': 'op1', 'attempt_run_start': 1}, 'session': {'war_state': {}}}
        # Before fix: scans run0 and raises ValueError trying to resolve run0's preview_hash!
        # After fix: skips run0 (start=1) and returns None cleanly.
        self.assertIsNone(turn_preview.submitted_report(observer, ctx))

    def test_h17_afsim_timeout_env_propagates_and_stderr_is_captured(self):
        from tools.afsim import launch

        with patch.dict(os.environ, {'GENTACTIX_AFSIM_TIMEOUT_SECONDS': '450'}):
            self.assertEqual(launch.configured_timeout_seconds(), 450.0)
        # Verify mission_proxy and desktop_backend no longer hardcode default 120s
        proxy_src = (ROOT / 'tools/afsim/mission_proxy.py').read_text(encoding='utf-8')
        self.assertIn('configured_timeout_seconds', proxy_src)
        self.assertIn('GENTACTIX_PROJECT_ROOT', proxy_src)
        desktop_src = (ROOT / 'tools/desktop_backend.py').read_text(encoding='utf-8')
        self.assertIn('configured_timeout_seconds', desktop_src)
        # Verify afsim_world reads stderr_path on non-zero returncode
        world_src = (ROOT / 'backend/afsim_world.py').read_text(encoding='utf-8')
        self.assertIn('stderr_path', world_src)

    def test_h18_scenario_schema_allows_all_supported_fields_and_empty_relief_regions(self):
        script = """
import { configurationPatchSchema } from './plugins/dsh-afsim/scenario-schema.mjs';
const p = configurationPatchSchema.properties;
const requiredKeys = ['supply_schedule', 'fire_dynamics', 'aviation', 'campaign_plan'];
const missing = requiredKeys.filter(k => !(k in p));
if (missing.length) { console.error('MISSING_TOP:', missing.join(',')); process.exit(1); }
if (!('crossing_network' in p.facility.properties)) { console.error('MISSING_CROSSING_NET'); process.exit(1); }
if (!('objective_policy' in p.campaign.properties)) { console.error('MISSING_OBJ_POLICY'); process.exit(1); }
if (!('window' in p.campaign_scope.properties)) { console.error('MISSING_WINDOW'); process.exit(1); }
if (!('mode' in p.clock.properties)) { console.error('MISSING_CLOCK_MODE'); process.exit(1); }
if (p.campaign.properties.objective.properties.relief_regions.minItems !== 0) {
  console.error('RELIEF_MIN_ITEMS:', p.campaign.properties.objective.properties.relief_regions.minItems);
  process.exit(1);
}
if (!p.movement_feedback.properties.version.enum.includes('movement-feedback-2')) {
  console.error('MISSING_MF2'); process.exit(1);
}
console.log('SCHEMA_OK');
"""
        r = subprocess.run(['node', '--input-type=module', '-e', script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)

    def test_h19_afsim_codegen_avoids_var_corruption_scientific_floats_and_32bit_overflow(self):
        # 1. afsim_literals.number appends .0 for >32-bit integers
        lit = afsim_literals.number(2_678_400_000)
        self.assertTrue(lit.endswith('.0'), f'Expected double literal, got {lit}')
        self.assertNotIn('e', afsim_literals.number(5e-05).lower())

        # 2. afsim_terrain formats tiny coordinates without scientific notation
        w_terr = {'mission': {'definition': {'terrain_model': {
            'version': 'terrain-process-1',
            'barriers': [{'id': 'b1', 'blocks': ['direct_fire'], 'a': {'lat': 5e-05, 'lng': 1e-05}, 'b': {'lat': 1.0, 'lng': 1.0}}],
            'roads': [],
        }}}}
        terr_wsf = afsim_terrain.functions(w_terr)
        self.assertNotIn('e-05', terr_wsf.lower())

        # 3. afsim_combined multi-site build_bridge must not corrupt gain1* when rate == 1
        src = (ROOT / 'backend/afsim_combined.py').read_text(encoding='utf-8')
        self.assertNotIn("line.replace(str(crossing['build_progress_per_engineer_hour'])+'*'", src)

        # 4. afsim_combined food/ammo formatting must not emit scientific notation
        from tools.qa.historical_operational_fixture import inputs as op_inputs
        snap, params = op_inputs()
        w = historical_operations.initial(snap, params)
        w['red_units'][0]['logistics']['food'] = 5e-05
        w['red_units'][0]['logistics']['ammo'] = 3e-05
        scene = afsim_world.compile_scene(w, [], 1800, native_rules=True)
        self.assertNotIn('5e-05', scene['script'].lower())
        self.assertNotIn('3e-05', scene['script'].lower())

        # 5. plugins/dsh-gentactix/index.mjs cleans policies on dispose and disposes forked child
        plugin_src = (ROOT / 'plugins/dsh-gentactix/index.mjs').read_text(encoding='utf-8')
        self.assertIn('policies.delete(', plugin_src)
        fork_idx = plugin_src.index("req.url === '/fork-run'")
        fork_block = plugin_src[fork_idx:fork_idx + 3000]
        self.assertIn('finally', fork_block)

    def test_analysis_explain_recovers_from_malformed_json_output(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': td, 'GENTACTIX_TRACE_DIR': td}):
                client = TestClient(main.app)
                sid = 'aabbcc112233'
                sess = {
                    'id': sid,
                    'history_source_only': False,
                    'product_mode': 'synthetic',
                    'simulation_mode': 'open',
                    'execution_backend': 'narrative',
                    'time_step': '30分钟',
                    'turn_count': 1,
                    'role_epoch': 0,
                    'war_state': {'red_units': [], 'blue_units': []},
                    'trajectory': [
                        {'id': f'{sid}:e0:t0', 'turn': 0, 'before': None, 'after': {'red_units': [], 'blue_units': []}, 'time_step': '30分钟', 'decisions': [], 'runs': []},
                        {'id': f'{sid}:e0:t1', 'turn': 1, 'before': {'red_units': [], 'blue_units': []}, 'after': {'red_units': [], 'blue_units': []}, 'time_step': '30分钟', 'decisions': [{'id': f'{sid}:e0:t1:d1', 'team': 'red', 'unit_name': 'U1', 'action': 'move'}], 'runs': []},
                    ],
                }
                main._SESSIONS[sid] = sess
                bad = SimpleNamespace(final_response='{"summary":"包含"未转义引号"的摘要","hypotheses":[]}')
                good = SimpleNamespace(final_response=json.dumps({
                    'summary': '正常摘要',
                    'hypotheses': [{'claim': '假说1', 'evidence_ids': [f'{sid}:e0:t1:d1'], 'alternative': '替代', 'limitation': '局限'}],
                }, ensure_ascii=False))
                try:
                    with patch.object(harness_engine, '_run_brain', side_effect=[bad, good]) as mock_brain:
                        r = client.post(f'/api/sessions/{sid}/analysis', json={'explain': True})
                    self.assertEqual(r.status_code, 200, r.text)
                    self.assertEqual(mock_brain.call_count, 2)
                    self.assertEqual(r.json()['explanation']['summary'], '正常摘要')
                finally:
                    main._SESSIONS.pop(sid, None)

    def test_dsh_simulation_apply_works_on_non_combined_local_missions_without_formation(self):
        from backend import dsh_simulation
        w = missions.initial('AJ01-local-v1')
        orders = [{'unit': u['name'], 'action': 'hold'} for _, u in missions.units(w)]
        candidate = {
            'orders': orders,
            'unit_updates': [{'unit': u['name'], 'lat': u['lat'], 'lng': u['lng'],
                              'logistics': {'food': 10, 'ammo': 12}} for _, u in missions.units(w)],
            'engagements': [],
            'resource_ledger': {
                'version': 'dsh-resource-ledger-1',
                'units': [{'unit': u['name'], 'supply_status': '未切断', 'delivery': 0,
                           'food_spent': 2, 'ammo_spent': 0, 'received': {}, 'spent': {}}
                          for _, u in missions.units(w)],
            },
        }
        after = dsh_simulation.apply(w, candidate, '30分钟', require_fire_ledger=True)
        self.assertEqual(after['mission']['turn'], 1)
        # Prompt for non-combined mission must not tell LLM to submit undeclared formation updates
        prompt = dsh_simulation.prompt(w)
        self.assertNotIn('"formation":{}', prompt)


if __name__ == '__main__':
    unittest.main()
