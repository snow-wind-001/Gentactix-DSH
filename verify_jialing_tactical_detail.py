import unittest
from gentactix import historical_initial as hi, historical_operations as ho
BATTLE="红军长征-嘉陵江战役-1935.03.28至1935.04.21"; VERSION="1.1.0"
class JialingTacticalDetailTests(unittest.TestCase):
    def setUp(self): self.definition=hi.definition(BATTLE,VERSION); self.phase=next(p for p in self.definition["phases"] if p["id"]=="tazishan_opening")
    def test_tazishan_operation_has_crossing_units(self):
        op=self.phase["operations"][0]; self.assertEqual(op["id"],"LM10-JIALING-tazishan-crossing-0328"); self.assertEqual(set(op["unit_ids"]),{"jl.red.reg263","jl.red.artillery","jl.blue.bn40_2"}); self.assertEqual(set(op["unit_scopes"]),set(op["unit_ids"]))
    def test_parent_and_other_axes_are_not_operation_members(self):
        op=self.phase["operations"][0]; self.assertNotIn("jl.red.army30",op["unit_ids"]); self.assertNotIn("jl.red.army31",op["unit_ids"]); self.assertNotIn("jl.blue.jianmen",op["unit_ids"]); selected=set(ho.partition(hi.initial(BATTLE,"tazishan_opening",version=VERSION)["historical_initial"])); self.assertTrue({"jl.red.reg263","jl.red.artillery","jl.blue.bn40_2"}<=selected); self.assertNotIn("jl.red.army30",selected)
    def test_old_version_and_unknown_facts_remain_frozen(self):
        self.assertFalse(any(p.get("operations") for p in hi.definition(BATTLE,"1.0.0")["phases"])); self.assertTrue(all(u["facts"][f]["value"] is None for u in self.definition["units"] for f in ("personnel","equipment","position")))
if __name__=="__main__": unittest.main(verbosity=2)
