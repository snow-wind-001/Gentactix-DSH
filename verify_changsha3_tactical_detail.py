"""Sourced Third Changsha Campaign city-opening window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-第三次长沙会战-1941.12.24至1942.01.16"
VERSION = "1.1.0"


class ChangshaThirdTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "city_jan1")

    def test_city_opening_operation_has_two_sourced_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ10-CHANGSHA3-city-opening-Jan01-0600"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {"ww2.cn.corps10", "ww2.jp.division3"})
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_later_chinese_corps(self):
        snapshot = hi.initial(BATTLE, "city_jan1", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {"ww2.cn.corps10", "ww2.jp.division3"})
        self.assertNotIn("ww2.cn.corps20", ho.partition(snapshot))
        self.assertNotIn("ww2.cn.corps58", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
