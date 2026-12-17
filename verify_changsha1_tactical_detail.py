"""Sourced Xinqiang River opening window for the First Changsha Campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-第一次长沙会战-1939.09.14至1939.10"
VERSION = "1.2.0"


class ChangshaFirstTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "xinqiang_sep18")

    def test_xinqiang_operation_has_two_chinese_divisions_and_one_japanese_division(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ08-CHANGSHA1-XINQIANG-Sep18-0600"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "ww2.cn.division2", "ww2.cn.division195", "ww2.jp.division6",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_out_of_scope_and_later_divisions(self):
        snapshot = hi.initial(BATTLE, "xinqiang_sep18", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "ww2.cn.division2", "ww2.cn.division195", "ww2.jp.division6",
        })
        self.assertNotIn("ww2.jp.division13", ho.partition(snapshot))
        self.assertNotIn("ww2.jp.division33", ho.partition(snapshot))

    def test_previous_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.1.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
