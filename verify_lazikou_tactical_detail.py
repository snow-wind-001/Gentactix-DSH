"""Sourced night-assault sequence for the Lazikou scenario."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho, history_replay


BATTLE = "红军长征-腊子口战斗-1935.09.16至1935.09.17"
VERSION = "1.1.0"
EXPECTED = {
    "LM08-LZ-front-contact-Sep16-evening",
    "LM08-LZ-cliff-flank-Sep16-night",
    "LM08-LZ-bridge-breakthrough-midnight",
    "LM08-LZ-follow-through-after-breakthrough",
}


class LazikouTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(row for row in self.definition["phases"] if row["id"] == "night_assault")

    def test_four_source_windows_are_ordered_and_scoped(self):
        operations = self.phase["operations"]
        self.assertEqual({row["id"] for row in operations}, EXPECTED)
        self.assertEqual(len(operations), 4)
        self.assertEqual(
            [row["unit_ids"] for row in operations],
            [["lz.red.reg4", "lz.blue.div14"]] * 4,
        )
        self.assertTrue(all(row["date"]["precision"] == "period" for row in operations))
        self.assertTrue(all(set(row["unit_scopes"]) == set(row["unit_ids"]) for row in operations))

    def test_phase_partition_keeps_red_and_blue_historical_units(self):
        snapshot = hi.initial(BATTLE, "night_assault", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {"lz.red.reg4", "lz.blue.div14"})

    def test_replay_binds_all_four_windows_and_old_version_is_frozen(self):
        pinned = history_replay.pin(BATTLE, version=VERSION)
        bound = [event for event in pinned["pack"]["events"] if event.get("historical_binding")]
        self.assertEqual({event["event_key"] for event in bound}, EXPECTED)
        old = hi.definition(BATTLE, "1.0.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(field["value"] is None
                            for unit in self.definition["units"]
                            for field in unit["facts"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
