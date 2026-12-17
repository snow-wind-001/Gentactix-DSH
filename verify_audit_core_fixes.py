"""Regression tests for audited functional and algorithmic defects in gentactix/."""
import copy
import unittest
from unittest.mock import patch

from gentactix import (
    adjudicator,
    commands,
    config,
    ferries,
    fire_control,
    force_organization,
    formation_conversion,
    formation_parts,
    formation_session,
    geo,
    historical_initial,
    historical_operations,
    integrity,
    missions,
    movement_feedback,
    phase_continuity,
    resource_accounts,
    supply_schedule,
    support_dynamics,
)


class AuditCoreFixesTests(unittest.TestCase):
    def test_c1_force_into_water_uses_longitude_not_latitude(self):
        # Singapore land point (1.35, 103.82): must stay near Singapore, not teleport to (1.35, 1.35)
        lat, lng = geo.force_into_water(1.35, 103.82, max_radius_deg=0.2, step_deg=0.005)
        self.assertLess(abs(lat - 1.35), 0.25)
        self.assertLess(abs(lng - 103.82), 0.25)
        self.assertTrue(geo.is_water_precise(lat, lng))

        # Busan land point (35.15, 129.05): must stay near Busan, not teleport to Mediterranean (35.15, 35.15)
        lat2, lng2 = geo.force_into_water(35.15, 129.05, max_radius_deg=0.2, step_deg=0.005)
        self.assertLess(abs(lat2 - 35.15), 0.25)
        self.assertLess(abs(lng2 - 129.05), 0.25)
        self.assertTrue(geo.is_water_precise(lat2, lng2))

    def test_h7_geo_and_to_float_reject_out_of_range_nan_inf_and_bool(self):
        self.assertIsNone(config.to_float(True))
        self.assertIsNone(config.to_float(float('nan')))
        self.assertIsNone(config.to_float(float('inf')))
        self.assertIsNone(config.to_float(float('-inf')))
        self.assertFalse(geo.is_water_precise(112.93, 35.71))
        self.assertFalse(geo.is_water_precise(float('nan'), 0.0))
        state = {
            'red_units': [{'name': '旗舰', 'type': '航母', 'lat': 112.93, 'lng': 35.71}],
            'blue_units': [{'name': '驱逐舰', 'type': '驱逐舰', 'lat': float('nan'), 'lng': 120.0}],
        }
        errs = geo.get_coordinate_errors(state)
        self.assertEqual(len(errs), 2)

    def test_h1_adjudicator_compact_digest_handles_no_opposing_units_and_nonfinite(self):
        red = [
            {'name': f'红军第{i}团', 'type': '步兵', 'lat': 35.70 + i * 0.001, 'lng': 112.90, 'hp': 100}
            for i in range(60)
        ]
        state = {'red_units': red, 'blue_units': []}
        res = adjudicator.adjudicate(state, time_step='3天', turn=1)
        self.assertIn('红军第0团', res['digest'])
        self.assertNotIn('None', res['digest'])

        bad_state = {
            'red_units': [{'name': 'A', 'type': '步兵', 'lat': float('nan'), 'lng': 112.9, 'hp': 100}],
            'blue_units': [{'name': 'B', 'type': '步兵', 'lat': 35.7, 'lng': 112.9, 'hp': 100}],
        }
        res_bad = adjudicator.adjudicate(bad_state, time_step='3天', turn=1, params={'terrain_factor': 0})
        self.assertIsInstance(res_bad['fingerprint'], str)

    def test_h2_movement_feedback_rest_fatigue_is_integer_and_uses_seconds(self):
        from verify_movement_feedback import world as mf_world

        w = mf_world()
        u = w['red_units'][0]
        u['formation']['fatigue'] = 10
        u['sustainment'] = {'shortage_hours': 0.0, 'noncombat_remainder': 0.0}
        w['mission']['definition']['time_step'] = '1分钟'  # 60s -> 12 * 60 / 1800 = 0.4 -> round = 0
        with patch.object(support_dynamics, 'configuration', return_value={'shortage_fatigue_per_hour': 0}):
            val = movement_feedback.fatigue_value(w, u, 'hold', 0)
            self.assertIs(type(val), int)
            self.assertEqual(val, 10)
            val_override = movement_feedback.fatigue_value(w, u, 'hold', 0, seconds=900)
            self.assertIs(type(val_override), int)
            self.assertEqual(val_override, 4)

    def test_h3_ferries_repositioning_uses_running_bank_and_multi_boat_idle_allowed(self):
        from verify_ferries import ferry_inputs

        snapshot, params = ferry_inputs()
        boat0 = copy.deepcopy(params['facility']['crossing_model']['ferry']['boats'][0])
        boat1 = copy.deepcopy(boat0)
        boat1['id'] = 'ferry_b2'
        params['facility']['crossing_model']['ferry']['boats'].append(boat1)
        params['rules'].update(command_base_s=0, command_signal_s=0, command_distance_s_per_km=0)
        w = historical_operations.initial(snapshot, params)

        # Case 1: 2 idle boats at bank 'a', only 1 eligible crossing order -> boat 0 loads, boat 1 stays idle
        # Pick a unit that fits in the ferry boat seats (e.g. the 5-man advance party)
        u0 = next(u for u in w['red_units'] if ferries.can_board(w, u, boat0))
        model = w['combined_arms']['bridge']['crossing_model']
        u0['lat'], u0['lng'] = model['banks']['a']['lat'], model['banks']['a']['lng']
        after = copy.deepcopy(w)
        after['mission']['turn'] = 1
        orders = [{'unit': u0['name'], 'action': 'move', 'lat': model['banks']['b']['lat'], 'lng': model['banks']['b']['lng']}]
        ferry_state = copy.deepcopy(w['combined_arms']['bridge']['ferry_state'])
        b0 = ferry_state['boats'][0]
        b0['phase'] = 'loading'
        b0['passenger'] = u0['name']
        b0['from_bank'] = 'a'
        b0['bank'] = 'a'
        b0['remaining_s'] = max(0, boat0['load_seconds'])
        b0['manifest_personnel'] = u0['personnel']['current']
        b0['manifest_equipment_work'] = sum(
            e['operational'] * model['equipment_work'][e['category']] for e in u0['equipment']
        )
        ferry_state['events'] = [
            {'boat_id': boat0['id'], 'phase': 'loading', 'unit': u0['name'], 'seconds': 10,
             'lat': model['banks']['a']['lat'], 'lng': model['banks']['a']['lng']}
        ]
        receipt = {'used_work': 0, 'cargo_work': 0, 'budget_work': model['throughput_work_per_hour'] * 10 / 3600}
        result = {'combined_arms': {'bridge': {'ferry_state': ferry_state, 'crossing_receipt': receipt}}, 'resource_ledger': {'units': []}}
        ferries.validate_transition(w, after, {}, orders, 10, result)

        # Case 2: boat starts returning from 'b' to 'a', completes returned@'a', then repositions to 'b'
        w2 = copy.deepcopy(w)
        w2['combined_arms']['bridge']['ferry_state']['boats'] = [w2['combined_arms']['bridge']['ferry_state']['boats'][0]]
        w2['combined_arms']['bridge']['crossing_model']['ferry']['boats'] = [
            w2['combined_arms']['bridge']['crossing_model']['ferry']['boats'][0]
        ]
        b_before = w2['combined_arms']['bridge']['ferry_state']['boats'][0]
        b_before['phase'] = 'returning'
        b_before['bank'] = 'b'
        b_before['from_bank'] = 'a'
        b_before['lat'], b_before['lng'] = model['banks']['a']['lat'], model['banks']['a']['lng']
        u0_b = next(u for u in w2['red_units'] if ferries.can_board(w2, u, boat0))
        u0_b['lat'], u0_b['lng'] = model['banks']['b']['lat'], model['banks']['b']['lng']
        after2 = copy.deepcopy(w2)
        after2['mission']['turn'] = 1
        fs2 = copy.deepcopy(w2['combined_arms']['bridge']['ferry_state'])
        b_after = fs2['boats'][0]
        b_after['phase'] = 'returning'
        b_after['bank'] = 'a'
        b_after['from_bank'] = 'b'
        b_after['lat'], b_after['lng'] = model['banks']['a']['lat'], model['banks']['a']['lng']
        fs2['events'] = [
            {'boat_id': boat0['id'], 'phase': 'returned', 'unit': None, 'seconds': 5,
             'lat': model['banks']['a']['lat'], 'lng': model['banks']['a']['lng']},
            {'boat_id': boat0['id'], 'phase': 'repositioning', 'unit': None, 'seconds': 6,
             'lat': model['banks']['a']['lat'], 'lng': model['banks']['a']['lng']},
        ]
        orders2 = [{'unit': u0_b['name'], 'action': 'move', 'lat': model['banks']['a']['lat'], 'lng': model['banks']['a']['lng']}]
        ferries.validate_transition(w2, after2, {}, orders2, 10, {'combined_arms': {'bridge': {'ferry_state': fs2, 'crossing_receipt': receipt}}, 'resource_ledger': {'units': []}})

    def test_h4_fire_control_guards_unconfigured_combined_and_dead_attacker(self):
        malformed = {
            'combined_arms': {'bridge': {}},
            'red_units': [{'name': '炮团', 'lat': 35.0, 'lng': 112.0, 'hp': 100, 'attack_range': 5000}],
            'blue_units': [{'name': '敌军', 'lat': 35.01, 'lng': 112.0, 'hp': 100}],
            'engagements': [{
                'attacker': '炮团', 'attacker_team': 'red', 'weapon_action': 'bombard',
                'attacker_pos': [35.0, 112.0], 'lat': 35.01, 'lng': 112.0,
            }],
        }
        issues = fire_control.check(malformed)
        self.assertTrue(any(i['code'] == 'invalid_artillery' for i in issues))

        prev = {'red_units': [{'name': '残部', 'lat': 35.0, 'lng': 112.0, 'hp': 0, 'personnel': {'current': 0}}], 'blue_units': []}
        curr = {
            'red_units': [{'name': '残部', 'lat': 35.0, 'lng': 112.0, 'hp': 0, 'personnel': {'current': 0}}],
            'blue_units': [{'name': '敌军', 'lat': 35.001, 'lng': 112.0, 'hp': 100}],
            'engagements': [{'attacker': '残部', 'attacker_team': 'red', 'attacker_pos': [35.0, 112.0], 'lat': 35.001, 'lng': 112.0}],
        }
        issues2 = fire_control.check(curr, previous=prev)
        self.assertTrue(any(i['code'] == 'inactive_attacker' for i in issues2))

    def test_h5_resource_accounts_handles_scheduled_supply_v2_omitted_fuel_liters(self):
        from verify_supply_schedule import world as scheduled_world

        w = scheduled_world(food=80, step='1小时')
        w['mission']['definition']['supply_schedule']['version'] = supply_schedule.PHYSICAL_VERSION
        after = copy.deepcopy(w)
        after['mission']['turn'] = 1
        orders = [{'unit': u['name'], 'action': 'hold'} for _, u in missions.units(w)]
        scheduled = {
            u['name']: {
                'delivery': 0, 'ammo_spent': 0, 'food_received': 0, 'ammo_received': 0,
                'nutrition': {'consumed': 0, 'demand': 0, 'shortage_hours': 0, 'noncombat_remainder': 0, 'noncombat_delta': 0},
                'received': {k: 0 for k in resource_accounts.CLASSIFIED},
                'spent': {k: 0 for k in resource_accounts.CLASSIFIED if k != 'fuel_liters'},
            }
            for _, u in missions.units(w)
        }
        from gentactix import split_supply
        is_split = bool(split_supply.configuration(w))
        ledger = {
            'version': 'dsh-resource-ledger-2' if is_split else resource_accounts.VERSION,
            'units': [
                {
                    'unit': u['name'], 'supply_status': '未切断',
                    'delivery': 0, 'food_spent': 0, 'ammo_spent': 0,
                    **({'food_received': 0, 'ammo_received': 0} if is_split else {}),
                    'received': {k: 0 for k in resource_accounts.CLASSIFIED},
                    'spent': {k: 0 for k in resource_accounts.CLASSIFIED},
                }
                for _, u in missions.units(w)
            ]
        }
        res = resource_accounts.validate_transition(w, after, ledger, orders, scheduled=scheduled)
        self.assertEqual(len(res), len(orders))

    def test_h6_formation_parts_effective_groups_includes_committed(self):
        from verify_formation_continuity import world as fc_world
        from gentactix import formation_continuity

        w = fc_world(initial_parts=True)
        plain = next(u for u in w['blue_units'] if not u.get('formation_part'))
        total_committed = plain['personnel']['committed']
        prop = formation_conversion.split_current(
            plain,
            [{'id': 'p1', 'label': '左翼', 'committed': total_committed // 2},
             {'id': 'p2', 'label': '右翼', 'committed': total_committed - total_committed // 2}],
            assumption='QA测试', operation_id='f' * 32, product_mode='synthetic',
        )
        after = formation_continuity.prepare(w, prop, team='blue')['world']
        groups = formation_parts.effective_groups(after)
        runtime_groups = [g for g in groups if g['id'].startswith('runtime-root:')]
        self.assertTrue(runtime_groups)
        for g in runtime_groups:
            self.assertIn('committed', g)
        formation_parts.validate(after)

    def test_h8_commands_available_handles_missing_and_none_hp(self):
        self.assertTrue(commands.available({'name': '无兵力记录单位'}))
        self.assertTrue(commands.available({'name': '未知兵力', 'hp': None, 'personnel': {'current': None}}))
        self.assertFalse(commands.available({'name': '零兵力', 'hp': 0}))
        self.assertFalse(commands.available({'name': '零现员', 'personnel': {'current': 0}}))

    def test_h9_cross_year_historical_phase_allows_in_range_months(self):
        from tools.qa.historical_operational_fixture import inputs as op_inputs

        snap, params = op_inputs()
        phase = next(p for p in snap['definition']['phases'] if p['id'] == snap['phase_id'])
        phase['date']['label'] = '1934年11月16日至1935年9月16日'
        phase['date']['precision'] = 'range'
        phase.pop('execution_window', None)
        snap['definition_hash'] = historical_initial.digest(snap['definition'])
        params['clock']['start'] = '1935-01-15T08:00:00'
        # Jan 1935 is inside 1934-11-16..1935-09-16 and must be accepted
        w = historical_operations.initial(snap, params)
        self.assertEqual(w['current_time'], '1935-01-15 08:00')
        # Out-of-range month (Oct 1935) must still be rejected
        params_bad = copy.deepcopy(params)
        params_bad['clock']['start'] = '1935-10-01T08:00:00'
        with self.assertRaises(ValueError):
            historical_operations.initial(snap, params_bad)

    def test_h10_force_organization_command_chain_not_self_superior(self):
        from tools.qa.formation_ownership_fixture import historical_parent_world

        w = historical_parent_world()
        s = {
            'id': 'c' * 12, 'war_state': w, 'turn_count': 0, 'role_epoch': 0,
            'product_mode': 'historical', 'simulation_mode': 'open',
            'execution_backend': 'narrative', 'time_step': w['mission']['definition']['time_step'],
        }
        s['command_state'] = commands.replace_queue(s, [], control_team='red', director=True, no_fire=False, intent='QA')
        parent = next(u for u in w['red_units'] if u['historical_unit_id'] == 'ww2.cn.army74')
        p = formation_conversion.split_current(
            parent,
            [{'id': 'a', 'historical_unit_id': 'ww2.cn.division51', 'committed': 4000},
             {'id': 'b', 'historical_unit_id': 'ww2.cn.division58', 'committed': 4000},
             {'id': 'rest', 'historical_unit_id': None, 'committed': 2000}],
            assumption='QA历史拆分', operation_id='d' * 32, product_mode='historical',
            historical_snapshot=w['historical_initial'],
        )
        after = formation_session.prepare(s, p, team='red')['session']
        chains = force_organization.effective_command_chains(after)
        div51 = next(u for u in after['war_state']['red_units'] if u.get('historical_unit_id') == 'ww2.cn.division51')
        rest = next(u for u in after['war_state']['red_units'] if u['name'].endswith('未分配余部（估计）'))
        self.assertNotIn('ww2.cn.division51', chains[force_organization.leaf_key('red', div51)])
        self.assertIn('ww2.cn.army74', chains[force_organization.leaf_key('red', div51)])
        self.assertIn('ww2.cn.army74', chains[force_organization.leaf_key('red', rest)])

        obs = force_organization.observation(after, {'kind': 'members', 'limit': 32})
        div51_row = next(r for r in obs['items'] if r['historical_unit_id'] == 'ww2.cn.division51')
        self.assertNotIn('ww2.cn.division51', [n['id'] for n in div51_row['administrative_path']])

    def test_h11_integrity_merge_does_not_resurrect_node_name_or_stale_alias(self):
        prev = {'name': '赵军', 'lat': 35.8, 'lng': 112.9, 'hp': 100, '兵力': 100, 'node_name': '长平-丹河河谷-长平村'}
        curr = {'name': '赵军', 'lat': 35.95, 'lng': 112.9, 'hp': 80}
        filled = integrity._merge_missing_fields(prev, curr)
        self.assertNotIn('node_name', curr)
        self.assertNotIn('兵力', curr)
        self.assertEqual(filled, [])

    def test_c2_phase_continuity_blocks_runtime_reorg_reset(self):
        from tools.qa.formation_ownership_fixture import historical_parent_world
        from gentactix import formation_runtime

        source = historical_parent_world()
        binding = copy.deepcopy(source['mission']['definition']['historical_calculation'])
        s = {
            'id': 'f' * 12, 'war_state': source, 'turn_count': 0, 'role_epoch': 0,
            'product_mode': 'historical', 'simulation_mode': 'open',
            'execution_backend': 'narrative', 'time_step': source['mission']['definition']['time_step'],
        }
        s['command_state'] = commands.replace_queue(s, [], control_team='red', director=True, no_fire=False, intent='QA')
        parent = next(u for u in source['red_units'] if u['historical_unit_id'] == 'ww2.cn.army74')
        p = formation_conversion.split_current(
            parent,
            [{'id': 'a', 'historical_unit_id': 'ww2.cn.division51', 'committed': 4000},
             {'id': 'b', 'historical_unit_id': 'ww2.cn.division58', 'committed': 4000},
             {'id': 'rest', 'historical_unit_id': None, 'committed': 2000}],
            assumption='QA拆合', operation_id='e' * 32, product_mode='historical',
            historical_snapshot=source['historical_initial'],
        )
        s1 = formation_session.prepare(s, p, team='red')['session']
        formation_runtime.seal(s1)
        parts = [u for u in s1['war_state']['red_units'] if u.get('runtime_allocation')]
        m = formation_conversion.merge_current(parts, assumption='QA归建', operation_id='g' * 32)
        s2 = formation_session.prepare(s1, m, team='red')['session']
        formation_runtime.seal(s2)
        merged_world = s2['war_state']
        merged_world['mission'].update(turn=1, status='completed')
        merged_world['campaign']['turn'] = 1
        merged_world['simulation_clock']['elapsed_seconds'] += 1800
        merged_world['current_time'] = '1938-10-07 00:00'
        next_params = copy.deepcopy(binding['parameters'])
        target = {'format': historical_operations.FORMAT, 'initial': binding['initial'], 'parameters': next_params}
        with self.assertRaisesRegex(ValueError, '编组拆合|重编分配账'):
            phase_continuity.definition(phase_continuity.bind(merged_world, target))


if __name__ == '__main__':
    unittest.main()
