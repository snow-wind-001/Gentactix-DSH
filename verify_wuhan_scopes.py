"""Wuhan process scopes preserve unknown facts and cover every operation."""
import unittest

from gentactix import historical_initial as hi


BATTLE = "抗日战争-武汉会战-1938.06至1938.10"
VERSION = "1.5.0"


class WuhanScopeTests(unittest.TestCase):
    def test_june_archive_distinguishes_city_variants_and_keeps_northern_window(self):
        from gentactix import campaign_windows, history_replay

        older = history_replay.pin(BATTLE, version="1.6.0")
        newer = history_replay.pin(BATTLE, version="1.6.1")
        events = newer["pack"]["events"]
        added = {"WH-Anqing-June12-13", "WH-Madang-June22"}
        self.assertEqual([event for event in events if event.get("event_key") not in added],
                         older["pack"]["events"])
        cursor, = (i for i, event in enumerate(events) if event.get("event_key") == "WH-Anqing-June12-13")
        view = history_replay.preview_pinned(newer, cursor)["replay"]
        record = view["source_operation"]
        self.assertEqual(record["phase_id"], "campaign_opening")
        self.assertEqual(record["date"]["label"], "1938-06-12")
        self.assertEqual(record["date_variants"][0]["label"], "1938-06-13 · 夜")
        self.assertIn("机场", record["limitations"])
        self.assertEqual(record["unit_scopes"]["ww2.cn.warzone5"]["extent"], "reference")
        self.assertIsNone(record["places"][0]["position"])
        self.assertFalse(view["event_binding_status"]["live_deployment"])
        self.assertEqual(newer["initial"]["definition"]["units"], older["initial"]["definition"]["units"])

        old_window = campaign_windows.load("WH-northern-sep17-18", "1.5.0")
        new_window = campaign_windows.load("WH-northern-sep17-18", "1.6.0")
        unchanged_fields = lambda row: {key: val for key, val in row.items()
                                       if key not in ("version", "historical_initial")}
        self.assertEqual(unchanged_fields(new_window), unchanged_fields(old_window))
        self.assertEqual(new_window["historical_initial"]["definition_hash"], newer["initial"]["definition_hash"])

    def test_every_latest_operation_has_a_source_scope(self):
        definition = hi.definition(BATTLE, VERSION)
        operations = [op for phase in definition["phases"] for op in phase.get("operations", [])]
        self.assertEqual(len(operations), 22)
        units = {unit["id"]: unit for unit in definition["units"]}
        for operation in operations:
            self.assertEqual(set(operation["unit_scopes"]), set(operation["unit_ids"]))
            for unit_id, scope in operation["unit_scopes"].items():
                self.assertIn(scope["extent"], {"reference", "elements"})
                self.assertTrue(scope["scope"])
                self.assertTrue(scope["evidence"])
                self.assertIsNone(units[unit_id]["facts"]["personnel"]["value"])
                self.assertIsNone(units[unit_id]["facts"]["equipment"]["value"])
                self.assertIsNone(units[unit_id]["facts"]["position"]["value"])

    def test_contemporaneous_wuhan_records_keep_issuance_and_observation_scopes(self):
        from gentactix import campaign_windows, history_replay

        prior = history_replay.pin(BATTLE, version="1.6.1")
        archive = history_replay.pin(BATTLE, version="1.6.2")
        events = archive["pack"]["events"]
        record_ids = {"WH-chen-jiujiang-dispatch-Jul14", "WH-command-catalog-Sep24"}
        self.assertEqual([row for row in events if row.get("event_key") not in record_ids
                          and not row.get("archive_entry_id")], prior["pack"]["events"])
        self.assertEqual(prior["initial"]["definition"]["units"], archive["initial"]["definition"]["units"])

        for identity, day, subjects in (
            ("WH-chen-jiujiang-dispatch-Jul14", "1938-07-14", {"ww2.cn.warzone9"}),
            ("WH-command-catalog-Sep24", "1938-09-24", {"ww2.cn.warzone5", "ww2.cn.warzone9"}),
        ):
            cursor, = [i for i, row in enumerate(events) if row.get("event_key") == identity]
            view = history_replay.preview_pinned(archive, cursor)["replay"]
            operation = view["source_operation"]
            self.assertEqual((operation["phase_id"], operation["date"]["label"]), ("campaign_reference", day))
            self.assertEqual(set(operation["unit_ids"]), subjects)
            self.assertTrue(all(scope["extent"] == "reference" for scope in operation["unit_scopes"].values()))
            self.assertTrue(all(place["position"] is None for place in operation["places"]))

        civil_id = "wh-hankou-civil-report-oct25"
        cursor, = [i for i, row in enumerate(events) if row.get("archive_entry_id") == civil_id]
        civil = history_replay.preview_pinned(archive, cursor)["replay"]
        self.assertIn("上午10时发电", civil["event"]["event"])
        self.assertFalse(civil["event_binding_status"]["live_deployment"])
        self.assertEqual([place["name"] for place in civil["document_places"]], ["汉口"])
        related = {row["id"]: row for row in civil["related_documents"]}
        announcement = related["wh-withdrawal-announcement-report-oct25"]
        announced = history_replay.preview_pinned(archive, announcement["cursor"])["replay"]["event"]
        self.assertIn("下午2时发电", announced["event"])
        self.assertIn("当日上午宣布", announced["event"])
        self.assertIn("wh-office-transfer-notice-oct20", related)
        world = history_replay.frame_pinned(archive, cursor)
        figure, = history_replay.figure_observation(world, {"query": civil_id})["figures"]
        self.assertEqual((figure["archive_entry_id"], figure["value"], figure["qualifier"]),
                         (civil_id, 100, "约（人）"))
        self.assertEqual(figure["sources"][0]["id"], "WH_FRUS_326")
        self.assertEqual(prior["pack"]["figures"], archive["pack"]["figures"][:-1])

        def scope_fields(version):
            window = campaign_windows.load("WH-northern-sep17-18", version)
            return {key: value for key, value in window.items() if key not in ("version", "historical_initial")}

        self.assertEqual(scope_fields("1.6.0"), scope_fields("1.7.0"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
