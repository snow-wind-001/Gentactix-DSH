"""Historical-fit guards for the versioned Xiangjiang event handoff."""
import unittest

from gentactix import historical_initial as hi, history_replay


BATTLE = "红军长征-湘江战役-1934.11.25至1934.12.01"
VERSION = "1.6.0"


class XiangjiangHistoricalFitTests(unittest.TestCase):
    def test_coverage_upgrade_is_explicit_and_previous_version_unchanged(self):
        old = hi.definition(BATTLE, "1.5.0")
        new = hi.definition(BATTLE, VERSION)
        old_index = {unit["id"]: unit for unit in old["units"]}
        self.assertEqual(sum("children_coverage" not in unit or unit["children_coverage"]["status"] == "unknown"
                             for unit in old["units"]),
                         sum(unit["children_coverage"]["status"] == "unknown" for unit in new["units"]))
        for unit in new["units"]:
            if "children_coverage" in old_index:
                self.assertEqual(unit["children_coverage"], old_index[unit["id"]]["children_coverage"])

    def test_guanghuapu_relief_is_structured_and_old_version_is_unchanged(self):
        old = hi.definition(BATTLE, "1.4.0")
        new = hi.definition(BATTLE, VERSION)
        self.assertNotIn("transitions", next(o for p in old["phases"] for o in p.get("operations", [])
                                             if o["id"] == "LM01-Nov30-guanghuapu-relief"))
        operation = next(o for p in new["phases"] for o in p.get("operations", [])
                         if o["id"] == "LM01-Nov30-guanghuapu-relief")
        transition = operation["transitions"][0]
        self.assertEqual(transition["kind"], "relief")
        self.assertEqual(transition["from_unit_ids"], ["lm.red.division4"])
        self.assertEqual(transition["to_unit_ids"], ["lm.red.division5"])
        self.assertIn("午后与当晚", transition["scope"])
        self.assertEqual(len(new["units"]), len(old["units"]))
        self.assertTrue(all(u["facts"]["personnel"]["value"] is None for u in new["units"]))

    def test_replay_exposes_relief_without_inventing_deployment(self):
        pinned = history_replay.pin(BATTLE, version=VERSION)
        cursor = next(i for i, event in enumerate(pinned["pack"]["events"])
                      if event.get("event_key") == "LM01-Nov30-guanghuapu-relief")
        world = history_replay.frame_pinned(pinned, cursor)
        operation = world["history_replay"]["source_operation"]
        self.assertEqual(operation["transitions"][0]["from_unit_ids"], ["lm.red.division4"])
        self.assertFalse(world["history_replay"]["event_binding_status"]["live_deployment"])
        self.assertTrue(all(unit["lat"] is None and unit["lng"] is None
                            for unit in world["red_units"] + world["blue_units"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
