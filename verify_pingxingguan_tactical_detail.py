"""Sourced Qiaogou ground ambush window for Pingxingguan."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho, history_replay as replay


BATTLE = "抗日战争-平型关伏击战-1937.09.25"
VERSION = "1.1.0"


class PingxingguanTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "qiaogou")

    def test_qiaogou_operation_keeps_four_ground_regiments_and_two_trains(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ03-PINGXINGGUAN-QIAOGOU-ground-0925"])
        op = self.phase["operations"][0]
        expected = {
            "ww2.cn.regiment685", "ww2.cn.regiment686",
            "ww2.cn.regiment687", "ww2.cn.regiment688",
            "ww2.jp.motor_transport6", "ww2.jp.regiment21.train",
        }
        self.assertEqual(set(op["unit_ids"]), expected)
        self.assertEqual(set(op["unit_scopes"]), expected)

    def test_partition_excludes_commands_outer_screen_and_later_aircraft(self):
        snapshot = hi.initial(BATTLE, "qiaogou", version=VERSION)["historical_initial"]
        expected = {
            "ww2.cn.regiment685", "ww2.cn.regiment686",
            "ww2.cn.regiment687", "ww2.cn.regiment688",
            "ww2.jp.motor_transport6", "ww2.jp.regiment21.train",
        }
        self.assertEqual(set(ho.partition(snapshot)), expected)
        self.assertNotIn("ww2.cn.115.independent", ho.partition(snapshot))
        self.assertNotIn("ww2.jp.qiaogou.air_reference", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment")))
        self.assertTrue(all(unit["facts"]["position"]["value"] is None
                            or unit["facts"]["position"]["value"]["kind"] == "deployment_area_reference"
                            for unit in self.definition["units"]))

    def test_preparation_archive_keeps_headquarters_scope_and_original_frames(self):
        old = replay.pin(BATTLE, version="1.1.1")
        new = replay.pin(BATTLE, version="1.1.2")
        before = old["initial"]["definition"]
        after = new["initial"]["definition"]
        self.assertEqual(before["units"], after["units"])
        self.assertEqual(before["phases"][1:], after["phases"][1:])
        operations = after["phases"][0]["operations"]
        self.assertEqual(len(operations), 4)
        self.assertTrue(all(op["unit_scopes"]["ww2.cn.division115"]["extent"] == "reference"
                            for op in operations))
        self.assertTrue(all(place["position"] is None for op in operations for place in op["places"]))
        self.assertEqual({place["name"] for place in operations[1]["places"]}, {"冉庄", "东长城村"})
        self.assertEqual(operations[0]["date"], {"label": "1937-09-23", "precision": "day"})
        events = new["pack"]["events"]
        meeting = next(row for row in events if row.get("event_key") == operations[0]["id"])
        self.assertEqual(meeting["date_label"], "1937-09-23")
        reused_frames = [row for row in events if row is not meeting]
        for original, current in zip(old["pack"]["events"], reused_frames, strict=True):
            self.assertEqual(original["event"], current["event"])
            self.assertEqual(original["sources"], current["sources"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
