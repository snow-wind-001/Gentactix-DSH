import unittest
from gentactix import historical_initial as hi, historical_operations as ho
BATTLE="抗日战争-湘西会战-1945.04.09至1945.06.07"; VERSION="1.1.0"
class XiangxiTacticalDetailTests(unittest.TestCase):
    def setUp(self): self.definition=hi.definition(BATTLE,VERSION); self.phase=next(p for p in self.definition["phases"] if p["id"]=="dongkou_late_april")
    def test_dongkou_operation_separates_air_reference(self):
        op=self.phase["operations"][0]; self.assertEqual(op["id"],"AJ18-XIANGXI-dongkou-defense-0425"); self.assertEqual(set(op["unit_ids"]),{"ww2.cn.division57","ww2.cacw.group5","ww2.jp.division116"}); self.assertEqual(op["unit_scopes"]["ww2.cacw.group5"]["extent"],"reference")
    def test_partition_excludes_reference_air_unit(self):
        selected=set(ho.partition(hi.initial(BATTLE,"dongkou_late_april",version=VERSION)["historical_initial"])); self.assertIn("ww2.cn.division57",selected); self.assertIn("ww2.jp.division116",selected); self.assertNotIn("ww2.cacw.group5",selected)
    def test_old_version_and_unknown_facts_remain_frozen(self):
        self.assertFalse(any(p.get("operations") for p in hi.definition(BATTLE,"1.0.0")["phases"])); self.assertTrue(all(u["facts"][f]["value"] is None for u in self.definition["units"] for f in ("personnel","equipment","position")))
if __name__=="__main__": unittest.main(verbosity=2)
