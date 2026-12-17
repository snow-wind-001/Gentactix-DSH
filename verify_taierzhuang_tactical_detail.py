"""Sourced Taierzhuang urban-opening window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-台儿庄战役-1938.03.23至1938.04.07"
VERSION = "1.1.0"


class TaierzhuangTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "urban_opening")

    def test_urban_opening_has_division_and_detachment_without_parent_double_count(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ05-TAIERZHUANG-urban-opening-Mar24-28"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "ww2.cn.division31", "ww2.jp.division10", "ww2.jp.seya_detachment",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_later_sakamoto_detachment_and_outer_commands(self):
        snapshot = hi.initial(BATTLE, "urban_opening", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "ww2.cn.division31", "ww2.jp.seya_detachment",
        })
        self.assertNotIn("ww2.jp.sakamoto_detachment", ho.partition(snapshot))
        self.assertNotIn("ww2.cn.warzone5", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
