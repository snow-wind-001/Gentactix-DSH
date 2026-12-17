"""Regression checks for the read-only historical completion queue."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gentactix import historical_initial, history_replay
from tools.qa import historical_completion_queue as queue
from tools.qa import history_process_audit


class UnitDocumentPlaceReviewTests(unittest.TestCase):
    def provenance(self, profile_id):
        record = next(row for row in historical_initial.catalog() if row['profile_id'] == profile_id)
        battle = record['battle']
        archive = history_replay.pin(battle, version=historical_initial.versions(battle)[-1]['version'])
        initial, pack = archive['initial'], archive['pack']
        frames, operations = {}, set()
        for number, event in enumerate(pack['events'], 1):
            if binding := event.get('historical_binding'):
                frames.setdefault(binding['phase_id'], []).append({
                    'operation_id': binding['operation_id'], 'entry_number': number})
                operations.add(binding['operation_id'])
        before = historical_initial.digest(archive)
        definition = initial['definition']
        gaps = history_process_audit.unit_fact_review_rows(definition, operations)
        phase_evidence = history_process_audit.phase_unit_evidence(definition, frames)
        result = queue.unit_fact_provenance(initial, pack, phase_evidence, gaps)
        self.assertEqual(historical_initial.digest(archive), before)
        return result

    def test_same_unit_across_baizhang_sources_keeps_different_place_labels_separate(self):
        rows = self.provenance('LM11-baizhang')
        compared = 0
        for row in rows.values():
            document, = row['documents']
            linked, = document['linked_events']
            self.assertEqual(document['place'], '百丈关及周边')
            self.assertEqual(linked['place_relation'], 'unit_context_only')
            self.assertEqual(linked['position_review_status'], 'context_only')
            self.assertEqual(linked['place_evidence'], [])
            self.assertFalse(linked['deployment_verified'])
            compared += 1
        self.assertGreater(compared, 0)

    def test_named_place_and_source_match_still_do_not_prove_deployment(self):
        rows = self.provenance('AJ07-wanjialing')
        document, = [doc for doc in rows['ww2.jp.division106']['documents']
                     if doc['archive_entry_id'] == 'wjl-saac-opening-overview']
        linked, = document['linked_events']
        self.assertEqual(linked['place_relation'], 'named_place_same_source')
        self.assertEqual(linked['position_review_status'], 'participant_scope_only')
        self.assertTrue(all(item['locator'] for item in linked['place_evidence']))
        self.assertTrue(linked['place_evidence'])
        self.assertFalse(linked['deployment_verified'])


class HistoricalCompletionQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = queue.build_queue()

    def test_latest_profiles_are_all_present_and_unverified(self):
        self.assertEqual(len(self.rows), 45)
        self.assertTrue(all(not row['coverage_complete'] for row in self.rows))

    def test_parent_source_only_matches_full_audit_rows(self):
        fast = queue.build_parent_source_queue()
        self.assertEqual(len(fast), len(self.rows))
        previous = {row['profile_id']: row for row in self.rows}
        for row in fast:
            with self.subTest(profile=row['profile_id']):
                self.assertEqual(row, {key: previous[row['profile_id']][key] for key in row})

    def test_figure_inventory_distinguishes_missing_values_from_missing_locators(self):
        def figure(value, references):
            return {'side': '甲方', 'metric': '登记人数', 'value': value, 'scope': '所列期间',
                    'qualifier': '', 'note': '只读史料', 'evidence_status': 'published_account',
                    'sources': [{'id': 'A'}, {'id': 'B'}], 'source_locator': references}

        frozen = [figure(None, {}), figure(0, {'A': '第一段'}), figure(100, {'A': '第一段', 'B': '第二段'})]
        editorial = [frozen[0], frozen[1], figure(100, {'A': '第一段', 'B': '第三段'})]
        result = queue.figure_inventory(frozen, editorial)
        self.assertEqual([row['origin'] for row in result],
                         ['both', 'both', 'frozen_only', 'editorial_only'])
        self.assertEqual([row['locator_status'] for row in result],
                         ['missing', 'partial', 'complete', 'complete'])
        self.assertIsNone(result[0]['value'])
        self.assertEqual(result[1]['value'], 0)
        self.assertEqual(result[1]['missing_source_ids'], ['B'])

    def test_all_45_profiles_include_frozen_number_inventory(self):
        for row in self.rows:
            self.assertRegex(row['frozen_source_hash'], r'^[a-f0-9]{64}$')
            self.assertIn('figure_inventory', row)
        rows = {row['profile_id']: row for row in self.rows}
        iron = rows['KW05-fifth']
        pinned = history_replay.pin(iron['battle'], version=iron['version'])['pack']
        self.assertEqual(iron['frozen_source_hash'], pinned['dataset_hash'])
        fields = ('archive_entry_id', 'metric', 'value', 'scope')

        def signature(figure):
            return tuple(figure.get(key) for key in fields)

        self.assertEqual(Counter(map(signature, iron['figure_inventory'])),
                         Counter(map(signature, pinned['figures'])))
        self.assertEqual({entry['metric']: entry['value'] for entry in iron['figure_inventory']
                          if entry['metric'] in ('民事救济与重建计划参与政府数', '最初一批捐助正式确认政府数',
                                                 '第561团第3营战史所记当面敌方毙伤')},
                         {'民事救济与重建计划参与政府数': 43, '最初一批捐助正式确认政府数': 12,
                          '第561团第3营战史所记当面敌方毙伤': 1300})
        self.assertTrue(all(entry['origin'] == 'both' and entry['locator_status'] == 'complete'
                            for entry in iron['figure_inventory']))
        self.assertGreater(iron['scoped_measurements'], 0)
        reunion = rows['LM15-reunion']['figure_inventory']
        self.assertTrue(any(row['value'] is None for row in reunion))
        self.assertTrue(any(row['value'] == 30000 and row['origin'] == 'both'
                            and row['locator_status'] == 'complete' for row in reunion))
        for profile, metric, value in (('LM09-red25', '出发兵力', 2980),
                                       ('LM13-jinsha1936', '渡江人数', 18000),
                                       ('KW02-second', '兴南海运撤离人数（约数）', 91000),
                                       ('KW09-summer1953', '要求遣返的战俘直接遣返期限', 60)):
            record, = [entry for entry in rows[profile]['figure_inventory'] if entry['metric'] == metric]
            self.assertEqual((record['origin'], record['value'], record['locator_status']),
                             ('both', value, 'complete'))

    def test_document_links_keep_original_numbers_matched_with_editorial_records(self):
        rows = {row['profile_id']: row for row in self.rows}
        for profile, document_id, count in (
            ('AJ07-wanjialing', 'wjl-guo-period-statistics', 4),
            ('LM01-xiangjiang', 'xj-oct8-reported-strength-table', 22),
            ('LM01-xiangjiang', 'xj-cumulative-loss-research-paper', 3),
            ('KW05-fifth', 'kw05-561-reported-casualties', 1),
            ('LM15-reunion', 'lm15-tongxin-reported-strength', 1),
            ('LM13-jinsha1936', 'lm13-shigu-crossing-total', 1),
        ):
            with self.subTest(profile=profile, document_id=document_id):
                inventory = rows[profile]['figure_inventory']
                linked = [figure for figure in inventory if figure['archive_entry_id'] == document_id]
                self.assertEqual(len(linked), count)
                for figure in linked:
                    self.assertEqual(figure['origin'], 'both')
                    self.assertEqual(figure['locator_status'], 'complete')
                    self.assertEqual([row for row in inventory
                                      if row['metric'] == figure['metric'] and row['scope'] == figure['scope']],
                                     [figure])

    def test_figure_comparison_does_not_strip_a_distinct_or_modified_record_identity(self):
        editorial = dict(side='甲方', metric='登记人数', value=50, qualifier='', scope='所列期间',
                         sources=[{'id': 'A'}], source_locator={'A': '表一'})
        linked = {**editorial, 'id': 'derived-id', 'archive_entry_id': 'doc'}
        bindings = {'derived-id': {'document_id': 'doc', 'figure_digest': history_replay._digest(editorial)}}
        self.assertEqual(queue.figure_inventory([linked], [editorial], bindings)[0]['origin'], 'both')
        for wrong in ({'value': 51}, {'id': 'another-record'}, {'archive_entry_id': 'different-doc'}):
            with self.subTest(wrong=wrong):
                rows = queue.figure_inventory([{**linked, **wrong}], [editorial], bindings)
                self.assertEqual([row['origin'] for row in rows], ['frozen_only', 'editorial_only'])

    def test_measurement_rich_profiles_are_first(self):
        self.assertEqual([row['profile_id'] for row in self.rows[:2]],
                         ['LM01-xiangjiang', 'KW05-fifth'])
        # Xiangjiang and Iron now have the largest scoped measurement sets.
        # Wanjialing remains measurement-rich, but its queue position follows
        # the current source-backed counts rather than a fixed battle priority.
        self.assertEqual([row['priority'] for row in self.rows[:2]], ['P1', 'P1'])
        self.assertGreater(self.rows[0]['scoped_measurements'], self.rows[1]['scoped_measurements'])

    def test_queue_does_not_promote_missing_facts(self):
        for row in self.rows:
            self.assertIn('人员事实缺载', row['blockers'])
            self.assertIn('装备事实缺载', row['blockers'])
            self.assertIn('部署事实不完整', row['blockers'])
            self.assertTrue('逐单位绑定' in row['next_step'] or '来源绑定' in row['next_step'])
            self.assertGreater(row['unit_fact_gap_count'], 0)
            self.assertLessEqual(row['source_bound_fact_gap_count'], row['unit_fact_gap_count'])
            self.assertEqual(sum(row['fact_gap_evidence_scope_counts'].values()), row['unit_fact_gap_count'])
            self.assertGreaterEqual(row['operation_scope_gap_count'], 0)
            self.assertEqual(row['fact_gap_counts']['personnel'], row['nodes'] - row['known_personnel'])
            self.assertEqual(row['fact_gap_counts']['equipment'], row['nodes'] - row['known_equipment'])
            self.assertEqual(row['fact_gap_counts']['position'], row['nodes'] - row['known_position'])
            self.assertEqual(row['unit_fact_provenance'].keys(), {unit['id'] for unit in row['unit_fact_gaps']})
            for unit in row['unit_fact_gaps']:
                provenance = row['unit_fact_provenance'][unit['id']]
                self.assertTrue(provenance['identity_evidence'])
                if unit['evidence_scope'] == 'no_event':
                    self.assertEqual(provenance['events'], [])

    def test_area_reference_does_not_close_unit_position_gap(self):
        ping = next(row for row in self.rows if row['profile_id'] == 'AJ03-pingxingguan')
        record = next(row for row in ping['unit_fact_gaps'] if row['id'] == 'ww2.cn.regiment686')
        self.assertEqual(record['position_evidence_kind'], 'deployment_area_reference')
        self.assertEqual(record['position_evidence_phase_id'], 'qiaogou')
        self.assertIn('position', record['missing'])
        self.assertEqual(ping['known_position'], 0)
        self.assertEqual(ping['position_area_reference_count'], 1)
        self.assertEqual(ping['fact_gap_counts']['position'], ping['nodes'])

    def test_queue_surfaces_parent_child_coverage_blockers(self):
        wanjialing = next(row for row in self.rows if row['profile_id'] == 'AJ07-wanjialing')
        xiangjiang = next(row for row in self.rows if row['profile_id'] == 'LM01-xiangjiang')
        self.assertGreater(wanjialing['coverage_partial_nodes'], 0)
        self.assertGreater(xiangjiang['coverage_unknown_nodes'], 0)
        self.assertTrue(any('下级覆盖仍有' in item for item in wanjialing['blockers']))
        self.assertIn('余部', wanjialing['next_step'])
        self.assertTrue(any(item['id'] == 'ww2.jp.division106'
                            for item in wanjialing['unit_fact_gaps']))
        division106 = next(item for item in wanjialing['unit_fact_gaps']
                           if item['id'] == 'ww2.jp.division106')
        self.assertEqual((division106['fact_priority'], division106['evidence_scope']), ('P1', 'participant'))
        division90 = next(item for item in wanjialing['unit_fact_gaps']
                          if item['id'] == 'ww2.cn.division90')
        self.assertEqual((division90['fact_priority'], division90['evidence_scope']), ('P1', 'participant'))
        self.assertTrue(any(ref['extent'] == 'elements' and ref['replay_bound']
                            for ref in division90['operation_refs']))
        self.assertEqual(wanjialing['operation_scope_gap_count'], 0)
        self.assertEqual(wanjialing['operation_scope_gaps'], [])
        self.assertGreater(wanjialing['hierarchy_overlap_candidate_count'], 0)
        self.assertTrue(any(item['disposition'] in {'requires_scope_or_exclusion', 'reference_declared'}
                            for item in wanjialing['hierarchy_overlap_candidates']))

    def test_gap_provenance_cites_the_pinned_event_and_keeps_document_mentions_separate(self):
        wanjialing = next(row for row in self.rows if row['profile_id'] == 'AJ07-wanjialing')
        gaps = {row['id']: row for row in wanjialing['unit_fact_gaps']}
        provenance = wanjialing['unit_fact_provenance']
        reserve = provenance['ww2.cn.division90']['events']
        archive = history_replay.pin(wanjialing['battle'], version=wanjialing['version'])
        operation_frames = archive['pack']['events']
        self.assertGreater(len(reserve), 1)
        for event in reserve:
            frame = operation_frames[event['entry_number'] - 1]
            self.assertEqual(frame['event_key'], event['operation_id'])
            self.assertEqual(frame['historical_binding']['phase_id'], event['phase_id'])
            self.assertEqual(frame['date_label'], event['replay_date_label'])
            self.assertTrue(event['evidence'])
            self.assertTrue(all(source['locator'] and source['url'] for source in event['evidence']))
        self.assertTrue(any(event['operation_kind'] == 'command' for event in reserve))
        documents = provenance['ww2.jp.division106']['documents']
        overview, = [entry for entry in documents if entry['archive_entry_id'] == 'wjl-saac-opening-overview']
        self.assertEqual(overview['place'], '万家岭')
        self.assertTrue(overview['place_scope'])
        linked, = overview['linked_events']
        self.assertEqual(linked['operation_id'], 'WJL-Sep-late-overview')
        self.assertEqual(linked['relation'], 'same_source')
        self.assertTrue(all(source['locator'] for source in linked['evidence']))
        self.assertEqual(operation_frames[overview['entry_number'] - 1]['archive_entry_id'], overview['archive_entry_id'])
        archived, = [event for event in provenance['ww2.jp.division106']['events']
                     if event['operation_id'] == 'WJL-Sep-late-overview']
        self.assertTrue(archived['phase_archive_only'])
        place, = archived['event_places']
        self.assertEqual(place['name'], '万家岭')
        self.assertFalse(place['coordinate_reference'])
        self.assertTrue(place['evidence'][0]['locator'])
        self.assertEqual(gaps['ww2.jp.division106']['evidence_scope'], 'participant')
        self.assertEqual(gaps['ww2.jp.division106']['missing'], ['personnel', 'equipment', 'position'])
        iron = next(row for row in self.rows if row['profile_id'] == 'KW05-fifth')
        self.assertFalse(any(document['archive_entry_id'] == 'kw05-iron-us-patrol-jun12'
                             for row in iron['unit_fact_provenance'].values() for document in row['documents']))

        with TemporaryDirectory() as temporary:
            output = Path(temporary) / 'historical-completion-queue.json'
            with (patch.object(queue, 'build_queue', return_value=[wanjialing]),
                  patch('sys.argv', ['historical_completion_queue.py', '--output', str(output)])):
                self.assertEqual(queue.main(), 0)
            with output.with_name('unit-fact-review.csv').open(encoding='utf-8-sig', newline='') as handle:
                rows = {row['unit_id']: row for row in csv.DictReader(handle)}
            self.assertEqual(rows.keys(), gaps.keys())
            self.assertEqual(json.loads(rows['ww2.jp.division106']['document_provenance']), documents)
            self.assertEqual(json.loads(rows['ww2.cn.division90']['event_provenance']), reserve)
            self.assertEqual(json.loads(rows['ww2.cn.army66']['measurement_provenance']),
                             provenance['ww2.cn.army66']['measurements'])
            self.assertEqual(rows['ww2.cn.division90']['frozen_source_hash'], archive['pack']['dataset_hash'])
            with output.with_name('parent-coverage-review.csv').open(encoding='utf-8-sig', newline='') as handle:
                complete = list(csv.DictReader(handle))
            with output.with_name('parent-source-followup.csv').open(encoding='utf-8-sig', newline='') as handle:
                followup = list(csv.DictReader(handle))
            self.assertEqual(followup, [row for row in complete
                                       if row['source_review_state'] in {'source_uncertain', 'unreviewed'}])
            self.assertEqual({row['parent_id'] for row in followup},
                             {'ww2.cn.army66', 'ww2.cn.army72', 'ww2.cn.army78', 'ww2.cn.division161'})
            self.assertTrue(all(row['initial_definition_hash'] == wanjialing['initial_definition_hash']
                                and row['frozen_source_hash'] == wanjialing['frozen_source_hash'] for row in followup))

    def test_local_roster_context_keeps_document_and_event_dates_distinct(self):
        baizhang = next(row for row in self.rows if row['profile_id'] == 'LM11-baizhang')
        for unit_id, provenance in baizhang['unit_fact_provenance'].items():
            with self.subTest(unit_id=unit_id):
                document, = provenance['documents']
                linked, = document['linked_events']
                self.assertEqual(document['archive_entry_id'], 'baizhang-november-regional-roster')
                self.assertTrue(document['date_label'].startswith('2025-12-01'))
                self.assertIn('1935-11-19至1935-11-21', linked['date_label'])
                matching_event, = (row for row in provenance['events'] if row['entry_number'] == linked['entry_number'])
                self.assertEqual(linked['operation_id'], matching_event['operation_id'])
                self.assertEqual(linked['phase_id'], matching_event['phase_id'])

    def test_missing_fact_export_preserves_scoped_measurements_without_allocating_totals(self):
        xiangjiang = next(row for row in self.rows if row['profile_id'] == 'LM01-xiangjiang')
        unit = 'lm.red.corps1'
        rows = xiangjiang['unit_fact_provenance'][unit]['measurements']
        existing = next(row for row in rows if row['measurement_id'] == 'XJ-M-oct8-corps1-existing')
        total = next(row for row in rows if row['measurement_id'] == 'XJ-M-oct8-total-reported_existing_strength')
        self.assertEqual(existing['unit_ids'], [unit])
        self.assertGreater(len(total['unit_ids']), 1)
        self.assertNotEqual(existing['quantity'], total['quantity'])
        self.assertEqual(existing['document']['archive_entry_id'], 'xj-oct8-reported-strength-table')
        self.assertEqual(existing['document'], total['document'])
        wanjialing = next(row for row in self.rows if row['profile_id'] == 'AJ07-wanjialing')
        archive = history_replay.pin(wanjialing['battle'], version=wanjialing['version'])
        documented = next(row for row in wanjialing['unit_fact_provenance']['ww2.cn.army66']['measurements']
                          if row['measurement_id'] == 'WJL-M-66-participants')
        document = documented['document']
        frame = archive['pack']['events'][document['entry_number'] - 1]
        self.assertEqual((frame['archive_entry_id'], frame['date_label']),
                         (document['archive_entry_id'], document['date_label']))
        self.assertTrue(all(row['evidence'] and row['population'] and row['limitations'] for row in rows))
        self.assertIn('personnel', next(row['missing'] for row in xiangjiang['unit_fact_gaps'] if row['id'] == unit))
        wujiang = next(row for row in self.rows if row['profile_id'] == 'LM02-wujiang')
        self.assertFalse(any(item['measurements'] for item in wujiang['unit_fact_provenance'].values()))

    def test_iron_parent_scopes_are_explicitly_resolved_in_latest_version(self):
        iron = next(row for row in self.rows if row['profile_id'] == 'KW05-fifth')
        self.assertEqual(iron['version'], historical_initial.versions(iron['battle'])[-1]['version'])
        self.assertGreater(iron['hierarchy_overlap_candidate_count'], 0)
        self.assertEqual(iron['hierarchy_overlap_unresolved_count'], 0)
        self.assertTrue(all(item['disposition'] == 'reference_declared'
                            for item in iron['hierarchy_overlap_candidates']))

    def test_parent_review_is_frozen_scoped_and_distinct_from_unit_fact_gaps(self):
        for row in self.rows:
            with self.subTest(profile=row['profile_id']):
                initial = historical_initial.initial(row['battle'], version=row['version'])['historical_initial']
                self.assertEqual(row['initial_definition_hash'], initial['definition_hash'])
                definition = initial['definition']
                units = {unit['id']: unit for unit in definition['units']}
                expected = [parent for parent in historical_initial.direct_children_coverage(units.values()).values()
                            if historical_initial.has_parent_coverage(parent)
                            and parent['unlisted_membership_unknown']]
                review = row['parent_coverage_review']
                self.assertEqual(row['parent_coverage_review_count'], len(expected))
                self.assertEqual([p['parent_id'] for p in review], [p['parent_id'] for p in expected])
                self.assertEqual('下级覆盖仍有部分/未知项' in row['blockers'], bool(expected))
                pinned = history_replay.pin(row['battle'], version=row['version'])
                world = history_replay.frame_pinned(pinned, 0)
                index = history_replay.parent_review_index(pinned, world['history_replay']['dataset_hash'])
                states = {record['parent_id']: record['source_review_state'] for record in review}
                self.assertEqual(states, index['review_state_by_parent'])
                for key, field in (
                    ('scope_reviewed', 'parent_source_scope_reviewed_count'),
                    ('source_uncertain', 'parent_source_uncertain_count'),
                    ('unreviewed', 'parent_source_unreviewed_count'),
                ):
                    self.assertEqual(row[field], list(states.values()).count(key))
                self.assertEqual(row['parent_coverage_source_review_count'],
                                 len(review) - row['parent_source_unreviewed_count'])
                for record, parent in zip(review, expected, strict=True):
                    self.assertTrue(record['unlisted_membership_unknown'])
                    self.assertEqual(record['coverage_scope'], parent['coverage_scope'])
                    self.assertEqual(record['registered_direct_child_count'],
                                     len(parent['registered_direct_children']))
                    self.assertEqual([{k: child[k] for k in ('id', 'name', 'echelon')}
                                      for child in record['registered_direct_children']],
                                     parent['registered_direct_children'])

                    def assert_citations(projected, original):
                        self.assertEqual([{k: v for k, v in citation.items() if k not in ('title', 'url')}
                                          for citation in projected], original)
                        for citation in projected:
                            source = definition['sources'][citation['source_id']]
                            self.assertEqual((citation['title'], citation['url']), (source['title'], source['url']))

                    assert_citations(record['coverage_sources'], parent['coverage_evidence'])
                    assert_citations(record['parent_identity_sources'], units[parent['parent_id']]['evidence'])
                    for child in record['registered_direct_children']:
                        assert_citations(child['identity_sources'], units[child['id']]['evidence'])
                    self.assertNotIn('personnel', record)
                    self.assertNotIn('equipment', record)

    def test_partial_parent_without_names_is_retained_but_an_unknown_leaf_is_not(self):
        record = {'id': 'parent', 'name': '上级', 'echelon': '机构', 'parent_id': None,
                  'evidence': [{'source_id': 'A', 'locator': '名录正文'}]}
        definition = {
            'units': [{**record, 'children_coverage': {'status': 'partial', 'scope': '仅说明有下属机构',
                                                     'evidence': record['evidence']}},
                      {**record, 'id': 'leaf', 'name': '独立条目',
                       'children_coverage': {'status': 'unknown', 'scope': '无下级记载',
                                             'evidence': record['evidence']}}],
            'sources': {'A': {'title': '名录', 'url': 'https://example.org/roster'}},
        }
        review, = queue.parent_coverage_review(definition)
        self.assertEqual(review['parent_id'], 'parent')
        self.assertEqual(review['review_status'], 'direct_list_missing')
        self.assertEqual(review['registered_direct_children'], [])
        self.assertTrue(review['unlisted_membership_unknown'])
        self.assertEqual(review['coverage_sources'][0]['locator'], '名录正文')

    def test_parent_source_findings_keep_all_seven_membership_questions_open(self):
        records = [parent for row in self.rows for parent in row['parent_coverage_review']
                   if parent['review_status'] == 'direct_list_missing']
        self.assertEqual(len(records), 7)
        for record in records:
            self.assertTrue(record['unlisted_membership_unknown'])
            self.assertEqual(record['registered_direct_children'], [])
            citation = record['source_scope_review']
            self.assertTrue(citation['finding'].strip())
            self.assertTrue(citation['locator'].strip())
            self.assertIn(citation['source_id'], {ref['source_id'] for ref in record['coverage_sources']})
            self.assertIn('另找', record['review_action'])

    def test_reviewed_partial_lists_keep_their_subordinate_gaps(self):
        expected = {
            'LM15-reunion': {
                're.red.front1': ('GUANGMANG', ['re.red.corps1', 're.red.corps15']),
                're.red.front4': ('GUANGMANG', ['re.red.army4', 're.red.army31']),
                're.red.corps1': ('PLA_LIUPAN', ['re.red.division1', 're.red.division2']),
                're.red.corps15': ('GUANGMANG', ['re.red.division73']),
                're.red.army4': ('GUANGMANG', ['re.red.army4.division10']),
            },
            'AJ07-wanjialing': {
                'ww2.cn.army66': ('WJL_GUO', ['ww2.cn.division159', 'ww2.cn.division160']),
                'ww2.cn.army74': ('WJL_GUO', ['ww2.cn.division51', 'ww2.cn.division58']),
            },
        }
        by_profile = {row['profile_id']: row['parent_coverage_review'] for row in self.rows}
        for profile, parents in expected.items():
            records = {parent['parent_id']: parent for parent in by_profile[profile]}
            for identity, (source, children) in parents.items():
                with self.subTest(profile=profile, identity=identity):
                    record = records[identity]
                    self.assertEqual(record['review_status'], 'scope_needs_review')
                    self.assertTrue(record['unlisted_membership_unknown'])
                    self.assertEqual([unit['id'] for unit in record['registered_direct_children']], children)
                    review = record['source_scope_review']
                    self.assertIsNotNone(review)
                    self.assertEqual(review['source_id'], source)
                    expected_action = '原件' if identity == 'ww2.cn.army66' else '另查'
                    self.assertIn(expected_action, record['review_action'])

    def test_parent_source_review_is_bound_to_edition_and_the_declared_coverage_source(self):
        battle = '红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12'
        definition = historical_initial.definition(battle, '1.4.2')
        identity = 'mg.red.right_column'
        note = {'source_id': 'PLAN', 'locator': '计划正文', 'finding': '只见临时编组记载。'}
        record = {'initial_definition_hash': historical_initial.digest(definition), 'parents': {identity: note}}
        review = next(parent for parent in queue.parent_coverage_review(definition, record)
                      if parent['parent_id'] == identity)
        self.assertEqual(review['source_scope_review']['url'], definition['sources']['PLAN']['url'])
        with self.assertRaisesRegex(ValueError, '初态摘要'):
            queue.parent_coverage_review(definition, {**record, 'initial_definition_hash': 'f' * 64})
        another_source = next(s for s in definition['sources'] if s != 'PLAN')
        with self.assertRaisesRegex(ValueError, '同版覆盖出处'):
            queue.parent_coverage_review(definition, {
                **record, 'parents': {identity: {**note, 'source_id': another_source}}})
        with self.assertRaisesRegex(ValueError, '未列入'):
            queue.parent_coverage_review(definition, {**record, 'parents': {'absent-parent': note}})


class ParentSourceQueueClassificationTests(unittest.TestCase):
    def test_latest_and_previous_edition_distinguish_review_from_direct_coverage(self):
        profile = 'LM09-red25'
        parent = 'r25.red.corps15'
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == profile)
        registry = queue.read_parent_source_reviews()[profile]
        for version, status in (('1.6.6', 'unreviewed'), ('1.6.7', 'scope_reviewed')):
            with self.subTest(version=version):
                definition = historical_initial.definition(battle, version)
                rows = queue.parent_coverage_review(definition, registry.get(version))
                result = next(row for row in rows if row['parent_id'] == parent)
                self.assertEqual(result['source_review_state'], status)
                self.assertEqual(result['review_status'], 'scope_needs_review')
                self.assertEqual(result['coverage_status'], 'partial')
                self.assertTrue(result['unlisted_membership_unknown'])


class WuhanParentSourceReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.battle = next(row['battle'] for row in historical_initial.catalog()
                          if row['profile_id'] == 'AJ06-wuhan')
        cls.definition = historical_initial.definition(cls.battle, '1.6.4')

    def test_wuhan_review_covers_the_two_read_sources_in_one_edition(self):
        from gentactix import historical_reviews

        notes = historical_reviews.parent_source_reviews(self.definition)
        sources = {'WH_OOB9', 'WH_ARCHIVE'}
        coverage = historical_initial.direct_children_coverage(self.definition['units'])
        expected = {unit['parent_id'] for unit in coverage.values()
                    if historical_initial.has_parent_coverage(unit)
                    and unit['unlisted_membership_unknown']
                    and any(ref['source_id'] in sources for ref in unit['coverage_evidence'])}
        self.assertEqual(len(expected), 47)
        self.assertEqual({identity for identity, note in notes.items() if note['source_id'] in sources}, expected)
        self.assertIn('排版', notes['ww2.cn.corps29']['finding'])
        self.assertIn('开列', notes['ww2.jp.army2']['finding'])
        self.assertEqual(historical_reviews.parent_source_reviews(
            historical_initial.definition(self.battle, '1.6.3')), {})

    def test_parent_review_supplement_is_scoped_to_the_pinned_roster(self):
        from gentactix import historical_reviews

        identity = 'ww2.jp.division10'
        supplement = {'source_id': 'WH_ZX_DABIE8', 'locator': '印刷第42页', 'scope': '所列支队记载'}
        note = {'source_id': 'WH_WUXI', 'locator': '北线概要', 'finding': '原引文没有列出该支队。'}

        def resolve(references):
            entry = {'initial_definition_hash': historical_initial.digest(self.definition),
                     'parents': {identity: {**note, 'supplementary_evidence': references}}}
            return historical_reviews.resolve_parent_source_reviews(self.definition, entry)

        resolved = resolve([supplement])[identity]
        actual, = resolved['supplementary_evidence']
        self.assertEqual({key:actual[key] for key in supplement}, supplement)
        self.assertEqual(actual['url'], self.definition['sources']['WH_ZX_DABIE8']['url'])
        for bad in ([], [supplement, supplement], [{**supplement, 'source_id': 'WH_ARCHIVE'}],
                    [{**supplement, 'source_id': 'WH_WUXI'}], [{**supplement, 'locator': ''}],
                    [{**supplement, 'url': 'https://example.com'}]):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, '补充出处'):
                resolve(bad)

    def test_wuhan_review_accounts_for_all_registered_open_parents(self):
        records = queue.parent_coverage_review(
            self.definition, queue.read_parent_source_reviews()['AJ06-wuhan']['1.6.4'])
        self.assertEqual(len(records), 53)
        self.assertTrue(all(row['unlisted_membership_unknown'] and row['source_scope_review']
                            for row in records))
        by_id = {row['parent_id']: row['source_scope_review'] for row in records}
        sources = by_id['ww2.jp.division10']
        self.assertEqual(sources['source_id'], 'WH_WUXI')
        supplement, = sources['supplementary_evidence']
        self.assertEqual(supplement['source_id'], 'WH_ZX_DABIE8')
        self.assertIn('第39页', supplement['locator'])
        self.assertEqual(by_id['ww2.cn.army71']['source_id'], 'WH_ZX_DABIE7')
        self.assertIn('第34页', by_id['ww2.cn.army71']['locator'])


class KoreanFirstParentSourceReviewTests(unittest.TestCase):
    def test_first_campaign_reviews_preserve_the_pinned_roster_scope(self):
        from gentactix import historical_reviews

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'KW01-first')
        definition = historical_initial.definition(battle, '1.2.4')
        notes = historical_reviews.parent_source_reviews(definition)
        coverage = historical_initial.direct_children_coverage(definition['units'])
        expected = {unit['parent_id'] for unit in coverage.values()
                    if historical_initial.has_parent_coverage(unit) and unit['unlisted_membership_unknown']}
        self.assertEqual(len(expected), 20)
        self.assertEqual(notes.keys(), expected)
        self.assertIn('战斗序列表', notes['kw.us.army8']['locator'])
        self.assertIn('10月31日', notes['kw.us.army8']['finding'])
        self.assertIn('预备队', notes['kw.us.corps1']['finding'])
        self.assertEqual({row['source_id'] for row in
                          notes['kw.us.cavalry_division1']['supplementary_evidence']},
                         {'KW1_DPAA_ARTY99', 'KW1_DPAA_TANK70'})
        self.assertEqual(historical_reviews.parent_source_reviews(
            historical_initial.definition(battle, '1.2.3')), {})


class WanjialingParentSourceReviewTests(unittest.TestCase):
    def test_uncertain_numbering_remains_visible_after_review(self):
        from gentactix import historical_reviews

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ07-wanjialing')
        definition = historical_initial.definition(battle, '2.3.3')
        notes = historical_reviews.parent_source_reviews(definition)
        edition = queue.read_parent_source_reviews()['AJ07-wanjialing']['2.3.3']
        records = queue.parent_coverage_review(definition, edition)
        self.assertEqual(len(notes), len(records))
        self.assertEqual({key for key, note in notes.items() if note.get('source_uncertain')},
                         {'ww2.cn.division161', 'ww2.cn.army66', 'ww2.cn.army72', 'ww2.cn.army78'})
        identity = 'ww2.cn.division161'
        record = next(row for row in records if row['parent_id'] == identity)
        self.assertTrue(record['source_scope_review']['source_uncertain'])
        self.assertIn('原件', record['review_action'])
        self.assertTrue(record['unlisted_membership_unknown'])
        self.assertEqual([u['id'] for u in record['registered_direct_children']],
                         ['ww2.cn.division161.wjl_part'])
        broken = {**notes[identity], 'source_uncertain': 'yes'}
        broken = {key:broken[key] for key in ('source_id', 'locator', 'finding', 'source_uncertain')}
        with self.assertRaisesRegex(ValueError, '待核标记'):
            historical_reviews.resolve_parent_source_reviews(definition, {
                **edition, 'parents': {identity:broken}})


class XiangjiangParentSourceReviewTests(unittest.TestCase):
    def test_review_keeps_provenance_and_temporary_grouping_distinct(self):
        from gentactix import historical_reviews

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'LM01-xiangjiang')
        definition = historical_initial.definition(battle, '1.7.2')
        notes = historical_reviews.parent_source_reviews(definition)
        coverage = historical_initial.direct_children_coverage(definition['units'])
        expected = {unit['parent_id'] for unit in coverage.values()
                    if historical_initial.has_parent_coverage(unit) and unit['unlisted_membership_unknown']}
        self.assertEqual(len(expected), 11)
        self.assertEqual(notes.keys(), expected)
        self.assertTrue(notes['lm.red.cmc']['source_uncertain'])
        self.assertIn('县志', notes['lm.red.division4']['locator'])
        self.assertIn('第十三团', notes['lm.red.division5']['finding'])
        self.assertEqual(notes['lm.red.division34']['source_id'], 'XJ_RED34_2022')
        self.assertEqual(historical_reviews.parent_source_reviews(
            historical_initial.definition(battle, '1.7.1')), {})


class JizhongParentSourceReviewTests(unittest.TestCase):
    def test_review_keeps_affiliation_and_same_numbered_units_distinct(self):
        from gentactix import historical_reviews

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ15-jizhong')
        definition = historical_initial.definition(battle, '1.1.2')
        reviews = historical_reviews.read_parent_source_reviews().get('AJ15-jizhong', {}).get('1.1.2')
        records = queue.parent_coverage_review(definition, reviews)
        self.assertEqual(len(records), 10)
        self.assertTrue(all(row['source_scope_review'] for row in records))
        rows = {row['parent_id']: row for row in records}
        ninth = rows['ww2.cn.jizhong.area9']
        self.assertIn('第34团', ninth['source_scope_review']['finding'])
        self.assertIn('第34地区队', ninth['source_scope_review']['finding'])
        self.assertTrue({'ww2.cn.jizhong.area9.reg34', 'ww2.cn.jizhong.area9.district34'} <=
                        {child['id'] for child in ninth['registered_direct_children']})
        attachment = rows['ww2.jp.division26']
        self.assertTrue(attachment['source_scope_review']['source_uncertain'])
        self.assertIn('配属', attachment['source_scope_review']['finding'])
        self.assertIn('原件', attachment['review_action'])
        self.assertTrue(attachment['unlisted_membership_unknown'])
        self.assertEqual(historical_reviews.parent_source_reviews(
            historical_initial.definition(battle, '1.1.1')), {})


class PingxingguanParentSourceReviewTests(unittest.TestCase):
    def test_review_preserves_the_scope_and_two_source_accounts(self):
        from gentactix import historical_reviews

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ03-pingxingguan')
        definition = historical_initial.definition(battle, '1.1.2')
        notes = historical_reviews.parent_source_reviews(definition)
        self.assertEqual(len(notes), 7)
        self.assertIn('预备', notes['ww2.cn.brigade344']['finding'])
        parent = notes['ww2.jp.north_china']
        self.assertTrue(parent['source_uncertain'])
        self.assertEqual(parent['source_id'], 'PXG_JAPAN')
        supplement, = parent['supplementary_evidence']
        self.assertEqual(supplement['source_id'], 'PXG_DEPLOY')
        self.assertIn('战役概述', supplement['scope'])
        self.assertEqual(historical_reviews.parent_source_reviews(
            historical_initial.definition(battle, '1.1.1')), {})


class DatedFormationSourceReviewTests(unittest.TestCase):
    def test_review_does_not_treat_support_as_a_complete_roster(self):
        from gentactix import historical_reviews

        battles = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        cases = (
            ('KW02-second', '1.2.4', '1.2.3', 6, 'kw.us.division7', '战斗队', 'KW2_DPAA'),
            ('LM07-baozuo', '1.3.1', '1.3.0', 6, 'lm.red.army30', '番号', 'BZ_PLA2025'),
            ('KW05-fifth', '2.3.3', '2.3.2', 5, 'kw.cn.corps63', '预备队', 'KW5_IRON_CN'),
        )
        for profile, version, previous, count, identity, wording, supplement in cases:
            with self.subTest(profile=profile):
                definition = historical_initial.definition(battles[profile], version)
                registry = historical_reviews.read_parent_source_reviews()
                rows = queue.parent_coverage_review(definition, registry.get(profile, {}).get(version))
                self.assertEqual(len(rows), count)
                self.assertTrue(all(row['source_scope_review'] and row['unlisted_membership_unknown']
                                    for row in rows))
                note = next(row['source_scope_review'] for row in rows if row['parent_id'] == identity)
                self.assertIn(wording, note['finding'])
                self.assertEqual([entry['source_id'] for entry in note['supplementary_evidence']],
                                 [supplement])
                self.assertEqual(historical_reviews.parent_source_reviews(
                    historical_initial.definition(battles[profile], previous)), {})


class LongMarchParentScopeReviewTests(unittest.TestCase):
    def test_dated_assignments_and_conflicting_accounts_remain_partial(self):
        from gentactix import historical_reviews

        battles = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        registry = historical_reviews.read_parent_source_reviews()
        cases = (
            ('LM06-maogong', '1.4.2', 3, 'mg.red.front4', '编组计划'),
            ('LM13-jinsha1936', '1.5.1', 3, 'lm.red.corps2', '第15团第7连'),
            ('LM10-jialing', '1.3.2', 5, 'jl.red.div88', '第268团'),
            ('LM04-jinsha1935', '1.3.2', 1, 'lm.red.cmc', '渡江指挥部'),
            ('LM02-wujiang', '1.1.4', 1, 'lm.blue.jiangfang', '回忆'),
            ('LM14-zhiluo', '1.3.3', 2, 'lm.ne.army57', '第117师'),
        )
        for profile, version, count, identity, wording in cases:
            with self.subTest(profile=profile):
                definition = historical_initial.definition(battles[profile], version)
                records = queue.parent_coverage_review(definition, registry.get(profile, {}).get(version))
                self.assertEqual(len(records), count)
                self.assertTrue(all(row['source_scope_review'] and row['unlisted_membership_unknown']
                                    for row in records))
                row = next(row for row in records if row['parent_id'] == identity)
                note = row['source_scope_review']
                self.assertIn(wording, note['finding'])
                if profile == 'LM10-jialing':
                    self.assertTrue(note['source_uncertain'])
                    self.assertEqual([entry['source_id'] for entry in note['supplementary_evidence']],
                                     ['JL_PEOPLE2016', 'JL_MOD_NANCHONG'])
                    correction = note['supplementary_evidence'][1]
                    self.assertTrue(correction['external'])
                    self.assertIn('第268团', correction['scope'])
                    self.assertEqual(row['registered_direct_child_count'], 2)

    def test_external_comparative_source_rejects_replacing_an_archived_source(self):
        from copy import deepcopy
        from gentactix import historical_reviews

        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'LM10-jialing')
        definition = historical_initial.definition(battle, '1.3.2')
        edition = historical_reviews.read_parent_source_reviews()['LM10-jialing']['1.3.2']
        defects = ({'id': 'JL_PEOPLE2016'}, {'url': 'javascript:alert(1)'}, {'scope': ''})
        for defect in defects:
            with self.subTest(defect=defect):
                invalid = deepcopy(edition)
                invalid['parents']['jl.red.div88']['external_evidence'][0].update(defect)
                with self.assertRaisesRegex(ValueError, '史料复核补充出处'):
                    historical_reviews.resolve_parent_source_reviews(definition, invalid)


class AntiJapaneseWarParentScopeReviewTests(unittest.TestCase):
    def test_reported_task_units_do_not_complete_a_parent_roster(self):
        from gentactix import historical_reviews

        battles = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        registry = historical_reviews.read_parent_source_reviews()
        for profile, version, parent, marker in (
            ('AJ17-cheqiao', '1.4.3', 'ww2.cn.new4_division1', '临时纵队'),
            ('AJ04-xuzhou', '1.3.3', 'ww2.jp.division5', '4月1日'),
            ('AJ05-taierzhuang', '1.1.2', 'ww2.jp.division5', '4月1日'),
            ('AJ18-xiangxi', '1.1.6', 'ww2.cn.corps74', '暂编第6师'),
        ):
            with self.subTest(profile=profile):
                definition = historical_initial.definition(battles[profile], version)
                rows = queue.parent_coverage_review(definition, registry.get(profile, {}).get(version))
                self.assertTrue(all(row['source_scope_review'] and row['unlisted_membership_unknown']
                                    for row in rows))
                row = next(row for row in rows if row['parent_id'] == parent)
                note = row['source_scope_review']
                self.assertIn(marker, note['finding'])
                if profile in {'AJ04-xuzhou', 'AJ05-taierzhuang'}:
                    reference = next(e for e in note['supplementary_evidence'] if e.get('external'))
                    self.assertEqual(reference['source_id'], 'JACAR_C11111465700')


class KoreanWarParentScopeClosureTests(unittest.TestCase):
    def test_replacement_and_temporary_assignments_remain_scoped_to_their_sources(self):
        from gentactix import historical_reviews

        battles = {row['profile_id']: row['battle'] for row in historical_initial.catalog()}
        cases = (
            ('KW08-sangganling', '1.2.3', 'kw.us.regiment31', '10月15日', None),
            ('KW09-summer1953', '1.4.6', 'kw.cn.regiment607', '临时配属', None),
            ('KW06-autumn1951', '1.2.3', 'kw.uk.commonwealth_brigade28', '支援', None),
            ('KW07-counter1952', '1.2.4', 'kw.us.division3', '第65步兵团', 'KW7_CMH_KELLY'),
            ('KW03-third', '1.2.4', 'kw.cn.corps40', '第119师', None),
            ('KW04-fourth', '1.2.3', 'kw.us.division2', '1950', 'KW4_US_GO49'),
        )
        for profile, version, parent, marker, external in cases:
            with self.subTest(profile=profile):
                definition = historical_initial.definition(battles[profile], version)
                notes = historical_reviews.parent_source_reviews(definition)
                self.assertTrue(notes)
                self.assertIn(marker, notes[parent]['finding'])
                if external:
                    references = [row['source_id'] for row in notes[parent]['supplementary_evidence']
                                  if row.get('external')]
                    self.assertIn(external, references)


class ParentSourceOnlyQueueTests(unittest.TestCase):
    def test_source_only_exports_latest_rows_without_running_other_audits(self):
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / 'parent-source-review.json'
            with (patch.object(queue, 'build_queue', side_effect=AssertionError('full audit invoked')),
                  patch.object(history_replay, 'dataset', side_effect=AssertionError('editorial fallback')),
                  patch('sys.argv', ['historical_completion_queue.py', '--parent-source-only',
                                     '--output', str(output)])):
                self.assertEqual(queue.main(), 0)
            self.assertEqual({p.name for p in output.parent.iterdir()}, {
                output.name, 'parent-coverage-review.csv', 'parent-source-followup.csv'})
            report = json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(report['format'], 'historical-parent-source-queue-1')
            rows = report['rows']
            self.assertEqual(len(rows), len({row['profile_id'] for row in rows}))
            self.assertEqual(len(rows), sum(row['status'] == 'profiled' for row in historical_initial.catalog()))
            for row in rows:
                self.assertEqual(row['version'], historical_initial.versions(row['battle'])[-1]['version'])
            counts = report['source_review_counts']
            self.assertEqual(sum(counts.values()), sum(len(row['parent_coverage_review']) for row in rows))
            with output.with_name('parent-source-followup.csv').open(encoding='utf-8-sig', newline='') as handle:
                followup = list(csv.DictReader(handle))
            self.assertEqual(len(followup), counts['source_uncertain'] + counts['unreviewed'])
            self.assertTrue(all(row['source_review_state'] in {'source_uncertain', 'unreviewed'}
                                for row in followup))

    def test_unsealed_or_malformed_latest_never_falls_back_to_old_version(self):
        record = next(row for row in historical_initial.catalog() if row['profile_id'] == 'AJ15-jizhong')
        older = historical_initial.definition(record['battle'], '1.1.3')
        registered_latest = re.escape(historical_initial.versions(record['battle'])[-1]['version'])
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / record['profile_id']
            folder.mkdir()
            (folder / '1.1.3.json').write_text(json.dumps(older), encoding='utf-8')
            latest = folder / '99.0.0.json'
            latest.write_text(json.dumps({**older, 'version': '99.0.0'}), encoding='utf-8')
            output = root / 'audit' / 'review.json'
            with (patch.object(historical_initial, 'catalog', return_value=[record]),
                  patch.object(historical_initial, 'DATA_ROOT', root),
                  patch('sys.argv', ['historical_completion_queue.py', '--parent-source-only',
                                     '--output', str(output)])):
                with self.assertRaisesRegex(ValueError, r'AJ15-jizhong/99\.0\.0.*缺少封存'):
                    queue.main()
                self.assertFalse(output.parent.exists())
                latest.write_text('{', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, r'AJ15-jizhong/99\.0\.0.*不可读'):
                    queue.main()
                self.assertFalse(output.parent.exists())
                latest.unlink()
                with self.assertRaisesRegex(ValueError, rf'AJ15-jizhong/{registered_latest}.*不可读'):
                    queue.main()
                self.assertFalse(output.parent.exists())

    def test_source_only_does_not_export_a_missing_or_corrupt_sealed_pack(self):
        record = next(row for row in historical_initial.catalog() if row['profile_id'] == 'AJ15-jizhong')
        profile = record['profile_id']
        registry = history_replay._read_frozen_registry()
        latest = historical_initial.versions(record['battle'])[-1]['version']
        pack_hash = registry['profiles'][profile][latest]['pack_hash']
        pack = history_replay._read_sealed_pack(pack_hash)
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'index.json').write_text(json.dumps(registry), encoding='utf-8')
            with (patch.object(historical_initial, 'catalog', return_value=[record]),
                  patch.object(history_replay, 'FROZEN_SOURCE_DIR', root)):
                with self.assertRaisesRegex(ValueError, rf'{profile}/{latest}.*封存包缺失'):
                    queue.build_parent_source_queue()
                pack['battle'] += '（被篡改）'
                (root / f'{pack_hash}.json').write_text(json.dumps(pack), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, rf'{profile}/{latest}.*摘要'):
                    queue.build_parent_source_queue()

    def test_latest_review_rejects_a_different_sealed_edition_digest(self):
        from gentactix import historical_reviews

        record = next(row for row in historical_initial.catalog() if row['profile_id'] == 'AJ15-jizhong')
        profile = record['profile_id']
        current = historical_initial.versions(record['battle'])[-1]['version']
        previous_review = historical_reviews.read_parent_source_reviews()[profile]['1.1.3']
        with (patch.object(historical_initial, 'catalog', return_value=[record]),
              patch.object(queue, 'read_parent_source_reviews', return_value={profile: {current: previous_review}}),
              self.assertRaisesRegex(ValueError, rf'{profile}/{current}.*复核.*摘要不一致')):
            queue.build_parent_source_queue()


if __name__ == '__main__':
    unittest.main(verbosity=2)
