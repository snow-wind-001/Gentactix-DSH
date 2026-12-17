"""Sourced Zhangjiashan opening defense window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-衡阳保卫战-1944.06至1944.08.08"
VERSION = "1.1.0"


class HengyangTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "zhangjiashan_june28")

    def test_zhangjiashan_operation_has_two_sourced_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ13-HENGYANG-ZHANGJIASHAN-Jun28-0600"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {"ww2.cn.regiment30", "ww2.jp.zhangjiashan_attack"})
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_parent_command(self):
        snapshot = hi.initial(BATTLE, "zhangjiashan_june28", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {"ww2.cn.regiment30", "ww2.jp.zhangjiashan_attack"})
        self.assertNotIn("ww2.cn.corps10", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
