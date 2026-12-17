"""Regression checks for the sourced Baozuo encirclement-and-relief window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "红军长征-包座战役-1935.08.29至1935.09.01"
VERSION = "1.1.0"


class BaozuoTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "baozuo_core")

    def test_encirclement_operation_keeps_attack_and_relief_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["LM07-BAOZUO-encircle-relief-0829-0901"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "lm.red.regiment263", "lm.red.regiment264",
            "lm.blue.dajie_garrison", "lm.blue.qiuji_garrison", "lm.blue.regiment289",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_keeps_phase_units_and_excludes_parent_commands(self):
        snapshot = hi.initial(BATTLE, "baozuo_core", version=VERSION)["historical_initial"]
        selected = set(ho.partition(snapshot))
        self.assertTrue({
            "lm.red.regiment263", "lm.red.regiment264",
            "lm.blue.dajie_garrison", "lm.blue.qiuji_garrison", "lm.blue.regiment289",
        } <= selected)
        self.assertNotIn("lm.red.army30", ho.partition(snapshot))
        self.assertNotIn("lm.blue.li_tiejun", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
