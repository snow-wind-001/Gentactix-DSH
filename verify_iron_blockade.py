"""Iron Triangle phase is distinct from the Imjin and 180th Division records."""
import unittest

from gentactix import historical_initial as hi


BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"


class IronBlockadeTests(unittest.TestCase):
    def test_iron_phase_has_a_version_pinned_objective_and_ready_template(self):
        from backend import scenario_builder
        basis = scenario_builder.historical_basis(
            BATTLE, "iron_blockade", version="1.3.0", force_scope="phase",
            termination_mode="objectives")
        self.assertTrue(basis["ready"], basis["error"])
        self.assertEqual(basis["initial"]["version"], "1.3.0")
        self.assertEqual(basis["initial"]["phase_id"], "iron_blockade")
        self.assertEqual(basis["objective_guidance"]["profile"], "delay")
        self.assertEqual(len(basis["actors"]), 9)

    def test_iron_version_is_explicit_without_migrating_the_legacy_default(self):
        versions = {row["version"]: row for row in hi.versions(BATTLE)}
        retained = {"1.0.0", "1.1.0", "1.2.0", "1.3.0", "1.4.0", "1.5.0", "1.6.0",
                    "1.7.0", "1.8.0", "1.9.0", "2.0.0", "2.1.0", "2.2.0",
                    "2.3.0", "2.3.1", "2.3.2", "2.3.3", "2.3.4"}
        self.assertEqual(retained - versions.keys(), set())
        self.assertFalse(versions["1.0.0"]["coverage"]["opening_deployment_complete"])
        self.assertEqual({name for name, row in versions.items() if row["default"]}, {"1.0.0"})

    def test_coverage_upgrade_is_explicit_without_changing_the_previous_snapshot(self):
        old = hi.definition(BATTLE, "1.9.0")
        current = hi.definition(BATTLE, "2.0.0")
        self.assertTrue(all("children_coverage" not in unit for unit in old["units"]))
        self.assertTrue(all("children_coverage" in unit for unit in current["units"]))
        statuses = [unit["children_coverage"]["status"] for unit in current["units"]]
        self.assertEqual(statuses.count("partial"), 2)
        self.assertEqual(statuses.count("unknown"), len(current["units"]) - 2)
        self.assertTrue(all(row["evidence"] for row in (u["children_coverage"] for u in current["units"])))
        self.assertEqual(current["sources"], old["sources"])

    def test_latest_operation_scopes_do_not_double_count_the_188th_parent(self):
        definition = hi.definition(BATTLE, "2.1.0")
        operations = {row["id"]: row for phase in definition["phases"]
                      for row in phase.get("operations", [])}
        for identity, child in (("KW05-Iron-relief-Jun3", "kw.cn.regiment563"),
                                ("KW05-Iron-563-Jun4-6", "kw.cn.regiment563"),
                                ("KW05-Iron-564-Jun9-10", "kw.cn.regiment564")):
            self.assertEqual(operations[identity]["unit_scopes"]["kw.cn.division188"]["extent"], "reference")
            self.assertEqual(operations[identity]["unit_scopes"][child]["extent"], "elements")

    def test_phase_and_operations_are_sourced_and_fact_unknown(self):
        definition = hi.definition(BATTLE, "1.3.0")
        phase = next(row for row in definition["phases"] if row["id"] == "iron_blockade")
        self.assertEqual(len(phase["operations"]), 7)
        self.assertIn("1951年5月28日", phase["date"]["label"])
        self.assertIn("180师", "".join(definition["coverage"]["notes"]))
        units = {unit["id"]: unit for unit in definition["units"]}
        for operation in phase["operations"]:
            self.assertEqual(set(operation["unit_scopes"]), set(operation["unit_ids"]))
            for unit_id, scope in operation["unit_scopes"].items():
                self.assertIn(scope["extent"], {"reference", "elements"})
                self.assertTrue(scope["evidence"])
                for field in ("personnel", "equipment", "position"):
                    self.assertIsNone(units[unit_id]["facts"][field]["value"])

    def test_partition_is_the_historical_leaf_roster_without_stale_campaign_records(self):
        from gentactix import historical_operations as ho
        snapshot = hi.initial(BATTLE, "iron_blockade", version="1.3.0")["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "kw.cn.division187", "kw.cn.division189", "kw.cn.regiment563",
            "kw.cn.regiment564", "kw.cn.division194", "kw.un.division1cav",
            "kw.un.division3", "kw.un.division24", "kw.un.division25",
        })
        selected = set(ho.partition(snapshot))
        self.assertNotIn("kw.cn.regiment560", selected)
        self.assertNotIn("kw.cn.division180", selected)
        self.assertNotIn("kw.uk.gloucestershire.battalion1", selected)

    def test_history_timeline_keeps_the_blockade_boundary_and_handoffs(self):
        definition = hi.definition(BATTLE, "1.3.0")
        phase = next(row for row in definition["phases"] if row["id"] == "iron_blockade")
        operations = {row["id"]: row for row in phase["operations"]}
        self.assertEqual(len(operations), 7)
        self.assertEqual(operations["KW05-Iron-order-May28-17"]["date"]["label"],
                         "1951-05-28 17时")
        self.assertEqual(operations["KW05-Iron-withdraw-Jun12"]["date"]["label"],
                         "1951-06-12 19时30分")
        self.assertIn("kw.cn.division189", operations["KW05-Iron-relief-Jun3"]["unit_ids"])
        self.assertIn("kw.cn.division188", operations["KW05-Iron-relief-Jun3"]["unit_ids"])
        self.assertIn("180师", "".join(definition["coverage"]["notes"]))

    def test_replay_exposes_alias_anchors_without_promoting_them_to_deployment(self):
        from gentactix import history_replay
        pinned = history_replay.pin(BATTLE, version="1.3.0")
        events = pinned["pack"]["events"]
        cursor = next(i for i, event in enumerate(events)
                      if event.get("event_key") == "KW05-Iron-assault-Jun1")
        world = history_replay.frame_pinned(pinned, cursor)
        status = world["history_replay"]["event_binding_status"]
        self.assertEqual(status["geography_reference"], "named_reference")
        self.assertTrue(any(row["place"] == "涟川山口" for row in status["catalog_anchor_references"]))
        self.assertTrue(all(row["deployment_claim"] is False
                            for row in status["catalog_anchor_references"]))
        self.assertTrue(all(unit["lat"] is None and unit["lng"] is None
                            for unit in world["red_units"] + world["blue_units"]))

    def test_all_iron_operations_are_replay_bound_in_historical_order(self):
        from gentactix import history_replay
        pinned = history_replay.pin(BATTLE, version="1.3.0")
        operation_ids = [
            "KW05-Iron-order-May28-17", "KW05-Iron-deployment-May30",
            "KW05-Iron-assault-Jun1", "KW05-Iron-relief-Jun3",
            "KW05-Iron-563-Jun4-6", "KW05-Iron-564-Jun9-10",
            "KW05-Iron-withdraw-Jun12",
        ]
        positions = {event.get("event_key"): index
                     for index, event in enumerate(pinned["pack"]["events"])}
        self.assertTrue(all(identity in positions for identity in operation_ids))
        cursors = [positions[identity] for identity in operation_ids]
        self.assertEqual(cursors, sorted(cursors))
        for identity, cursor in zip(operation_ids, cursors):
            world = history_replay.frame_pinned(pinned, cursor)
            self.assertEqual(world["history_replay"]["source_operation"]["id"], identity)
            self.assertFalse(world["history_replay"]["event_binding_status"]["live_deployment"])
            self.assertFalse(world["history_replay"]["event_binding_status"]["live_losses"])

    def test_attached_194th_division_relation_is_available_to_history_retrieval(self):
        from gentactix import history_replay
        pinned = history_replay.pin(BATTLE, version="1.3.0")
        cursor = next(index for index, event in enumerate(pinned["pack"]["events"])
                      if event.get("event_key") == "KW05-Iron-order-May28-17")
        world = history_replay.frame_pinned(pinned, cursor)
        relations = world["history_replay"]["source_operation"]["relations"]
        relation = next(row for row in relations
                        if row["child_id"] == "kw.cn.division194")
        self.assertEqual(relation["kind"], "operational_command")
        self.assertIn("行政上属于第65军", relation["scope"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
