"""Sourced Dayun opening window for the Second Changsha Campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-第二次长沙会战-1941.09.07至1941.10.09"
VERSION = "1.2.0"


class ChangshaSecondTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "dayun_sep7")

    def test_dayun_operation_has_two_sourced_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ09-CHANGSHA2-DAYUN-Sep07-0600"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {"ww2.cn.corps4.dayun", "ww2.jp.division6"})
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_preserves_the_fourth_army_scope(self):
        snapshot = hi.initial(BATTLE, "dayun_sep7", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {"ww2.cn.corps4.dayun", "ww2.jp.division6"})
        self.assertNotIn("ww2.cn.corps40", ho.partition(snapshot))

    def test_previous_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.1.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
