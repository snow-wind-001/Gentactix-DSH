import unittest
from gentactix import historical_initial as hi, historical_operations as ho
BATTLE="抗日战争-全面反攻与受降总览-1945.08至1945.09"; VERSION="1.1.0"
class ReceptionTacticalDetailTests(unittest.TestCase):
    def setUp(self): self.definition=hi.definition(BATTLE,VERSION); self.phase=next(p for p in self.definition["phases"] if p["id"]=="zhangjiakou_aug20")
    def test_zhangjiakou_operation_separates_garrison(self):
        op=self.phase["operations"][0]; self.assertEqual(op["id"],"AJ20-RECEPTION-zhangjiakou-opening-0820"); self.assertEqual(set(op["unit_ids"]),{"ww2.cn.pingbei_regiment10","ww2.cn.pingbei_regiment40","ww2.jp.zhangjiakou_garrison","ww2.puppet.zhangjiakou_garrison"})
    def test_reception_follow_on_unit_remains_outside_window(self):
        selected=set(ho.partition(hi.initial(BATTLE,"zhangjiakou_aug20",version=VERSION)["historical_initial"])); self.assertTrue({"ww2.cn.pingbei_regiment10","ww2.cn.pingbei_regiment40"}<=selected); self.assertNotIn("ww2.cn.pingbei_new_regiment6",selected)
    def test_old_version_and_unknown_facts_remain_frozen(self):
        self.assertFalse(any(p.get("operations") for p in hi.definition(BATTLE,"1.0.0")["phases"])); self.assertTrue(all(u["facts"][f]["value"] is None for u in self.definition["units"] for f in ("personnel","equipment","position")))
if __name__=="__main__": unittest.main(verbosity=2)
