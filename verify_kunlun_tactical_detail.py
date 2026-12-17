"""Sourced Kunlun Pass opening counterattack window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-桂南会战与昆仑关攻坚-1939.11至1940.01"
VERSION = "1.1.0"


class KunlunTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "kunlun_dec18")

    def test_kunlun_operation_has_two_sourced_units(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ11-KUNLUN-counterattack-Dec18-0600"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {"ww2.cn.honor_division1", "ww2.jp.kunlun_garrison"})
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_command_and_later_division(self):
        snapshot = hi.initial(BATTLE, "kunlun_dec18", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {"ww2.cn.honor_division1", "ww2.jp.kunlun_garrison"})
        self.assertNotIn("ww2.jp.division5", ho.partition(snapshot))
        self.assertNotIn("ww2.cn.division159", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
