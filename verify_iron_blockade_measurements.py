"""Iron Blockade phase measurements keep aggregate denominators separate."""
import copy
import unittest

from gentactix import historical_initial as hi, historical_links as links


BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"


class IronBlockadeMeasurementTests(unittest.TestCase):
    def test_public_phase_totals_are_bound_without_filling_unit_facts(self):
        definition = hi.definition(BATTLE, "1.6.0")
        phase = next(row for row in definition["phases"] if row["id"] == "iron_blockade")
        self.assertEqual(len(phase["measurements"]), 8)
        values = {}
        for row in phase["measurements"]:
            values.setdefault((row["metric"], row["statistic"]), []).append(row)
        self.assertEqual({row["quantity"]["lower"] for row in values[("personnel", "reported_strength")]},
                         {0, 24000, 47000})
        self.assertEqual({row["quantity"]["lower"] for row in values[("artillery", "reported_equipment")]},
                         {240, 1300})
        self.assertEqual(values[("tanks", "reported_equipment")][0]["quantity"],
                         {"relation": "gt", "lower": 400, "upper": None, "unit": "vehicles"})
        self.assertEqual({row["quantity"]["lower"] for row in values[("personnel", "reported_existing_strength")]},
                         {1600, 2800})
        self.assertEqual(values[("personnel", "reported_strength")][0]["quantity"],
                         {"relation": "gt", "lower": 24000, "upper": None, "unit": "persons"})
        self.assertIn({"relation": "range", "lower": 0, "upper": 9999, "unit": "persons"},
                      [row["quantity"] for row in values[("personnel", "reported_strength")]])
        self.assertTrue(all(unit["facts"]["personnel"]["value"] is None
                            and unit["facts"]["equipment"]["value"] is None
                            for unit in definition["units"]))

    def test_measurement_observation_is_readonly_and_preserves_population_scope(self):
        world = hi.initial(BATTLE, "iron_blockade", version="1.6.0")
        session = {"war_state": world}
        before = copy.deepcopy(session)
        result = links.observation(session, {"kind": "measurements", "limit": 8})
        self.assertEqual(result["total"], 8)
        self.assertEqual(result["measurements"][0]["date"]["precision"], "period")
        self.assertIn("不是本局当前人员", result["scope"])
        self.assertEqual(session, before)

    def test_previous_version_and_default_remain_immutable(self):
        self.assertEqual(hi.definition(BATTLE, "1.3.0")["version"], "1.3.0")
        self.assertEqual(hi.definition(BATTLE)["version"], "1.0.0")
        self.assertEqual(len(next(row for row in hi.definition(BATTLE, "1.3.0")["phases"]
                                  if row["id"] == "iron_blockade").get("measurements", [])), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
