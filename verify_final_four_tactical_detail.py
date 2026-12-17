import unittest
from gentactix import historical_initial as hi
SPECS=[('抗日战争-冀中五一反扫荡-1942.05.01至1942.06.20','AJ15-jizhong','sweep_opening'),('抗日战争-敌后局部反攻总览-1944','AJ16-counter1944','gaogou_apr19'),('抗日战争-缅北滇西反攻总览-1943.10至1945.03','AJ19-burma','songshan_june4'),('长平之战','CP01-changping','encirclement')]
class FinalFourTacticalDetailTests(unittest.TestCase):
    def test_all_final_profiles_have_versioned_operation(self):
        for battle,profile,phase_id in SPECS:
            d=hi.definition(battle,'1.1.0'); p=next(x for x in d['phases'] if x['id']==phase_id); self.assertEqual(len(p['operations']),1); self.assertTrue(p['operations'][0]['unit_scopes'])
    def test_old_versions_and_unknown_facts_remain_frozen(self):
        for battle,_,_ in SPECS:
            old=hi.definition(battle,'1.0.0'); self.assertFalse(any(p.get('operations') for p in old['phases'])); new=hi.definition(battle,'1.1.0'); self.assertTrue(all(u['facts'][f]['value'] is None for u in new['units'] for f in ('personnel','equipment','position')))
if __name__=='__main__': unittest.main(verbosity=2)
