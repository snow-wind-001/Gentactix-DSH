"""Source-backed tactical detail guards for Iron Blockade 2.2.0."""
import unittest

from gentactix import historical_initial as hi
from backend import scenario_builder


BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
VERSION = "2.2.0"


class IronTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(row for row in self.definition["phases"] if row["id"] == "iron_blockade")
        self.operations = {row["id"]: row for row in self.phase["operations"]}

    def test_latest_snapshot_registers_tactical_source_and_keeps_unknown_facts(self):
        source = self.definition["sources"]["KW5_IRON_81"]
        self.assertIn("81.cn", source["url"])
        tactical = {"kw.cn.regiment561", "kw.cn.regiment566", "kw.cn.regiment563", "kw.cn.regiment564"}
        units = {row["id"]: row for row in self.definition["units"]}
        self.assertTrue(tactical <= units.keys())
        self.assertTrue(all(units[uid]["facts"][field]["value"] is None
                            for uid in tactical for field in ("personnel", "equipment", "position")))

    def test_contact_and_full_assault_are_separate_ordered_events(self):
        contact = self.operations["KW05-Iron-contact-May28-30"]
        deployment = self.operations["KW05-Iron-deployment-May30"]
        assault = self.operations["KW05-Iron-assault-Jun1"]
        self.assertLess(self.phase["operations"].index(contact), self.phase["operations"].index(deployment))
        self.assertLess(self.phase["operations"].index(deployment), self.phase["operations"].index(assault))
        self.assertIn("5月28日起", contact["description"])
        self.assertIn("全面进攻", assault["description"])

    def test_561_and_566_are_bound_to_their_sourced_actions(self):
        first = self.operations["KW05-Iron-assault-Jun1"]
        second = self.operations["KW05-Iron-189-566-Jun2-3"]
        self.assertIn("kw.cn.division187", first["unit_ids"])
        self.assertIn("kw.cn.regiment566", second["unit_ids"])
        self.assertIn("种子山", second["description"])
        self.assertEqual(next(row for row in self.definition["units"] if row["id"] == "kw.cn.regiment566")["parent_id"],
                         "kw.cn.division189")

    def test_563_and_564_descriptions_preserve_tactical_subunits_without_faking_oob(self):
        three = self.operations["KW05-Iron-563-Jun4-6"]
        four = self.operations["KW05-Iron-564-Jun9-10"]
        self.assertIn("第1连第2排", three["description"])
        self.assertIn("第8连", three["description"])
        self.assertIn("第5连两个排", four["description"])
        self.assertIn("14时", four["description"])
        self.assertEqual(three["unit_scopes"]["kw.cn.division188"]["extent"], "reference")
        self.assertEqual(four["unit_scopes"]["kw.cn.division188"]["extent"], "reference")

    def test_new_readonly_measurements_have_explicit_enemy_scope(self):
        rows = {row["id"]: row for row in self.phase["measurements"]}
        enemy = rows["KW05-Iron-M-561-enemy-casualties"]
        armor = rows["KW05-Iron-M-564-tanks-water"]
        self.assertEqual(enemy["statistic"], "reported_enemy_casualties")
        self.assertEqual(enemy["quantity"]["lower"], 1300)
        self.assertEqual(armor["metric"], "tanks")
        self.assertEqual(armor["quantity"]["lower"], 10)
        self.assertIn("不写入人员账", enemy["limitations"])
        self.assertIn("不写入敌方全师库存", armor["limitations"])

    def test_partial_coverage_is_explicit_for_189th_division(self):
        unit = next(row for row in self.definition["units"] if row["id"] == "kw.cn.division189")
        self.assertEqual(unit["children_coverage"]["status"], "partial")
        self.assertIn("第565、566团", unit["children_coverage"]["scope"])

    def test_latest_process_template_remains_historically_unready(self):
        basis = scenario_builder.historical_basis(BATTLE, "iron_blockade", version=VERSION,
                                                  force_scope="phase", termination_mode="objectives")
        self.assertTrue(basis["ready"], basis["error"])
        self.assertFalse(basis["initial_readiness"]["ready_for_process_simulation"])
        self.assertEqual({row["id"] for row in basis["actors"]}, {
            "kw.cn.regiment561", "kw.cn.division194",
            "kw.cn.regiment563", "kw.cn.regiment564", "kw.cn.regiment566",
            "kw.un.division1cav", "kw.un.division3", "kw.un.division24", "kw.un.division25",
        })


if __name__ == "__main__":
    unittest.main(verbosity=2)
