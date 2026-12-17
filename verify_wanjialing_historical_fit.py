"""Historical-fit guard for the sourced Wanjialing command relation."""
import unittest

from gentactix import historical_initial as hi, history_replay


BATTLE = "抗日战争-万家岭战役-1938.09下旬至1938.10"
VERSION = "2.3.0"


class WanjialingHistoricalFitTests(unittest.TestCase):
    def test_coverage_upgrade_is_explicit_and_previous_version_unchanged(self):
        old = hi.definition(BATTLE, "2.2.0")
        new = hi.definition(BATTLE, VERSION)
        self.assertTrue(all("children_coverage" in unit for unit in new["units"]))
        self.assertEqual(sum(unit["children_coverage"]["status"] == "unknown" for unit in new["units"]),
                         sum("children_coverage" not in unit for unit in old["units"]))
        old_index = {unit["id"]: unit for unit in old["units"]}
        for unit in new["units"]:
            if "children_coverage" in old_index:
                self.assertEqual(unit["children_coverage"], old_index[unit["id"]]["children_coverage"])

    def test_149th_regiment_assignment_is_structured_and_old_version_unchanged(self):
        old = hi.definition(BATTLE, "2.1.0")
        new = hi.definition(BATTLE, VERSION)
        old_op = next(o for p in old["phases"] for o in p.get("operations", [])
                      if o["id"] == "WJL-Sep28-149-attachment")
        new_op = next(o for p in new["phases"] for o in p.get("operations", [])
                      if o["id"] == "WJL-Sep28-149-attachment")
        self.assertNotIn("transitions", old_op)
        transition = new_op["transitions"][0]
        self.assertEqual(transition["kind"], "task_assignment")
        self.assertEqual(transition["from_unit_ids"], ["ww2.jp.division106"])
        self.assertEqual(transition["to_unit_ids"], ["ww2.jp.regiment149"])
        self.assertIn("行政隶属", transition["scope"])
        self.assertTrue(all(u["facts"]["personnel"]["value"] is None for u in new["units"]))

    def test_replay_exposes_assignment_without_live_deployment(self):
        pinned = history_replay.pin(BATTLE, version=VERSION)
        cursor = next(i for i, event in enumerate(pinned["pack"]["events"])
                      if event.get("event_key") == "WJL-Sep28-149-attachment")
        world = history_replay.frame_pinned(pinned, cursor)
        transition = world["history_replay"]["source_operation"]["transitions"][0]
        self.assertEqual(transition["to_unit_ids"], ["ww2.jp.regiment149"])
        self.assertFalse(world["history_replay"]["event_binding_status"]["live_deployment"])
        self.assertTrue(all(unit["lat"] is None and unit["lng"] is None
                            for unit in world["red_units"] + world["blue_units"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
