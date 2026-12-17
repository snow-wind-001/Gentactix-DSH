"""Sourced local windows for the Second Campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-第二次战役-1950.11.07至1950.12.24"
VERSION = "1.1.0"


class KoreanSecondTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)

    def test_samsori_and_chosin_windows_are_source_scoped(self):
        expected = {
            "samsori_blocking": ("KW02-SAMSORI-blocking-Nov29",
                                  {"kw.cn.division113", "kw.us.cavalry_division1"}),
            "chosin_east_nov30": ("KW02-CHOSIN-xinxing-Nov30-evening",
                                   {"kw.cn.division80", "kw.cn.division81", "kw.us.regiment31.task_force"}),
        }
        for phase_id, (operation_id, unit_ids) in expected.items():
            phase = next(p for p in self.definition["phases"] if p["id"] == phase_id)
            self.assertEqual([p["id"] for p in phase["operations"]], [operation_id])
            op = phase["operations"][0]
            self.assertEqual(set(op["unit_ids"]), unit_ids)
            self.assertEqual(set(op["unit_scopes"]), unit_ids)
            self.assertTrue(op["evidence"])

    def test_phase_partitions_keep_the_local_historical_leaves(self):
        samsori = hi.initial(BATTLE, "samsori_blocking", version=VERSION)["historical_initial"]
        chosin = hi.initial(BATTLE, "chosin_east_nov30", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(samsori)), {"kw.cn.division113", "kw.us.cavalry_division1"})
        self.assertEqual(set(ho.partition(chosin)), {"kw.cn.division80", "kw.cn.division81", "kw.us.regiment31.task_force"})

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
