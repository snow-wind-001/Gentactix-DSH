"""Long March data provenance, catalog, scope, anchors and rendering regressions.

Offline contract checks do not prove historical truth or live-model compliance.
"""
import copy
import csv
import io
import json
from pathlib import Path
import unittest

from gentactix import adjudication_lib as lib, anchors, prompts, rag
from gentactix.unit_types import modern_unit_instruction
from tools.render_long_march import render

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data/long_march"
SCENARIOS = json.loads((DATA / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
SOURCES = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))["sources"]


class LongMarchTests(unittest.TestCase):
    def test_red25_stage_repair_links_original_meeting_record_once(self):
        from gentactix import historical_initial, history_replay

        battle = next(row['name'] for row in SCENARIOS if row['id'] == 'LM09')
        prior = history_replay.pin(battle, version='1.6.1')
        repaired = history_replay.pin(battle, version='1.6.2')
        meeting = 'LM09-RED25-yongping-reunion-0916'
        evening = 'LM09-RED25-dushu-evening-breakout-1126'
        old_links = {event['event_key']: event['historical_binding']['phase_id']
                     for event in prior['pack']['events'] if event.get('historical_binding')}
        self.assertEqual({old_links[meeting], old_links[evening]}, {'dushu_first_contact'})

        events = repaired['pack']['events']
        self.assertEqual(len(events), len(prior['pack']['events']) - 1)
        by_id = {event['event_key']: cursor for cursor, event in enumerate(events) if event.get('event_key')}
        self.assertEqual(events[by_id[evening]]['historical_binding']['phase_id'], 'dushu_evening')
        meeting_frame = history_replay.preview_pinned(repaired, by_id[meeting])['replay']
        operation = meeting_frame['source_operation']
        self.assertEqual(operation['phase_id'], 'yongping_reunion')
        self.assertEqual(operation['date'], {'label': '1935-09-16', 'precision': 'day'})
        self.assertEqual({part['extent'] for part in operation['unit_scopes'].values()}, {'reference'})
        self.assertIsNone(operation['places'][0]['position'])
        original, = (event for event in prior['pack']['events'] if event.get('date') == '1935-09-16')
        self.assertEqual({k: v for k, v in meeting_frame['event'].items()
                          if k not in ('event_key', 'historical_binding')}, original)
        self.assertEqual([row['date'] for row in events if row.get('date', '').startswith('1935-09-1')],
                         ['1935-09-15', '1935-09-16', '1935-09-17', '1935-09-18'])
        self.assertEqual(repaired['initial']['definition']['units'], prior['initial']['definition']['units'])
        self.assertEqual(historical_initial.initial(battle)['historical_initial']['version'], '1.0.0')

        edited = copy.deepcopy(repaired)
        pack = edited['pack']
        pack['events'][by_id[meeting]]['event'] += '未核补写。'
        pack['dataset_hash'] = history_replay._digest({k: v for k, v in pack.items() if k != 'dataset_hash'})
        with self.assertRaisesRegex(ValueError, '阶段史料事件与原回放条目不一致'):
            history_replay.preview_pinned(edited, 0)

    def test_yongping_phase_links_follow_frozen_dates_without_advancing_replay(self):
        from gentactix import historical_initial, historical_operations, history_replay

        battle = next(row['name'] for row in SCENARIOS if row['id'] == 'LM09')
        before = history_replay.pin(battle, version='1.6.2')
        after = history_replay.pin(battle, version='1.6.3')
        cursors = {event.get('date'): cursor for cursor, event in enumerate(after['pack']['events'])}
        meeting, decision, celebration = (cursors[f'1935-09-{day}'] for day in (16, 17, 18))
        self.assertEqual(len(before['pack']['events']), len(after['pack']['events']))
        self.assertNotIn('related_phase_events', history_replay.preview_pinned(before, meeting)['replay'])
        self.assertEqual(before['pack']['events'][celebration], after['pack']['events'][celebration])
        self.assertNotIn('related_phase_events', history_replay.preview_pinned(after, celebration)['replay'])

        for origin, target, relation, phase in (
            (meeting, decision, 'later', 'yongping_organization'),
            (decision, meeting, 'earlier', 'yongping_reunion'),
        ):
            with self.subTest(relation=relation):
                view = history_replay.preview_pinned(after, origin)['replay']
                link, = view['related_phase_events']
                self.assertEqual((link['cursor'], link['phase']['relation'], link['phase']['id']),
                                 (target, relation, phase))
                self.assertEqual(link['date_label'], after['pack']['events'][target]['date_label'])
                self.assertEqual(link['sources'][0]['id'], 'LM_RED25_CHEN')
                self.assertIn('17日联席会议', link['sources'][0]['locator'])
        world = history_replay.frame_pinned(after, 0)
        saved = copy.deepcopy(world)
        query = history_replay.event_observation(world, {
            'query': 'LM09-RED25-yongping-organization-decision-0917',
        })
        event, = query['events']
        self.assertEqual(event['related_phase_events'][0]['cursor'], meeting)
        self.assertEqual(world, saved)
        opening = historical_initial.initial(battle, 'yongping_organization', version='1.6.3')
        self.assertIn('本阶段为史料附录', historical_initial.readiness(opening)['missing'])
        for force_scope in ('phase', 'campaign'):
            with self.assertRaisesRegex(ValueError, '本阶段为史料附录'):
                historical_operations.configuration_template(opening['historical_initial'], force_scope)

    def test_yongping_phase_links_reject_unsupported_and_reversed_records(self):
        from gentactix import historical_initial, history_replay

        battle = next(row['name'] for row in SCENARIOS if row['id'] == 'LM09')
        initial = history_replay.pin(battle, version='1.6.3')['initial']
        definition = initial['definition']
        link, = definition['archive_phase_links']
        earlier, later = link['earlier_event_id'], link['later_event_id']
        link['later_event_id'] = earlier
        with self.assertRaisesRegex(ValueError, '不同阶段'):
            historical_initial.validate_definition(definition)
        link['earlier_event_id'], link['later_event_id'] = later, earlier
        historical_initial.validate_definition(definition)
        with self.assertRaisesRegex(ValueError, '前后日期'):
            history_replay._author_pack(battle, initial)

    def test_versioned_meeting_and_reunion_records_keep_distinct_dates(self):
        from gentactix import history_replay

        by_scenario = {row['id']: row for row in SCENARIOS}

        def archival_rows(scenario, version):
            pack = history_replay.pin(by_scenario[scenario]['name'], version=version)['pack']
            return {row['date']: row for row in pack['events'] if 'date' in row}

        hou = archival_rows('LM02', '1.1.2')['1934-12-31至1935-01-01']
        self.assertEqual(hou['precision'], '时段')
        self.assertIn('报告', hou['event'])
        self.assertIn('报告条款', hou['source_locator']['LM_GZ_MEETINGS'])

        before = archival_rows('LM03', '1.1.0')
        revised = archival_rows('LM03', '1.2.0')
        self.assertNotIn('1935-02-08', before)
        self.assertIn('起草', revised['1935-01-15至1935-01-17']['event'])
        self.assertIn('成稿时间另存异议', revised['1935-01-15至1935-01-17']['event'])
        self.assertIn('再分工', revised['1935-02-05']['event'])
        decision = revised['1935-02-08']
        self.assertEqual(decision['precision'], '日')
        self.assertIn('通过', decision['event'])
        self.assertIn('大河滩', decision['source_locator']['LM_YN_ZHAXI'])

        before = archival_rows('LM09', '1.1.0')
        revised = archival_rows('LM09', '1.2.0')
        self.assertFalse(before['1934-11-16']['source_locator'])
        self.assertIn('何家冲', revised['1934-11-16']['source_locator']['S15'])
        self.assertNotIn('1935-09-17', before)
        self.assertNotIn('1935-09-18', before)
        for date, keyword in (('1935-09-15', '抵达'), ('1935-09-16', '会合'),
                              ('1935-09-17', '联席会议'), ('1935-09-18', '联欢大会')):
            with self.subTest(date=date):
                record = revised[date]
                self.assertIn(keyword, record['event'])
                self.assertEqual(record['precision'], '日')
                citations = history_replay.event_citations(record)
                cited = next(item for item in citations if item['id'] == 'LM_RED25_CHEN')
                self.assertIn('陈鹤桥', cited['publisher'])
                self.assertTrue(cited['locator'])
        self.assertIn('合记在15日', revised['1935-09-15']['event'])
        self.assertIn('人民政协报回顾', revised['1935-09-18']['event'])

    def test_maogong_replay_exposes_five_separate_archive_locators(self):
        from gentactix import history_replay

        battle = next(row["name"] for row in SCENARIOS if row["id"] == "LM06")
        pinned = history_replay.pin(battle, version="1.2.0")
        locations = {
            "1935-06-12": "六月段",
            "1935-06-18": "六月段",
            "1935-08-24至1935-08-26": "草地第一村",
            "1935-08-29": "巴西会议会址",
            "1935-09-02": "巴西会议会址",
        }
        rows = [event for event in pinned["pack"]["events"] if event.get("date") in locations]
        self.assertEqual(len(rows), len(locations))
        for event in rows:
            with self.subTest(date=event["date"]):
                self.assertIn(locations[event["date"]], history_replay.event_citations(event)[0]["locator"])
                self.assertNotIn("historical_binding", event)

    def test_all_editable_sources_have_provenance_and_explicit_unknowns(self):
        self.assertEqual(len(SCENARIOS), 15)
        self.assertEqual(len({s["id"] for s in SCENARIOS}), 15)
        aliases = []
        for s in SCENARIOS:
            with self.subTest(battle=s["name"]):
                aliases.extend(s["aliases"])
                self.assertTrue(s["name"].startswith("红军长征-"))
                self.assertTrue(s["uncertainties"])
                self.assertGreaterEqual(len(s["events"]), 4)
                for row in s["events"] + s["forces"] + s["figures"]:
                    self.assertTrue(row["sources"])
                    self.assertTrue(set(row["sources"]) <= set(s["sources"]))
                    self.assertTrue(set(row["sources"]) <= set(SOURCES))
                    self.assertIn(row["evidence_status"], {"published_account", "source_conflict", "teaching_window", "unverified"})
                for e in s["events"]:
                    self.assertIn(e["precision"], {"小时", "时段", "日", "日期范围"})
                    self.assertTrue(e["time_label"])
                for c in s["figures"]:
                    self.assertTrue(c["scope"] and c["note"])
                    self.assertTrue(c["value"] is None or c["value"] >= 0)
                    if c['value']==0:
                        self.assertEqual(s['id'],'LM02')
                        self.assertEqual(c['sources'],['S32'])
                        self.assertEqual(c['evidence_status'],'published_account')
                        self.assertTrue(c['source_locator'])
                        self.assertIn('中流前',c['scope'])
        self.assertEqual(len(aliases), len(set(aliases)))
        for source in SOURCES.values():
            self.assertTrue(source["url"].startswith(("https://", "http://")))
            self.assertTrue(source["publisher"] and source["evidence_type"])
            self.assertFalse(source["original_archive_examined"])

    def test_catalog_aliases_and_geometry_contract(self):
        names = lib.list_battles()
        for s in SCENARIOS:
            with self.subTest(battle=s["name"]):
                self.assertIn(s["name"], names)
                resolved = lib.resolve(battle=s["name"])
                self.assertFalse(resolved.errors)
                self.assertTrue(resolved.calibrated)
                self.assertEqual(resolved.validation_status, "teaching_estimate")
                self.assertIn("未经史实验证", resolved.summary_line())
                self.assertNotIn("已标定", resolved.summary_line())
                self.assertEqual(resolved.time_step_hint, s["time_step"])
                for alias in s["aliases"]:
                    self.assertEqual(lib.resolve("推演" + alias).name, s["name"])
                    self.assertNotIn(alias, names)

    def test_exports_are_current_and_keep_unknown_distinct_from_zero(self):
        for path, expected in render().items():
            self.assertEqual(path.read_bytes(), expected.encode("utf-8"), str(path))
        events = list(csv.DictReader(io.StringIO((DATA / "timeline.csv").read_text())))
        self.assertEqual(len(events), sum(len(s["events"]) for s in SCENARIOS))
        figures = list(csv.DictReader(io.StringIO((DATA / "figures.csv").read_text())))
        self.assertTrue(any(row["value"] == "null" for row in figures))
        for row in figures:
            if row['value']=='0':
                self.assertEqual(row['scenario_id'],'LM02')
                self.assertIn('中流前',row['scope'])
                self.assertIn('不是',row['note'])
                self.assertEqual(row['source_ids'],'S32')
        forces = list(csv.DictReader(io.StringIO((DATA / "forces.csv").read_text())))
        self.assertEqual(len(forces), sum(len(s["forces"]) for s in SCENARIOS))
        gaps = list(csv.DictReader(io.StringIO((DATA / "verification_gaps.csv").read_text())))
        self.assertEqual({g["scenario_id"] for g in gaps}, {s["id"] for s in SCENARIOS})

    def test_anchor_provenance_and_no_automatic_mixing_of_river_crossings(self):
        for s in SCENARIOS:
            nodes = anchors.collect_available_nodes("其他战役", battle=s["name"])
            self.assertTrue(nodes)
            expected = anchors.LONG_MARCH_ANCHORS["campaigns"][s["name"]]["points"]
            self.assertEqual(len(nodes), len(expected))
            for name, (lat, lng) in nodes.items():
                meta = anchors.node_metadata(name)
                self.assertIn("非战术阵地", meta["kind"])
                self.assertGreater(meta["uncertainty_km"], 0)
                self.assertTrue(set(meta["identity_sources"]) <= set(SOURCES))
                self.assertIn(str(meta["geoname_id"]), meta["source_url"])
                self.assertTrue(24 < lat < 39 and 98 < lng < 115)
        old = anchors.collect_available_nodes("1935年巧渡金沙江")
        new = anchors.collect_available_nodes("1936年抢渡金沙江")
        self.assertTrue(old and new)
        self.assertFalse(set(old) & set(new))
        before = copy.deepcopy(old)
        next(iter(old.values()))[0] = 0
        self.assertEqual(anchors.collect_available_nodes("1935年巧渡金沙江"), before)
        self.assertEqual(anchors.collect_available_nodes("红军长征"), {})

    def test_retrieval_is_scoped_before_ranking_in_both_series(self):
        for s in SCENARIOS:
            hits = rag.search("兵力 伤亡 指挥", battle=s["name"], top_k=8)
            self.assertTrue(hits)
            self.assertTrue(all(h["source"] == s["name"] + ".md" or
                                h["source"].startswith("红军长征/") for h in hits))
        selected = lib.resolve("上甘岭").name
        hits = rag.search("湘江战役 四渡赤水 兵力", battle=selected, top_k=10)
        self.assertTrue(hits)
        self.assertTrue(all(h["source"] == selected + ".md" or
                            h["source"].startswith("抗美援朝/") for h in hits))
        selected = lib.resolve("1936年抢渡金沙江").name
        hits = rag.search("1935年巧渡金沙江 皎平渡 37名船工", battle=selected, top_k=10)
        self.assertTrue(hits)
        self.assertTrue(all(h["source"] == selected + ".md" or
                            h["source"].startswith("红军长征/") for h in hits))

    def test_source_clock_and_casualty_scope_regressions(self):
        by_id = {s["id"]: s for s in SCENARIOS}
        wujiang = by_id["LM02"]
        eight = next(f for f in wujiang["figures"] if f["value"] == 8)
        self.assertIn("回龙场", eight["scope"])
        self.assertIn("不能", eight["note"])
        self.assertTrue(any(f["value"] is None and f["metric"] == "战斗伤亡合计"
                            for f in wujiang["figures"]))
        crossing = next(e for e in wujiang["events"] if e["date"] == "1935-01-03" and e["precision"] == "小时")
        self.assertIn("9时", crossing["time_label"])
        self.assertEqual(crossing["sources"], ["S05"])
        self.assertEqual(crossing["evidence_status"], "published_account")
        self.assertIn("1935.11.24", by_id["LM14"]["name"])
        self.assertEqual(by_id["LM11"]["name"], "红军长征-百丈关战役-1935.11")
        self.assertIn("异文", " ".join(by_id["LM11"]["uncertainties"]) + by_id["LM11"]["scope"])

    def test_wujiang_memoir_party_scope_and_approximate_clock_are_preserved(self):
        row=next(s for s in SCENARIOS if s['id']=='LM02')
        self.assertIn('S32',row['sources'])
        party=next(u for u in row['forces'] if u['unit']=='红4团第3连夜渡分队（回忆记述）')
        self.assertIn('5人',party['description'])
        self.assertIn('1挺',party['description'])
        self.assertIn('不是军委纵队',party['description'])
        clock=next(e for e in row['events'] if e['date']=='1935-01-02' and '约9时' in e['time_label'])
        self.assertEqual(clock['precision'],'时段')
        self.assertEqual(clock['sources'],['S32'])
        note=' '.join(row['uncertainties'])
        self.assertIn('毛正华',note);self.assertIn('毛振华',note)
        zero=next(f for f in row['figures'] if f['value']==0)
        self.assertIn('中流前',zero['scope']);self.assertIn('不是全战役',zero['note'])

    def test_init_keeps_complete_scope_forces_and_uncertainties(self):
        for s in SCENARIOS:
            with self.subTest(battle=s["name"]):
                hits = rag.search(s["name"], battle=s["name"], phase="init", top_k=8)
                before = copy.deepcopy(hits)
                passages = rag.select_passages(hits, 3200)
                required = [p for p in passages if p.get("required")]
                self.assertEqual({p["section"] for p in required}, {"时间与地点", "双方兵力与指挥", "争议与待考"})
                self.assertTrue(all(not p["excerpted"] for p in required))
                text, used = rag.build_briefing(hits, 3200)
                self.assertEqual(used, len(passages))
                self.assertLessEqual(len(text) - len(rag.BRIEFING_HEADER), 3200)
                self.assertNotIn("500……", text)
                self.assertEqual(hits, before)

    def test_dates_command_chain_and_old_baozuo_alias(self):
        by_id = {s["id"]: s for s in SCENARIOS}
        events = by_id["LM06"]["events"]
        for date, source in {
                "1935-06-26": "LM06_LIANGHEKOU_DATES", "1935-08-03": "LM06_SUMMER_PLAN_DATE",
                "1935-08-20": "S26", "1935-09-12": "S26"}.items():
            with self.subTest(date=date):
                entry, = [event for event in events if event["date"] == date]
                self.assertIn(source, entry["sources"])
                self.assertTrue(entry["source_locator"][source])
        tucheng = next(e for e in by_id["LM03"]["events"] if e["date"] == "1935-01-28")
        self.assertEqual(tucheng["sources"], ["S26"])
        old = "红军长征-包座战役-1935.08.29至1935.08.31"
        new = by_id["LM07"]["name"]
        self.assertNotIn(old, lib.list_battles())
        self.assertEqual(lib.resolve(battle=old).name, new)
        self.assertEqual(anchors.collect_available_nodes("", battle=old), anchors.collect_available_nodes("", battle=new))
        endings = [e for e in by_id["LM07"]["events"] if e.get("variant_group") == "baozuo_end"]
        self.assertEqual({e["date"] for e in endings}, {"1935-08-31", "1935-09-01"})
        self.assertTrue(all(e["evidence_status"] == "source_conflict" for e in endings))

    def test_era_guidance_does_not_change_unrelated_year_gates(self):
        for s in SCENARIOS:
            prompt = prompts.build_init_prompt(s["name"], {})
            self.assertIn("【红军长征兵种与资料边界】", prompt)
            self.assertIn("hp不等于人数", prompt)
        self.assertEqual(modern_unit_instruction("1935年独立欧洲想定"), "")
        self.assertEqual(modern_unit_instruction("长征运载火箭"), "")
        self.assertEqual(modern_unit_instruction("1951年中东独立想定"), "")
        self.assertIn("【近现代兵种", modern_unit_instruction("上甘岭战役"))

    def test_frozen_backend_includes_new_reference_data(self):
        script = (ROOT / "tools/build_linux.py").read_text()
        self.assertIn("'long_march_anchors.json'", script)


if __name__ == "__main__":
    unittest.main(verbosity=2)
