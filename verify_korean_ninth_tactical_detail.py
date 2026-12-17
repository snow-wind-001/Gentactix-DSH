"""Sourced White Tiger direction opening window for the Summer 1953 campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27"
VERSION = "1.1.0"


class KoreanNinthTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "white_tiger_july13")

    def test_white_tiger_operation_keeps_three_sourced_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["KW09-WHITE-TIGER-penetration-Jul13-2100"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "kw.cn.regiment609.battalion2",
            "kw.cn.regiment607.recon_squad",
            "kw.rok.capital.regiment1",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_parent_and_reference_only_artillery(self):
        snapshot = hi.initial(BATTLE, "white_tiger_july13", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "kw.cn.regiment609.battalion2",
            "kw.cn.regiment607.recon_squad",
            "kw.rok.capital.regiment1",
        })
        self.assertNotIn("kw.us.artillery555", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
