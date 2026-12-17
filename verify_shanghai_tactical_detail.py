"""Sourced Shanghai opening contact window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-淞沪会战-1937.08.13至1937.11.12"
VERSION = "1.1.0"


class ShanghaiTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "city_aug13")

    def test_city_opening_operation_has_three_sourced_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ01-SHANGHAI-city-opening-Aug13-1600"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "ww2.cn.division87", "ww2.cn.division88", "ww2.jp.shanghai_marines",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_later_divisions(self):
        snapshot = hi.initial(BATTLE, "city_aug13", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "ww2.cn.division87", "ww2.cn.division88", "ww2.jp.shanghai_marines",
        })
        self.assertNotIn("ww2.cn.division36", ho.partition(snapshot))
        self.assertNotIn("ww2.jp.division3", ho.partition(snapshot))
        self.assertNotIn("ww2.jp.division11", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
