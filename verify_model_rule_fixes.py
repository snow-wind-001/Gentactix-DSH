"""TDD regressions for model-rule defects M3, M6 and L03 (2026-12-17)."""
import copy
import unittest

from gentactix import missions, motion_state, resource_accounts, supply_schedule as ss


def crossing_model():
    return {'version': 'formation-crossing-1',
            'barrier': {'a': {'lat': 27.3, 'lng': 107.35}, 'b': {'lat': 27.3, 'lng': 107.45}},
            'banks': {'a': {'lat': 27.299, 'lng': 107.4}, 'b': {'lat': 27.301, 'lng': 107.4}},
            'throughput_work_per_hour': 1000,
            'equipment_work': {'armor': 10, 'artillery': 5, 'air_defense': 5, 'engineer': 0, 'transport': 2},
            'build_progress_per_engineer_hour': 10, 'supply_work_per_unit': 100,
            'assumption': 'QA估计河线和能力，不是历史标定。'}


def construction_before(*, progress=0, integrity=50, materials=40, engineers=10):
    unit = {'name': '工兵连', 'type': '工兵', 'lat': 27.299, 'lng': 107.4, 'supply_node_id': 'n1',
            'personnel': {'committed': 600, 'current': 600},
            'equipment': [{'name': '工兵作业组', 'category': 'engineer', 'committed': engineers,
                           'operational': engineers, 'damaged': 0, 'destroyed': 0}],
            'formation': {'signal': 100, 'materials': 40, 'motorized': False}}
    return {'red_units': [unit], 'blue_units': [],
            'supply_nodes': [{'id': 'n1', 'team': 'red', 'lat': 27.298, 'lng': 107.4, 'stock': 100}],
            'mission': {'definition': {'combined_rules': {
                'command_base_s': 0, 'command_signal_s': 0, 'command_distance_s_per_km': 0,
                'build_gain': 50, 'build_materials': 4}}},
            'combined_arms': {'bridge': {'id': 's', 'name': '桥', 'lat': 27.3, 'lng': 107.4,
                                         'progress': progress, 'integrity': integrity, 'materials': materials,
                                         'capacity': 2, 'used': 0, 'crossing_model': crossing_model()}}}


def construction_call(before, *, progress, integrity, site_materials, spent, orders=None, seconds=3600):
    after = copy.deepcopy(before)
    after['combined_arms']['bridge'].update(progress=progress, integrity=integrity, materials=site_materials)
    if orders is None:
        orders = [{'unit': '工兵连', 'action': 'build_bridge'}]
    result = {'resource_ledger': {'units': [{'unit': '工兵连', 'spent': {'materials': spent}}]}}
    from gentactix import crossings
    crossings.validate_construction(before, after, orders, seconds, result)


def schedule_params(period, time_step):
    return {'supply_schedule': {
                'version': 'scheduled-supply-1', 'period_seconds': period,
                'passive_work_per_hour': 4, 'resupply_work_per_hour': 16,
                'convoy_speed_kph': 15, 'loading_hours': .25,
                'warehouse_tons_per_hour': {'n': 100}, 'assumption': 'QA'},
            'support_dynamics': {'version': 'x'}, 'supply_distribution': {'version': 'x'},
            'rules': {'bridge_enabled': False}, 'clock': {'time_step': time_step}}


class L03DeliveryBoundaryTests(unittest.TestCase):
    """Definition-time and runtime bounds must use the same worst-phase count."""

    def test_definition_rejects_configs_that_some_phase_would_push_to_97(self):
        for period, label in ((60, '1.61小时'), (3600, '96.1小时'), (900, '1441分钟')):
            with self.subTest(period=period, time_step=label):
                with self.assertRaisesRegex(ValueError, '96'):
                    ss.validate_parameters(schedule_params(period, label))

    def test_exact_96_deliveries_remains_accepted_for_every_start_phase(self):
        for period, label, seconds in ((60, '96分钟', 5760), (3600, '96小时', 345600)):
            with self.subTest(period=period):
                ss.validate_parameters(schedule_params(period, label))
                cfg = schedule_params(period, label)['supply_schedule']
                for elapsed in (0, 1, 37, period - 1, 9 * seconds):
                    world = {'mission': {'definition': {'supply_schedule': cfg}},
                             'simulation_clock': {'elapsed_seconds': elapsed}}
                    times = ss.event_times(world, seconds)
                    deliveries = [t for t, kind in times if kind == 'delivery']
                    self.assertLessEqual(len(deliveries), 96)
                    self.assertEqual(times[-1], (seconds, 'settlement'))

    def test_runtime_still_fails_closed_when_an_unvalidated_old_config_hits_97(self):
        cfg = schedule_params(60, '1.61小时')['supply_schedule']
        world = {'mission': {'definition': {'supply_schedule': cfg}},
                 'simulation_clock': {'elapsed_seconds': 5796}}
        with self.assertRaisesRegex(ValueError, '每轮超过96次到货'):
            ss.event_times(world, 5796)


class M3ConstructionBudgetTests(unittest.TestCase):
    """Progress and integrity share one work/material budget; no double credit."""

    def test_double_credit_of_one_budget_is_rejected(self):
        before = construction_before(progress=0, integrity=50, materials=40)
        # 10 engineers * 1h * 10 = 100 time budget; 4 materials * 50/4 = 50 limit.
        with self.assertRaisesRegex(ValueError, '施工|进度|材料|预算'):
            construction_call(before, progress=50, integrity=100, site_materials=36, spent=4)

    def test_individually_legal_but_sum_over_budget_is_rejected(self):
        before = construction_before(progress=0, integrity=50, materials=40)
        # Each increment is <=50, but 40+20=60 > shared limit 50.
        with self.assertRaisesRegex(ValueError, '施工|进度|材料|预算'):
            construction_call(before, progress=40, integrity=70, site_materials=36, spent=4)

    def test_one_state_or_a_split_within_the_shared_budget_is_accepted(self):
        before = construction_before(progress=0, integrity=50, materials=40)
        construction_call(before, progress=50, integrity=50, site_materials=36, spent=4)
        construction_call(before, progress=30, integrity=70, site_materials=36, spent=4)
        construction_call(before, progress=20, integrity=80, site_materials=36, spent=4)

    def test_budget_uses_engineer_hours_and_spent_materials(self):
        before = construction_before(progress=0, integrity=50, materials=40, engineers=2)
        construction_call(before, progress=20, integrity=50, site_materials=36, spent=4)
        with self.assertRaisesRegex(ValueError, '施工|进度|材料|预算'):
            construction_call(before, progress=21, integrity=50, site_materials=36, spent=4)

    def test_material_and_demolition_conservation_are_unchanged(self):
        before = construction_before(progress=0, integrity=50, materials=40)
        with self.assertRaisesRegex(ValueError, '材料'):
            construction_call(before, progress=20, integrity=50, site_materials=37, spent=4)
        with self.assertRaisesRegex(ValueError, '进度'):
            construction_call(construction_before(progress=40), progress=30, integrity=50,
                              site_materials=36, spent=4)
        with self.assertRaisesRegex(ValueError, '损伤'):
            construction_call(before, progress=0, integrity=40, site_materials=40, spent=0,
                              orders=[{'unit': '工兵连', 'action': 'hold'}])
        construction_call(construction_before(progress=100, integrity=100),
                          progress=100, integrity=50, site_materials=40, spent=0,
                          orders=[{'unit': '工兵连', 'action': 'demolish'}])

    def test_reference_native_allocation_is_shared_budget_progress_first(self):
        from gentactix import crossings
        self.assertEqual(crossings.construction_allocation(0, 0, 30), (30, 0))
        self.assertEqual(crossings.construction_allocation(0, 50, 50), (50, 0))
        self.assertEqual(crossings.construction_allocation(80, 70, 30), (20, 10))
        self.assertEqual(crossings.construction_allocation(100, 20, 30), (0, 30))
        self.assertEqual(crossings.construction_allocation(100, 100, 30), (0, 0))

    def test_native_crossing_codegen_allocates_shared_budget_once(self):
        from unittest.mock import patch
        from backend import afsim_world
        import verify_afsim_crossing as fixture_module
        spec = fixture_module.fixture()
        site = spec['initial_state']['combined_arms']['bridge']
        site.update(progress=0, integrity=0)
        unit = spec['initial_state']['red_units'][0]
        unit['formation']['materials'] = 20
        for e in unit['equipment']:
            if e['category'] == 'engineer':
                e.update(committed=6, operational=6)
        with patch.object(missions, 'definition', return_value=spec):
            world = missions.from_definition(copy.deepcopy(spec))
            scene = afsim_world.compile_scene(world, [{'unit': unit['name'], 'action': 'build_bridge'}], 1800, native_rules=True)
        script = scene['script']
        for token in ('buildBudget', 'progressGain', 'integrityGain', 'stateGain'):
            self.assertTrue(token in script, token)
        self.assertTrue('stateGain0=progressGain0+integrityGain0' in script)
        self.assertFalse('+gain0)' in script)
        self.assertTrue('Math.Min(Math.Max(0,100-' in script)


class M6NonSplitTransportTests(unittest.TestCase):
    """Legacy/non-split supply must obey the same transport capacity as native."""

    TARGET = '红方教学步兵团'

    def candidate(self, before, delivery=2):
        rows, ledger, orders, nodes = [], [], [], copy.deepcopy(before['supply_nodes'])
        for _, u in missions.units(before):
            d = delivery if u['name'] == self.TARGET else 0
            rows.append({'unit': u['name'],
                         'logistics': {'food': u['logistics']['food'] + d - 2, 'ammo': u['logistics']['ammo'] + d},
                         'formation': {'intel_age_min': u['formation']['intel_age_min'] + 30}})
            ledger.append({'unit': u['name'], 'delivery': d, 'food_spent': 2, 'ammo_spent': 0,
                           'supply_status': '未切断' if d else '已切断', 'received': {}, 'spent': {}})
            orders.append({'unit': u['name'], 'action': 'hold'})
            node = next(n for n in nodes if n['id'] == u['supply_node_id'])
            node['stock'] -= d
        return {'unit_updates': rows, 'orders': orders, 'supply_nodes': nodes,
                'resource_ledger': {'version': 'dsh-resource-ledger-1', 'units': ledger}}

    def transport(self, world, target_name, operational):
        target = next(u for _, u in missions.units(world) if u['name'] == target_name)
        entry = next(e for e in target['equipment'] if e['category'] == 'transport')
        entry.update(operational=operational, damaged=entry['committed'] - operational, destroyed=0)

    def test_zero_transport_cannot_deliver_on_non_split_path(self):
        from backend import dsh_simulation
        world = missions.initial('CA-AJ18-v1')
        for _, u in missions.units(world):
            for e in u['equipment']:
                if e['category'] == 'transport':
                    e.update(operational=0, damaged=0, destroyed=e['committed'])
        with self.assertRaisesRegex(ValueError, '运输载重|运输'):
            dsh_simulation.apply(world, self.candidate(world), '30分钟')

    def test_enough_transport_still_delivers_on_non_split_path(self):
        from backend import dsh_simulation
        world = missions.initial('CA-AJ18-v1')
        after = dsh_simulation.apply(world, self.candidate(world), '30分钟')
        target = next(u for _, u in missions.units(after) if u['name'] == self.TARGET)
        self.assertEqual(target['logistics']['food'], 80)
        self.assertEqual(target['logistics']['ammo'], 82)

    def test_partial_transport_capacity_bounds_delivery_like_native(self):
        from backend import dsh_simulation
        world = missions.initial('CA-AJ18-v1')
        self.transport(world, self.TARGET, 1)  # 0.15 t capacity < 2 packages (0.5 t)
        with self.assertRaisesRegex(ValueError, '运输载重|运输'):
            dsh_simulation.apply(world, self.candidate(world), '30分钟')
        world = missions.initial('CA-AJ18-v1')
        self.transport(world, self.TARGET, 4)  # 0.6 t capacity fits 2 packages
        after = dsh_simulation.apply(world, self.candidate(world), '30分钟')
        target = next(u for _, u in missions.units(after) if u['name'] == self.TARGET)
        self.assertEqual(target['logistics']['ammo'], 82)

    def test_cross_river_capacity_uses_bank_route_not_straight_line(self):
        from gentactix import crossings
        from verify_dsh_resources import model_result
        world = missions.initial('CA-AJ18-v1')
        target = next(u for _, u in missions.units(world) if u['name'] == self.TARGET)
        node = next(n for n in world['supply_nodes'] if n['id'] == target['supply_node_id'])
        model = crossing_model()
        model.update(barrier={'a': {'lat': 27.3, 'lng': 107.3}, 'b': {'lat': 27.3, 'lng': 107.7}},
                     banks={'a': {'lat': 27.295, 'lng': 107.7}, 'b': {'lat': 27.305, 'lng': 107.7}})
        world['combined_arms']['bridge']['crossing_model'] = model
        world['combined_arms']['bridge'].update(progress=100, integrity=100)
        target.update(lat=27.305, lng=107.4)
        node.update(lat=27.295, lng=107.4)
        self.transport(world, self.TARGET, 10)
        proposal = model_result(world)
        target_row = next(r for r in proposal['resource_ledger']['units'] if r['unit'] == self.TARGET)
        target_row.update(delivery=2, supply_status='未切断')
        update = next(r for r in proposal['unit_updates'] if r['unit'] == self.TARGET)
        update['logistics'] = {'food': target['logistics']['food'], 'ammo': target['logistics']['ammo'] + 2}
        next(n for n in proposal['supply_nodes'] if n['id'] == node['id'])['stock'] -= 2
        after = copy.deepcopy(world)
        for row in proposal['unit_updates']:
            u = next(x for _, x in missions.units(after) if x['name'] == row['unit'])
            if 'logistics' in row:
                u['logistics'].update(row['logistics'])
            if 'formation' in row:
                u['formation'].update(row['formation'])
        after['supply_nodes'] = proposal['supply_nodes']
        after['mission']['turn'] = 1
        orders = [{'unit': u['name'], 'action': 'hold'} for _, u in missions.units(world)]
        cfg = world['mission']['definition']['combined_rules']
        self.assertLess(missions.distance(node, target), 5)
        self.assertGreater(crossings.transport_route_km(world, node, target), 15)
        self.assertLess(crossings.transport_capacity(world, target, node, target),
                        2 * cfg['ton_per_supply_unit'])
        with self.assertRaisesRegex(ValueError, '运输载重|运输'):
            resource_accounts.validate_transition(world, after, proposal['resource_ledger'], orders)


class M6PhysicalMicrofuelTests(unittest.TestCase):
    """Physical scheduled-supply-2 uses microfuel conservation, not integer buckets."""

    def physical_case(self, *, timeline='full'):
        from verify_scheduled_physical import world as pworld, receipt as physical_receipt
        world = pworld()
        cfg = world['mission']['definition']['combined_rules']
        target = next(u for _, u in missions.units(world)
                      if u['formation'].get('motorized', cfg['motorized']) and u['personnel']['current'] > 0)
        target_name = target['name']
        destination = {'lat': target['lat'] + .001, 'lng': target['lng']}
        target['formation'].update(fuel_liters=100, fuel_credit_microliters=0, motorized=True)
        rate = sum(e['operational'] * {'armor': 2, 'transport': .1}.get(e['category'], 0) for e in target['equipment'])
        movement_spend = round(missions.distance(target, destination) * rate * motion_state.SCALE)
        ledger = physical_receipt(world, seconds=120, food=0, fuel=1)
        if timeline == 'full':
            item = next(r for r in ledger['units'] if r['unit'] == target_name)
            delivery_index = next(i for i, e in enumerate(item['events']) if e['kind'] == 'delivery')
            events = item['fuel_timeline']['events']
            events[delivery_index]['movement_spent_microliters'] = movement_spend
            for j in range(delivery_index, len(events)):
                event = events[j]
                if j > delivery_index:
                    event['opening_microliters'] = events[j - 1]['closing_microliters']
                event['closing_microliters'] = (event['opening_microliters'] + event['received_microliters']
                                                - event['movement_spent_microliters']
                                                - event['support_spent_microliters'])
        orders = [{'unit': u['name'], 'action': 'move', 'lat': destination['lat'], 'lng': destination['lng']}
                  if u['name'] == target_name else {'unit': u['name'], 'action': 'hold'}
                  for _, u in missions.units(world)]
        checked = ss.validate_ledger(world, ledger, orders, 120)
        after = copy.deepcopy(world)
        after['mission']['turn'] = 1
        next(u for _, u in missions.units(after) if u['name'] == target_name).update(destination)
        opening_by_name = {name: motion_state.fuel_load(u) for name, u in
                           ((u['name'], u) for _, u in missions.units(world))}
        for name, row in checked.items():
            u = next(x for _, x in missions.units(after) if x['name'] == name)
            if timeline == 'full':
                closing = row['fuel_timeline']['closing_microliters']
            else:
                closing = opening_by_name[name] + row['received'].get('fuel_liters', 0) * motion_state.SCALE
            liters, credit = divmod(closing, motion_state.SCALE)
            u['formation'].update(fuel_liters=liters, fuel_credit_microliters=credit)
            u['logistics'].update(food=row['food_after'], ammo=row['ammo_after'])
        for team in ('red', 'blue'):
            received_fuel = sum(row['received'].get('fuel_liters', 0) for name, row in checked.items()
                                if next(t for t, u in missions.units(world) if u['name'] == name) == team)
            after['combined_arms']['depots'][team]['fuel_liters'] -= received_fuel
        if timeline == 'full':
            scheduled = checked
        else:
            scheduled = {name: {k: row[k] for k in ('delivery', 'ammo_spent', 'food_received', 'ammo_received',
                                                    'received', 'spent', 'nutrition')}
                         for name, row in checked.items()}
        rows = [{'unit': name, 'delivery': row['delivery'],
                 'food_spent': row['nutrition']['consumed'], 'ammo_spent': row['ammo_spent'],
                 'supply_status': '未切断', 'food_received': row['food_received'],
                 'ammo_received': row['ammo_received'], 'received': row['received'],
                 'spent': row['spent']} for name, row in scheduled.items()]
        return world, after, {'version': 'dsh-resource-ledger-2', 'units': rows}, orders, scheduled, target_name

    def test_physical_move_with_microfuel_timeline_is_accepted(self):
        world, after, proposal, orders, scheduled, target_name = self.physical_case(timeline='full')
        result = resource_accounts.validate_transition(world, after, proposal, orders, seconds=120,
                                                       scheduled=scheduled)
        self.assertEqual(len(result), len(orders))
        for row in result:
            self.assertEqual(row['spent'].get('fuel_liters', 0), 0)
        target = next(u for _, u in missions.units(after) if u['name'] == target_name)
        self.assertEqual(target['formation']['fuel_liters'] > 0, True)

    def test_physical_timeline_mismatch_and_integer_bucket_spend_are_rejected(self):
        world, after, proposal, orders, scheduled, target_name = self.physical_case(timeline='full')
        bad = copy.deepcopy(after)
        target = next(u for _, u in missions.units(bad) if u['name'] == target_name)
        target['formation']['fuel_liters'] += 1
        with self.assertRaisesRegex(ValueError, '燃油|fuel_liters'):
            resource_accounts.validate_transition(world, bad, proposal, orders, seconds=120, scheduled=scheduled)
        bad_rows = copy.deepcopy(proposal)
        bad_rows['units'][0]['spent'] = {'fuel_liters': 1}
        with self.assertRaisesRegex(ValueError, '燃油|fuel_liters'):
            resource_accounts.validate_transition(world, after, bad_rows, orders, seconds=120, scheduled=scheduled)

    def test_stripped_microfuel_summary_uses_conservation_not_old_integer_minimum(self):
        world, after, proposal, orders, scheduled, target_name = self.physical_case(timeline='stripped')
        result = resource_accounts.validate_transition(world, after, proposal, orders, seconds=120,
                                                       scheduled=scheduled)
        self.assertEqual(len(result), len(orders))

    def test_legacy_non_physical_move_still_requires_integer_fuel_spending(self):
        from backend import dsh_simulation
        from tools.qa.historical_operational_fixture import inputs
        from gentactix import historical_operations
        before = historical_operations.initial(*inputs())
        unit = next(u for _, u in missions.units(before) if u['historical_unit_id'] == 'ww2.jp.seya_detachment')
        from verify_dsh_resources import model_result
        value = model_result(before)
        order = next(r for r in value['orders'] if r['unit'] == unit['name'])
        order.update(action='move', lat=unit['lat'] + .0005, lng=unit['lng'])
        row = next(r for r in value['unit_updates'] if r['unit'] == unit['name'])
        row.update(lat=order['lat'], lng=order['lng'])
        row['logistics']['food'] -= 2
        ledger = next(r for r in value['resource_ledger']['units'] if r['unit'] == unit['name'])
        ledger['food_spent'] = 4
        with self.assertRaisesRegex(ValueError, '燃油消耗'):
            dsh_simulation.apply(before, value, '30分钟')


class S2ScheduledRoadTimingTests(unittest.TestCase):
    """Scheduled event positions on a registered road use destination-aware speed."""

    def road_world(self):
        from gentactix import historical_operations as ho
        from tools.qa.historical_operational_fixture import inputs
        from verify_support_dynamics import config as nutrition_config
        from verify_supply_schedule import config as schedule_config
        from verify_split_supply import config as split_config
        source, params = inputs()
        schedule = schedule_config()
        schedule['period_seconds'] = 300
        params.update(support_dynamics=nutrition_config(), supply_distribution=split_config(),
                      supply_schedule=schedule,
                      movement_feedback={'version': 'movement-feedback-1', 'assumption': 'QA道路定时补给'})
        params['clock']['time_step'] = '30分钟'
        params['rules']['bridge_enabled'] = False
        for actor in params['actors'].values():
            actor['logistics'] = {'food': 80, 'ammo': 100}
            actor['ground_control_radius_km'] = 0
        params['terrain_model'] = {
            'version': 'local-terrain-1', 'assumption': 'QA直线道路，不是已核历史路线。', 'barriers': [],
            'roads': [{'id': 'qa-road', 'a': {'lat': 34.55, 'lng': 117.73817},
                       'b': {'lat': 34.57, 'lng': 117.73817}, 'width_m': 50, 'speed_factor': 1.5,
                       'source': 'QA道路加速先验'}]}
        return ho.initial(source, params)

    def ledger(self, world, target_name, destination, *, fraction=1.0):
        from gentactix import fire_process
        target = next(u for _, u in missions.units(world) if u['name'] == target_name)
        seconds = 1800
        order = {'unit': target_name, 'action': 'move', **destination}
        orders = [order if u['name'] == target_name else {'unit': u['name'], 'action': 'hold'}
                  for _, u in missions.units(world)]
        f = target['formation']
        delay = fire_process.delay_seconds(world, target)
        pause = max(delay + seconds * (f['fatigue'] / 200 + f['suppression'] / 250),
                    seconds * (1 - target['personnel']['current'] / target['personnel']['committed']))
        nominal = missions.move_budget(world, target, destination)
        speed = nominal / seconds
        distance = missions.distance(target, destination)

        def position(when):
            reach = max(0.0, speed * (when - pause))
            share = min(1.0, reach / distance) if distance else 0.0
            return {'lat': target['lat'] + (destination['lat'] - target['lat']) * share,
                    'lng': target['lng'] + (destination['lng'] - target['lng']) * share}

        times = ss.event_times(world, seconds)
        units = []
        for _, u in missions.units(world):
            events = []
            for when, kind in times:
                pos = position(when) if u['name'] == target_name else {'lat': u['lat'], 'lng': u['lng']}
                events.append({'seconds': when, 'kind': kind, 'supply_status': '未切断', 'position': pos,
                               'food_received': 0.1 if kind == 'delivery' else 0, 'ammo_received': 0,
                               'ammo_spent': 0, 'received': {}, 'spent': {}})
            units.append({'unit': u['name'], 'events': events})
        return {'version': ss.VERSION, 'units': units}, orders

    def test_road_speed_accepts_native_timed_positions_but_rejects_early_arrival(self):
        world = self.road_world()
        unit = world['red_units'][0]
        destination = {'lat': 34.56428, 'lng': 117.73817}
        ledger, orders = self.ledger(world, unit['name'], destination)
        instance = ss.validate_ledger(world, ledger, orders, 1800)
        self.assertGreater(instance[unit['name']]['food_received'], 0)
        early, early_orders = self.ledger(world, unit['name'], destination)
        early_row = next(row for row in early['units'] if row['unit'] == unit['name'])
        early_row['events'][1]['position'] = {
            'lat': unit['lat'] + (destination['lat'] - unit['lat']) * .8, 'lng': unit['lng']}
        with self.assertRaisesRegex(ValueError, '时点机动预算|机动预算'):
            ss.validate_ledger(world, early, early_orders, 1800)
        no_road = copy.deepcopy(world)
        no_road['mission']['definition'].pop('terrain_model')
        with self.assertRaisesRegex(ValueError, '时点机动预算|机动预算'):
            ss.validate_ledger(no_road, ledger, orders, 1800)


class S4FerryBudgetTests(unittest.TestCase):
    """One-minute ferry movement checks land distance, not the boat segment."""

    def test_one_minute_ferry_budget_uses_land_distance(self):
        from backend import afsim_world
        from gentactix import historical_operations as ho
        from tools.qa.noncontact_fixture import inputs
        world = ho.initial(*inputs())
        unit = world['red_units'][0]
        bank = world['combined_arms']['bridge']['crossing_model']['banks']['b']
        self.assertGreater(missions.distance(unit, bank), missions.move_budget(world, unit, bank))
        scene = afsim_world.compile_scene(world, [{'unit': unit['name'], 'action': 'move', **bank}], 60, native_rules=True)
        script = scene['script']
        self.assertIn('GtxFerryGroundDistance(', script)
        self.assertIn('double ferryGround0=GtxFerryGroundDistance(', script)
        self.assertIn('if (ferryGround0>', script)
        self.assertNotIn('if (distance0>', script)


if __name__ == '__main__':
    unittest.main()
