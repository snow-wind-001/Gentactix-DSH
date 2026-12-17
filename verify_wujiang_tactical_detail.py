"""Sourced Jiangjiehe bridge and follow-on crossing windows."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho, history_replay


BATTLE = "红军长征-强渡乌江-1935.01.01至1935.01.06"
VERSION = "1.1.1"


class WujiangTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(row for row in self.definition["phases"] if row["id"] == "follow_on_jan3")

    def test_bridge_open_and_follow_on_crossing_are_separate(self):
        operations = self.phase["operations"]
        self.assertEqual(
            [row["id"] for row in operations],
            ["LM02-WJ-jiangjiehe-bridge-open-Jan3-morning",
             "LM02-WJ-follow-on-crossing-Jan3-afternoon"],
        )
        self.assertTrue(all(row["date"]["precision"] == "period" for row in operations))
        self.assertTrue(all(set(row["unit_scopes"]) == set(row["unit_ids"]) for row in operations))

    def test_partition_keeps_all_historical_units_and_crossing_operation_is_red_only(self):
        snapshot = hi.initial(BATTLE, "follow_on_jan3", version=VERSION)["historical_initial"]
        # The Jiangfang parent is replaced by its three sourced child units.
        self.assertEqual(len(ho.partition(snapshot)), 5)
        self.assertEqual(self.phase["operations"][1]["unit_ids"],
                         ["lm.red.cmc", "lm.red.cmc_column", "lm.red.corps5"])

    def test_replay_binds_bridge_event_and_old_version_is_frozen(self):
        pinned = history_replay.pin(BATTLE, version=VERSION)
        bound = [event for event in pinned["pack"]["events"] if event.get("historical_binding")]
        self.assertEqual({event["event_key"] for event in bound},
                         {"LM02-WJ-jiangjiehe-bridge-open-Jan3-morning",
                          "LM02-WJ-follow-on-crossing-Jan3-afternoon"})
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
