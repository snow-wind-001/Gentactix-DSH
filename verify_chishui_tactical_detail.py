"""Sourced executable windows for the Four Crossings of Chishui."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho, history_replay


BATTLE = "红军长征-四渡赤水-1935.01.19至1935.03.22"
VERSION = "1.1.0"


class ChishuiTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)

    def test_each_historical_window_has_a_source_bound_operation(self):
        expected = {
            "tucheng_jan28": "LM03-CS-tucheng-contact-Jan28",
            "crossing_one": "LM03-CS-crossing-one-Jan29",
            "crossing_two": "LM03-CS-crossing-two-Feb18",
            "crossing_three": "LM03-CS-crossing-three-Mar16",
            "crossing_four": "LM03-CS-crossing-four-Mar21-night",
        }
        for phase_id, operation_id in expected.items():
            phase = next(row for row in self.definition["phases"] if row["id"] == phase_id)
            self.assertEqual([row["id"] for row in phase["operations"]], [operation_id])
            operation = phase["operations"][0]
            self.assertEqual(set(operation["unit_scopes"]), set(operation["unit_ids"]))
            self.assertTrue(operation["evidence"])
            self.assertTrue(all(scope["extent"] == "elements"
                                for scope in operation["unit_scopes"].values()))

    def test_tucheng_is_contact_and_crossings_are_single_side_transfers(self):
        tucheng = hi.initial(BATTLE, "tucheng_jan28", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(tucheng)), {
            "cs.red.r3", "cs.red.r5", "cs.red.r2div", "cs.blue.guo"})
        for phase_id in ("crossing_one", "crossing_two", "crossing_three", "crossing_four"):
            snapshot = hi.initial(BATTLE, phase_id, version=VERSION)["historical_initial"]
            self.assertEqual(ho.partition(snapshot), ["cs.red.crossing"])
            phase = next(row for row in snapshot["definition"]["phases"]
                         if row["id"] == phase_id)
            self.assertEqual(phase["interaction"]["active_teams"], ["red"])
            self.assertEqual(len(phase["operations"]), 1)

    def test_replay_binds_only_the_five_sourced_windows(self):
        pinned = history_replay.pin(BATTLE, version=VERSION)
        bound = [event for event in pinned["pack"]["events"] if event.get("historical_binding")]
        self.assertEqual(len(bound), 5)
        self.assertEqual(
            {event["historical_binding"]["operation_id"] for event in bound},
            {
                "LM03-CS-tucheng-contact-Jan28",
                "LM03-CS-crossing-one-Jan29",
                "LM03-CS-crossing-two-Feb18",
                "LM03-CS-crossing-three-Mar16",
                "LM03-CS-crossing-four-Mar21-night",
            })

    def test_unknown_facts_and_old_version_remain_unchanged(self):
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertEqual(len(old["units"]), len(self.definition["units"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))
        self.assertFalse(any(self.definition["coverage"][key]
                             for key in ("order_of_battle_complete",
                                         "opening_deployment_complete", "strength_complete")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
