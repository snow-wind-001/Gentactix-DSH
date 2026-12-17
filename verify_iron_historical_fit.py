"""Historical-fit guards for the versioned Iron Blockade archive."""
import unittest

from gentactix import historical_initial as hi, historical_links, historical_operations, history_replay


BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
VERSION = "1.9.0"


class IronHistoricalFitTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = hi.initial(BATTLE, "iron_blockade", version=VERSION)["historical_initial"]
        self.definition = self.snapshot["definition"]
        self.phase = next(row for row in self.definition["phases"] if row["id"] == "iron_blockade")

    def test_handoff_is_structured_and_does_not_change_admin_tree(self):
        operation = next(row for row in self.phase["operations"] if row["id"] == "KW05-Iron-relief-Jun3")
        transition = operation["transitions"][0]
        self.assertEqual(transition["kind"], "relief")
        self.assertEqual(transition["from_unit_ids"], ["kw.cn.division189"])
        self.assertEqual(transition["to_unit_ids"], ["kw.cn.division188"])
        units = {row["id"]: row for row in self.definition["units"]}
        self.assertEqual(units["kw.cn.division189"]["parent_id"], "kw.cn.corps63")
        self.assertEqual(units["kw.cn.division188"]["parent_id"], "kw.cn.corps63")

    def test_aggregate_loss_measurements_are_readonly_and_source_scoped(self):
        rows = [row for row in self.phase["measurements"] if row["statistic"] == "reported_casualties"]
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["quantity"]["lower"] for row in rows}, {15000, 20000})
        self.assertTrue(any("KW5_IRON_XH" in {e["source_id"] for e in row["evidence"]} for row in rows))
        self.assertTrue(all(unit["facts"]["personnel"]["value"] is None
                            and unit["facts"]["equipment"]["value"] is None
                            for unit in self.definition["units"]))
        observed = historical_links.observation({"war_state": {"historical_initial": self.snapshot}},
                                                 {"kind": "measurements", "limit": 8})
        self.assertEqual(observed["total"], 10)
        self.assertIsNotNone(observed["next_args"])
        tail = historical_links.observation({"war_state": {"historical_initial": self.snapshot}},
                                             observed["next_args"])
        self.assertEqual(len(observed["measurements"]) + len(tail["measurements"]), 10)
        self.assertIn("不是本局当前人员", observed["scope"])

    def test_replay_exposes_relief_transition_without_live_loss(self):
        pinned = history_replay.pin(BATTLE, version=VERSION)
        cursor = next(index for index, event in enumerate(pinned["pack"]["events"])
                      if event.get("event_key") == "KW05-Iron-relief-Jun3")
        world = history_replay.frame_pinned(pinned, cursor)
        operation = world["history_replay"]["source_operation"]
        self.assertEqual(operation["transitions"][0]["kind"], "relief")
        self.assertEqual(world["history_replay"]["event_binding_status"]["binding"], "operation_bound")
        self.assertFalse(world["history_replay"]["event_binding_status"]["live_losses"])

    def test_command_date_variant_is_visible_without_changing_primary_anchor(self):
        operation = next(row for row in self.phase["operations"]
                         if row["id"] == "KW05-Iron-order-May28-17")
        self.assertEqual(operation["date"]["label"], "1951-05-28 17时")
        self.assertEqual(operation["date_variants"][0]["label"], "1951年5月27日")
        pinned = history_replay.pin(BATTLE, version=VERSION)
        event = next(event for event in pinned["pack"]["events"]
                     if event.get("event_key") == "KW05-Iron-order-May28-17")
        self.assertEqual(event["date_label"], "1951-05-28 17时")

    def test_latest_process_template_keeps_historical_fit_as_unready(self):
        from backend import scenario_builder
        basis = scenario_builder.historical_basis(BATTLE, "iron_blockade", version=VERSION,
                                                  force_scope="phase", termination_mode="objectives")
        self.assertTrue(basis["ready"], basis["error"])
        self.assertFalse(basis["initial_readiness"]["ready_for_process_simulation"])
        self.assertEqual(len(basis["actors"]), 9)
        self.assertEqual(basis["initial"]["version"], VERSION)

    def test_template_exposes_only_sourced_scope_and_time_defaults(self):
        from gentactix import historical_operations
        template = historical_operations.configuration_template(self.snapshot)
        phase = self.phase
        self.assertEqual(template["area"]["center"], phase["geographic_scope"]["center"])
        self.assertEqual(template["area"]["radius_km"], phase["geographic_scope"]["radius_km"])
        self.assertEqual(template["clock"]["start"], phase["execution_window"]["start"])
        self.assertIn("不生成单位阵位", template["area"]["assumption"])
        self.assertIn("同刻到场", template["clock"]["assumption"])
        self.assertIn("南撤通路", template["goal"]["description"])
        self.assertIsNone(template["goal"]["objective"]["lat"])
        self.assertTrue(all(row["position"]["lat"] is None
                            for row in template["actors"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
