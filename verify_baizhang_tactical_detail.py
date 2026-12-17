import unittest
from gentactix import historical_initial as hi, historical_operations as ho
BATTLE="红军长征-百丈关战役-1935.11"; VERSION="1.1.0"
class BaizhangTacticalDetailTests(unittest.TestCase):
    def setUp(self): self.definition=hi.definition(BATTLE,VERSION); self.phase=next(p for p in self.definition["phases"] if p["id"]=="baizhang_contest")
    def test_baizhang_operation_keeps_both_sides(self):
        op=self.phase["operations"][0]; self.assertEqual(op["id"],"LM11-BAIZHANG-contest-1119-1121"); self.assertEqual(len(op["unit_ids"]),9); self.assertEqual(set(op["unit_scopes"]),set(op["unit_ids"]))
    def test_partition_keeps_phase_units_without_command_parent(self):
        selected=set(ho.partition(hi.initial(BATTLE,"baizhang_contest",version=VERSION)["historical_initial"])); self.assertEqual(len(selected),9); self.assertTrue({"bz.red.div25","bz.blue.li"}<=selected)
    def test_old_version_and_unknown_facts_remain_frozen(self):
        self.assertFalse(any(p.get("operations") for p in hi.definition(BATTLE,"1.0.0")["phases"])); self.assertTrue(all(u["facts"][f]["value"] is None for u in self.definition["units"] for f in ("personnel","equipment","position")))
if __name__=="__main__": unittest.main(verbosity=2)
