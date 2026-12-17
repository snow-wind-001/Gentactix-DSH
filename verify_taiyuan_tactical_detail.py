"""Sourced Xinkou local attack window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-太原会战-1937.09至1937.11"
VERSION = "1.1.0"


class TaiyuanTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "xinkou_oct13")

    def test_xinkou_operation_has_three_sourced_ground_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ02-XINKOU-local-attack-Oct13-0600"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "ww2.cn.division54", "ww2.cn.independent_brigade5", "ww2.jp.division5",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_corps_reference_and_outer_769th_regiment(self):
        snapshot = hi.initial(BATTLE, "xinkou_oct13", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "ww2.cn.division54", "ww2.cn.independent_brigade5", "ww2.jp.division5",
        })
        self.assertNotIn("ww2.cn.regiment769", ho.partition(snapshot))
        self.assertNotIn("ww2.cn.corps9", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
