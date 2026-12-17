"""Sourced local windows for the First Campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-第一次战役-1950.10.25至1950.11.05"
VERSION = "1.1.0"


class KoreanFirstTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)

    def test_two_local_windows_have_scoped_source_operations(self):
        expected = {
            "liangshuidong_opening": ("KW01-LSD-contact-Oct25-1020",
                                       {"kw.cn.regiment354", "kw.rok.regiment2.battalion3"}),
            "unsan_evening": ("KW01-UNSAN-ground-attack-Nov1-1700",
                               {"kw.cn.division115", "kw.cn.division116", "kw.cn.division117",
                                "kw.us.cavalry8.battalion1", "kw.us.cavalry8.battalion2",
                                "kw.us.cavalry8.battalion3", "kw.rok.regiment15",
                                "kw.us.artillery99.battery_c", "kw.us.tank70.company_b.attached_platoon"}),
        }
        for phase_id, (operation_id, unit_ids) in expected.items():
            phase = next(p for p in self.definition["phases"] if p["id"] == phase_id)
            self.assertEqual([p["id"] for p in phase["operations"]], [operation_id])
            op = phase["operations"][0]
            self.assertEqual(set(op["unit_ids"]), unit_ids)
            self.assertEqual(set(op["unit_scopes"]), unit_ids)
            self.assertTrue(op["evidence"])

    def test_phase_partitions_match_the_two_historical_windows(self):
        liang = hi.initial(BATTLE, "liangshuidong_opening", version=VERSION)["historical_initial"]
        unsan = hi.initial(BATTLE, "unsan_evening", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(liang)), {"kw.cn.regiment354", "kw.rok.regiment2.battalion3"})
        self.assertEqual(len(ho.partition(unsan)), 9)

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
