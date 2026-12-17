"""Sourced Chipyong-ni second-night window for the Fourth Campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-第四次战役-1951.01.25至1951.04.21"
VERSION = "1.1.0"


class KoreanFourthTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "chipyong_second_night")

    def test_second_night_operation_keeps_six_non_overlapping_actors(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["KW04-CHIPYONG-second-night-Feb14-1800"])
        op = self.phase["operations"][0]
        expected = {
            "kw.cn.division119",
            "kw.cn.division115.chipyong_elements",
            "kw.cn.division126.chipyong_elements",
            "kw.us.infantry_regiment23",
            "kw.fr.battalion",
            "kw.us.artillery37",
        }
        self.assertEqual(set(op["unit_ids"]), expected)
        self.assertEqual(set(op["unit_scopes"]), expected)
        self.assertEqual({scope["extent"] for scope in op["unit_scopes"].values()}, {"elements"})
        self.assertTrue(op["evidence"])

    def test_partition_matches_the_local_window_and_excludes_later_tanks(self):
        snapshot = hi.initial(BATTLE, "chipyong_second_night", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "kw.cn.division119",
            "kw.cn.division115.chipyong_elements",
            "kw.cn.division126.chipyong_elements",
            "kw.us.infantry_regiment23",
            "kw.fr.battalion",
            "kw.us.artillery37",
        })
        self.assertNotIn("kw.us.cavalry_regiment5", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
