"""Sourced Koyangdae opening window for the 1952 counterattack."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31"
VERSION = "1.1.0"


class KoreanSeventhTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "koyangdae_sep18")

    def test_opening_operation_has_two_sourced_ground_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["KW07-KOYANGDAE-assault-Sep18-2005"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "kw.cn.regiment348.battalion2",
            "kw.us.division3.koyangdae_garrison",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))
        self.assertTrue(all(scope["extent"] == "elements" for scope in op["unit_scopes"].values()))

    def test_partition_excludes_commands_and_later_reinforcement(self):
        snapshot = hi.initial(BATTLE, "koyangdae_sep18", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "kw.cn.regiment348.battalion2",
            "kw.us.division3.koyangdae_garrison",
        })
        self.assertNotIn("kw.cn.regiment348.company8", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
