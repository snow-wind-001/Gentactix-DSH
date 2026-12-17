"""Sourced Maryang San 317-heights window for the Autumn 1951 campaign."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗美援朝-夏秋季防御战役-1951.08.18至1951.10.22"
VERSION = "1.1.0"


class KoreanSixthTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "maryang_oct5")

    def test_maryang_operation_keeps_only_the_two_sourced_ground_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["KW06-MARYANG-317-Oct5-0400"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {"kw.cn.regiment571", "kw.au.rar3"})
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))
        self.assertTrue(all(scope["extent"] == "elements" for scope in op["unit_scopes"].values()))
        self.assertTrue(op["evidence"])

    def test_partition_excludes_reference_only_support(self):
        snapshot = hi.initial(BATTLE, "maryang_oct5", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {"kw.cn.regiment571", "kw.au.rar3"})
        self.assertNotIn("kw.nz.artillery16", ho.partition(snapshot))
        self.assertNotIn("kw.uk.hussars8", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
