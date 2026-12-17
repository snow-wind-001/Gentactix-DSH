"""Regression checks for the sourced Xuzhou campaign opening window."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-徐州会战总览-1938.01至1938.05"
VERSION = "1.3.0"


class XuzhouTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "taierzhuang_opening")

    def test_archival_opening_preserves_orders_and_peripheral_events_separately(self):
        from gentactix import history_replay

        previous = history_replay.pin(BATTLE, version="1.3.2")
        latest = history_replay.pin(BATTLE, version="1.3.3")
        events = latest["pack"]["events"]
        self.assertEqual(len(events), len(previous["pack"]["events"]) + 4)
        indexed = {row.get("event_key"): i for i, row in enumerate(events)}
        opening = history_replay.preview_pinned(latest, indexed["XZ-Group22-January-Transfer"])["replay"]
        self.assertEqual(opening["source_operation"]["date"]["precision"], "period")
        order = history_replay.preview_pinned(latest, indexed["XZ-Warzone5-Feb06-Orders"])["replay"]
        self.assertEqual({scope["extent"] for scope in order["source_operation"]["unit_scopes"].values()},
                         {"reference"})
        peripheral = history_replay.preview_pinned(latest, indexed["XZ-Lanling-Apr01"])["replay"]
        self.assertEqual(peripheral["source_operation"]["phase_id"], "taierzhuang")
        self.assertEqual(peripheral["source_operation"]["places"][0]["name"], "兰陵")
        self.assertFalse(peripheral["event_binding_status"]["live_deployment"])
        telegram, = (row for row in events if row.get("archive_entry_id") == "xz-mar31-31st-division-telegram")
        self.assertEqual(telegram["date"], "1938-03-31")
        self.assertIn("电报日期", telegram["event"])
        self.assertNotIn("historical_binding", telegram)
        before = hi.initial(BATTLE, "taierzhuang_opening", version="1.3.2")["historical_initial"]
        after = hi.initial(BATTLE, "taierzhuang_opening", version="1.3.3")["historical_initial"]
        self.assertEqual(ho.configuration_template(after), ho.configuration_template(before))

    def test_opening_operation_has_scoped_participants(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ04-XUZHOU-taierzhuang-opening-Mar24-28"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "ww2.cn.division31", "ww2.jp.division10", "ww2.jp.seya_detachment",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))
        self.assertEqual(op["unit_scopes"]["ww2.jp.division10"]["extent"], "reference")

    def test_partition_excludes_reference_parent_and_later_axis(self):
        snapshot = hi.initial(BATTLE, "taierzhuang_opening", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "ww2.cn.division31", "ww2.jp.seya_detachment",
        })
        self.assertNotIn("ww2.jp.division10", ho.partition(snapshot))
        self.assertNotIn("ww2.jp.sakamoto_detachment", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.2.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
