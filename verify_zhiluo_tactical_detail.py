import unittest
from gentactix import historical_initial as hi, historical_operations as ho, history_replay as replay
BATTLE="红军长征-直罗镇战役-1935.11.20至1935.11.24"; VERSION="1.1.0"
class ZhiluoTacticalDetailTests(unittest.TestCase):
    def setUp(self): self.definition=hi.definition(BATTLE,VERSION); self.phase=next(p for p in self.definition["phases"] if p["id"]=="first_attack")
    def test_first_attack_separates_corps_and_division(self):
        op=self.phase["operations"][0]; self.assertEqual(op["id"],"LM14-ZHILUO-first-attack-1121"); self.assertEqual(set(op["unit_ids"]),{"lm.red.corps1","lm.red.corps15","lm.ne.army57","lm.ne.division109"}); self.assertEqual(op["unit_scopes"]["lm.ne.army57"]["extent"],"reference")
    def test_later_relief_units_remain_outside_phase(self):
        selected=set(ho.partition(hi.initial(BATTLE,"first_attack",version=VERSION)["historical_initial"])); self.assertTrue({"lm.red.corps1","lm.red.corps15","lm.ne.division109"}<=selected); self.assertNotIn("lm.ne.division106",selected); self.assertNotIn("lm.ne.division117",selected)
    def test_old_version_and_unknown_facts_remain_frozen(self):
        self.assertFalse(any(p.get("operations") for p in hi.definition(BATTLE,"1.0.0")["phases"])); self.assertTrue(all(u["facts"][f]["value"] is None for u in self.definition["units"] for f in ("personnel","equipment","position")))

    def test_archive_bindings_keep_initial_attack_and_distinguish_later_scopes(self):
        old = replay.pin(BATTLE, version="1.3.1")
        new = replay.pin(BATTLE, version="1.3.2")
        before = old["initial"]["definition"]
        after = new["initial"]["definition"]
        self.assertEqual(before["units"], after["units"])
        self.assertEqual(before["phases"][1], after["phases"][1])
        arrival, = after["phases"][0]["operations"]
        withdrawal, tuzhai = after["phases"][2]["operations"]
        self.assertEqual(arrival["unit_ids"], ["lm.ne.division109"])
        self.assertEqual(set(withdrawal["unit_ids"]), {"lm.ne.division106", "lm.ne.division111"})
        self.assertEqual(tuzhai["unit_scopes"]["lm.ne.division109"]["extent"], "elements")
        self.assertEqual(tuzhai["date"]["label"], "1935-11-23至1935-11-24 · 午夜至上午")
        self.assertTrue(all(op.get("replay_event_digest") for op in (arrival, withdrawal, tuzhai)))
        for original, current in zip(old["pack"]["events"], new["pack"]["events"], strict=True):
            self.assertEqual(original["date_label"], current["date_label"])
            self.assertEqual(original["event"], current["event"])
            self.assertEqual(original["sources"], current["sources"])

    def test_archival_stage_links_are_bidirectional_and_keep_the_source_pack(self):
        before = replay.pin(BATTLE, version="1.3.2")
        after = replay.pin(BATTLE, version="1.3.3")
        self.assertEqual(before["pack"], after["pack"])
        cursors = {event.get("event_key"): cursor for cursor, event in enumerate(after["pack"]["events"])}
        head = "LM14-ZHILUO-first-attack-1121"
        self.assertNotIn("related_phase_events", replay.preview_pinned(before, cursors[head])["replay"])
        record = replay.preview_pinned(after, cursors[head])["replay"]
        expected = {
            "LM14-ZHILUO-arrival-1120": ("earlier", "campaign_reference"),
            "LM14-ZHILUO-relief-1123": ("later", "relief_reference"),
            "LM14-ZHILUO-tuzhai-1123-24": ("later", "relief_reference"),
        }
        self.assertEqual({row["id"]: (row["phase"]["relation"], row["phase"]["id"])
                          for row in record["related_phase_events"]}, expected)
        for row in record["related_phase_events"]:
            self.assertEqual(row["cursor"], cursors[row["id"]])
            [reference] = row["sources"]
            self.assertEqual(reference["id"], "LM14_CAC")
            peer = replay.preview_pinned(after, row["cursor"])["replay"]
            [reverse] = peer["related_phase_events"]
            self.assertEqual(reverse["id"], head)

if __name__=="__main__": unittest.main(verbosity=2)
