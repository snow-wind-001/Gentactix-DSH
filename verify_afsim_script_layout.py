"""Native code layout bounds interpreter frames without changing equations."""
import copy
import hashlib
import os
import unittest
from unittest.mock import patch

from backend import afsim_world


class SettlementLayoutTests(unittest.TestCase):
    @staticmethod
    def lower(header,actors,tail,**kwargs):
        from backend.afsim_script_layout import lower_settlement
        return lower_settlement(header,actors,tail,**kwargs)

    def sample(self):
        return ([' WsfPlatform hub=WsfSimulation.FindPlatform("hub");',' double stock=10; int survivors=0; bool available=true;'],
                [[' double current0=3; double private0=2; stock=stock-private0; survivors=survivors+1;',
                  ' writeln("current0 stock // not code",current0);'],
                 [' double current1=4; if (available) { stock=stock-1; } survivors=survivors+1;']],
                [' writeln("result",stock,survivors,current0,current1);'])

    def test_small_layout_is_left_byte_exact(self):
        args=self.sample();saved=copy.deepcopy(args)
        self.assertIsNone(self.lower(*args));self.assertEqual(args,saved)

    def test_shared_stock_and_survivors_keep_type_reset_and_order(self):
        prefix,body,meta=self.lower(*self.sample(),max_flat_locals=0)
        declarations='\n'.join(prefix);execution='\n'.join(body)
        self.assertIn('double gtx_settlement_stock=0;',declarations)
        self.assertIn('int gtx_settlement_survivors=0;',declarations)
        self.assertIn('bool gtx_settlement_available=false;',declarations)
        self.assertLess(execution.index('gtx_settlement_stock=10'),execution.index('GtxSettlementActor0('))
        self.assertLess(execution.index('GtxSettlementActor0('),execution.index('GtxSettlementActor1('))
        self.assertIn('gtx_settlement_stock=gtx_settlement_stock-private0',declarations)
        self.assertEqual(meta['actor_count'],2)

    def test_tail_counts_export_but_actor_private_values_stay_local(self):
        prefix,body,_=self.lower(*self.sample(),max_flat_locals=0);text='\n'.join(prefix)
        globals=text.split('end_script_variables')[0]
        self.assertIn('double gtx_settlement_current0=0;',globals)
        self.assertNotIn('private0',globals);self.assertIn('double private0=2;',text)
        self.assertIn('gtx_settlement_current1','\n'.join(body))

    def test_strings_and_comments_are_not_rewritten_as_variables(self):
        args=self.sample();args[1][0].append(' // current0 stock keep this comment')
        prefix,_,_=self.lower(*args,max_flat_locals=0);text='\n'.join(prefix)
        self.assertIn('"current0 stock // not code"',text)
        self.assertIn('// current0 stock keep this comment',text)

    def test_cross_actor_platform_lifetime_is_explicitly_rejected(self):
        header,actors,tail=self.sample();actors[0].append(' WsfPlatform leaked=WsfSimulation.FindPlatform("unit");');tail.append(' writeln(leaked.Latitude());')
        with self.assertRaisesRegex(ValueError,'平台引用'):
            self.lower(header,actors,tail,max_flat_locals=0)

    def test_scratch_namespace_and_ambiguous_declarations_are_rejected(self):
        header,actors,tail=self.sample();header.append(' double gtx_settlement_stock=5;')
        with self.assertRaisesRegex(ValueError,'命名空间'):self.lower(header,actors,tail,max_flat_locals=0)
        header,actors,tail=self.sample();actors[1].append(' double current0=9;')
        with self.assertRaisesRegex(ValueError,'重复'):self.lower(header,actors,tail,max_flat_locals=0)

    def small_profile_scenes(self):
        from verify_fire_density import world
        scenes={}
        for selected,accounting in ((False,False),(False,True),(True,False),(True,True)):
            w=world(selected=selected,accounting=accounting);orders=[dict(unit=u['name'],action='hold')for team in ['red','blue']for u in w[team+'_units']]
            scenes[(selected,accounting)]=afsim_world.compile_scene(w,orders,1800,native_rules=True)
        return scenes

    def test_four_small_physical_profiles_default_scripts_omit_event_output(self):
        # Extra event files are opt-in diagnostics; the default receipt uses
        # stdout only, so the generated WSF must not create events.evt.
        gold={(False,False):'502326fdb992c12e7b3b0371d066cd3d4c56aec24b42b0660e4a45957267e5ff',
              (False,True):'f73bd7b26402627e9916458ff885ddf59e3ae679db2ab3cce7236c32fe5856e5',
              (True,False):'5b6fe9b4818d897432e9d390077b012c46e2a9ed863109d14fac6be509fe3cd6',
              (True,True):'68d3e988823819e98eee158a84f4125b44a72d0ec88481f76c6534950dacd0fe'}
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(afsim_world.EVENT_LOG_ENV, None)
            scenes=self.small_profile_scenes()
        for key,scene in scenes.items():
            script=scene['script']
            self.assertEqual(hashlib.sha256(script.encode()).hexdigest(),gold[key])
            self.assertNotIn('event_output',script);self.assertNotIn('events.evt',script)
            self.assertNotIn('settlement_layout',scene['native_model'])

    def test_four_small_physical_profiles_keep_previous_wsf_bytes_with_event_log_opt_in(self):
        gold={(False,False):'201039d4cdf4e5ebd02240e41a9229e8550741ceb2873f9fdc28b0bb480bb978',
              (False,True):'b999e0ff8dc011f6c8398c039ef71a0096d93c3e75a42ac8ddf6efc5afa97e84',
              (True,False):'484bd4d7825d4b8acb577ad022857ecde708804edc4d0191388183549b00fcba',
              (True,True):'6c42a89e4db1eada27ce20008ce713936cf4a3283052e7de6ab293d51345af5f'}
        with patch.dict(os.environ, {afsim_world.EVENT_LOG_ENV:'1'}):
            scenes=self.small_profile_scenes()
        for key,scene in scenes.items():
            script=scene['script']
            self.assertEqual(hashlib.sha256(script.encode()).hexdigest(),gold[key])
            self.assertIn('event_output',script);self.assertIn('file events.evt',script)
            self.assertNotIn('settlement_layout',scene['native_model'])

    def test_large_campaign_compiles_bounded_frames_and_binds_layout(self):
        from tools.qa.campaign_capacity_fixture import inputs,configuration
        from gentactix import historical_operations as ho,synthetic_history as sh,missions
        snapshot,params=inputs();binding=ho.definition(snapshot,params)['historical_calculation']
        w=missions.from_definition(sh.definition(binding,configuration(binding,112,16)));saved=copy.deepcopy(w)
        orders=[dict(unit=u['name'],action='move',lat=u['lat']+.0002,lng=u['lng'])for team in ['red','blue']for u in w[team+'_units']]
        scene=afsim_world.compile_scene(w,orders,1800,native_rules=True);layout=scene['native_model'].get('settlement_layout')
        self.assertIsNotNone(layout,'Large native settlement must not retain a10000-local callback')
        self.assertEqual(layout['version'],'actor-settlement-frames-1');self.assertEqual(layout['actor_count'],128)
        self.assertLess(layout['max_actor_locals'],256);self.assertGreater(layout['flat_local_declarations'],4096)
        self.assertIn('GtxSettlementActor127(hub);',scene['script']);self.assertEqual(w,saved)
        self.assertIn('GTXMODEL|'+scene['native_model']['input_digest'],scene['script'])

    @staticmethod
    def scheduled_world(step='30分钟'):
        from tools.qa.campaign_capacity_fixture import inputs,configuration
        from gentactix import historical_operations as ho,synthetic_history as sh,missions
        from verify_support_dynamics import config as nutrition
        from verify_supply_schedule import config as scheduled
        from verify_movement_feedback import CONFIG
        snapshot,params=inputs()
        params.update(support_dynamics=nutrition(),supply_schedule=scheduled(),movement_feedback=copy.deepcopy(CONFIG))
        params['clock']['time_step']=step
        binding=ho.definition(snapshot,params)['historical_calculation']
        return missions.from_definition(sh.definition(binding,configuration(binding,112,16)))

    def test_large_scheduled_supply_and_mobility_keep_native_models(self):
        w=self.scheduled_world()
        orders=[dict(unit=u['name'],action='hold')for team in ['red','blue']for u in w[team+'_units']]
        scene=afsim_world.compile_scene(w,orders,1800,native_rules=True)
        self.assertIn('settlement_layout',scene['native_model'])
        self.assertIn('supply_schedule',scene['native_model']);self.assertIn('support_dynamics',scene['native_model'])
        self.assertIn('movement_feedback',scene['native_model'])
        self.assertIn('GTXMOVEMENT|',scene['script'])

    @staticmethod
    def ferry_world():
        from verify_ferries import ferry_inputs
        from gentactix import historical_operations as ho,synthetic_history as sh,missions
        from tools.qa.campaign_capacity_fixture import configuration
        snapshot,params=ferry_inputs();params.pop('partitions')
        binding=ho.definition(snapshot,params)['historical_calculation']
        return missions.from_definition(sh.definition(binding,configuration(binding,64,64)))

    def test_large_crossing_and_ferry_keep_native_completion_receipts(self):
        w=self.ferry_world()
        orders=[dict(unit=u['name'],action='hold')for team in ['red','blue']for u in w[team+'_units']]
        scene=afsim_world.compile_scene(w,orders,60,native_rules=True)
        self.assertEqual(scene['native_model']['settlement_layout']['actor_count'],128)
        self.assertIn('GTXFERRY|',scene['script']);self.assertIn('GTXCROSS|',scene['script'])


if __name__=='__main__':unittest.main(verbosity=2)
