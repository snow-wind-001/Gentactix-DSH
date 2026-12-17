"""Regression checks for the sourced Cheqiao opening assault."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho


BATTLE = "抗日战争-车桥战役-1944.03.05至1944.03.06"
VERSION = "1.4.0"


class CheqiaoTacticalDetailTests(unittest.TestCase):
    def setUp(self):
        self.definition = hi.definition(BATTLE, VERSION)
        self.phase = next(p for p in self.definition["phases"] if p["id"] == "cheqiao_mar5")

    def test_departure_accounts_are_alternatives_with_versioned_phase_bindings(self):
        from gentactix import history_replay

        prior = history_replay.pin(BATTLE, version="1.4.2")
        latest = history_replay.pin(BATTLE, version="1.4.3")
        events = latest["pack"]["events"]
        self.assertEqual(len(events), len(prior["pack"]["events"]) + 1)
        dates = ("1944-03-06 · 晨", "1944-03-07")
        for index, phase in enumerate(("core_march5_6", "core_march5_7")):
            with self.subTest(phase=phase):
                cursor = next(i for i, event in enumerate(events) if event["date_label"] == dates[index])
                view = history_replay.preview_pinned(latest, cursor)["replay"]
                operation = view["source_operation"]
                side, = operation["date_variants"]
                self.assertEqual(operation["phase_id"], phase)
                self.assertEqual(side["label"], dates[1 - index])
                self.assertIn("不累计", operation["limitations"])
                self.assertEqual(operation["unit_scopes"]["ww2.jp.cheqiao_garrison"]["extent"], "reference")
                self.assertIsNone(operation["places"][0]["position"])
                self.assertFalse(view["event_binding_status"]["live_deployment"])
                before = hi.initial(BATTLE, phase, version="1.4.2")["historical_initial"]
                after = hi.initial(BATTLE, phase, version="1.4.3")["historical_initial"]
                self.assertEqual(ho.configuration_template(before), ho.configuration_template(after))
        old_morning = next(event for event in prior["pack"]["events"] if event["date_label"] == dates[0])
        new_morning = next(event for event in events if event["date_label"] == dates[0])
        self.assertEqual({k: v for k, v in new_morning.items()
                          if k not in ("event_key", "historical_binding")}, old_morning)
        self.assertEqual(events[-1], prior["pack"]["events"][-1])

    def test_opening_assault_separates_garrison_and_artillery(self):
        self.assertEqual([op["id"] for op in self.phase["operations"]],
                         ["AJ17-CHEQIAO-opening-assault-0305"])
        op = self.phase["operations"][0]
        self.assertEqual(set(op["unit_ids"]), {
            "ww2.cn.new4_regiment7", "ww2.cn.new4_artillery_battalion",
            "ww2.jp.cheqiao_garrison", "ww2.puppet.cheqiao_garrison",
        })
        self.assertEqual(set(op["unit_scopes"]), set(op["unit_ids"]))

    def test_partition_excludes_relief_and_later_battle_units(self):
        snapshot = hi.initial(BATTLE, "cheqiao_mar5", version=VERSION)["historical_initial"]
        self.assertEqual(set(ho.partition(snapshot)), {
            "ww2.cn.new4_regiment7", "ww2.cn.new4_artillery_battalion",
            "ww2.jp.cheqiao_garrison", "ww2.puppet.cheqiao_garrison",
        })
        self.assertNotIn("ww2.cn.regiment52", ho.partition(snapshot))
        self.assertNotIn("ww2.jp.huaian_relief", ho.partition(snapshot))

    def test_old_version_and_unknown_facts_remain_frozen(self):
        old = hi.definition(BATTLE, "1.3.0")
        self.assertFalse(any(phase.get("operations") for phase in old["phases"]))
        self.assertTrue(all(unit["facts"][field]["value"] is None
                            for unit in self.definition["units"]
                            for field in ("personnel", "equipment", "position")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
