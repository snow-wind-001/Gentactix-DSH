"""Sourced opening events for the executable Xiangjiang local windows."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "红军长征-湘江战役-1934.11.25至1934.12.01"
VERSION = "1.7.0"


class XiangjiangTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)

    def test_each_executable_window_has_a_source_bound_opening_event(self):
        for phase_id, event_id in (
            ("xinxu_nov28", "LM01-XJ-xinxu-opening-Nov28"),
            ("guanghuapu_nov30_morning", "LM01-XJ-guanghuapu-opening-Nov30-morning"),
        ):
            phase = next(row for row in self.definition["phases"] if row["id"] == phase_id)
            self.assertEqual([row["id"] for row in phase["operations"]], [event_id])
            event = phase["operations"][0]
            self.assertEqual(set(event["unit_scopes"]), set(event["unit_ids"]))
            self.assertTrue(event["evidence"])
            self.assertTrue(all(scope["extent"] == "elements" for scope in event["unit_scopes"].values()))

    def test_opening_events_match_the_four_and_two_actor_windows(self):
        for phase_id, expected in (
            ("xinxu_nov28", {"lm.red.regiment14", "lm.red.regiment15",
                             "lm.red.cmc_artillery_battalion", "lm.gx.division44"}),
            ("guanghuapu_nov30_morning", {"lm.red.regiment10", "lm.gx.division43"}),
        ):
            snapshot = hi.initial(BATTLE, phase_id, version=VERSION)["historical_initial"]
            self.assertEqual(set(ho.partition(snapshot)), expected)
            phase = next(row for row in snapshot["definition"]["phases"] if row["id"] == phase_id)
            self.assertEqual(set(phase["operations"][0]["unit_ids"]), expected)

    def test_later_reinforcements_remain_outside_the_xinxu_opening_event(self):
        phase = next(row for row in self.definition["phases"] if row["id"] == "xinxu_nov28")
        event_ids = set(phase["operations"][0]["unit_ids"])
        self.assertNotIn("lm.gx.division24", event_ids)
        self.assertNotIn("lm.gx.division45", event_ids)
        self.assertIn("后续事件", phase["operations"][0]["description"])

    def test_previous_snapshot_and_unknown_facts_are_preserved(self):
        old = hi.definition(BATTLE, "1.6.0")
        new = self.definition
        self.assertEqual(len(old["units"]), len(new["units"]))
        self.assertEqual(old["phases"][1].get("operations", []), [])
        self.assertTrue(all(field["value"] is None for unit in new["units"] for field in unit["facts"].values()))
        self.assertFalse(any(new["coverage"][key] for key in ("order_of_battle_complete", "opening_deployment_complete", "strength_complete")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
