"""Regression tests for Medium/Low audited defects across gentactix/, backend/, AFSIM, and app.py."""
import copy
import math
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import (
    afsim_campaign,
    afsim_combined,
    afsim_comparison,
    afsim_ferries,
    afsim_supply_schedule,
    afsim_world,
    agent_tools,
    llm_settings,
    main,
)
from gentactix import (
    adjudicator,
    campaign_plan,
    combat_effects,
    combined_arms,
    fire_effect_bounds,
    fire_process,
    formation_conversion,
    historical_operations,
    integrity,
    missions,
    sim_clock,
    state,
    strength_clock,
    sustainment_intervals,
    terrain_process,
    unit_participation,
)


ROOT = Path(__file__).resolve().parent


class AuditMediumFixesTests(unittest.TestCase):
    def test_m1_adjudicator_encirclement_and_retreat_do_not_tunnel_small_control_circles(self):
        # 24 enemies forming a 360° ring at 0.75 km with r = 0.15 km (between 0.5 and 1.0 km sample steps!)
        center = (35.0, 112.0)
        threats = [
            (f'E{i}', adjudicator.offset_point(center, 360.0 * i / 24, 0.75), 0.15)
            for i in range(24)
        ]
        sealed = adjudicator._sealed_ratio(center, threats, max_km=2.0)
        self.assertGreaterEqual(sealed, 0.99, f'Expected analytic encirclement >= 0.99, got {sealed}')
        retreat_ok, _ = adjudicator._retreat_open(center, threats, away_bearing=0.0, max_km=2.0)
        self.assertFalse(retreat_ok, 'Expected retreat blocked by dense 0.15 km ring at 0.75 km')

    def test_m2_strength_clock_rejects_overkill_combat_plus_noncombat_exceeding_initial(self):
        # Initial=10, noncombat=6 in [0, 5000], then combat kills 8 at t=5000 (combat_current=2) -> 2-6 = -4 (overkill!)
        unit = {'personnel': {'current': 10}}
        events = [{'at_ms': 0, 'combat_current': 10}, {'at_ms': 5000, 'combat_current': 2}]
        segments = [
            {'start_ms': 0, 'end_ms': 5000, 'people': 10, 'noncombat_delta': 6},
            {'start_ms': 5000, 'end_ms': 10000, 'people': 0, 'noncombat_delta': 0},
        ]
        with self.assertRaises(ValueError):
            strength_clock.validate(unit, 10, segments, events, final_current=0)

    def test_m4_sustainment_intervals_carries_reference_state_and_clamps_food_floor(self):
        src = (ROOT / 'gentactix/sustainment_intervals.py').read_text(encoding='utf-8')
        # Must carry reference wanted['shortage_hours'] / wanted['noncombat_remainder'] rather than noisy r[k]
        self.assertIn("u['sustainment'].update({k:wanted[k]", src)
        self.assertIn("max(0.0,", src)

    def test_m5_combined_arms_actions_checks_engineering_site_materials_in_crossing_network(self):
        from verify_crossing_network import fixture as cn_fixture

        spec = cn_fixture()
        with patch.object(missions, 'definition', return_value=spec):
            w = missions.from_definition(spec)
        sites = w['combined_arms']['bridge']['crossing_network']['sites']
        w['combined_arms']['bridge']['materials'] = 0
        sites[0]['materials'] = 50
        eng = w['red_units'][0]
        for eq in eng['equipment']:
            if eq['category'] == 'engineer':
                eq['operational'] = max(eq['operational'], 4)
                eq['committed'] = max(eq['committed'], 4)
        eng['lat'] = sites[0]['lat']
        eng['lng'] = sites[0]['lng']
        eng['formation']['materials'] = 10
        actions = combined_arms.actions(w, eng, 'red')
        self.assertIn('build_bridge', actions)

    def test_m8_missions_compare_states_handles_empty_roster_without_zero_division(self):
        from tools.qa.historical_operational_fixture import inputs as op_inputs

        snap, params = op_inputs()
        w = historical_operations.initial(snap, params)
        w['blue_units'] = []
        res = missions.compare_states(w, copy.deepcopy(w), copy.deepcopy(w), 'solo test')
        self.assertIn('metrics', res)

    def test_m8_campaign_plan_control_excludes_withdrawn_enemy_reserve(self):
        from tools.qa.campaign_plan_fixture import inputs as cp_inputs

        snap, params = cp_inputs()
        w = historical_operations.initial(snap, params)
        plan = campaign_plan.definition(w)
        ctrl_node = next(n for n in plan['nodes'] if n['condition']['kind'] == 'control')
        region = ctrl_node['condition']['region']
        enemy_team = 'blue' if ctrl_node['team'] == 'red' else 'red'
        # Place own unit inside region, enemy unit inside region but in 'reserve'
        own_unit = next(u for _, u in missions.units(w) if u.get('historical_unit_id') in ctrl_node['unit_ids'] or u.get('calculation_unit_id') in ctrl_node['unit_ids'])
        own_unit['lat'], own_unit['lng'] = region['center']['lat'], region['center']['lng']
        enemy_unit = w[enemy_team + '_units'][0]
        enemy_unit['lat'], enemy_unit['lng'] = region['center']['lat'], region['center']['lng']
        # Mark enemy unit as 'reserve' in unit_participation
        key = unit_participation._key(w, enemy_unit)
        w['unit_participation'] = {
            'version': unit_participation.VERSION,
            'definition_hash': w['mission']['definition_hash'],
            'turn': 0, 'elapsed_seconds': 0,
            'actors': {
                key: {'team': enemy_team, 'name': enemy_unit['name'], 'status': 'reserve',
                      'pending': None, 'transition_count': 1, 'status_since': 0, 'last_transition': None}
            },
            'last_changes': [],
        }
        index = {campaign_plan.unit_key(u): (t, u) for t, u in missions.units(w)}
        met, metrics, _, _ = campaign_plan._predicate(w, ctrl_node, index)
        self.assertEqual(metrics['enemy_personnel_in_region'], 0)
        self.assertTrue(met)

    def test_m8_unit_participation_unit_view_respects_explicit_team(self):
        w = {
            'red_units': [{'name': '第1团', 'personnel': {'current': 100}}],
            'blue_units': [{'name': '第1团', 'personnel': {'current': 100}}],
            'mission': {'definition': {}, 'turn': 0},
        }
        red_view = unit_participation.unit_view(w, {'name': '第1团', 'personnel': {'current': 100}}, team='red')
        blue_view = unit_participation.unit_view(w, {'name': '第1团', 'personnel': {'current': 100}}, team='blue')
        self.assertNotEqual(red_view['entity_id'], blue_view['entity_id'])

    def test_m9_afsim_parity_guards(self):
        # 1. next_fire_s must be inside if (ca_fire_stop_reason == 0)
        src_comb = (ROOT / 'backend/afsim_combined.py').read_text(encoding='utf-8')
        idx = src_comb.index('GtxCAFire(')
        snippet = src_comb[idx:idx + 400]
        # next_fire_s must appear inside the fire_stop_reason==0 branch (before closing ' }')
        stop_idx = snippet.index('fire_stop_reason')
        next_idx = snippet.index('next_fire_s')
        close_idx = snippet.index("' }'", stop_idx)
        self.assertLess(next_idx, close_idx, 'next_fire_s must be updated inside fire_stop_reason==0 block')

        # 2. GtxCAAirDefense must check live_strength_ratio > 0
        aa_idx = src_comb.index('GtxCAAirDefense(')
        aa_block = src_comb[aa_idx:aa_idx + 1200]
        self.assertIn('live_strength_ratio', aa_block)

        # 3. Dead units without support_dynamics must not consume food in afsim_combined
        food_idx = src_comb.index('double food{i}=')
        food_block = src_comb[food_idx - 250:food_idx + 250]
        self.assertIn('current', food_block)

        # 4. afsim_ferries repositioning must check ca_live_strength_ratio > 0 and loading checks ca_cross_ready_s
        src_ferry = (ROOT / 'backend/afsim_ferries.py').read_text(encoding='utf-8')
        remote_idx = src_ferry.index('remote_{identity}')
        remote_block = src_ferry[remote_idx:remote_idx + 400]
        self.assertIn('ca_live_strength_ratio', remote_block)
        load_idx = src_ferry.index('q_{identity}.AuxDataDouble("ca_cross_entered")')
        load_block = src_ferry[load_idx:load_idx + 350]
        self.assertIn('ca_cross_ready_s', load_block)

        # 5. afsim_comparison safe .get for combat_profile
        src_cmp = (ROOT / 'backend/afsim_comparison.py').read_text(encoding='utf-8')
        self.assertNotIn("factual['afsim']['combat_profile']", src_cmp)

    def test_m11_backend_exception_and_vault_hardening(self):
        # 1. run_decision_turn isolates ValueError from retrieve_history(operations/relations/measurements)
        src_at = (ROOT / 'backend/agent_tools.py').read_text(encoding='utf-8')
        self.assertIn('def _safe_call(call):', src_at)

        # 2. _prepare_import catches RecursionError as 422 instead of 500
        deep = '[' * 2000 + ']' * 2000
        with self.assertRaises(main.HTTPException) as ctx:
            main._prepare_import({'document_json': deep})
        self.assertEqual(ctx.exception.status_code, 422)

        # 3. llm_settings.save refuses non-regular CONFIG_PATH (e.g., FIFO)
        with tempfile.TemporaryDirectory() as td:
            fifo = Path(td) / 'vault.enc'
            os.mkfifo(fifo)
            with patch.object(llm_settings, 'CONFIG_PATH', fifo), \
                 patch.object(llm_settings, 'KEY_PATH', Path(td) / 'vault.key'), \
                 patch.object(llm_settings, 'LOAD_ERROR', 'bad'):
                with self.assertRaises(llm_settings.ConfigWriteError):
                    llm_settings.save({
                        'base_url': 'http://127.0.0.1:8081/v1', 'model': 'm', 'api_key': 'k',
                        'max_tokens': 4096, 'context_window': 32768, 'timeout_seconds': 60,
                    })

    def test_l1_l4_l5_sim_clock_terrain_combat_effects_state_integrity(self):
        # L1: decimal hours exact to integer seconds must not fail due to binary float error
        self.assertEqual(sim_clock.duration_seconds('0.07小时'), 252)
        self.assertEqual(sim_clock.duration_seconds('0.14小时'), 504)
        self.assertEqual(sim_clock.duration_seconds('0.28小时'), 1008)
        # L1: meridiem parsing
        self.assertEqual(sim_clock.parse_timestamp('1938-03-31 中午11时').hour, 11)
        self.assertEqual(sim_clock.parse_timestamp('1938-03-31 夜间10时').hour, 22)

        # L4: overlapping roads take max(speed_factor), order-independent
        road_slow = {'id': 'r1', 'a': {'lat': 35.0, 'lng': 112.0}, 'b': {'lat': 35.1, 'lng': 112.0}, 'width_m': 500, 'speed_factor': 1.2}
        road_fast = {'id': 'r2', 'a': {'lat': 35.0, 'lng': 112.0}, 'b': {'lat': 35.1, 'lng': 112.0}, 'width_m': 500, 'speed_factor': 2.0}
        w_roads = {'mission': {'definition': {'terrain_model': {'version': 'terrain-process-1', 'barriers': [], 'roads': [road_slow, road_fast]}}}}
        self.assertEqual(terrain_process.road_factor(w_roads, {'lat': 35.01, 'lng': 112.0}, {'lat': 35.09, 'lng': 112.0}), 2.0)

        # L5: combat_effects.loss_summary guards committed == 0
        before = {'red_units': [{'name': 'U', 'personnel': {'committed': 0, 'current': 0, 'casualties': 0, 'noncombat_losses': 0}}], 'blue_units': []}
        summary = combat_effects.loss_summary(before, before)
        self.assertIn('人员账', summary)

        # L5: state alias fallback handles explicit None, integrity.unit_hp rejects bool & inf & continues past None
        battle = {'attacker_pos': {'lat': None, '纬度': 35.5, 'lng': None, '经度': 112.5}}
        state.normalize_engagement_keys(battle)
        self.assertEqual(battle['attacker_pos'], [35.5, 112.5])
        self.assertEqual(integrity.unit_hp({'hp': None, '兵力': 500}), 500.0)
        self.assertIsNone(integrity.unit_hp({'hp': True}))
        self.assertIsNone(integrity.unit_hp({'hp': float('inf')}))

    def test_h22_streamlit_compat_and_viz_html_escape(self):
        app_src = (ROOT / 'app.py').read_text(encoding='utf-8')
        # Must not hardcode raw width="stretch" without version-safe helper
        self.assertNotIn('width="stretch"', app_src)
        self.assertIn("control_radius_km", app_src)

        viz_src = (ROOT / 'gentactix/viz.py').read_text(encoding='utf-8')
        self.assertIn('html.escape', viz_src)
        self.assertIn('extract_lat_lng(last_unit)', viz_src)


if __name__ == '__main__':
    unittest.main()
