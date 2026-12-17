"""Sourced Triangle Hill first-day window for the Sangganling campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-上甘岭战役-1952.10.14至1952.11.25"
VERSION = "1.1.0"


class KoreanEighthTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "triangle_oct14")

    def test_triangle_operation_has_three_first_day_ground_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["KW08-TRIANGLE-first-day-Oct14-0500"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "kw.cn.regiment135.triangle_elements",
            "kw.us.regiment31.battalion1",
            "kw.us.regiment31.battalion3",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_later_battalions_and_other_high_ground(self):
        snapshot = hi.initial(BATTLE, "triangle_oct14", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "kw.cn.regiment135.triangle_elements",
            "kw.us.regiment31.battalion1",
            "kw.us.regiment31.battalion3",
        })
        self.assertNotIn("kw.us.regiment31.battalion2", ho.partition(snapshot))
        self.assertNotIn("kw.us.regiment32.battalion1", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
