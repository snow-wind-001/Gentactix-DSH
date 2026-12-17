"""Cumulative OOB opt-in is distinct from strict same-day historical presence."""
import copy
import unittest
from unittest.mock import patch
from gentactix import historical_initial,historical_operations as op


class CampaignScopeTests(unittest.TestCase):
    def test_wuhan_legacy_reference_does_not_invent_blue_combat_units(self):
        from gentactix import campaign_scope
        s=historical_initial.initial('抗日战争-武汉会战-1938.06至1938.10',version='1.0.0')['historical_initial']
        with self.assertRaisesRegex(ValueError,'双方'):campaign_scope.select(s)

    def test_explicit_campaign_selects_all_nonoverlapping_leaves_with_sources(self):
        from gentactix import campaign_scope
        s=historical_initial.initial('抗日战争-武汉会战-1938.06至1938.10',version='1.1.0')['historical_initial']
        saved=copy.deepcopy(s);ids=campaign_scope.select(s);index={u['id']:u for u in s['definition']['units']}
        self.assertGreaterEqual(len(ids),64)
        self.assertEqual({index[i]['team'] for i in ids},{'red','blue'})
        self.assertTrue(all(index[i]['evidence'] for i in ids))
        for i in ids:
            parent=index[i]['parent_id']
            while parent:self.assertNotIn(parent,ids);parent=index[parent]['parent_id']
        self.assertEqual(s,saved)
        with self.assertRaises(ValueError):op.partition(s)

    def test_builder_exposes_qualified_campaign_deployment_without_changing_source(self):
        from backend import scenario_builder
        b=scenario_builder.historical_basis('抗日战争-武汉会战-1938.06至1938.10',version='1.1.0',force_scope='campaign')
        self.assertTrue(b['ready'],b['error']);p=b['configuration_template']
        self.assertIn('campaign_scope',p);self.assertIn('campaign',p)
        self.assertEqual(len(p['actors']),len(b['actors']))
        self.assertGreaterEqual(len(p['actors']),64)
        self.assertIn('估计',b['scope'])

    def test_legacy_parent_child_snapshots_require_explicit_remainder_policy(self):
        """Missing source coverage cannot silently become a complete parent."""
        from gentactix import campaign_scope
        battle = '抗日战争-武汉会战-1938.06至1938.10'
        snapshot = historical_initial.initial(battle, version='1.1.0')['historical_initial']
        self.assertFalse(any('children_coverage' in unit
                             for unit in snapshot['definition']['units']))
        parameters = op.configuration_template(snapshot, 'campaign', termination_mode='objectives')
        self.assertTrue(parameters['campaign_scope']['remainders'])
        with self.assertRaisesRegex(ValueError, '余部须明确'):
            campaign_scope.validate(snapshot, parameters)

    def test_79_leaf_world_freezes_all_source_identities_and_restore_is_exact(self):
        from tools.qa.large_formation_fixture import inputs
        from gentactix import missions,force_organization as f
        s,p=inputs();world=op.initial(s,p)
        self.assertEqual(len(world['red_units']),70);self.assertEqual(len(world['blue_units']),9)
        missions.validate(world)
        binding=world['mission']['definition']['historical_calculation']
        self.assertEqual(op.from_binding(binding),world['mission']['definition'])
        v=f.view(dict(id='b'*12,war_state=world,turn_count=0))
        self.assertEqual(v['totals']['red']['current'],210000)
        self.assertEqual(v['totals']['blue']['current'],72000)
        from backend import afsim_state
        session=dict(id='b'*12,war_state=world,turn_count=0,time_step='30分钟',execution_backend='afsim')
        initial=afsim_state.initial_observation(session)
        self.assertLessEqual(len(initial['units']),8)
        self.assertEqual(initial['force_organization']['totals'],v['totals'])
        self.assertNotIn('nodes',initial['force_organization'])

    def test_campaign_cannot_silently_revert_to_local_roster(self):
        from backend.scenario_assembly import validate_build_constraints
        from tools.qa.large_formation_fixture import inputs
        s,p=inputs()
        with self.assertRaisesRegex(ValueError,'范围'):validate_build_constraints(p,{'force_scope':'phase'})
        with self.assertRaises(ValueError):op.initial(s,{k:v for k,v in p.items() if k!='campaign'})
        p['actors'].pop(next(iter(p['actors'])))
        with self.assertRaises(ValueError):op.initial(s,p)

    def test_legacy_unit_order_is_independent_of_actor_json_key_order(self):
        from tools.qa.historical_operational_fixture import inputs
        s,p=inputs();original=op.definition(s,p)
        p['actors']=dict(reversed(list(p['actors'].items())))
        self.assertEqual(op.definition(s,p),original)

    def test_complete_claim_requires_coverage_in_each_selected_branch(self):
        from gentactix import campaign_scope

        def unit(identity, parent, covered=None):
            row = {'id': identity, 'parent_id': parent, 'role': 'formation',
                   'name': identity, 'echelon': 'QA'}
            if covered is not None:
                row['children_coverage'] = {'status': 'complete', 'covered_child_ids': covered}
            return row

        snapshot = {'definition': {'units': [unit('parent', None, ['branch-a', 'branch-b']),
                    unit('branch-a', 'parent', ['leaf-1', 'leaf-2']), unit('branch-b', 'parent'),
                    unit('leaf-1', 'branch-a'), unit('leaf-2', 'branch-a')]}}
        full = {'policy': 'covered_by_children', 'assumption': 'QA 完整名册声明'}
        unknown = {'policy': 'excluded_unquantified', 'assumption': 'QA 未选余部不作补齐'}
        cases = (
            (['leaf-1', 'branch-b'], {'parent': full, 'branch-a': unknown}, False),
            (['leaf-1', 'leaf-2', 'branch-b'], {'parent': full, 'branch-a': unknown}, False),
            (['leaf-1', 'leaf-2', 'branch-b'], {'parent': full, 'branch-a': full}, True),
            (['branch-a', 'branch-b'], {'parent': full}, True),
            (['leaf-1', 'branch-b'], {'parent': unknown, 'branch-a': unknown}, True),
        )
        for path in ('local', 'campaign', 'window'):
            for selected, policies, valid in cases:
                with self.subTest(path=path, leaves=selected, policies=policies):
                    before = copy.deepcopy(snapshot)
                    if path == 'local':
                        args = {'oob_coverage': {'version': campaign_scope.LOCAL_VERSION, 'remainders': policies}}
                        validator = campaign_scope.validate_local
                    else:
                        scope = {'version': campaign_scope.VERSION, 'planning_end': '2000-01-02 00:00',
                                 'assumption': 'QA 名册边界', 'remainders': policies}
                        if path == 'window':
                            scope.update(version=campaign_scope.WINDOW_VERSION,
                                         window={'definition': {'bounds': {
                                             'start': '2000-01-01 00:00', 'end': scope['planning_end']}}})
                        args = {'campaign_scope': scope, 'actors': dict.fromkeys(selected), 'campaign': True,
                                'clock': {'start': '2000-01-01 00:00'}}
                        validator = campaign_scope.validate
                    original_args = copy.deepcopy(args)
                    with (patch.object(op, 'partition', return_value=selected),
                          patch.object(campaign_scope, 'select', return_value=selected) as select):
                        if valid:
                            validator(snapshot, args)
                            campaign_scope.validate_continuation_claims(snapshot, args)
                        else:
                            with self.assertRaisesRegex(ValueError, '分支'):
                                validator(snapshot, args)
                            validator(snapshot, args, frozen=True)
                            with self.assertRaisesRegex(ValueError, '分支'):
                                campaign_scope.validate_continuation_claims(snapshot, args)
                        if path == 'window' and any(item['policy'] == 'covered_by_children' for item in policies.values()):
                            select.assert_called_with(snapshot, scope['window'], frozen=True)
                    self.assertEqual(snapshot, before)
                    self.assertEqual(args, original_args)

    def test_old_bound_definition_remains_readable_without_admitting_new_false_claim(self):
        from gentactix import campaign_scope
        from tools.qa.large_formation_fixture import inputs

        snapshot, parameters = inputs()
        units = snapshot['definition']['units']
        selected = campaign_scope.select(snapshot)
        parent_id = campaign_scope.coverage(snapshot, selected)[0]['parent_id']
        parent = next(u for u in units if u['id'] == parent_id)
        children = [u for u in units if u['parent_id'] == parent_id]
        absent = copy.deepcopy(children[0])
        absent.update(id='qa.not-selected-branch', name='QA 未纳入的直属条目')
        for row in absent['presence']:
            row['status'] = 'outside_scope'
        units.append(absent)
        parent['children_coverage'] = {
            'status': 'complete', 'covered_child_ids': [u['id'] for u in (*children, absent)],
            'scope': '仅验证选取与存档合同的 QA 名册', 'evidence': parent['evidence'],
        }
        snapshot['definition_hash'] = historical_initial.digest(snapshot['definition'])
        self.assertEqual(campaign_scope.select(snapshot), selected)
        parameters['campaign_scope']['remainders'][parent_id]['policy'] = 'covered_by_children'
        saved = {'format': op.FORMAT, 'initial': snapshot, 'parameters': parameters}
        before = copy.deepcopy(saved)
        with self.assertRaisesRegex(ValueError, '分支.*qa.not-selected-branch'):
            op.definition(snapshot, parameters)
        restored = op.from_binding(saved)
        self.assertEqual(restored['historical_calculation'], before)
        self.assertEqual(saved, before)

    def test_legacy_complete_label_without_an_exact_list_is_not_new_evidence(self):
        from gentactix import campaign_scope

        snapshot = {'definition': {'units': [
            {'id': 'parent', 'name': 'QA 上级', 'parent_id': None, 'echelon': 'QA',
             'children_coverage': {'status': 'complete'}},
            {'id': 'child', 'name': 'QA 下级', 'parent_id': 'parent', 'echelon': 'QA'},
        ]}}
        rows = [{'parent_id': 'parent', 'selected_descendant_ids': ['child'], 'children_coverage': 'complete'}]
        declarations = {'parent': {'policy': 'covered_by_children', 'assumption': 'QA 旧标签'}}
        with self.assertRaisesRegex(ValueError, '逐项直属名单'):
            campaign_scope.validate_remainders(rows, declarations, snapshot=snapshot)
        campaign_scope.validate_remainders(rows, declarations, snapshot=snapshot, frozen=True)


if __name__=='__main__':unittest.main()
