import unittest
from gentactix import historical_initial as hi
SPECS=[('红军长征-中央红军巧渡金沙江-1935.05.03至1935.05.09','LM04-jinsha1935','column_may3_night','LM04-JINSHA1935-follow-on-crossing-0503'),('红军长征-乌蒙山回旋战-1936.02.27至1936.03.28','LM12-wumeng','western_blockade','LM12-WUMENG-western-blockade-0302-0307'),('红军长征-红二六军团抢渡金沙江-1936.04.25至1936.04.28','LM13-jinsha1936','regiment12_apr25_night','LM13-JINSHA1936-regiment12-crossing-0425'),('红军长征-红二十五军长征-1934.11.16至1935.09.16','LM09-red25','dushu_first_contact','LM09-RED25-dushu-first-contact-1126')]
class LongMarchRemainingTacticalDetailTests(unittest.TestCase):
    def test_each_window_has_source_operation(self):
        for battle,profile,phase_id,op_id in SPECS:
            d=hi.definition(battle,'1.1.0'); phase=next(p for p in d['phases'] if p['id']==phase_id); self.assertEqual([o['id'] for o in phase['operations']], [op_id] if profile!='LM09-red25' else [op_id,'LM09-RED25-dushu-evening-breakout-1126','LM09-RED25-yongping-reunion-0916'])
    def test_old_versions_and_unknown_facts_remain_frozen(self):
        for battle,profile,_,_ in SPECS:
            old=hi.definition(battle,'1.0.0'); self.assertFalse(any(p.get('operations') for p in old['phases'])); new=hi.definition(battle,'1.1.0'); self.assertTrue(all(u['facts'][f]['value'] is None for u in new['units'] for f in ('personnel','equipment','position')))
if __name__=='__main__': unittest.main(verbosity=2)
