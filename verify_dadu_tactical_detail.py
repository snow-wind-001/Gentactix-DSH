"""Sourced Luding Bridge windows for the Dadu River scenario."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho, history_replay


BATTLE = "红军长征-强渡大渡河与飞夺泸定桥-1935.05.24至1935.05.29"
VERSION = "1.1.0"


class DaduTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(row for row in self.definition["phases"] if row["id"] == "luding_may29")

    def test_arrival_and_assault_windows_are_separate_and_sourced(self):
        operations = self.phase["operations"]
        self.assertEqual(
            [row["id"] for row in operations],
            ["LM05-DD-luding-arrival-May29-06", "LM05-DD-luding-assault-May29-16"],
        )
        self.assertEqual([row["date"]["precision"] for row in operations], ["hour", "hour"])
        for operation in operations:
            self.assertEqual(set(operation["unit_ids"]), {"dd.red.reg4", "dd.blue.reg38"})
            self.assertEqual(set(operation["unit_scopes"]), set(operation["unit_ids"]))
            self.assertTrue(operation["evidence"])
            self.assertTrue(all(scope["extent"] == "elements"
                                for scope in operation["unit_scopes"].values()))

    def test_phase_partition_keeps_both_historical_sides(self):
        snapshot = hi.initial(BATTLE, "luding_may29", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {"dd.red.reg4", "dd.blue.reg38"})
        self.assertEqual(len(self.phase["operations"]), 2)

    def test_replay_binds_both_same_day_events_without_collapsing_them(self):
        pinned = history_replay.pin(BATTLE, version=VERSION)
        bound = [event for event in pinned["pack"]["events"] if event.get("historical_binding")]
        self.assertEqual(
            {event["historical_binding"]["operation_id"] for event in bound},
            {"LM05-DD-luding-arrival-May29-06", "LM05-DD-luding-assault-May29-16"},
        )

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))
        self.assertFalse(any(self.definition["coverage"][key]
                             for key in ("order_of_battle_complete",
                                         "opening_deployment_complete", "strength_complete")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
