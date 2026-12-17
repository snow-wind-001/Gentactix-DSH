"""Regression checks for the sourced Hundred Regiments local window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-百团大战-1940.08.20至1941.01.24"
VERSION = "1.1.0"


class HundredRegimentsTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "shinaoshan_aug21")

    def test_shinaoshan_operation_has_sourced_regiments(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ14-HUNDRED-shinaoshan-cover-0821"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "ww2.cn.regiment14", "ww2.cn.regiment769", "ww2.jp.independent_battalion15",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_parent_and_campaign_totals(self):
        snapshot = hi.initial(BATTLE, "shinaoshan_aug21", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "ww2.cn.regiment14", "ww2.cn.regiment769", "ww2.jp.independent_battalion15",
        })
        self.assertNotIn("ww2.cn.brigade385", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
