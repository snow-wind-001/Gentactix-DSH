"""Reunion operations keep source scope explicit without inventing facts."""
from copy import deepcopy
import unittest

from gentactix import historical_initial as hi
from gentactix import historical_links, historical_reviews, history_replay
from tools.qa import historical_completion_queue as queue


BATTLE = "红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22"


class ReunionScopeTests(unittest.TestCase):
    def test_all_reunion_operations_are_scoped(self):
        definition = hi.definition(BATTLE, "1.2.0")
        operations = [op for phase in definition["phases"] for op in phase.get("operations", [])]
        self.assertEqual(len(operations), 7)
        units = {unit["id"]: unit for unit in definition["units"]}
        for operation in operations:
            self.assertEqual(set(operation["unit_scopes"]), set(operation["unit_ids"]))
            for unit_id, scope in operation["unit_scopes"].items():
                self.assertIn(scope["extent"], {"reference", "elements"})
                self.assertTrue(scope["evidence"])
                for field in ("personnel", "equipment", "position"):
                    self.assertIsNone(units[unit_id]["facts"][field]["value"])

    def test_reunion_dated_relations_do_not_fill_the_static_roster(self):
        definition = hi.definition(BATTLE, "1.5.2")
        parent = "re.red.front2"
        row = next(row for row in queue.parent_coverage_review(definition) if row["parent_id"] == parent)
        self.assertEqual(row["registered_direct_children"], [])
        self.assertTrue(row["unlisted_membership_unknown"])
        evidence = row["phase_relationships"]
        self.assertEqual([record["phase_id"] for record in evidence],
                         ["second_front_formation"] * 3 + ["jiangtaibao_meeting"])
        self.assertTrue(all(record["kind"] == "administrative" for record in evidence))
        self.assertEqual({record["child_id"] for record in evidence[:3]},
                         {"re.red.corps2", "re.red.corps6", "re.red.army32"})
        self.assertEqual(evidence[-1]["child_id"], "re.red.corps2")

    def test_maogong_plan_relations_remain_operational_and_are_read_only(self):
        battle = "红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12"
        definition = hi.definition(battle, "1.4.2")
        phase = next(row for row in definition["phases"] if row["id"] == "right_column_grassland")
        original = hi.digest(definition)
        rows = historical_links.phase_relationships(definition, phase_id=phase["id"])
        records = rows["mg.red.right_column"]
        self.assertEqual({record["kind"] for record in records}, {"operational_command"})
        self.assertEqual(len(records), 4)
        self.assertEqual(historical_links.phase_relationships(definition, phase_id="campaign_reference"), {})
        records[0]["evidence"][0]["locator"] = "test"
        self.assertEqual(hi.digest(definition), original)
        self.assertEqual(hi.direct_children_coverage(definition["units"])["mg.red.right_column"][
            "registered_direct_children"], [])

    def test_replay_details_only_expose_relations_for_the_bound_frame(self):
        archive = history_replay.pin(BATTLE, version="1.5.2")
        frames = archive["pack"]["events"]
        cursor = next(index for index, event in enumerate(frames)
                      if event.get("historical_binding", {}).get("phase_id") == "second_front_formation")
        world = history_replay.frame_pinned(archive, cursor)
        summary = history_replay.observation(world, roster_ids=["re.red.front2"])["units"][0]
        self.assertNotIn("phase_relationships", summary.get("subordinate_coverage", {}))
        details = history_replay.observation(world, roster_ids=["re.red.front2"], roster_details=True)["units"][0]
        self.assertEqual(len(details["subordinate_coverage"]["phase_relationships"]), 3)
        self.assertEqual(details["subordinate_coverage"]["registered_direct_children"], [])
        self.assertTrue(details["subordinate_coverage"]["unlisted_membership_unknown"])
        another_cursor = next(index for index, event in enumerate(frames)
                              if event.get("historical_binding", {}).get("phase_id") == "ganzi_assembly")
        earlier = history_replay.frame_pinned(archive, another_cursor)
        details = history_replay.observation(earlier, roster_ids=["re.red.front2"], roster_details=True)["units"][0]
        self.assertNotIn("phase_relationships", details["subordinate_coverage"])

    def test_ganzi_reorganization_keeps_the_order_and_meeting_evidence_separate(self):
        previous = history_replay.pin(BATTLE, version="1.5.5")
        current = history_replay.pin(BATTLE, version="1.5.6")
        before, after = [archive["initial"]["definition"] for archive in (previous, current)]
        self.assertEqual(before["units"], after["units"])
        old_world, world = [history_replay.frame_pinned(archive, 0) for archive in (previous, current)]
        query = {"query": "LM15-Jul5-organization"}
        old_event, = history_replay.event_observation(old_world, query)["events"]
        event, = history_replay.event_observation(world, query)["events"]
        self.assertNotIn("transitions", old_event)
        self.assertEqual(event["source_operation_id"], old_event["source_operation_id"])
        self.assertEqual(event["date_label"], old_event["date_label"])
        archive_cursor = event["entry_number"] - 1
        preview = history_replay.preview_pinned(current, archive_cursor)["replay"]["source_operation"]
        self.assertEqual(preview["date"], {"label": "1936-07-05", "precision": "day"})
        self.assertEqual({scope["extent"] for scope in preview["unit_scopes"].values()}, {"reference"})
        transition, = event["transitions"]
        self.assertEqual(transition["kind"], "reorganization")
        self.assertEqual(transition["from_unit_ids"], ["re.red.corps2", "re.red.corps6", "re.red.army32"])
        self.assertEqual(transition["to_unit_ids"], ["re.red.front2"])
        self.assertEqual({s["id"] for s in transition["sources"]}, {"LM15_GANZI_XIANGXI", "REUNION"})
        self.assertTrue(all(s["locator"] and s["url"] for s in transition["sources"]))
        self.assertEqual({k: v for k, v in transition.items() if k != "sources"}, preview["transitions"][0])
        linked, = event["related_documents"]
        self.assertEqual(linked["id"], "ganzi-front2-order-july5")

        dates = {doc["id"]: doc["date"] for doc in after["archive_entries"]}
        self.assertEqual(dates["ganzi-catalogue-report-june27"], "1936-06-27")
        self.assertEqual(dates["ganzi-congratulations-july1"], "1936-07-01")
        self.assertEqual(dates["ganzi-front2-order-july5"], "1936-07-05")
        for identity in ("LM15-Jul1-assembly", "LM15-Jul2-celebration"):
            original, = history_replay.event_observation(old_world, {"query": identity})["events"]
            updated, = history_replay.event_observation(world, {"query": identity})["events"]
            self.assertEqual(updated["date_label"], original["date_label"])
            self.assertNotIn("transitions", updated)

    def test_ganzi_catalogue_and_greeting_do_not_date_physical_arrival(self):
        previous, current = [history_replay.pin(BATTLE, version=version) for version in ("1.5.6", "1.5.7")]
        self.assertEqual(previous["pack"], current["pack"])
        self.assertEqual(previous["initial"]["definition"]["phases"], current["initial"]["definition"]["phases"])
        world = history_replay.frame_pinned(current, 0)
        expected = {
            "ganzi-catalogue-report-june27": ("1936-06-27", None),
            "ganzi-congratulations-july1": ("1936-07-01", None),
            "ganzi-front2-order-july5": ("1936-07-05", ["1936-07-05"] * 2),
        }
        for identity, (document_day, bounds) in expected.items():
            with self.subTest(document=identity):
                response = history_replay.document_observation(world, {"query": document_day, "limit": 8})
                entry, = [item for item in response["documents"] if item["id"] == identity]
                self.assertEqual(entry["date_label"], document_day + " · 未载钟点")
                report, = entry["document_reported_dates"]
                self.assertEqual(report["bounds"], bounds)
                self.assertEqual(bool(entry.get("reported_date_match")), bounds is not None)
                self.assertTrue(all(source["url"] and source["locator"] for source in report["sources"]))
                self.assertNotIn("document_reported_dates", history_replay.preview_pinned(
                    previous, entry["entry_number"] - 1)["replay"])
        event, = history_replay.event_observation(world, {"query": "LM15-Jul5-organization"})["events"]
        self.assertEqual(event["transitions"][0]["kind"], "reorganization")
        self.assertNotIn("document_reported_dates", event)

    def test_reunion_regiment_references_keep_original_events_and_dates(self):
        previous = history_replay.pin(BATTLE, version="1.5.2")
        new = history_replay.pin(BATTLE, version="1.5.3")
        definition = new["initial"]["definition"]
        appendix = "reunion_regimental_sources"
        identifiers = {"reunion-reg217-august", "reunion-reg1-sept18", "reunion-reg1-oct17"}
        original = previous["initial"]["definition"]
        self.assertEqual(definition["units"], original["units"])
        self.assertEqual([row for row in definition["phases"] if row["id"] != appendix], original["phases"])
        self.assertEqual([row for row in new["pack"]["events"] if row.get("archive_entry_id") not in identifiers],
                         previous["pack"]["events"])
        self.assertEqual(new["pack"]["figures"], previous["pack"]["figures"])
        snapshot = dict(new["initial"], phase_id=appendix)
        with self.assertRaisesRegex(ValueError, "史料附录"):
            hi.require_computable_phase(snapshot)
        records = {row["id"]: row for row in definition["archive_entries"] if row["id"] in identifiers}
        self.assertEqual({key: row["date"] for key, row in records.items()}, {
            "reunion-reg217-august": None,
            "reunion-reg1-sept18": "1936-09-18",
            "reunion-reg1-oct17": "1936-10-17",
        })
        frames = {row["archive_entry_id"]: index for index, row in enumerate(new["pack"]["events"])
                  if row.get("archive_entry_id") in identifiers}
        september = history_replay.preview_pinned(new, frames["reunion-reg1-sept18"])["replay"]
        october = history_replay.preview_pinned(new, frames["reunion-reg1-oct17"])["replay"]
        self.assertEqual([row["id"] for row in september["related_documents"]], ["reunion-reg1-oct17"])
        self.assertEqual([row["id"] for row in october["related_documents"]], ["reunion-reg1-sept18"])
        self.assertEqual([row["name"] for row in october["document_places"]], ["静宁"])

    def test_parent_review_uses_the_same_edition_archive_document(self):
        previous = hi.definition(BATTLE, "1.5.2")
        definition = hi.definition(BATTLE, "1.5.3")
        parent = "re.red.division73"
        source_id = "LM15_XH_ZHANG_YUANHE"
        earlier = historical_reviews.parent_source_reviews(previous)[parent]["supplementary_evidence"]
        current = historical_reviews.parent_source_reviews(definition)[parent]["supplementary_evidence"]
        self.assertEqual(len(current), 1)
        self.assertEqual(current[0]["source_id"], source_id)
        self.assertEqual(current[0]["archive_document_id"], "reunion-reg217-august")
        self.assertEqual(current[0]["url"], earlier[0]["url"])
        self.assertEqual(current[0]["title"], definition["sources"][source_id]["title"])
        self.assertTrue(earlier[0]["external"])
        self.assertIn("8月底", current[0]["scope"])
        row = next(row for row in queue.parent_coverage_review(
            definition, historical_reviews.read_parent_source_reviews()["LM15-reunion"]["1.5.3"])
                   if row["parent_id"] == parent)
        self.assertTrue(row["unlisted_membership_unknown"])
        self.assertEqual(row["registered_direct_children"], [])

    def test_parent_review_rejects_an_archive_reference_from_a_different_document(self):
        definition = hi.definition(BATTLE, "1.5.3")
        entry = historical_reviews.read_parent_source_reviews()["LM15-reunion"]["1.5.3"]
        corrupted = deepcopy(entry)
        ref = corrupted["parents"]["re.red.division73"]["archive_evidence"][0]
        ref["archive_document_id"] = "reunion-reg1-sept18"
        with self.assertRaisesRegex(ValueError, "同版文书"):
            historical_reviews.resolve_parent_source_reviews(definition, corrupted)

    def test_reunion_document_mentions_preserve_dates_names_and_detachment(self):
        previous = history_replay.pin(BATTLE, version="1.5.3")
        current = history_replay.pin(BATTLE, version="1.5.4")
        self.assertEqual(previous["pack"], current["pack"])
        self.assertEqual(previous["initial"]["definition"]["units"], current["initial"]["definition"]["units"])
        cursor = next(i for i, row in enumerate(current["pack"]["events"])
                      if row.get("archive_entry_id") == "reunion-reg1-oct17")
        old = history_replay.preview_pinned(previous, cursor)["replay"]
        self.assertNotIn("unit_mentions", old["document_places"][0])
        new = history_replay.preview_pinned(current, cursor)["replay"]
        place, = new["document_places"]
        self.assertEqual(place["name"], "静宁")
        mentions = {row["name"]: row for row in place["unit_mentions"]}
        self.assertEqual(mentions["红6军团"]["roster_unit_id"], "re.red.corps6")
        self.assertNotIn("roster_unit_id", mentions["红一军团第1师第1团"])
        self.assertTrue(all(row["sources"][0]["id"] == "JINGNING" for row in mentions.values()))
        self.assertFalse(new["event_binding_status"]["live_deployment"])
        self.assertEqual(new["event_binding_status"]["unit_binding"], "document_named")
        world = history_replay.frame_pinned(current, cursor)
        self.assertTrue(all(unit["lat"] is None for unit in world["red_units"]))
        self.assertEqual(history_replay.observation(world)["document_places"], [place])
        documents = history_replay.document_observation(world, {"query": "re.red.corps6"})
        self.assertEqual([row["id"] for row in documents["documents"]], ["reunion-reg1-oct17"])
        self.assertEqual(documents["documents"][0]["document_places"], [place])
        events = history_replay.event_observation(world, {"query": "re.red.corps6"})
        mentioned = next(row for row in events["events"] if row.get("archive_entry_id") == "reunion-reg1-oct17")
        self.assertEqual(mentioned["document_places"], [place])
        self.assertEqual(mentioned["units"], [])

    def test_reunion_document_mentions_reject_mismatched_identity_source_and_coordinates(self):
        definition = hi.definition(BATTLE, "1.5.4")
        for defect, message in (
            ({"roster_unit_id": "re.red.division1"}, "同版身份"),
            ({"source_ids": ["GUANGMANG"]}, "地点出处"),
            ({"lat": 1}, "文书单位记载字段"),
        ):
            with self.subTest(defect=defect):
                broken = deepcopy(definition)
                broken["archive_document_places"]["reunion-reg1-oct17"][0]["unit_mentions"][0].update(defect)
                with self.assertRaisesRegex(ValueError, message):
                    hi.validate_definition(broken)


if __name__ == "__main__":
    unittest.main(verbosity=2)
