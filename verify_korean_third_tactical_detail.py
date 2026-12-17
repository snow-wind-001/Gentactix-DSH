"""Sourced Corps 40 breakthrough window for the Third Campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-第三次战役-1950.12.31至1951.01.08"
VERSION = "1.1.0"


class KoreanThirdTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "corps40_breakthrough")

    def test_breakthrough_operation_has_three_sourced_actors(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["KW03-corps40-breakthrough-Dec31-1700"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]),
                         {"kw.cn.division118", "kw.cn.division119", "kw.rok.division6"})
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))
        self.assertTrue(op["evidence"])

    def test_partition_matches_the_local_breakthrough(self):
        snapshot = hi.initial(BATTLE, "corps40_breakthrough", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)),
                         {"kw.cn.division118", "kw.cn.division119", "kw.rok.division6"})

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
