"""Event-to-unit/place association audit remains read-only and source-bound."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gentactix import anchors, historical_initial, history_replay
from tools.qa.history_archive_lineage_audit import check_transitions
from tools.qa.history_process_audit import (
    audit, document_date_review_rows, event_association_summary, event_document_review_rows,
    operation_scope_audit, phase_event_coverage_by_role,
    phase_evidence_review_rows, phase_unit_evidence, unit_fact_review_rows, write_document_date_review_csv,
    write_event_document_review_csv, write_phase_evidence_review_csv,
)

LAZIKOU = '红军长征-腊子口战斗-1935.09.16至1935.09.17'


class ArchiveLineageAuditTests(unittest.TestCase):
    def test_audit_catches_false_attribution_and_wrong_source_locator(self):
        source = {'title': '文书', 'url': 'https://example.org/reference'}
        record = {'id': 'change', 'kind': 'reorganization', 'from_unit_ids': ['before', 'both'],
                  'to_unit_ids': ['after', 'both'], 'scope': '只读名册',
                  'evidence': [{'source_id': 'a', 'locator': '第7页'}]}
        event_transition = {**record, 'sources': [{**source, 'id': 'a', 'locator': '第7页'}]}
        row = {'transitions': [event_transition],
               'unit_transitions': [{**event_transition, 'unit_side': 'both'}]}
        args = ([record], {'a': source})
        self.assertEqual(check_transitions(row, *args, 'both'), 1)
        self.assertEqual(check_transitions({**row, 'unit_transitions': []}, *args, 'context-only'), 0)
        with self.assertRaisesRegex(AssertionError, '误归或缺失'):
            check_transitions(row, *args, 'context-only')
        bad_locator = {**event_transition, 'sources': [{**source, 'id': 'a', 'locator': '第8页'}]}
        with self.assertRaisesRegex(AssertionError, '出处与同版登记不一致'):
            check_transitions({'transitions': [bad_locator]}, *args)


class EventDocumentComparisonTests(unittest.TestCase):
    def setUp(self):
        self.a = {'id': 'A', 'url': 'https://example.org/a', 'locator': '卷一'}
        self.b = {'id': 'B', 'url': 'https://example.org/b', 'locator': '卷二'}
        self.operation = {
            'date': {'label': '1936-07-05至1936-07-06'}, 'unit_ids': ['u'],
            'places': [{'name': '甲地'}], 'unit_scopes': {'u': {'extent': 'reference'}},
        }
        self.frame = {'date_label': '1936-07-05'}
        self.link = {'id': 'doc', 'note': '对照阅读', 'sources': [self.a, self.b], 'relation': 'comparison'}
        self.place = {
            'name': '甲地', 'sources': [self.a, self.b],
            'unit_mentions': [{'roster_unit_id': 'u', 'scope': '仅作参考', 'sources': [self.a]}],
        }
        self.document = {
            'entry_number': 2, 'date_label': '1936-07-05', 'sources': [self.a, self.b],
            'document_places': [self.place],
        }

    def comparison(self, *dates):
        return history_replay.event_document_comparison(
            self.frame, self.operation, self.link, {**self.document, 'document_reported_dates': list(dates)})

    def date(self, source, day, kind='reported'):
        return {'kind': kind, 'bounds': [day, day], 'scope': '事项日期', 'sources': [source]}

    def test_document_filing_date_is_not_a_reported_date_and_plans_do_not_qualify(self):
        record = self.comparison(self.date(self.a, '1936-07-05', kind='planned'))
        mention, = record['unit_place_mentions']
        self.assertFalse(mention['reported_date_overlap_in_same_source'])
        self.assertEqual(mention['event_extent'], 'reference')
        self.assertEqual(record['reported_date_checks'][0]['kind'], 'planned')
        self.assertFalse(self.comparison()['unit_place_mentions'][0]['reported_date_overlap_in_same_source'])

    def test_scope_must_match_both_dates_and_cannot_join_different_document_sources(self):
        record = self.comparison(self.date(self.b, '1936-07-05'), self.date(self.a, '1936-07-06'))
        checks = record['reported_date_checks']
        self.assertEqual((checks[1]['operation_relation'], checks[1]['frame_relation']), ('within_phase', 'disjoint'))
        self.assertFalse(record['unit_place_mentions'][0]['reported_date_overlap_in_same_source'])
        record = self.comparison(self.date({**self.a, 'locator': '卷一第3页'}, '1936-07-05'))
        self.assertTrue(record['unit_place_mentions'][0]['reported_date_overlap_in_same_source'])

    def test_shared_date_projection_keeps_only_sources_on_the_linked_document_side(self):
        date = {**self.date(self.a, '1936-07-05'), 'sources': [self.a, self.b]}
        self.link['sources'] = [self.a]
        result = self.comparison(date)['reported_date_checks']
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['sources'], [self.a])
        self.assertEqual(date['sources'], [self.a, self.b])
        self.assertEqual(self.comparison(self.date(self.b, '1936-07-05'))['reported_date_checks'], [])

    def test_document_spanning_two_disjoint_dates_is_not_a_day_match(self):
        self.operation['unit_scopes']['u']['extent'] = 'elements'
        self.operation['date']['label'] = '1936-07-06'
        day_range = {**self.date(self.a, '1936-07-05'), 'bounds': ['1936-07-05', '1936-07-06']}
        result = self.comparison(day_range)
        check, = result['reported_date_checks']
        self.assertEqual((check['frame_relation'], check['operation_relation']), ('partial_overlap', 'partial_overlap'))
        mention, = result['unit_place_mentions']
        self.assertFalse(mention['reported_date_overlap_in_same_source'])
        self.assertFalse(mention['reported_date_overlap_at_same_locator'])
        self.assertEqual(history_replay.document_position_review_status([mention], [result]), 'participant_scope_only')

        self.operation['date']['label'] = '1936-07-05至1936-07-06'
        result = self.comparison(day_range)
        mention, = result['unit_place_mentions']
        self.assertTrue(mention['reported_date_overlap_in_same_source'])
        self.assertTrue(mention['reported_date_overlap_at_same_locator'])
        self.assertEqual(history_replay.document_position_review_status([mention], [result]),
                         'participant_same_locator_candidate')

    def test_names_only_are_not_unit_identity_and_similar_places_are_not_merged(self):
        self.place['unit_mentions'] = [
            {'name': 'u', 'scope': '名称相似', 'sources': [self.a]},
            {'kind': 'organization', 'roster_unit_id': 'u', 'scope': '机构', 'sources': [self.a]},
        ]
        self.assertEqual(self.comparison()['same_named_places'], ['甲地'])
        self.assertEqual(self.comparison()['unit_place_mentions'], [])
        self.place['name'] = '甲地附近'
        self.assertEqual(self.comparison()['same_named_places'], [])

    def test_place_review_does_not_promote_reference_units_or_join_distinct_locators(self):
        def summary(comparison):
            frame = {**self.frame, 'operation_id': 'fixture', 'entry_number': 1,
                     'sources': [self.a], 'document_comparisons': [comparison]}
            row, = event_document_review_rows([{'battle': '史料夹具', 'event_association': {
                'latest_source_version': '1.0.0', 'event_dataset_hash': 'frozen',
                'phase_event_coverage': [{'phase_id': 'readable', 'frames': [frame]}],
            }}])
            self.assertFalse(row['deployment_verified'])
            return row['position_review_status']

        reference = self.comparison(self.date(self.a, '1936-07-05'))
        self.assertTrue(reference['unit_place_mentions'][0]['reported_date_overlap_at_same_locator'])
        self.assertEqual(summary(reference), 'reference_only')
        self.operation['unit_scopes']['u']['extent'] = 'elements'
        elsewhere = self.comparison(self.date({**self.a, 'locator': '卷一另页'}, '1936-07-05'))
        self.assertTrue(elsewhere['unit_place_mentions'][0]['reported_date_overlap_in_same_source'])
        self.assertFalse(elsewhere['unit_place_mentions'][0]['reported_date_overlap_at_same_locator'])
        self.assertEqual(summary(elsewhere), 'participant_same_source_candidate')
        matching = self.comparison(self.date(self.a, '1936-07-05'))
        self.assertEqual(summary(matching), 'participant_same_locator_candidate')
        missed = self.comparison(self.date(self.a, '1936-07-06'))
        self.assertEqual(summary(missed), 'participant_scope_only')
        self.operation['unit_scopes'].clear()
        self.assertEqual(summary(self.comparison(self.date(self.a, '1936-07-05'))), 'event_scope_unstated')


class HistoryPlaceEvidenceTests(unittest.TestCase):
    def test_native_read_only_lookup_and_receipt_do_not_promote_reference_units(self):
        from copy import deepcopy
        from backend.agent_tools import exec_retrieve_history

        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'LM15-reunion')
        archive = history_replay.pin(battle, version='1.5.10')
        world = history_replay.frame_pinned(archive, 0)
        before = historical_initial.digest(world)
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': world}
        args = {'kind': 'events', 'query': 'LM15-Jul5-organization', 'unit_id': 're.red.front2'}
        result = exec_retrieve_history(session, args)
        row, = result['events']
        review = row['related_document_place_review']
        self.assertEqual(review['status'], 'reference_only')
        self.assertFalse(review['deployment_verified'])
        document, = review['documents']
        self.assertEqual(document['document_id'], 'ganzi-front2-order-july5')
        mention, = document['unit_place_mentions']
        self.assertEqual(mention['unit_id'], 're.red.front2')
        self.assertTrue(mention['sources'][0]['locator'])
        self.assertNotIn('coordinates', mention)
        self.assertEqual(historical_initial.digest(world), before)
        self.assertNotIn('related_document_place_review', world['history_replay'])

        linked = history_replay.read_evidence_links(world, [(args, result, None)])
        self.assertEqual(linked['cursors'], sorted([row['entry_number'] - 1, document['document_entry_number'] - 1]))
        forged = deepcopy(result)
        forged['events'][0]['related_document_place_review']['documents'][0]['document_entry_number'] = 1
        rejected = history_replay.read_evidence_links(world, [(args, forged, None)])
        self.assertEqual(rejected['cursors'], [row['entry_number'] - 1])

    def test_old_frozen_lookup_does_not_borrow_newer_place_evidence(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'LM15-reunion')
        old = history_replay.pin(battle, version='1.5.0')
        retrieval = history_replay.event_observation(history_replay.frame_pinned(old, 0),
                                                     {'query': 'LM15-Jul5-organization'})
        self.assertNotIn('ganzi-front2-order-july5', json.dumps(retrieval))

    def test_unit_filter_does_not_return_another_units_place_mention(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'AJ07-wanjialing')
        archive = history_replay.pin(battle, version='2.3.15')
        world = history_replay.frame_pinned(archive, 0)
        args = {'query': 'WJL-Sep-late-overview'}
        broad, = history_replay.event_observation(world, args)['events']
        unfiltered = broad['related_document_place_review']['documents']
        self.assertGreater(len({mention['unit_id'] for doc in unfiltered for mention in doc['unit_place_mentions']}), 1)
        filtered, = history_replay.event_observation(world, {**args, 'unit_id': 'ww2.jp.division106'})['events']
        documents = filtered['related_document_place_review']['documents']
        self.assertEqual({mention['unit_id'] for doc in documents for mention in doc['unit_place_mentions']},
                         {'ww2.jp.division106'})
        self.assertFalse(filtered['related_document_place_review']['deployment_verified'])

    def test_replay_preview_and_saved_view_share_the_unfiltered_native_place_review(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'LM15-reunion')
        archive = history_replay.pin(battle, version='1.5.10')
        cursor = next(i for i, event in enumerate(archive['pack']['events'])
                      if event.get('event_key') == 'LM15-Jul5-organization')
        world = history_replay.frame_pinned(archive, cursor)
        before = historical_initial.digest(world)
        saved = history_replay.timeline_context(world)
        preview = history_replay.preview_pinned(archive, cursor)
        native, = history_replay.event_observation(world, {'query': 'LM15-Jul5-organization'})['events']
        self.assertEqual(saved['related_document_place_review'], native['related_document_place_review'])
        self.assertEqual(preview['timeline'], saved)
        self.assertNotIn('related_document_place_review', preview['replay'])
        self.assertEqual(historical_initial.digest(world), before)

    def test_wanjialing_overview_retains_two_literal_periods_without_inferred_days(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'AJ07-wanjialing')
        prior = history_replay.pin(battle, version='2.3.15')
        revised = history_replay.pin(battle, version='2.3.16')
        self.assertEqual(prior['pack'], revised['pack'])
        world = history_replay.frame_pinned(revised, 0)
        identity = 'wjl-saac-opening-overview'
        doc, = history_replay.document_observation(world, {'query': identity})['documents']
        periods = doc['document_reported_dates']
        self.assertEqual([(row['source_date_label'], row['bounds']) for row in periods],
                         [('9月下旬', None), ('10月初', None)])
        self.assertTrue(all(row['sources'][0]['id'] == 'A12' for row in periods))

        def matching_document_ids(**args):
            found = []
            while args is not None:
                page = history_replay.document_observation(world, args)
                found.extend(row['id'] for row in page['documents'])
                args = page['next_args']
            return found

        for label in ('9月下旬', '10月初'):
            self.assertIn(identity, matching_document_ids(query=label))
        self.assertNotIn(identity, matching_document_ids(query='1938-10-04', date_role='reported'))
        for key in ('WJL-Sep-late-overview', 'WJL-Baishuijie-early-Oct-account'):
            event, = history_replay.event_observation(world, {'query': key})['events']
            self.assertEqual(event['related_document_place_review']['status'], 'participant_scope_only')
            self.assertTrue(all(item['frame_relation'] == 'incomparable'
                                for group in event['related_document_dates'] for item in group['items']))
        old_doc, = history_replay.document_observation(history_replay.frame_pinned(prior, 0),
                                                        {'query': identity})['documents']
        self.assertNotIn('document_reported_dates', old_doc)


class PhaseUnitEvidenceTests(unittest.TestCase):
    def test_phase_review_separates_filed_reported_planned_and_unresolved_documents(self):
        source = {'id': 'A', 'locator': '第2页', 'url': 'https://example.org/archive'}
        case = {'phase_id': 'reference', 'phase_label': '累计参考',
                'phase_date': {'label': '1938-10-08', 'precision': 'day'},
                'phase_role': 'cumulative_reference', 'status': 'no_registered_events',
                'phase_scope': '历史对读', 'phase_citations': [], 'frames': [], 'binding_gaps': []}

        def stage(identity, number):
            return {**case, 'phase_id': identity,
                    'reference_documents': [{'document_id': identity, 'entry_number': number}]}

        def item(kind, bounds):
            return {'kind': kind, 'bounds': bounds, 'scope': '文书自述范围', 'sources': [source]}

        records = [
            ('dated', [item('reported', ['1938-10-07', '1938-10-08']),
                       item('reported', ['1938-10-10', '1938-10-10']),
                       item('reported', None)]),
            ('plan-only', [item('planned', ['1938-10-08', '1938-10-08'])]),
            ('file-only', []),
            ('outside', [item('reported', ['1938-10-10', '1938-10-10'])]),
        ]
        archive = {'latest_source_version': '1.0.0', 'event_dataset_hash': 'pack',
                   'archive_documents': [
                       {'archive_entry_id': i, 'entry_number': n, 'date_label': '1938-10-08',
                        'sources': [source], 'document_reported_dates': dates}
                       for n, (i, dates) in enumerate(records, 1)],
                   'phase_event_coverage': [stage(i, n) for n, (i, _) in enumerate(records, 1)]
                   + [stage('dated', 91), {**case, 'phase_id': 'citation', 'phase_citations': [source]}]}
        reviews = phase_evidence_review_rows([{'battle': '固定档案夹具', 'event_association': archive}])
        self.assertEqual([r['source_review_status'] for r in reviews],
                         ['reported_overlap', 'document_context_only', 'document_context_only',
                          'reported_disjoint', 'unresolved_reference', 'citation_only'])
        self.assertEqual(reviews[0]['phase_bounds'], ['1938-10-08', '1938-10-08'])
        dated, = reviews[0]['documents']
        self.assertEqual(dated['archive_date_label'], '1938-10-08')
        self.assertEqual([r['phase_relation'] for r in dated['document_dates']],
                         ['partial_overlap', 'disjoint', 'incomparable'])
        self.assertEqual(dated['document_dates'][0]['sources'], [source])
        self.assertEqual(reviews[1]['documents'][0]['document_dates'][0]['kind'], 'planned')
        self.assertTrue(all(not r['bound_events'] for r in reviews))
        self.assertEqual(reviews[4]['documents'], [])

    def test_phase_review_does_not_turn_documentary_context_into_an_event(self):
        citations = [{'source_id': 'A', 'locator': '第2页'}]
        absent = {'phase_id': 'reference', 'phase_label': '参战参考', 'phase_date': '日期未定',
                  'phase_role': 'cumulative_reference', 'status': 'no_registered_events',
                  'phase_scope': '全程概况', 'phase_citations': citations,
                  'frames': [], 'binding_gaps': []}
        measurement = {'measurement_id': 'm', 'document_id': 'doc', 'entry_number': 7}
        stages = [absent, {**absent, 'phase_id': 'stats', 'phase_role': 'statistical_reference',
                           'measurement_documents': [measurement]},
                  {**absent, 'phase_id': 'appendix', 'phase_role': 'archive_appendix',
                   'archive_document_entries': [{'document_id': 'doc', 'entry_number': 7}]},
                  {**absent, 'phase_id': 'unresolved', 'phase_role': 'archive_appendix',
                   'archive_document_entries': [{'document_id': 'doc', 'entry_number': 6}]}]
        archive = {'latest_source_version': '1.1.0', 'event_dataset_hash': 'pack',
                   'archive_documents': [{'archive_entry_id': 'doc', 'entry_number': 7, 'sources': citations}],
                   'phase_event_coverage': stages}
        rows = phase_evidence_review_rows([{'battle': '历史档案', 'event_association': archive}])
        self.assertEqual([row['evidence_kinds'] for row in rows], [
            ['phase_citation'], ['phase_citation', 'measurement_document'],
            ['phase_citation', 'direct_document'], ['phase_citation'],
        ])
        self.assertEqual([row['event_status'] for row in rows], ['no_registered_events'] * 4)
        self.assertEqual(rows[1]['documents'][0]['measurement_id'], 'm')
        self.assertEqual(rows[1]['documents'][0]['sources'], citations)
        self.assertEqual(rows[3]['unresolved_documents'][0]['entry_number'], 6)
        self.assertEqual(rows[3]['documents'], [])
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'evidence.csv'
            write_phase_evidence_review_csv(path, rows)
            with path.open(encoding='utf-8-sig', newline='') as handle:
                output = list(csv.DictReader(handle))
        self.assertEqual(json.loads(output[1]['documents']), rows[1]['documents'])
        self.assertEqual(output[3]['version'], '1.1.0')

    def test_document_date_inventory_separates_unannotated_explicitly_undated_and_mixed(self):
        witness = {'id': 'A', 'locator': '第2页', 'url': 'https://example.org/a'}
        known = {'kind': 'reported', 'bounds': ['1936-07-05'] * 2, 'scope': '文书所述日期', 'sources': [witness]}
        unknown = {**known, 'bounds': None, 'scope': '事项日期缺载'}
        docs = [{'archive_entry_id': identity, 'entry_number': index, 'date_label': '1937-01-01',
                 'sources': [witness], **({'document_reported_dates': evidence} if evidence else {})}
                for index, (identity, evidence) in enumerate(
                    (('unannotated', []), ('unknown', [unknown]), ('mixed', [known, unknown]),
                     ('known', [known]), ('statistic', []),
                     ('literal', [{**unknown, 'source_date_label': '年初'}])), start=1)]
        comparisons = [
            {'document_id': 'unannotated', 'entry_number': 1, 'kind': 'direct_document', 'phase_date': '1936-07',
             'relation': 'disjoint'},
            {'document_id': 'statistic', 'entry_number': 5, 'kind': 'measurement_period', 'phase_date': '1936-07',
             'relation': 'disjoint', 'measurement_id': 'stat01'},
        ]
        archive = {'battle': '固定档案夹具', 'event_association': {
            'latest_source_version': '1.0.0', 'event_dataset_hash': 'frozen',
            'archive_documents': docs, 'phase_event_coverage': [
                {'phase_id': 'recording', 'phase_label': '查阅区间', 'document_date_comparisons': comparisons},
            ]}}
        rows = {row['document_id']: row for row in document_date_review_rows([archive])}
        self.assertEqual({key: row['date_status'] for key, row in rows.items()},
                         {'unannotated': 'unannotated', 'unknown': 'explicitly_undated', 'mixed': 'mixed',
                          'known': 'recorded', 'statistic': 'unannotated', 'literal': 'literal_only'})
        self.assertTrue(rows['unannotated']['review_candidate'])
        self.assertFalse(rows['statistic']['review_candidate'])
        self.assertEqual(rows['statistic']['phase_date_comparisons'][0]['measurement_id'], 'stat01')
        self.assertEqual(rows['mixed']['sources'], [witness])
        self.assertEqual(rows['mixed']['reported_dates'], [known, unknown])
        self.assertEqual(rows['known']['version'], '1.0.0')
        self.assertEqual(rows['known']['source_pack_hash'], 'frozen')
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'audit' / 'dates.csv'
            write_document_date_review_csv(path, rows.values())
            with path.open(encoding='utf-8-sig', newline='') as handle:
                exported = {row['document_id']: row for row in csv.DictReader(handle)}
        self.assertEqual(set(exported), set(rows))
        self.assertEqual(json.loads(exported['mixed']['reported_dates']), [known, unknown])
        self.assertEqual(json.loads(exported['statistic']['phase_date_comparisons']),
                         rows['statistic']['phase_date_comparisons'])

    def test_phase_evidence_keeps_mixed_scopes_and_separates_roster_presence(self):
        def unit(identity, presence=()):
            return {'id': identity, 'name': identity, 'team': 'red', 'presence': presence}

        def event(identity, scopes):
            return {'id': identity, 'unit_ids': list(scopes), 'unit_scopes': {key: {
                'extent': extent, 'evidence': [{'source_id': 'A', 'locator': identity}]}
                for key, extent in scopes.items()}}

        definition = {
            'units': [unit('mixed'), unit('reference'), unit('roster', [
                {'phase_id': 'opening', 'status': 'reported_present', 'evidence': []}]),
                unit('unbound'), unit('other')],
            'phases': [{'id': 'opening', 'operations': [
                event('one', {'mixed': 'elements', 'reference': 'reference'}),
                event('two', {'mixed': 'reference'}),
                event('three', {'unbound': 'whole'})]},
                {'id': 'later', 'operations': [event('four', {'other': 'whole'})]}],
        }
        frames = {'opening': [{'operation_id': 'one', 'entry_number': 2},
                              {'operation_id': 'two', 'entry_number': 4}],
                  'later': [{'operation_id': 'four', 'entry_number': 7}]}
        report = phase_unit_evidence(definition, frames)
        by_id = {row['unit_id']: row for row in report['opening']['units']}
        self.assertEqual(report['opening']['counts'],
                         {'participant': 1, 'reference_only': 1, 'needs_review': 1, 'no_event': 1})
        self.assertEqual([(row['entry_number'], row['extent']) for row in by_id['mixed']['event_refs']],
                         [(2, 'elements'), (4, 'reference')])
        self.assertEqual(by_id['mixed']['event_refs'][0]['evidence'], [{'source_id': 'A', 'locator': 'one'}])
        self.assertEqual(by_id['roster']['presence']['status'], 'reported_present')
        self.assertEqual(by_id['roster']['event_scope'], 'no_event')
        self.assertIsNone(by_id['unbound']['event_refs'][0]['entry_number'])
        self.assertEqual([row['unit_id'] for row in report['later']['units']], ['other'])
        self.assertNotIn('other', by_id)

    def test_ancestor_overlap_is_resolved_when_either_identity_is_only_reference(self):
        units = [{'id': 'parent', 'parent_id': None}, {'id': 'child', 'parent_id': 'parent'}]
        scopes = [('whole', 'reference'), ('reference', 'elements'), ('whole', 'elements')]
        phases = [{'id': 'opening', 'operations': [
            {'id': str(index), 'unit_ids': ['parent', 'child'],
             'unit_scopes': {'parent': {'extent': parent}, 'child': {'extent': child}}}
            for index, (parent, child) in enumerate(scopes)]}]
        gaps, candidates = operation_scope_audit({'units': units, 'phases': phases})
        self.assertEqual(gaps, [])
        self.assertEqual([candidate['disposition'] for candidate in candidates],
                         ['reference_declared', 'reference_declared', 'requires_scope_or_exclusion'])


class HistoryProcessAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = audit()
        cls.by_battle = {row['battle']: row for row in cls.rows}

    def test_all_catalog_scenarios_are_reviewed(self):
        self.assertEqual(len(self.rows), 45)
        self.assertTrue(all(row['event_association']['scope'].startswith('事件绑定测量') for row in self.rows))

    def test_luding_publication_review_does_not_substitute_a_filing_date_for_an_event(self):
        rows = {doc['document_id']: doc for doc in document_date_review_rows(self.rows)}
        report = rows['luding-wartime-186']
        side = rows['luding-186-printed-imprint']
        self.assertEqual(report['date_status'], 'explicitly_undated')
        self.assertFalse(report['review_candidate'])
        self.assertTrue(report['date_label'].startswith('1935-06-03'))
        self.assertEqual([r['bounds'] for r in report['reported_dates']], [None])
        self.assertEqual([r['bounds'] for r in side['reported_dates']], [['1935-05-03'] * 2, None])
        self.assertFalse(side['phase_date_comparisons'])

    def test_priority_document_dates_keep_source_gaps_and_separate_history_from_preservation(self):
        rows = {doc['document_id']: doc for doc in document_date_review_rows(self.rows)}
        sparse = rows['tez-retro-march23-27']
        self.assertEqual([datum['bounds'] for datum in sparse['reported_dates']],
                         [[day] * 2 for day in ('1938-03-23', '1938-03-24', '1938-03-27')])
        review = rows['xz-yuwangshan-later-period-retrospective']
        self.assertEqual(review['date_status'], 'mixed')
        self.assertIsNone(review['reported_dates'][-1]['bounds'])
        preservation = rows['wh-zhongshan-conservation-1997']
        self.assertEqual([datum['bounds'] for datum in preservation['reported_dates']],
                         [['1997-01-01', '1997-01-31'], ['1999-11-01', '1999-11-30'],
                          ['2008-05-15', '2008-05-25'], ['2011-09-26', '2011-09-26']])
        self.assertEqual([item['relation'] for item in preservation['phase_date_comparisons']], ['disjoint'])
        sinking = rows['wh-zhongshan-jinkou-oct24']
        self.assertEqual([datum['bounds'] for datum in sinking['reported_dates']], [['1938-10-24'] * 2])
        for item in (sparse, review, sinking, preservation, rows['bt-three-stage-retrospective']):
            self.assertFalse(item['review_candidate'])
            self.assertTrue(all(source['locator'] and source['url'] for datum in item['reported_dates']
                                for source in datum['sources']))

        battle = rows['bt-three-stage-retrospective']
        archive = history_replay.pin(battle['battle'], version=battle['version'])
        world = history_replay.frame_pinned(archive, 0)
        for query, matches in (('1940-09-11', False), ('1940-09-19', False), ('1940-09-20', True)):
            response = history_replay.document_observation(world, {'query':query, 'limit':8})
            hits = {item['id'] for item in response['documents'] if item.get('reported_date_match')}
            self.assertEqual('bt-three-stage-retrospective' in hits, matches)

    def test_phase_event_summary_keeps_reference_entries_and_declared_windows_distinct(self):
        roles = phase_event_coverage_by_role(self.rows)
        stages = [stage for row in self.rows for stage in row['event_association']['phase_event_coverage']]
        self.assertEqual(sum(sum(statuses.values()) for statuses in roles.values()), len(stages))
        self.assertEqual(roles['declared_window'].get('no_registered_events', 0),
                         sum(stage['has_declared_window'] and stage['status'] == 'no_registered_events'
                             for stage in stages))
        xiangjiang = self.by_battle['红军长征-湘江战役-1934.11.25至1934.12.01']
        by_id = {stage['phase_id']: stage for stage in xiangjiang['event_association']['phase_event_coverage']}
        self.assertEqual(by_id['campaign_reference']['phase_role'], 'cumulative_reference')
        measurement = by_id['oct8_strength_reference']
        self.assertEqual(measurement['phase_role'], 'statistical_reference')
        self.assertEqual(measurement['status'], 'no_registered_events')
        self.assertTrue(measurement['measurement_documents'])
        self.assertTrue(all(stage['phase_role'] == 'archive_appendix'
                            for stage in stages if stage.get('archive_only')))

    def test_phase_evidence_inventory_agrees_with_frozen_replay_addresses(self):
        reviews = phase_evidence_review_rows(self.rows)
        by_battle = {}
        for row in reviews:
            by_battle.setdefault(row['battle'], []).append(row)
        self.assertEqual(set(by_battle), set(self.by_battle))
        checked = set()
        for battle, rows in by_battle.items():
            pinned = history_replay.pin(battle, version=rows[0]['version'])
            events = pinned['pack']['events']
            self.assertEqual(len(rows), len(pinned['initial']['definition']['phases']))
            for row in rows:
                self.assertEqual(row['source_pack_hash'], pinned['pack']['dataset_hash'])
                self.assertEqual(row['unresolved_documents'], [])
                reported_relations = set()
                for link in row['documents']:
                    event = events[link['entry_number'] - 1]
                    self.assertEqual(event['archive_entry_id'], link['document_id'])
                    self.assertEqual(history_replay.event_citations(event), link['sources'])
                    self.assertEqual(event['date_label'], link['archive_date_label'])
                    dates = history_replay.preview_pinned(pinned, link['entry_number'] - 1)['replay'].get(
                        'document_reported_dates', [])
                    self.assertEqual(dates, [{k: v for k, v in item.items() if k != 'phase_relation'}
                                             for item in link['document_dates']])
                    for date_row in link['document_dates']:
                        relation = history_replay.date_scope_relation(row['phase_bounds'], date_row['bounds'])
                        self.assertEqual(relation, date_row['phase_relation'])
                        if date_row['kind'] == 'reported':
                            reported_relations.add(relation)
                    checked.add(link['kind'])
                for frame in row['bound_events']:
                    self.assertEqual(events[frame['entry_number'] - 1]['event_key'], frame['operation_id'])
                if row['event_status'] == 'no_registered_events':
                    self.assertNotIn('bound_event', row['evidence_kinds'])
                    self.assertEqual(row['source_review_status'] == 'reported_overlap',
                                     bool(reported_relations & {'within_phase', 'partial_overlap'}))
        self.assertEqual(checked, {'direct_document', 'measurement_document', 'reference_document'})

    def test_cumulative_documents_are_versioned_comparisons_and_preserve_replay(self):
        from copy import deepcopy
        from backend.main import _native_tool_dispatch

        editions = {
            '万家岭战役': ('2.3.7', '2.3.8', 'campaign_reference', 2),
            '台儿庄战役': ('1.1.5', '1.1.6', 'campaign_reference', 2),
            '湘西会战': ('1.1.6', '1.1.7', 'campaign_reference', 2),
            '桂南会战与昆仑关攻坚': ('1.1.4', '1.1.5', 'reference', 3),
            '强渡乌江': ('1.1.6', '1.1.7', 'campaign_reference', 2),
            '嘉陵江战役': ('1.3.4', '1.3.5', 'campaign_reference', 2),
            '四渡赤水': ('1.4.8', '1.4.9', 'campaign_reference', 3),
            '乌蒙山回旋战': ('1.3.1', '1.3.2', 'campaign_reference', 2),
            '第一次长沙会战': ('1.2.4', '1.2.5', 'reference', 2),
            '第二次长沙会战': ('1.2.3', '1.2.4', 'reference', 2),
            '第三次长沙会战': ('1.1.3', '1.1.4', 'reference', 3),
            '衡阳保卫战': ('1.1.3', '1.1.4', 'reference', 3),
            '豫湘桂战役总览': ('1.1.2', '1.1.3', 'reference', 3),
            '百团大战': ('1.1.4', '1.1.5', 'reference', 2),
            '敌后局部反攻总览': ('1.1.3', '1.1.4', 'reference', 3),
            '长平之战': ('1.2.2', '1.2.3', 'campaign_reference', 3),
            '第四次战役': ('1.2.4', '1.2.5', 'campaign_reference', 3),
            '第五次战役': ('2.3.5', '2.3.6', 'campaign_reference', 2),
            '秋季战术反击作战': ('1.2.4', '1.2.5', 'campaign_reference', 1),
            '夏季反击战役含金城战役': ('1.4.8', '1.4.9', 'campaign_reference', 2),
            '中央红军巧渡金沙江': ('1.3.3', '1.3.4', 'campaign_reference', 2),
            '强渡大渡河与飞夺泸定桥': ('1.3.2', '1.3.3', 'campaign_reference', 2),
            '包座战役': ('1.3.2', '1.3.3', 'campaign_reference', 2),
            '湘江战役': ('1.7.3', '1.7.4', 'campaign_reference', 2),
            '百丈关战役': ('1.3.3', '1.3.4', 'campaign_reference', 2),
            '红二十五军长征': ('1.6.3', '1.6.4', 'campaign_reference', 1),
        }
        observed = set()
        for battle in self.by_battle:
            if (name := battle.split('-')[1] if '-' in battle else battle) not in editions:
                continue
            observed.add(name)
            before, after, phase_id, total = editions[name]
            with self.subTest(battle=battle):
                prev, new = (history_replay.pin(battle, version=version) for version in (before, after))
                first, last = (item['initial']['definition'] for item in (prev, new))
                self.assertEqual(prev['pack'], new['pack'])
                self.assertEqual(first['phases'], last['phases'])
                self.assertEqual(first['units'], last['units'])
                self.assertNotIn('archive_reference_documents', first)
                links = last['archive_reference_documents'][phase_id]
                world = history_replay.frame_pinned(new, 0)
                session = {'war_state': world, 'turn_count': 0, 'use_rag': True}
                original = deepcopy(session)
                args = {'kind': 'documents', 'phase_id': phase_id, 'limit': 1}
                results = []
                old_session = {**session, 'war_state': history_replay.frame_pinned(prev, 0)}
                for _ in range(total):
                    reply = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})
                    self.assertTrue(reply['ok'], reply)
                    self.assertEqual(reply['total'], total)
                    doc, = reply['documents']
                    results.append(doc['id'])
                    cursor = doc['entry_number'] - 1
                    context, = doc['document_reference_phases']
                    self.assertEqual(context['document_scope'], links[doc['id']])
                    self.assertEqual(context['phase_id'], phase_id)
                    old_item, new_item = (history_replay.preview_pinned(archive, cursor)
                                          for archive in (prev, new))
                    self.assertEqual(old_item['replay']['event'], new_item['replay']['event'])
                    self.assertEqual(new_item['timeline']['document_reference_phases'], [context])
                    self.assertNotIn('document_reference_phases', old_item['timeline'])
                    self.assertNotIn(phase_id, [ref['phase_id'] for ref in
                                               new_item['timeline'].get('document_phase_dates', [])])
                    args = reply['next_args']
                    if len(results) == 1 and args is not None:
                        rejected = _native_tool_dispatch({'session': old_session}, {
                            'tool': 'retrieve_history', 'args': args,
                        })
                        self.assertFalse(rejected['ok'])
                        self.assertIn('版本或检索条件已变化', rejected['error'])
                self.assertIsNone(args)
                self.assertCountEqual(results, links)
                self.assertEqual(session, original)
                invalid_links = [{phase_id: {'no-such-document': '范围'}},
                                 {'nonexistent-stage': links}, {phase_id: {next(iter(links)): ' '}}]
                invalid_links.extend({other['id']: links} for other in last['phases']
                                     if 'execution_window' in other or other.get('archive_only'))
                for invalid in invalid_links:
                    with self.assertRaisesRegex(ValueError, '累计阶段对读'):
                        historical_initial.validate_definition({**last, 'archive_reference_documents': invalid})
        self.assertEqual(observed, set(editions))

    def test_cumulative_document_keywords_share_the_frozen_event_and_document_search(self):
        battle = next(name for name in self.by_battle if '强渡乌江' in name)
        before, after = (history_replay.pin(battle, version=version) for version in ('1.1.6', '1.1.7'))
        old, current = (history_replay.frame_pinned(archive, 0) for archive in (before, after))
        phase_id = 'campaign_reference'
        definition = after['initial']['definition']
        stage = next(phase for phase in definition['phases'] if phase['id'] == phase_id)
        context = definition['archive_reference_documents'][phase_id]
        doc_id, scope = next(iter(context.items()))
        self.assertTrue(stage['label'])
        for kind, lookup, key in (('events', history_replay.event_observation, 'archive_entry_id'),
                                  ('documents', history_replay.document_observation, 'id')):
            with self.subTest(kind=kind):
                for query in (phase_id, stage['label']):
                    first = lookup(current, {'query': query, 'limit': 1})
                    following = lookup(current, first['next_args'])
                    self.assertEqual(first['view_version'], following['view_version'])
                    self.assertEqual({first[kind][0][key], following[kind][0][key]}, set(context))
                    self.assertIsNone(following['next_args'])
                    stale = {**first['next_args'], 'view_version': history_replay._archive_view_hash(
                        kind, first['dataset_hash'], history_replay._archive_search_text(query), 1)}
                    with self.assertRaisesRegex(ValueError, '版本或检索条件已变化'):
                        lookup(current, stale)
                single = lookup(current, {'query': scope, 'limit': 4})
                self.assertEqual([item[key] for item in single[kind]], [doc_id])
                self.assertFalse(single[kind][0].get('reported_date_match'))
                self.assertEqual(lookup(old, {'query': scope, 'limit': 4})['total'], 0)

    def test_first_cumulative_document_editions_preserve_historical_frame_content(self):
        editions = {
            '缅北滇西反攻总览': ('1.1.2', '1.1.3', 'reference', 1),
            '车桥战役': ('1.4.3', '1.4.4', 'reference', 2),
            '上甘岭战役': ('1.2.3', '1.2.4', 'campaign_reference', 2),
            '夏秋季防御战役': ('1.2.3', '1.2.4', 'campaign_reference', 1),
            '第一次战役': ('1.2.4', '1.2.5', 'campaign_reference', 2),
            '第二次战役': ('1.2.4', '1.2.5', 'campaign_reference', 2),
            '第三次战役': ('1.2.4', '1.2.5', 'campaign_reference', 2),
            '腊子口战斗': ('1.1.3', '1.1.4', 'campaign_reference', 2),
        }
        observed = set()
        for battle in self.by_battle:
            if (name := battle.split('-')[1] if '-' in battle else battle) not in editions:
                continue
            observed.add(name)
            with self.subTest(battle=battle):
                before, after, phase_id, expected = editions[name]
                previous, current = (history_replay.pin(battle, version=version) for version in (before, after))
                original, updated = (pin['initial']['definition'] for pin in (previous, current))
                self.assertEqual(updated['units'], original['units'])
                self.assertEqual(updated['phases'], original['phases'])
                self.assertEqual(previous['pack']['figures'], current['pack']['figures'])
                original_events = previous['pack']['events']
                new_events = current['pack']['events']
                originals = [event for event in new_events if not event.get('archive_entry_id')]
                self.assertCountEqual(map(history_replay._digest, originals),
                                      map(history_replay._digest, original_events))
                if name not in ('上甘岭战役', '夏秋季防御战役'):
                    self.assertEqual(originals, original_events)
                self.assertNotIn('archive_reference_documents', original)
                self.assertEqual(current['pack']['ordering']['version'], history_replay.ORDER_VERSION)
                world = history_replay.frame_pinned(current, 0)
                result = history_replay.document_observation(world, {'phase_id': phase_id, 'limit': 8})
                self.assertEqual(result['total'], expected)
                for document in result['documents']:
                    cursor = document['entry_number'] - 1
                    preview = history_replay.preview_pinned(current, cursor)
                    self.assertEqual(preview['replay']['event']['archive_entry_id'], document['id'])
                    self.assertEqual(preview['timeline']['document_reference_phases'],
                                     document['document_reference_phases'])
                    self.assertNotIn('event_key', preview['replay']['event'])
                if name == '第二次战役':
                    dates = next(document['document_reported_dates'] for document in result['documents']
                                 if document['id'] == 'kw02-pla-two-distinct-opening-dates')
                    self.assertEqual([d['bounds'] for d in dates],
                                     [[day] * 2 for day in ('1950-11-25', '1950-11-27')])
        self.assertEqual(observed, set(editions))

    def test_measurement_date_comparisons_use_the_statistical_period(self):
        xiangjiang = self.by_battle['红军长征-湘江战役-1934.11.25至1934.12.01']
        stages = {stage['phase_id']: stage for stage in xiangjiang['event_association']['phase_event_coverage']}
        strength = stages['oct8_strength_reference']['document_date_comparisons']
        losses = stages['loss_scope_reference']['document_date_comparisons']
        self.assertEqual(len(strength), 22)
        self.assertEqual(len(losses), 3)
        self.assertEqual({row['kind'] for row in strength + losses}, {'measurement_period'})
        self.assertEqual({row['relation'] for row in strength}, {'within_phase'})
        self.assertEqual({row['relation'] for row in losses}, {'incomparable'})
        self.assertEqual({row['document_date'] for row in losses}, {'2026-01-29 · 未载钟点'})
        self.assertEqual({row['comparison_bounds'] for row in losses}, {None})
        self.assertTrue(all(row['comparison_date'].startswith('1934年') for row in losses))

    def test_cumulative_statistics_can_end_before_the_indexed_stage(self):
        wanjialing = next(row for row in self.rows if '万家岭' in row['battle'])
        stages = {stage['phase_id']: stage for stage in wanjialing['event_association']['phase_event_coverage']}
        for phase_id, relation, end in (('oct12_redeployment', 'partial_overlap', '1938-10-12'),
                                        ('oct17_withdrawal', 'disjoint', '1938-10-15')):
            with self.subTest(phase_id=phase_id):
                comparisons = stages[phase_id]['document_date_comparisons']
                self.assertEqual(len(comparisons), 2)
                self.assertEqual({row['relation'] for row in comparisons}, {relation})
                self.assertEqual({row['document_date'] for row in comparisons}, {'日期未定'})
                self.assertEqual({row['comparison_bounds'][1] for row in comparisons}, {end})

    def test_all_linked_periods_match_their_read_only_document_preview(self):
        checked = 0
        for row in self.rows:
            association = row['event_association']
            comparisons = [item for stage in association['phase_event_coverage']
                           for item in stage.get('document_date_comparisons', [])
                           if item['kind'] == 'measurement_period']
            if not comparisons:
                continue
            pinned = history_replay.pin(row['battle'], version=association['latest_source_version'])
            for item in comparisons:
                preview = history_replay.preview_pinned(pinned, item['entry_number'] - 1)
                displayed = next(context for context in preview['measurement_periods']
                                 if context['measurement_id'] == item['measurement_id'])
                self.assertEqual(preview['replay']['event']['date_label'], item['document_date'])
                self.assertEqual(displayed['relation'], item['relation'])
                self.assertEqual(displayed['phase']['date_label'], item['phase_date'])
                self.assertEqual(displayed['period'], {'label': item['comparison_date'],
                                                       'precision': item['comparison_precision']})
                checked += 1
        self.assertGreaterEqual(checked, 10)

    def test_cumulative_telegram_records_expose_report_subjects_and_keep_prior_frames(self):
        cases = (
            ('抗日战争-淞沪会战-1937.08.13至1937.11.12', 'SH-command-report-Aug27',
             '1937-08-27', {'ww2.cn.armygroup9', 'ww2.cn.division87', 'ww2.cn.division88'}),
            ('抗日战争-太原会战-1937.09至1937.11', 'TY-command-report-Oct17',
             '1937-10-17', {'ww2.cn.corps9'}),
        )
        for battle, identity, date, unit_ids in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version='1.1.2')
                current = history_replay.pin(battle, version='1.1.3')
                before, after = (item['initial']['definition'] for item in (old, current))
                self.assertEqual(after['units'], before['units'])
                self.assertEqual(after['phases'][1:], before['phases'][1:])
                archive = self.by_battle[battle]['event_association']
                phase = next(stage for stage in archive['phase_event_coverage']
                             if stage['phase_id'] == 'reference')
                self.assertEqual(phase['phase_role'], 'cumulative_reference')
                self.assertEqual(phase['status'], 'registered_events_bound')
                frame, = phase['frames']
                self.assertEqual(frame['operation_id'], identity)
                # A latest-version entry number cannot address a different frozen version.
                latest = history_replay.pin(battle, version=archive['latest_source_version'])
                latest_preview = history_replay.preview_pinned(latest, frame['entry_number'] - 1)['replay']
                pinned_cursor, = (index for index, event in enumerate(current['pack']['events'])
                                  if event.get('event_key') == identity)
                op = history_replay.preview_pinned(current, pinned_cursor)['replay']['source_operation']
                self.assertEqual(latest_preview['source_operation'], op)
                self.assertEqual((op['id'], op['date']), (identity, {'label': date, 'precision': 'day'}))
                self.assertEqual(set(op['unit_ids']), unit_ids)
                self.assertTrue(all(scope['extent'] == 'reference' for scope in op['unit_scopes'].values()))
                self.assertEqual(op['places'], [])
                self.assertIn('发报日', op['limitations'])
                self.assertEqual(old['pack']['events'], [
                    event for event in current['pack']['events'] if event.get('event_key') != identity
                ])

    def test_archive_transition_inventory_resolves_event_entries_and_scope(self):
        indexed = []
        for row in self.rows:
            association = row['event_association']
            records = association['archival_event_transitions']
            if not records:
                continue
            archive = history_replay.pin(row['battle'], version=association['latest_source_version'])
            for item in records:
                frame = history_replay.preview_pinned(archive, item['entry_number'] - 1)['replay']
                operation = frame['source_operation']
                self.assertEqual((item['phase_id'], item['operation_id']), (operation['phase_id'], operation['id']))
                original = next(transition for transition in operation['transitions'] if transition['id'] == item['id'])
                self.assertEqual(item['scope'], original['scope'])
                self.assertEqual(item['record_scope'], 'single_event')
                self.assertEqual(item['event_date'], operation['date'])
                for unit_id in original['from_unit_ids'] + original['to_unit_ids']:
                    self.assertEqual(item['unit_extents'][unit_id],
                                     operation.get('unit_scopes', {}).get(unit_id, {}).get('extent'))
                self.assertTrue(all(source['locator'] and source['url'] for source in item['evidence']))
                indexed.append(item['kind'])
        self.assertCountEqual(indexed, ['task_assignment', 'relief', 'relief', *(['reorganization'] * 4)])

    def test_archive_transition_inventory_keeps_unavailable_source_entry_unknown(self):
        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        with patch.object(history_replay, 'pin', side_effect=ValueError('测试封存档案缺失')):
            report = event_association_summary(battle)
        record, = report['archival_event_transitions']
        self.assertIsNone(record['entry_number'])
        self.assertEqual(record['record_scope'], 'single_event')

    def test_partial_stage_dates_keep_source_specific_review_notes(self):
        expected = {
            'oct10_attacks': ('preceding_event', 'WJL_GUO'),
            'preparation': ('opening_date', 'PXG_DEPLOY'),
            'sweep_opening': ('opening_date', 'JZ_OOB'),
            'white_tiger_july13': ('editorial_end', 'KW9_CN'),
            'western_blockade': ('editorial_end', 'BLOCKADE'),
            'baizhang_contest': ('following_event', 'LOCAL'),
        }
        reviewed = {}
        for row in self.rows:
            report = row['event_association']
            self.assertEqual(report['phase_event_date_stale_reviews'], [])
            for stage in report['phase_event_coverage']:
                for item in stage['event_date_comparisons']:
                    if item['relation'] != 'partial_overlap':
                        continue
                    note = item['review']
                    self.assertIsNotNone(note)
                    evidence, = note['evidence']
                    self.assertTrue(evidence['url'] and evidence['locator'] and note['reason'])
                    reviewed[stage['phase_id']] = (note['disposition'], evidence['source_id'])
        self.assertEqual(reviewed, expected)

    def test_stage_date_review_is_stale_when_the_source_definition_changes(self):
        battle = '抗日战争-冀中五一反扫荡-1942.05.01至1942.06.20'
        for changed in ('definition', 'pack'):
            archive = history_replay.pin(battle, version='1.1.2')
            if changed == 'definition':
                initial = archive['initial']
                initial['definition']['sources']['JZ_OOB']['limitations'] += ' QA 变更。'
                initial['definition_hash'] = historical_initial.digest(initial['definition'])
            else:
                pack = archive['pack']
                pack['evidence'] += ' QA 变更。'
                pack['dataset_hash'] = history_replay._digest({k: v for k, v in pack.items() if k != 'dataset_hash'})
            with self.subTest(changed=changed), patch.object(history_replay, 'pin', return_value=archive):
                result = event_association_summary(battle)
                candidate, = [item for stage in result['phase_event_coverage']
                              for item in stage['event_date_comparisons'] if item['relation'] == 'partial_overlap']
                self.assertIsNone(candidate['review'])
                self.assertEqual(len(result['phase_event_date_stale_reviews']), 1)

    def test_stage_date_review_cannot_borrow_an_unrelated_registered_source(self):
        from tools.qa import history_process_audit as phase_audit

        battle = '红军长征-百丈关战役-1935.11'
        registry = json.loads(phase_audit.PHASE_DATE_REVIEW_FILE.read_text(encoding='utf-8'))
        latest_version = max((entry['version'] for entry in historical_initial.versions(battle)),
                             key=historical_initial.version_sort_key)
        note, = registry['profiles']['LM11-baizhang'][latest_version].values()
        note['evidence'][0]['source_id'] = 'GEO_baizhang'
        with TemporaryDirectory() as directory:
            target = Path(directory) / 'reviews.json'
            target.write_text(json.dumps(registry, ensure_ascii=False), encoding='utf-8')
            with patch.object(phase_audit, 'PHASE_DATE_REVIEW_FILE', target):
                with self.assertRaisesRegex(ValueError, '未关联到本阶段日期或本事件的出处'):
                    event_association_summary(battle)

    def test_phase_event_date_audit_detects_the_archived_red25_stage_mismatch(self):
        battle = '红军长征-红二十五军长征-1934.11.16至1935.09.16'
        with patch.object(historical_initial, 'versions', return_value=[{'version': '1.6.1'}]):
            prior = event_association_summary(battle)
        original = next(stage for stage in prior['phase_event_coverage']
                        if stage['phase_id'] == 'dushu_first_contact')
        relationships = {row['operation_id']: row for row in original['event_date_comparisons']}
        meeting = relationships['LM09-RED25-yongping-reunion-0916']
        self.assertEqual(meeting['relation'], 'disjoint')
        self.assertEqual(meeting['phase_bounds'], ['1934-11-26', '1934-11-26'])
        self.assertEqual(meeting['event_bounds'], ['1935-09-16', '1935-09-17'])
        self.assertEqual(relationships['LM09-RED25-dushu-evening-breakout-1126']['relation'], 'partial_overlap')

        current = self.by_battle[battle]['event_association']
        for stage in current['phase_event_coverage']:
            for event in stage['event_date_comparisons']:
                self.assertEqual(event['relation'], 'within_phase')

    def test_phase_event_date_bounds_keep_approximate_and_open_dates_unresolved(self):
        from tools.qa.history_process_audit import archival_day_bounds

        cases = {
            '1935年6月12日至9月12日': ['1935-06-12', '1935-09-12'],
            '1938年6月至10月': ['1938-06-01', '1938-10-31'],
            '1943年10月至1945年3月': ['1943-10-01', '1945-03-31'],
            '1938年6月下旬至10月': None,
            '1935年9月16日至17日': ['1935-09-16', '1935-09-17'],
            '1935年12月31日至1936年1月2日': ['1935-12-31', '1936-01-02'],
            '1945.08至1945.09': ['1945-08-01', '1945-09-30'],
            '1938年6月': ['1938-06-01', '1938-06-30'],
            '1940.02': ['1940-02-01', '1940-02-29'],
            '1937.08.13至1937.11.12': ['1937-08-13', '1937-11-12'],
            '1941.02.29': None,
            '1951-06-04至06-06': ['1951-06-04', '1951-06-06'],
            '1938-09-17夜至18日': ['1938-09-17', '1938-09-18'],
            '1938-10-09夜至10日3时（论文记述）': ['1938-10-09', '1938-10-10'],
            '1938-12-31夜至2日3时': None,
            '1935-09-16至1935-09-17 夜间': ['1935-09-16', '1935-09-17'],
            '1935-03-21至1935-03-22 21日晚起': ['1935-03-21', '1935-03-22'],
            '1935-03-21至1935-03-22 20日晚起': None,
            '1938-10-06；13时下反攻令，15时指挥所命令（论文转引）': ['1938-10-06', '1938-10-06'],
            '1938-09-17，15时、17时许及夜23时': ['1938-09-17', '1938-09-17'],
            '1934-12-01 3时半；S29公开回顾所载': ['1934-12-01', '1934-12-01'],
            '1938-10-10，拂晓前': ['1938-10-10', '1938-10-10'],
            '1934-11-30 午后或晚间，公开回顾异文': ['1934-11-30', '1934-11-30'],
            '1938-10-10；25时（论文记述）': None,
            '1938-10-10 7时；次日继续': None,
            '1934-11-26 逐日行程，出发和抵达钟点未载': ['1934-11-26', '1934-11-26'],
            '1935年2月30日': None,
            '1935年12月31日至2日': None,
            '1935年9月16日前后': None,
            '1945年4月下旬': None,
            '1938-09-07起，布防确时未载': None,
            '1934-11-29 当日起；未载统一钟点': None,
            '1938-10-10及其后；论文未给统一终止钟点': None,
            '公元前260年（确日未载）': None,
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(archival_day_bounds(label), expected)

    def test_stage_index_names_unrecorded_phases_and_addresses_bound_entries(self):
        unrecorded = 0
        for row in self.rows:
            battle = row['battle']
            association = row['event_association']
            archive = history_replay.pin(battle, version=association['latest_source_version'])
            definition = archive['initial']['definition']
            definition_phases = definition['phases']
            stages = association['phase_event_coverage']
            self.assertEqual([stage['phase_id'] for stage in stages], [phase['id'] for phase in definition_phases])
            for stage, phase in zip(stages, definition_phases):
                self.assertEqual(stage['registered_event_ids'], [op['id'] for op in phase.get('operations', [])])
                self.assertEqual(stage['has_declared_window'], 'execution_window' in phase)
                self.assertEqual(stage['phase_scope'], phase['scope'])
                self.assertEqual(stage['phase_citations'], [
                    {**ref, 'title': definition['sources'][ref['source_id']]['title'],
                     'url': definition['sources'][ref['source_id']]['url']} for ref in phase['evidence']])
                self.assertEqual(stage['binding_gaps'], [], (battle, stage['phase_id']))
                if not stage['registered_event_ids']:
                    self.assertEqual(stage['status'], 'no_registered_events')
                    unrecorded += 1
                    continue
                self.assertEqual(stage['status'], 'registered_events_bound')
                for frame in stage['frames']:
                    event = archive['pack']['events'][frame['entry_number'] - 1]
                    self.assertEqual(event['historical_binding'], {
                        'operation_id': frame['operation_id'], 'phase_id': phase['id']})
            self.assertEqual(sum(len(stage['frames']) for stage in stages), association['source_events_bound'])
        self.assertGreater(unrecorded, 0)

    def test_latest_archives_do_not_step_back_between_disjoint_known_dates(self):
        for battle, row in self.by_battle.items():
            with self.subTest(battle=battle):
                self.assertEqual(row['event_association']['date_reversals'], [])
                self.assertEqual(row['event_association']['date_scope_review_stale'], [])

    def test_date_reversal_audit_reports_cursors_even_with_an_uncertain_date_between(self):
        cases = (
            ('抗日战争-第二次长沙会战-1941.09.07至1941.10.09', '1.2.0', 5,
             '1941-10-09 · 当日', '1941-09-07 06时至14时'),
            ('抗日战争-徐州会战总览-1938.01至1938.05', '1.3.1', 3,
             '1938-04-07 · 当日', '1938-03-24至1938-03-28'),
        )
        for battle, version, reference, reference_date, current_date in cases:
            with (self.subTest(battle=battle),
                  patch.object(historical_initial, 'versions', return_value=[{'version': version}])):
                historical = event_association_summary(battle)
                self.assertEqual(historical['date_reversals'], [{
                    'reference_entry_number': reference, 'reference_date_label': reference_date,
                    'entry_number': 6, 'date_label': current_date,
                }])

    def test_counting_bound_frames_does_not_promote_keys_on_pin_failure(self):
        with patch.object(history_replay, 'pin', side_effect=ValueError('invalid source pin')):
            summary = event_association_summary(LAZIKOU)
        self.assertEqual(summary['event_source'], 'base_dataset')
        self.assertGreater(summary['source_events_with_event_key'], 0)
        self.assertEqual(summary['source_events_bound'], 0)
        self.assertEqual(summary['source_events_unbound'], summary['source_event_count'])
        self.assertEqual(summary['pin_error'], 'invalid source pin')
        self.assertTrue(all(row['status'] == 'pin_failed' for row in summary['event_binding_gaps']))
        self.assertEqual(summary['source_event_review_counts']['integrity_issue'], summary['source_event_count'])
        self.assertEqual(summary['source_event_review_counts']['unassessed'], 0)
        self.assertEqual(summary['event_document_context_by_binding'], {
            'bound': {'with_document': 0, 'without_document': 0, 'links': 0},
            'unbound': {'with_document': 0, 'without_document': summary['source_event_count'], 'links': 0},
        })

    def test_review_counts_distinguish_context_and_reviewed_entries_from_open_items(self):
        totals = dict.fromkeys(('unassessed', 'reviewed_separate', 'document_context', 'integrity_issue'), 0)
        for row in self.rows:
            summary = row['event_association']
            saved_reviews = {item['entry_number']: item for item in summary['same_day_binding_review']
                             if item['review'] is not None}
            expected = dict.fromkeys(totals, 0)
            for gap in summary['event_binding_gaps']:
                if gap['status'] != 'missing_event_key':
                    status = 'integrity_issue'
                elif gap.get('related_documents'):
                    status = 'document_context'
                elif gap['entry_number'] in saved_reviews or gap.get('independent_review'):
                    status = 'reviewed_separate'
                else:
                    status = 'unassessed'
                self.assertEqual(gap['review_status'], status, (row['battle'], gap['entry_number']))
                expected[status] += 1
            self.assertEqual(summary['source_event_review_counts'], expected)
            self.assertEqual(sum(expected.values()), summary['source_events_unbound'])
            self.assertEqual(sum(expected.values()) + summary['source_events_bound']
                             + summary['source_archive_documents'], summary['source_event_count'])
            for status, count in expected.items():
                totals[status] += count
        self.assertGreater(totals['unassessed'], 0)
        self.assertGreater(totals['reviewed_separate'], 0)
        self.assertGreater(totals['document_context'], 0)
        self.assertEqual(totals['integrity_issue'], 0)

    def test_document_context_audit_counts_bound_and_unbound_frames_separately(self):
        from tools.qa import history_process_audit

        total = {'bound': [0, 0, 0], 'unbound': [0, 0, 0]}
        for row in self.rows:
            report = row['event_association']
            documents = {item['entry_number'] - 1: item for item in report['archive_documents']}
            groups = {
                'bound': [frame for stage in report['phase_event_coverage'] for frame in stage['frames']],
                'unbound': report['event_binding_gaps'],
            }
            seen = set()
            with self.subTest(battle=row['battle']):
                for group, frames in groups.items():
                    count = links = 0
                    for frame in frames:
                        related = frame.get('related_documents', [])
                        count += bool(related)
                        links += len(related)
                        for link in related:
                            target = documents[link['cursor']]
                            self.assertEqual(link['id'], target['archive_entry_id'])
                            self.assertEqual(link['date_label'], target['date_label'])
                            self.assertTrue(all(ref['locator'] and ref['url'] for ref in link['sources']))
                            backlinks = [ref for ref in target['related_context']
                                         if ref['cursor'] == frame['entry_number'] - 1]
                            self.assertEqual(len(backlinks), 1)
                            self.assertEqual(backlinks[0]['date_label'], frame['date_label'])
                            self.assertEqual(backlinks[0].get('relation'), link.get('relation'))
                            seen.add((link['cursor'], frame['entry_number'] - 1))
                    metrics = report['event_document_context_by_binding'][group]
                    self.assertEqual(metrics, {'with_document': count, 'without_document': len(frames) - count,
                                               'links': links})
                    total[group][0] += count
                    total[group][1] += len(frames) - count
                    total[group][2] += links
                self.assertEqual(seen, {(cursor, ref['cursor']) for cursor, doc in documents.items()
                                        for ref in doc.get('related_context', [])})
                self.assertEqual(report['source_events_with_document_context'],
                                 report['event_document_context_by_binding']['unbound']['with_document'])
        self.assertEqual(history_process_audit.event_document_context_totals(self.rows), {
            group: dict(zip(('with_document', 'without_document', 'links'), counts, strict=True))
            for group, counts in total.items()})
        self.assertGreater(total['bound'][0], 0)
        self.assertGreater(total['unbound'][0], 0)
        self.assertGreater(total['unbound'][2], total['unbound'][0])

    def test_wanjialing_context_audit_uses_validated_reference_index(self):
        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        healthy = self.by_battle[battle]['event_association']
        self.assertEqual(healthy['event_document_context_by_binding']['unbound']['with_document'], 0)
        pin = history_replay.pin(battle, version=healthy['latest_source_version'])
        comparison_count = sum(
            bool(history_replay.preview_pinned(pin, cursor)['replay'].get('related_documents'))
            for cursor, event in enumerate(pin['pack']['events']) if event.get('historical_binding')
        )
        self.assertEqual(healthy['event_document_context_by_binding']['bound']['with_document'], comparison_count)
        with patch.object(history_replay, 'preview_pinned', side_effect=AssertionError('整包预览重复校验')):
            report = event_association_summary(battle)
        self.assertEqual(report['source_event_review_counts']['integrity_issue'], 0)
        self.assertEqual(report['source_events_bound'], healthy['source_events_bound'])
        self.assertEqual(report['event_document_context_by_binding']['bound']['with_document'], comparison_count)
        frames = (frame for stage in report['phase_event_coverage'] for frame in stage['frames'])
        target, = [frame for frame in frames if frame['operation_id'] == 'WJL-Oct6-redeployment']
        self.assertIn('wjl-army74-oct3-6-map', {link['id'] for link in target['related_documents']})

    def test_event_document_review_csv_indexes_events_and_preserves_evidence_granularity(self):
        rows = event_document_review_rows(self.rows)
        self.assertEqual(len(rows), sum(row['event_association']['source_events_bound'] for row in self.rows))
        addresses = {(row['battle'], row['version'], row['entry_number']) for row in rows}
        self.assertEqual(len(addresses), len(rows))
        self.assertTrue(all(row['source_pack_hash'] and row['event_sources'] for row in rows))
        july5, = [row for row in rows if row['operation_id'] == 'LM15-Jul5-organization']
        self.assertEqual(july5['review_status'], 'unit_place_date_candidate')
        self.assertEqual(july5['position_review_status'], 'reference_only')
        self.assertFalse(july5['deployment_verified'])
        linked, = july5['document_comparisons']
        self.assertEqual(linked['document_id'], 'ganzi-front2-order-july5')
        mention, = linked['unit_place_mentions']
        self.assertEqual((mention['unit_id'], mention['place'], mention['event_extent']),
                         ('re.red.front2', '甘孜', 'reference'))
        other, = [row for row in rows if row['operation_id'] == 'WJL-Oct6-redeployment']
        self.assertEqual(other['review_status'], 'context_only')
        self.assertTrue(any(row['review_status'] == 'no_linked_document' for row in rows))
        archived = next(
            event for row in phase_evidence_review_rows(self.rows) for event in row['bound_events']
            if event['operation_id'] == july5['operation_id']
        )
        self.assertEqual(list(archived), ['entry_number', 'operation_id', 'date_label', 'related_documents'])
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'evidence.csv'
            write_event_document_review_csv(path, [july5])
            with path.open(encoding='utf-8-sig', newline='') as handle:
                exported, = csv.DictReader(handle)
            self.assertEqual(json.loads(exported['document_comparisons']), [linked])
            self.assertEqual(json.loads(exported['event_sources']), july5['event_sources'])
            self.assertEqual(exported['position_review_status'], 'reference_only')

    def test_independent_historical_reviews_apply_without_creating_event_bindings(self):
        cases = {
            '淞沪会战': {'1937-11-08', '1937-11-11', '1937-11-12'},
            '武汉会战': {'1938-10-24', '1938-10-25'},
            '懋功会师': {
                '1935-06-29', '1935-07-18', '1935-07-21', '1935-08-15', '1935-08-19',
                '1935-08-24至1935-08-26', '1935-08-29', '1935-09-02',
                '1935-09-09及随后', '1935-09-11',
            },
            '抗美援朝-第二次战役': {'1950-12-24'},
            '抗美援朝-第一次战役': {'1950-11-05'},
            '抗美援朝-第三次战役': {'1951-01-04'},
            '缅北滇西反攻总览': {'1945-01-27', '1945年3月'},
            '湘西会战': {'1945-04-09'},
            '甘孜会师': {'1936-09-01', '1936-10-07至1936-10-08'},
            '红二十五军长征': {'1934-11-16', '1934-12-10', '1935-09-15'},
            '直罗镇战役': {'1935-11-21至1935-11-26'},
        }
        for label, expected in cases.items():
            battle = next(battle for battle in self.by_battle if label in battle)
            association = self.by_battle[battle]['event_association']
            with self.subTest(battle=battle):
                reviews = [gap for gap in association['event_binding_gaps'] if gap.get('independent_review')]
                self.assertEqual({gap['date_label'].split(' · ')[0] for gap in reviews}, expected)
                self.assertFalse(association.get('independent_review_stale'))
                self.assertTrue(all(gap['review_status'] == ('document_context' if gap.get('related_documents')
                                                             else 'reviewed_separate')
                                    and gap['status'] == 'missing_event_key' and not gap['event_key']
                                    for gap in reviews))

    def test_independent_review_rejects_unrelated_citation_and_flags_changed_record(self):
        from tools.qa import history_process_audit as process_audit

        gap = {'status': 'missing_event_key', 'entry_number': 1,
               'sources': [{'id': 'A', 'url': 'https://example.org', 'locator': '第3页'}]}
        original = {'date': '1935-09-02', 'event': '召开会议'}
        digest = historical_initial.digest(original)
        note = {'reason': '原记录提供日级记录。', 'source_ids': ['B']}
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'reviews.json'

            def save():
                path.write_text(json.dumps({'format': 'independent-source-reviews-1',
                                           'profiles': {'test': {digest: note}}}), encoding='utf-8')

            with patch.object(process_audit, 'INDEPENDENT_SOURCE_REVIEW_FILE', path):
                save()
                with self.assertRaisesRegex(ValueError, '出处'):
                    process_audit._annotate_independent_source_reviews([gap], [original], 'test')
                note['source_ids'] = ['A']
                save()
                changed = {**original, 'date': '1935-09-03'}
                self.assertEqual(process_audit._annotate_independent_source_reviews([gap], [changed], 'test'), [digest])
                self.assertNotIn('independent_review', gap)
                gap['related_documents'] = [{'id': 'diary'}]
                self.assertEqual(process_audit._annotate_independent_source_reviews([gap], [original], 'test'), [])
                self.assertEqual(gap['independent_review']['evidence'], gap['sources'])

    def test_yongping_organization_keeps_the_original_review_and_discards_unproven_inheritance(self):
        from gentactix import historical_operations, historical_reviews

        battle = next(name for name in self.by_battle if '红二十五军长征' in name)
        previous = history_replay.pin(battle, version='1.6.5')
        current = history_replay.pin(battle, version='1.6.6')
        op_id = 'LM09-RED25-yongping-formation-reference-0918'
        cursor, = [i for i, row in enumerate(current['pack']['events']) if row.get('event_key') == op_id]
        history = history_replay.preview_pinned(current, cursor)['replay']
        record = history['event']
        operation = history['source_operation']
        original = previous['pack']['events'][cursor]
        self.assertEqual(original, {k: v for k, v in record.items() if k not in ('event_key', 'historical_binding')})
        self.assertEqual(previous['pack']['events'][:cursor], current['pack']['events'][:cursor])
        self.assertEqual(previous['pack']['events'][cursor + 1:], current['pack']['events'][cursor + 1:])
        self.assertEqual(operation['date']['label'], '1935-09-18')
        self.assertTrue(all(unit['extent'] == 'reference' for unit in operation['unit_scopes'].values()))
        self.assertFalse(history['event_binding_status']['live_deployment'])
        expected = {('r25.red.army25', 'r25.red.div75'), ('r25.red.army26', 'r25.red.div78'),
                    ('r25.red.army27', 'r25.red.div81')}
        self.assertEqual({(row['from_unit_ids'][0], row['to_unit_ids'][0]) for row in operation['transitions']},
                         expected)
        definitions = current['initial']['definition']
        phase = next(p for p in definitions['phases'] if p['id'] == operation['phase_id'])
        self.assertTrue(phase['archive_only'])
        self.assertNotIn('execution_window', phase)
        coverage = historical_initial.direct_children_coverage(definitions['units'])['r25.red.corps15']
        self.assertTrue(coverage['unlisted_membership_unknown'])
        self.assertEqual(coverage['coverage_status'], 'partial')
        self.assertEqual({child['id'] for child in coverage['registered_direct_children']},
                         {target for _, target in expected})
        old_ids = {unit['id'] for unit in previous['initial']['definition']['units']}
        for unit in definitions['units']:
            if unit['id'] not in old_ids:
                presence = {row['phase_id']: row['status'] for row in unit['presence']}
                self.assertEqual(presence[phase['id']], 'unverified')
                self.assertEqual(presence['campaign_reference'], 'outside_scope')
                self.assertEqual(presence['yongping_reunion'], 'later_participant')
                self.assertTrue(all(fact['value'] is None for fact in unit['facts'].values()))
        for phase_id in ('dushu_first_contact', 'dushu_evening', 'yongping_reunion'):
            old = historical_operations.partition({**previous['initial'], 'phase_id': phase_id})
            latest = historical_operations.partition({**current['initial'], 'phase_id': phase_id})
            self.assertEqual(old, latest, phase_id)
        with self.assertRaisesRegex(ValueError, '史料附录'):
            historical_operations.partition({**current['initial'], 'phase_id': phase['id']})
        archive = self.by_battle[battle]['event_association']
        self.assertFalse(archive.get('independent_review_stale'))
        bound = next(frame for stage in archive['phase_event_coverage']
                     for frame in stage['frames'] if frame['operation_id'] == op_id)
        review = historical_reviews.match(original, history_replay.event_citations(original),
                                          historical_reviews.read_profile('LM09-red25'))
        self.assertIsNotNone(review)
        self.assertEqual(bound['independent_review'], review)
        world = history_replay.frame_pinned(current, 0)
        receipt, = history_replay.event_observation(world, {'query': op_id})['events']
        self.assertEqual(receipt['archive_review']['event_digest'], review['event_digest'])
        self.assertEqual(receipt['archive_review']['reason'], review['reason'])
        self.assertEqual(len(receipt['transitions']), 3)
        earlier, = history['related_phase_events']
        self.assertEqual(earlier['phase']['relation'], 'earlier')

    def test_relinked_editorial_review_requires_exact_binding_and_original_digest(self):
        from gentactix import historical_reviews

        raw = {'date_label': '1935-09-18', 'event': '史料原文'}
        expected = historical_initial.digest(raw)
        evidence = [{'id': 'A', 'url': 'https://example.org', 'locator': '第6页'}]
        registry = {expected: {'reason': '原记录说明', 'source_ids': ['A']}}
        event = {**raw, 'event_key': 'op', 'historical_binding': {'operation_id': 'op', 'phase_id': 'appendix'}}
        operation = {'id': 'op', 'phase_id': 'appendix', 'replay_event_digest': expected}
        self.assertIsNotNone(historical_reviews.match(event, evidence, registry, operation=operation))
        self.assertIsNone(historical_reviews.match(event, evidence, registry))
        self.assertIsNone(historical_reviews.match({**event, 'event': '改写'}, evidence, registry, operation=operation))
        self.assertIsNone(historical_reviews.match(event, evidence, registry, operation={**operation, 'phase_id': 'wrong'}))
        self.assertIsNone(historical_reviews.match(event, evidence, registry,
                                                    operation={**operation, 'replay_event_digest': '0' * 64}))

    def test_independent_review_validates_supplementary_publication_fields(self):
        from gentactix import historical_reviews

        event = {'date': '1935-07-21', 'event': '会议记载'}
        digest = historical_initial.digest(event)
        source = {'id': 'EXT', 'title': '公开会期纪事', 'url': 'https://example.org/supplement',
                  'locator': '芦花会议段', 'scope': '只用于会期日历'}
        citation = {'id': 'S26', 'title': '主档案', 'url': 'https://example.org/chapter', 'locator': '第12章'}
        note = {'reason': '独立复核意见', 'source_ids': ['S26']}
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'reviews.json'
            def read(refs):
                value = {'format': historical_reviews.FORMAT, 'profiles': {
                    'test': {digest: {**note, 'supplementary_evidence': refs}},
                }}
                path.write_text(json.dumps(value), encoding='utf-8')
                return historical_reviews.read_profile('test', path)
            review = historical_reviews.match(event, [citation], read([source]))
            self.assertEqual(review['evidence'], [citation])
            self.assertEqual(review['supplementary_evidence'], [source])
            for malformed in (None, [], [source, source], [dict(source, id='S26')],
                              [dict(source, url='file:///unsafe')], [dict(source, scope=' ')],
                              [dict(source, url='https://user:pass@example.org/chapter')]):
                with self.subTest(refs=malformed), self.assertRaisesRegex(ValueError, '补充出处'):
                    read(malformed)

    def test_invalid_archive_document_without_event_key_is_an_integrity_issue(self):
        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        healthy = self.by_battle[battle]['event_association']
        with patch.object(history_replay, 'preview_pinned', side_effect=AssertionError('整包预览重复校验')):
            self.assertEqual(event_association_summary(battle), healthy)
        archive = history_replay.pin(battle, version=healthy['latest_source_version'])
        document, = [event for event in archive['pack']['events'] if event.get('archive_entry_id') == 'tokyo-bay-instrument']
        self.assertFalse(document.get('event_key'))
        document['event'] += '伪造正文'
        with (patch.object(history_replay, 'pin', return_value=archive),
              self.assertRaisesRegex(ValueError, '文书史料条目与固定档案不一致')):
            event_association_summary(battle)

    def test_unbound_entries_have_reproducible_addresses_and_source_references(self):
        for battle, row in self.by_battle.items():
            summary = row['event_association']
            gaps = summary['event_binding_gaps']
            self.assertEqual(len(gaps), summary['source_events_unbound'], battle)
            self.assertEqual(len({item['entry_number'] for item in gaps}), len(gaps), battle)
            archive = history_replay.pin(battle, version=summary['latest_source_version'])['pack']
            self.assertEqual(summary['event_dataset_hash'], archive['dataset_hash'], battle)
            citations = [ref for event in archive['events'] for ref in history_replay.event_citations(event)]
            self.assertEqual(summary['citation_count'], len(citations), battle)
            self.assertEqual(summary['citations_missing_id'], sum(not ref.get('id') for ref in citations), battle)
            self.assertEqual(summary['citations_missing_locator'], sum(not ref.get('locator') for ref in citations), battle)
            self.assertEqual(summary['citation_locator_gaps'], [
                {'entry_number': i, 'date_label': event['date_label'], 'source_id': cite.get('id'),
                 'title': cite['title'], 'url': cite.get('url')}
                for i, event in enumerate(archive['events'], start=1)
                for cite in history_replay.event_citations(event) if not cite.get('locator')
            ], battle)
            for item in gaps:
                event = archive['events'][item['entry_number'] - 1]
                self.assertEqual(item['status'], 'missing_event_key', battle)
                self.assertEqual(item['date_label'], event['date_label'], battle)
                self.assertEqual(item['precision'], event['precision'], battle)
                self.assertIsNone(item['event_key'], battle)
                original_locators = event.get('source_locator', {})
                for source, reference in zip(event['sources'], item['sources'], strict=True):
                    self.assertEqual(reference['title'], source['title'], battle)
                    self.assertEqual(reference.get('url'), source.get('url'), battle)
                    self.assertEqual(reference.get('locator'), source.get('locator')
                                     or original_locators.get(source.get('id')), battle)
        self.assertGreater(sum(len(row['event_association']['event_binding_gaps']) for row in self.rows), 0)

    def test_event_audit_uses_numeric_version_order(self):
        real = history_replay.pin(LAZIKOU, version='1.1.0')
        versions = [{'version': '1.10.0'}, {'version': '1.9.0'}]
        with (patch.object(historical_initial, 'versions', return_value=versions),
              patch.object(history_replay, 'pin', return_value=real) as pin):
            summary = event_association_summary(LAZIKOU)
        self.assertEqual(summary['latest_source_version'], '1.10.0')
        pin.assert_called_once_with(LAZIKOU, version='1.10.0')

    def test_locator_gaps_are_counted_separately_from_unbound_source_events(self):
        reunion = self.by_battle['红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22']['event_association']
        self.assertGreater(reunion['source_events_unbound'], 0)
        self.assertEqual(reunion['unbound_events_missing_source_locator'], 0)
        for row in self.rows:
            summary = row['event_association']
            self.assertEqual(summary['unbound_events_missing_source_locator'], sum(
                not any(ref.get('locator') for ref in gap['sources'])
                for gap in summary['event_binding_gaps']), row['battle'])

    def test_all_unbound_frames_have_at_least_one_source_locator(self):
        for row in self.rows:
            with self.subTest(battle=row['battle']):
                association = row['event_association']
                self.assertEqual(association['event_source'], 'pinned_version')
                self.assertEqual(association['unbound_events_missing_source_locator'], 0)

    def test_korean_campaigns_have_per_frame_citation_locators(self):
        campaigns = [name for name in self.by_battle if name.startswith('抗美援朝-')]
        self.assertEqual(len(campaigns), 9)
        for battle in campaigns:
            with self.subTest(battle=battle):
                association = self.by_battle[battle]['event_association']
                for frame in association['event_binding_gaps']:
                    self.assertTrue(frame['sources'] and all(source.get('locator') for source in frame['sources']), frame)

    def test_reunion_binds_one_frame_per_source_event_and_retains_the_dated_report(self):
        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        old = history_replay.pin(battle, version='1.3.0')
        new = history_replay.pin(battle, version='1.5.0')
        self.assertEqual(len(new['pack']['events']), len(old['pack']['events']) - 7)
        self.assertEqual(new['initial']['definition']['units'], old['initial']['definition']['units'])
        by_id = {entry['event_key']: i for i, entry in enumerate(new['pack']['events']) if entry.get('event_key')}
        self.assertEqual(len(by_id), 8)
        reorganization = history_replay.preview_pinned(new, by_id['LM15-Jul5-organization'])['replay']
        operation = reorganization['source_operation']
        self.assertEqual(operation['places'][0]['name'], '甘孜')
        self.assertIsNone(operation['places'][0]['position'])
        self.assertTrue(all(scope['extent'] == 'reference' for scope in operation['unit_scopes'].values()))
        self.assertFalse(reorganization['event_binding_status']['live_deployment'])
        meeting = new['pack']['events'][by_id['LM15-Oct22-jiangtai-meeting']]
        dispatch = new['pack']['events'][by_id['LM15-Oct22-arrival-report']]
        self.assertNotIn('24时', meeting['date_label'])
        self.assertIn('24时', dispatch['date_label'])
        self.assertTrue(history_replay.event_citations(dispatch)[0]['locator'])

    def test_reunion_comparisons_preserve_published_differences_and_old_frames(self):
        cases = {
            '懋功会师': ('1.4.2', '1.4.3', {
                'LM06-Jun12-dawei-reunion': {
                    'maogong-dawei-june12-telegram-print', 'maogong-dawei-june12-xh-account'},
            }),
            '红二十五军长征': ('1.6.4', '1.6.5', {
                'LM09-RED25-yongping-reunion-0916': {
                    'red25-yongping-arrival-and-reunion-review', 'red25-yongping-sept15-archive-article'},
                'LM09-RED25-yongping-organization-decision-0917': {'red25-yongping-sept18-notice-reference'},
            }),
            '甘孜会师': ('1.5.7', '1.5.8', {
                'LM15-Oct22-jiangtai-meeting': {'reunion-jiangtai-oct22-xh-account'},
                'LM15-Oct23-xinglong-meeting': {'reunion-xinglong-oct23-xh-account'},
            }),
        }
        for title, (old_version, new_version, mappings) in cases.items():
            battle = next(name for name in self.by_battle if title in name)
            old = history_replay.pin(battle, version=old_version)
            new = history_replay.pin(battle, version=new_version)
            with self.subTest(battle=battle):
                documents = set().union(*mappings.values())
                self.assertEqual([entry for entry in new['pack']['events']
                                  if entry.get('archive_entry_id') not in documents], old['pack']['events'])
                for field in ('units', 'phases'):
                    self.assertEqual(new['initial']['definition'][field], old['initial']['definition'][field])
                cursor_by_event = {entry['event_key']: i for i, entry in enumerate(new['pack']['events'])
                                   if entry.get('event_key')}
                for event_id, expected in mappings.items():
                    frame = history_replay.preview_pinned(new, cursor_by_event[event_id])['replay']
                    self.assertFalse(frame['event_binding_status']['live_deployment'])
                    self.assertEqual({doc['id'] for doc in frame['related_documents']}, expected)
                    for doc in frame['related_documents']:
                        self.assertEqual(doc['relation'], 'comparison')
                        back = history_replay.preview_pinned(new, doc['cursor'])['replay']['related_context']
                        self.assertEqual([row['cursor'] for row in back], [cursor_by_event[event_id]])

        by_event = {row['operation_id']: row for row in event_document_review_rows(self.rows)}
        dawei = by_event['LM06-Jun12-dawei-reunion']
        self.assertNotIn('12时', dawei['frame_date_label'])
        self.assertEqual(dawei['review_status'], 'unit_place_date_candidate')
        yongping = by_event['LM09-RED25-yongping-reunion-0916']
        dates = {doc['document_id']: doc['reported_date_checks'] for doc in yongping['document_comparisons']}
        self.assertEqual([row['operation_relation'] for row in dates['red25-yongping-arrival-and-reunion-review']],
                         ['disjoint', 'within_phase'])
        self.assertEqual(dates['red25-yongping-sept15-archive-article'][0]['operation_relation'], 'disjoint')
        ja = by_event['LM15-Oct22-jiangtai-meeting']['document_comparisons'][0]['unit_place_mentions']
        self.assertEqual({row['unit_id'] for row in ja}, {'re.red.front2', 're.red.corps2'})
        xl = by_event['LM15-Oct23-xinglong-meeting']['document_comparisons'][0]['unit_place_mentions']
        self.assertEqual({row['unit_id'] for row in xl}, {'re.red.corps6'})

    def test_event_date_comparison_agrees_in_timeline_and_native_retrieval_without_checkpoint_fields(self):
        battle = next(name for name in self.by_battle if '红二十五军长征' in name)
        key = 'LM09-RED25-yongping-reunion-0916'
        for version in ('1.6.4', '1.6.5'):
            pinned = history_replay.pin(battle, version=version)
            cursor = next(i for i, event in enumerate(pinned['pack']['events']) if event.get('event_key') == key)
            world = history_replay.frame_pinned(pinned, cursor)
            original = historical_initial.digest(world)
            timeline = history_replay.timeline_context(world)
            preview = history_replay.preview_pinned(pinned, cursor)
            retrieval = history_replay.event_observation(world, {'query': key})
            row, = retrieval['events']
            self.assertEqual(timeline, preview['timeline'])
            self.assertNotIn('related_document_dates', world['history_replay'])
            self.assertNotIn('related_document_dates', preview['replay'])
            self.assertEqual(historical_initial.digest(world), original)
            self.assertEqual(timeline.get('related_document_dates'), row.get('related_document_dates'))
            if version == '1.6.4':
                self.assertNotIn('related_document_dates', timeline)
                continue
            documents = {comparison['document_id']: comparison['items']
                         for comparison in timeline['related_document_dates']}
            sequence = documents['red25-yongping-arrival-and-reunion-review']
            self.assertEqual([item['frame_relation'] for item in sequence], ['disjoint', 'within_phase'])
            difference, = documents['red25-yongping-sept15-archive-article']
            self.assertEqual(difference['frame_relation'], 'disjoint')
            self.assertEqual(difference['sources'][0]['id'], 'LM09_YONGPING_HB_ARCHIVE')

    def test_reception_keeps_the_august_statement_separate_from_regional_records(self):
        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        latest = self.by_battle[battle]['event_association']['latest_source_version']
        new = history_replay.pin(battle, version=latest)
        statement, = [entry for entry in new['pack']['events'] if entry.get('archive_entry_id') == 'august-9-public-statement']
        self.assertTrue(statement['date_label'].startswith('1945-08-09'))
        self.assertFalse(statement.get('historical_binding'))
        self.assertTrue(any('600' in ref.get('locator', '') for ref in history_replay.event_citations(statement)))
        cursor, = [i for i, entry in enumerate(new['pack']['events']) if entry['date_label'].startswith('1945-08-23')]
        reception = history_replay.preview_pinned(new, cursor)['replay']['source_operation']
        self.assertEqual(reception['id'], 'AJ20-RECEPTION-zhangjiakou-entry-0823')
        self.assertEqual(reception['phase_id'], 'reference')
        self.assertTrue(all(scope['extent'] == 'reference' for scope in reception['unit_scopes'].values()))
        self.assertEqual(reception['places'][0]['name'], '张家口')
        self.assertIsNone(reception['places'][0]['position'])

    def test_armistice_followup_separates_proposal_exchange_and_meeting_dates(self):
        battle = '抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27'
        old = history_replay.pin(battle, version='1.4.7')
        new = history_replay.pin(battle, version='1.4.8')
        previous, definition = (item['initial']['definition'] for item in (old, new))
        self.assertEqual(definition['units'], previous['units'])
        self.assertEqual(definition['phases'][:-2], previous['phases'])
        expected = {
            'armistice-political-conference-recommendation': '1953-07-27 · 未载钟点',
            'korea-direct-repatriation-19530805': '1953-08-05 · 未载钟点',
            'korea-direct-repatriation-cutoff-19530815': '1953-08-15 · 未载钟点',
            'un-resolution-711a-19530828': '1953-08-28 · 未载钟点',
            'geneva-korea-first-plenary-19540426': '1954-04-26 · 15:10',
            'geneva-korea-final-plenary-19540615': '1954-06-15 · 15:05',
        }
        events = new['pack']['events']
        self.assertEqual([event for event in events if event.get('archive_entry_id') not in expected],
                         old['pack']['events'])
        world = history_replay.frame_pinned(new, 0)
        for identity, label in expected.items():
            with self.subTest(identity=identity):
                row, = history_replay.document_observation(world, {'query': identity})['documents']
                self.assertEqual(row['date_label'], label)
                self.assertTrue(all(ref['locator'] for ref in row['sources']))
                preview = history_replay.preview_pinned(new, row['entry_number'] - 1)['replay']
                self.assertFalse(preview.get('source_operation'))
                for edge in row['related_documents']:
                    related = history_replay.preview_pinned(new, edge['cursor'])['replay']
                    self.assertIn(identity, {link['id'] for link in related['related_documents']})
        figures = history_replay.figure_observation(world, {'query': '第75号报告所列累计交接人数'})['figures']
        self.assertEqual([(row['value'], row['archive_entry_id']) for row in figures], [
            (29630, 'korea-direct-repatriation-cutoff-19530815'),
            (4376, 'korea-direct-repatriation-cutoff-19530815'),
        ])
        self.assertNotEqual(figures[0]['scope'], figures[1]['scope'])
        for stage in ('armistice_repatriation_followup', 'armistice_political_conference'):
            definition_phase = historical_initial.initial(battle, stage, version='1.4.8')['historical_initial']
            with self.assertRaisesRegex(ValueError, '史料附录'):
                historical_initial.require_computable_phase(definition_phase)

    def test_jiangxi_and_changheng_keep_ceremony_print_and_report_dates_separate(self):
        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        old = history_replay.pin(battle, version='1.6.7')
        current = history_replay.pin(battle, version='1.6.8')
        old_definition, definition = (item['initial']['definition'] for item in (old, current))
        self.assertEqual(definition['units'], old_definition['units'])
        self.assertEqual([p for p in definition['phases'] if not p.get('archive_only')],
                         [p for p in old_definition['phases'] if not p.get('archive_only')])
        frames = current['pack']['events']
        expected = {
            'nanchang-instrument-presentation-0914': ('1945-09-14 · 未载钟点', '日'),
            'changsha-ceremony-0915': ('1945-09-15 · 未载钟点', '日'),
            'nanchang-dispatch-print-1003': ('1945-10-03 · 未载钟点', '日'),
            'nanchang-dispatch-print-1004': ('1945-10-04 · 未载钟点', '日'),
            'changhengyue-report-december': ('1945年12月', '月'),
        }
        self.assertEqual([row for row in frames if row.get('archive_entry_id') not in expected],
                         old['pack']['events'])
        world = history_replay.frame_pinned(current, 0)
        for document_id, (label, precision) in expected.items():
            with self.subTest(document_id=document_id):
                hit, = history_replay.document_observation(world, {'query': document_id})['documents']
                self.assertEqual((hit['date_label'], hit['precision']), (label, precision))
                self.assertTrue(hit['sources'][0]['locator'])
                preview = history_replay.preview_pinned(current, hit['entry_number'] - 1)['replay']
                self.assertNotIn('source_operation', preview)
                for relation in hit['related_documents']:
                    related = history_replay.preview_pinned(current, relation['cursor'])['replay']
                    self.assertIn(document_id, {item['id'] for item in related['related_documents']})
        followup = 'regional_reception_followup_documents'
        result = history_replay.document_observation(world, {'phase_id': followup})
        self.assertEqual([row['id'] for row in result['documents']], list(expected)[2:])
        with self.assertRaisesRegex(ValueError, '史料附录'):
            historical_initial.require_computable_phase(historical_initial.initial(
                battle, followup, version='1.6.8')['historical_initial'])
        by_phase = {row['phase_id']: row for row in
                    self.by_battle[battle]['event_association']['phase_event_coverage']}
        comparisons = by_phase[followup]['document_date_comparisons']
        self.assertEqual({row['relation'] for row in comparisons}, {'within_phase'})

    def test_reception_document_phases_resolve_frozen_entries_as_readonly(self):
        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        archive = history_replay.pin(battle, version='1.6.8')
        old = history_replay.pin(battle, version='1.6.5')
        report = self.by_battle[battle]['event_association']
        latest = history_replay.pin(battle, version=report['latest_source_version'])
        entries = {event['archive_entry_id']: i for i, event in enumerate(archive['pack']['events'], start=1)
                   if 'archive_entry_id' in event}
        latest_entries = {event['archive_entry_id']: i for i, event in enumerate(latest['pack']['events'], start=1)
                          if 'archive_entry_id' in event}
        for phase_id, baseline_count in (('surrender_documents', 9), ('regional_reception_documents', 10)):
            base_phase = next(phase for phase in archive['initial']['definition']['phases'] if phase['id'] == phase_id)
            latest_phase = next(phase for phase in latest['initial']['definition']['phases'] if phase['id'] == phase_id)
            self.assertEqual(len(base_phase['archive_document_ids']), baseline_count)
            expected = latest_phase['archive_document_ids']
            self.assertTrue(set(base_phase['archive_document_ids']) <= set(expected))
            stage = next(phase for phase in report['phase_event_coverage'] if phase['phase_id'] == phase_id)
            self.assertEqual([row['document_id'] for row in stage['archive_document_entries']], expected)
            self.assertFalse(stage['registered_event_ids'])
            self.assertTrue(stage['archive_only'])
            self.assertTrue(all(latest_entries[row['document_id']] == row['entry_number']
                                for row in stage['archive_document_entries']))
            comparisons = stage['document_date_comparisons']
            self.assertEqual(len(comparisons), len(expected))
            for row in comparisons:
                self.assertEqual(row['kind'], 'direct_document')
                self.assertEqual(row['relation'], 'within_phase')
                self.assertEqual(row['comparison_date'], row['document_date'])
                self.assertEqual(latest_entries[row['document_id']], row['entry_number'])
            if phase_id == 'surrender_documents':
                notices = next(row for row in comparisons
                               if row['document_id'] == 'august-10-11-reception-notices-account')
                self.assertEqual(notices['comparison_bounds'], ['1945-08-10', '1945-08-11'])
            with self.assertRaisesRegex(ValueError, '史料附录'):
                historical_initial.require_computable_phase({**archive['initial'], 'phase_id': phase_id})
        shanghai = history_replay.preview_pinned(archive, entries['shanghai-ceremony-0911'] - 1)['replay']
        self.assertEqual({row['date_label'].split(' · ')[0] for row in shanghai['related_documents']},
                         {'1945-08-20', '1945-09-19'})
        self.assertFalse(shanghai.get('source_operation'))
        old_ids = {row.get('archive_entry_id') for row in old['pack']['events']}
        self.assertNotIn('shanghai-ceremony-0911', old_ids)
        self.assertEqual([row for row in archive['pack']['events'] if row.get('archive_entry_id') in old_ids],
                         old['pack']['events'])

    def test_huining_telegram_records_the_document_date_and_preserves_prior_entries(self):
        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        previous = history_replay.pin(battle, version='1.5.0')
        archive = history_replay.pin(battle, version='1.5.1')
        definition = archive['initial']['definition']
        self.assertEqual(definition['units'], previous['initial']['definition']['units'])
        self.assertEqual(definition['phases'][:-1], previous['initial']['definition']['phases'])
        events = archive['pack']['events']
        document_id = 'huining-congratulations-telegram-1010'
        cursor, = [i for i, event in enumerate(events) if event.get('archive_entry_id') == document_id]
        self.assertEqual(events[:cursor] + events[cursor + 1:], previous['pack']['events'])
        entry = history_replay.preview_pinned(archive, cursor)['replay']
        self.assertEqual(entry['event']['date_label'], '1936-10-10 · 未载钟点')
        self.assertFalse(entry.get('source_operation'))
        self.assertFalse(entry.get('document_places'))
        citations = history_replay.event_citations(entry['event'])
        self.assertEqual({cite['id'] for cite in citations}, {'LM15_DSWX_FACSIMILE', 'LM15_GSDA_TELEGRAM'})
        self.assertIn('10月22日', entry['event']['event'])
        stage = definition['phases'][-1]
        self.assertEqual(stage['archive_document_ids'], [document_id])
        with self.assertRaisesRegex(ValueError, '史料附录'):
            historical_initial.require_computable_phase({**archive['initial'], 'phase_id': stage['id']})
        stages = self.by_battle[battle]['event_association']['phase_event_coverage']
        comparisons = next(item['document_date_comparisons'] for item in stages if item['phase_id'] == stage['id'])
        self.assertEqual([(item['document_id'], item['relation']) for item in comparisons],
                         [(document_id, 'within_phase')])

    def test_single_side_archive_can_append_a_readonly_document_stage(self):
        from copy import deepcopy

        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        definition = deepcopy(historical_initial.definition(battle, '1.5.0'))
        entry, = definition['archive_entries']
        definition['phases'].append({
            'id': 'diary_appendix', 'label': '日记附录', 'archive_only': True,
            'date': {'label': entry['date'], 'precision': 'day', 'evidence': entry['evidence']},
            'scope': '只读查看日记', 'evidence': entry['evidence'], 'archive_document_ids': [entry['id']],
        })
        self.assertTrue(historical_initial.validate_definition(definition))
        definition['phases'][1].pop('interaction')
        with self.assertRaisesRegex(ValueError, '单方仅限'):
            historical_initial.validate_definition(definition)

    def test_hadapu_diary_and_later_narrative_keep_independent_provenance(self):
        battle = '红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22'
        previous = history_replay.pin(battle, version='1.5.1')
        archive = history_replay.pin(battle, version='1.5.2')
        identity = 'hadapu-diary-sept1'
        events = archive['pack']['events']
        cursor, = [i for i, event in enumerate(events) if event.get('archive_entry_id') == identity]
        self.assertEqual(events[:cursor] + events[cursor + 1:], previous['pack']['events'])
        diary = history_replay.preview_pinned(archive, cursor)['replay']
        self.assertEqual(diary['event']['date_label'], '1936-09-01 · 未载钟点')
        source = history_replay.event_citations(diary['event'])[0]
        self.assertIn('《两当县志》', source['title'])
        self.assertIn('第807页', source['locator'])
        self.assertIn('影像', source['facsimile_review'])
        self.assertFalse(source['original_archive_examined'])
        self.assertFalse(diary.get('source_operation'))
        original, = diary['related_context']
        narrative = history_replay.preview_pinned(archive, original['cursor'])['replay']
        self.assertEqual([(row['id'], row['cursor']) for row in narrative['related_documents']],
                         [(identity, cursor)])
        self.assertFalse(narrative.get('source_operation'))
        association = self.by_battle[battle]['event_association']
        latest = history_replay.pin(battle, version=association['latest_source_version'])
        latest_cursor = next(i for i, event in enumerate(latest['pack']['events'])
                             if event.get('archive_entry_id') == identity)
        latest_diary = history_replay.preview_pinned(latest, latest_cursor)['replay']
        latest_reference, = latest_diary['related_context']
        self.assertEqual(latest_reference['id'], original['id'])
        self.assertEqual(latest['pack']['events'][latest_reference['cursor']], narrative['event'])
        gap = next(row for row in association['event_binding_gaps']
                   if row['entry_number'] == latest_reference['cursor'] + 1)
        self.assertEqual(gap['review_status'], 'document_context')
        self.assertTrue(gap['independent_review'])
        self.assertFalse(association.get('independent_review_stale'))
        stage = next(item for item in association['phase_event_coverage'] if item['phase_id'] == 'hadapu_diary_archive')
        self.assertEqual([(item['document_id'], item['relation']) for item in stage['document_date_comparisons']],
                         [(identity, 'within_phase')])

    def test_document_phase_rejects_non_archive_stage_and_unknown_or_duplicate_ids(self):
        from copy import deepcopy

        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        original = historical_initial.definition(battle, '1.6.6')
        for changed in ({'archive_only': False},
                        {'archive_document_ids': ['missing']},
                        {'archive_document_ids': ['districts-designation', 'districts-designation']}):
            definition = deepcopy(original)
            definition['phases'][-1].update(changed)
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, '史料附录|文书阶段'):
                historical_initial.validate_definition(definition)

    def test_wuhan_civil_documents_distinguish_proposal_reply_and_planned_handover(self):
        battle = '抗日战争-武汉会战-1938.06至1938.10'
        previous = history_replay.pin(battle, version='1.6.3')
        archive = history_replay.pin(battle, version='1.6.4')
        new_ids = {'wh-refugee-zone-proposal-aug01', 'wh-refugee-zone-diplomatic-reply-oct17'}
        events = archive['pack']['events']
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in new_ids],
                         previous['pack']['events'])
        self.assertEqual(archive['initial']['definition']['phases'][:-1], previous['initial']['definition']['phases'])
        stage = archive['initial']['definition']['phases'][-1]
        self.assertEqual(stage['id'], 'civilian_refugee_documents')
        self.assertTrue(stage['archive_only'])
        self.assertEqual(len(stage['archive_document_ids']), 5)
        dates = {row['archive_entry_id']: row['date_label'] for row in events if row.get('archive_entry_id') in new_ids}
        self.assertEqual(dates, {'wh-refugee-zone-proposal-aug01': '1938-08-01 · 未载钟点',
                                 'wh-refugee-zone-diplomatic-reply-oct17': '1938-10-17 · 未载钟点'})
        proposal_cursor, = [i for i, row in enumerate(events) if row.get('archive_entry_id') == 'wh-refugee-zone-proposal-aug01']
        proposal = history_replay.preview_pinned(archive, proposal_cursor)['replay']
        self.assertEqual({place['name'] for place in proposal['document_places']}, {'汉口', '武昌'})
        self.assertFalse(proposal.get('source_operation'))
        self.assertIn('wh-hankou-civil-report-oct25', {item['id'] for item in proposal['related_documents']})
        figures = [item for item in archive['pack']['figures'] if item.get('id') == 'wh-refugee-committee-named-members']
        self.assertEqual([(item['value'], item['archive_entry_id']) for item in figures],
                         [(9, 'wh-refugee-zone-proposal-aug01')])
        association = self.by_battle[battle]['event_association']
        report = next(s for s in association['phase_event_coverage'] if s['phase_id'] == stage['id'])
        self.assertEqual({item['relation'] for item in report['document_date_comparisons']}, {'within_phase'})

    def test_shanghai_closing_accounts_link_consular_documents_in_original_order(self):
        from copy import deepcopy

        battle = '抗日战争-淞沪会战-1937.08.13至1937.11.12'
        previous = history_replay.pin(battle, version='1.1.4')
        archive = history_replay.pin(battle, version='1.1.5')
        definition = archive['initial']['definition']
        self.assertEqual(definition['units'], previous['initial']['definition']['units'])
        self.assertEqual(definition['phases'][:-1], previous['initial']['definition']['phases'])
        stage = definition['phases'][-1]
        self.assertTrue(stage['archive_only'])
        self.assertNotIn('operations', stage)
        invalid = deepcopy(definition)
        del invalid['archive_context_links'][0]['document_source_id']
        with self.assertRaisesRegex(ValueError, '须明确登记原条目与文书出处'):
            historical_initial.validate_definition(invalid)
        mismatched = deepcopy(definition)
        mismatched['archive_context_links'][0]['document_source_id'] = 'SH_FRUS_737'
        with self.assertRaisesRegex(ValueError, '缺少唯一且可定位的固定出处'):
            history_replay._author_pack(battle, {**archive['initial'], 'definition': mismatched})
        expected = [('1937-11-08 · 当日', 'sh-withdrawal-report-nov09', '1937-11-09 · 18:00'),
                    ('1937-11-11 · 当日', 'sh-nantao-status-nov11', '1937-11-11 · 20:00'),
                    ('1937-11-12 · 当日', 'sh-nantao-status-nov12', '1937-11-12 · 20:00')]
        self.assertEqual(stage['archive_document_ids'], [doc for _, doc, _ in expected])
        frames = archive['pack']['events']
        self.assertEqual([frame for frame in frames if frame.get('archive_entry_id') not in stage['archive_document_ids']],
                         previous['pack']['events'])
        for date, document_id, reported in expected:
            with self.subTest(document=document_id):
                cursor, = [i for i, event in enumerate(frames) if event['date_label'] == date]
                record = history_replay.preview_pinned(archive, cursor)['replay']
                link, = record['related_documents']
                self.assertEqual(link['id'], document_id)
                self.assertEqual(link['relation'], 'comparison')
                self.assertEqual(len({item['url'] for item in link['sources']}), 2)
                document = history_replay.preview_pinned(archive, link['cursor'])['replay']
                self.assertEqual(document['event']['date_label'], reported)
                self.assertEqual(document['related_context'][0]['cursor'], cursor)
                self.assertFalse(document['event_binding_status']['live_deployment'])

    def test_wuhan_replay_distinguishes_withdrawal_and_announcement(self):
        battle = '抗日战争-武汉会战-1938.06至1938.10'
        previous = history_replay.pin(battle, version='1.6.8')
        archive = history_replay.pin(battle, version='1.6.9')
        self.assertEqual(archive['pack']['events'], previous['pack']['events'])
        self.assertEqual(archive['initial']['definition']['phases'], previous['initial']['definition']['phases'])
        self.assertEqual(archive['initial']['definition']['units'], previous['initial']['definition']['units'])
        frames = archive['pack']['events']
        cursor, = [i for i, event in enumerate(frames) if event['date_label'] == '1938-10-25 · 当日']
        record = history_replay.preview_pinned(archive, cursor)['replay']
        note, = record['related_documents']
        self.assertEqual(note['id'], 'wh-withdrawal-announcement-report-oct25')
        self.assertIn('上午', note['note'])
        self.assertIn('下午2时', note['note'])
        self.assertNotIn('source_operation', record)
        document = history_replay.preview_pinned(archive, note['cursor'])['replay']
        self.assertEqual(document['related_context'][0]['cursor'], cursor)
        self.assertEqual(document['document_places'][0]['unit_mentions'][0]['kind'], 'organization')

    def test_shanghai_nantao_documents_keep_opening_time_distinct_from_reporting(self):
        battle = '抗日战争-淞沪会战-1937.08.13至1937.11.12'
        previous = history_replay.pin(battle, version='1.1.3')
        archive = history_replay.pin(battle, version='1.1.4')
        old_definition = previous['initial']['definition']
        definition = archive['initial']['definition']
        self.assertEqual(definition['units'], old_definition['units'])
        self.assertEqual(definition['phases'][:-1], old_definition['phases'])
        stage = definition['phases'][-1]
        self.assertTrue(stage['archive_only'])
        self.assertEqual(stage['id'], 'nantao_refugee_documents')
        expected = {
            'sh-nantao-proclamation-nov03': ('1937-11-03 · 未载钟点', '日'),
            'sh-nantao-consular-report-nov03': ('1937-11-03 · 18:00', '钟点'),
            'sh-nantao-opening-nov09': ('1937-11-09 · 17:00', '钟点'),
        }
        events = archive['pack']['events']
        self.assertEqual({row['archive_entry_id']: (row['date_label'], row['precision']) for row in events
                          if row.get('archive_entry_id') in expected}, expected)
        self.assertEqual(set(stage['archive_document_ids']), set(expected))
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in expected],
                         previous['pack']['events'])
        cursor, = [i for i, row in enumerate(events) if row.get('archive_entry_id') == 'sh-nantao-opening-nov09']
        opening = history_replay.preview_pinned(archive, cursor)['replay']
        self.assertFalse(opening.get('source_operation'))
        self.assertEqual([place['name'] for place in opening['document_places']], ['南市'])
        self.assertEqual([row['id'] for row in opening['related_documents']], ['sh-nantao-proclamation-nov03'])
        figure, = [row for row in archive['pack']['figures'] if row.get('id') == 'sh-nantao-committee-listed']
        self.assertEqual((figure['value'], figure['archive_entry_id']), (7, 'sh-nantao-proclamation-nov03'))
        association = self.by_battle[battle]['event_association']
        report = next(row for row in association['phase_event_coverage'] if row['phase_id'] == stage['id'])
        self.assertEqual([item['relation'] for item in report['document_date_comparisons']], ['within_phase'] * 3)

    def test_guilin_civilian_records_keep_dates_and_population_scopes(self):
        battle = '抗日战争-豫湘桂战役总览-1944.04至1944.12'
        previous = history_replay.pin(battle, version='1.1.0')
        archive = history_replay.pin(battle, version='1.1.1')
        before = previous['initial']['definition']
        after = archive['initial']['definition']
        self.assertEqual(after['units'], before['units'])
        self.assertEqual(after['phases'][:-1], before['phases'])
        stage = after['phases'][-1]
        self.assertEqual(stage['id'], 'guilin_civilian_documents')
        self.assertTrue(stage['archive_only'])
        expected = {
            'ichigo-kweilin-report-may25': '1944-05-25 · 未载钟点',
            'ichigo-kunming-report-july25': '1944-07-25 · 未载钟点',
            'ichigo-guilin-evacuation-deadline': '1944-09-14 · 12:00',
        }
        events = archive['pack']['events']
        self.assertEqual(set(stage['archive_document_ids']), set(expected))
        documents = {row['archive_entry_id']: row for row in events if row.get('archive_entry_id') in expected}
        self.assertEqual({key: row['date_label'] for key, row in documents.items()}, expected)
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in expected],
                         history_replay._sort_dated_events(previous['pack']['events']))
        self.assertNotIn('ordering', previous['pack'])
        self.assertEqual(archive['pack']['ordering']['version'], 'dated-events-1')
        cursor, = [i for i, row in enumerate(events)
                   if row.get('archive_entry_id') == 'ichigo-kunming-report-july25']
        report = history_replay.preview_pinned(archive, cursor)['replay']
        self.assertFalse(report.get('source_operation'))
        self.assertEqual([place['name'] for place in report['document_places']], ['桂林', '昆明'])
        self.assertEqual([row['id'] for row in report['related_documents']], ['ichigo-kweilin-report-may25'])
        figure, = [row for row in archive['pack']['figures'] if row.get('id') == 'ichigo-us-civilians-arrived']
        self.assertEqual((figure['value'], figure['qualifier'], figure['archive_entry_id']),
                         (130, '约（人）', 'ichigo-kunming-report-july25'))
        self.assertIn('截至发报前一周', figure['scope'])
        self.assertIn('白人美国侨民', figure['scope'])
        self.assertNotIn('全市', figure['scope'])
        association = self.by_battle[battle]['event_association']
        coverage = next(row for row in association['phase_event_coverage'] if row['phase_id'] == stage['id'])
        self.assertEqual([item['relation'] for item in coverage['document_date_comparisons']], ['within_phase'] * 3)

    def test_archive_document_clock_rejects_invalid_time_and_unspecified_day(self):
        from copy import deepcopy

        battle = '抗日战争-武汉会战-1938.06至1938.10'
        original = historical_initial.definition(battle, '1.6.4')
        for changed in ({'time': '24:00'}, {'time': '7:30'}, {'time': None}, {'time': '17:00', 'date': None}):
            definition = deepcopy(original)
            entry = next(row for row in definition['archive_entries'] if row.get('date'))
            entry.update(changed)
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, '文书史料钟点'):
                historical_initial.validate_definition(definition)

    def test_same_day_review_keeps_independent_events_unbound(self):
        battle = '抗日战争-平型关伏击战-1937.09.25'
        summary = self.by_battle[battle]['event_association']
        reviews = summary['same_day_binding_review']
        self.assertGreaterEqual(len(reviews), 2)
        archive = history_replay.pin(battle, version=summary['latest_source_version'])['pack']
        for review in reviews:
            frame = archive['events'][review['entry_number'] - 1]
            self.assertFalse(frame.get('historical_binding'))
            self.assertEqual(review['day'], '1937-09-25')
            self.assertTrue(review['linked_frames'])
            for candidate in review['linked_frames']:
                linked = archive['events'][candidate['entry_number'] - 1]
                self.assertEqual(linked['historical_binding']['operation_id'], candidate['operation_id'])

    def test_same_day_review_links_audited_preservation_to_exact_evidence(self):
        battle = '红军长征-强渡乌江-1935.01.01至1935.01.06'
        summary = self.by_battle[battle]['event_association']
        candidates = summary['same_day_binding_review']
        self.assertTrue(candidates)
        self.assertEqual(summary['same_day_review_stale'], [])
        self.assertTrue(all(row['review']['disposition'] == 'keep_separate' for row in candidates))
        self.assertTrue(all(row['sources'] and row['linked_frames'][0]['sources'] for row in candidates))
        archive = history_replay.pin(battle, version=summary['latest_source_version'])
        first = candidates[0]
        archive['pack']['events'][first['entry_number'] - 1]['event'] += ' 校对版文字。'
        with patch.object(history_replay, 'pin', return_value=archive):
            revised = event_association_summary(battle)
        replacement = next(row for row in revised['same_day_binding_review']
                           if row['entry_number'] == first['entry_number'])
        self.assertIsNone(replacement['review'])
        self.assertIn(first['review_basis'], revised['same_day_review_stale'])
        self.assertNotEqual(replacement['review_basis'], first['review_basis'])

    def test_maogong_keeps_meetings_and_arrivals_distinct(self):
        battle = next(name for name in self.by_battle if '懋功会师' in name)
        old = history_replay.pin(battle, version='1.2.0')
        new = history_replay.pin(battle, version='1.4.1')
        self.assertEqual(len(new['pack']['events']), len(old['pack']['events']) - 2)
        self.assertEqual(new['initial']['definition']['units'], old['initial']['definition']['units'])
        entries = new['pack']['events']
        bound = {entry['event_key']: i for i, entry in enumerate(entries) if entry.get('event_key')}
        for key, places in [('LM06-Jun12-dawei-reunion', ['达维']),
                            ('LM06-Jun18-maogong-arrival', ['懋功']),
                            ('LM06-Aug4-shawo-headquarters', ['沙窝'])]:
            with self.subTest(key=key):
                preview = history_replay.preview_pinned(new, bound[key])['replay']
                record = preview['source_operation']
                self.assertEqual([item['name'] for item in record['places']], places)
                self.assertTrue(all(item['position'] is None for item in record['places']))
                self.assertTrue(all(scope['extent'] == 'reference' for scope in record['unit_scopes'].values()))
                self.assertFalse(preview['event_binding_status']['live_deployment'])
        self.assertLess(bound['LM06-Jun12-dawei-reunion'], bound['LM06-Jun18-maogong-arrival'])
        earlier, = [entry for entry in old['pack']['events'] if entry['date_label'].startswith('1935-08-24')]
        self.assertIn(earlier, entries)
        self.assertTrue(entries[bound['LM06-Aug27-baxi']]['date_label'].startswith('1935-08-27'))
        decision, = [entry for entry in entries if entry.get('archive_entry_id') == 'lianghekou-decision-june28']
        self.assertTrue(decision['date_label'].startswith('1935-06-28'))
        self.assertFalse(decision.get('historical_binding'))

    def test_maogong_document_chain_distinguishes_decision_notice_and_meeting(self):
        battle = next(name for name in self.by_battle if '懋功会师' in name)
        prior = history_replay.pin(battle, version='1.4.1')
        archive = history_replay.pin(battle, version='1.4.2')
        expected = {
            'maogong-maoergai-decision-aug20': ('1935-08-20', '543'),
            'maogong-maoergai-notice-aug24': ('1935-08-24', '547'),
            'maogong-ejie-decision-sept12': ('1935-09-12', '556'),
        }
        events = archive['pack']['events']
        self.assertEqual([row for row in events if row.get('archive_entry_id') not in expected],
                         prior['pack']['events'])
        self.assertEqual(archive['initial']['definition']['units'], prior['initial']['definition']['units'])
        cursors = {row['archive_entry_id']: i for i, row in enumerate(events) if row.get('archive_entry_id') in expected}
        self.assertEqual(set(cursors), set(expected))
        for identity, (day, page) in expected.items():
            with self.subTest(document=identity):
                view = history_replay.preview_pinned(archive, cursors[identity])['replay']
                self.assertEqual(view['event']['date_label'], day + ' · 未载钟点')
                self.assertIn('印刷第' + page + '页', view['event']['sources'][0]['locator'])
                self.assertFalse(view.get('source_operation'))
        decision = history_replay.preview_pinned(archive, cursors['maogong-maoergai-decision-aug20'])['replay']
        self.assertEqual({row['id'] for row in decision['related_documents']},
                         {'lianghekou-decision-june28', 'maogong-maoergai-notice-aug24'})
        self.assertEqual(len(decision['related_context']), 1)
        ejie = history_replay.preview_pinned(archive, cursors['maogong-ejie-decision-sept12'])['replay']
        self.assertEqual([row['name'] for row in ejie['document_places']], ['俄界'])
        arrival, = [row for row in self.by_battle[battle]['event_association']['event_binding_gaps']
                    if row['date_label'] == '1935-09-11 · 晚间']
        self.assertEqual(arrival['review_status'], 'reviewed_separate')

    def test_audit_uses_replay_binding_validation_and_identifies_bad_entries(self):
        latest = self.by_battle[LAZIKOU]['event_association']['latest_source_version']
        pinned = history_replay.pin(LAZIKOU, version=latest)
        number, event = next((i, event) for i, event in enumerate(pinned['pack']['events'], 1)
                             if event.get('historical_binding'))
        event['historical_binding']['phase_id'] = 'wrong-stage'
        key = event['event_key']
        with patch.object(history_replay, 'pin', return_value=pinned):
            summary = event_association_summary(LAZIKOU)
        self.assertEqual(summary['source_events_bound'],
                         self.by_battle[LAZIKOU]['event_association']['source_events_bound'] - 1)
        self.assertEqual(summary['source_events_invalid_bindings'], 1)
        self.assertEqual(summary['source_archive_documents'],
                         self.by_battle[LAZIKOU]['event_association']['source_archive_documents'])
        self.assertIn(key, summary['unresolved_event_keys'])
        gap = next(row for row in summary['event_binding_gaps'] if row['entry_number'] == number)
        self.assertEqual(gap['status'], 'invalid_binding')
        self.assertEqual(gap['event_key'], key)
        stage = next(row for row in summary['phase_event_coverage'] if key in row['registered_event_ids'])
        self.assertEqual(stage['status'], 'binding_gap')
        self.assertEqual(stage['binding_gaps'], [key])

    def test_report_preserves_frame_and_operation_date_ranges_for_review(self):
        summary = self.by_battle[LAZIKOU]['event_association']
        self.assertEqual(summary['source_events_bound'], 4)
        self.assertEqual(summary['source_events_unresolved_keys'], 0)
        item = next(row for row in summary['date_scope_differences']
                    if row['operation_id'] == 'LM08-LZ-follow-through-after-breakthrough')
        self.assertEqual(item['frame_day_range'], ['1935-09-16', '1935-09-17'])
        self.assertEqual(item['operation_day_range'], ['1935-09-17', '1935-09-17'])
        self.assertEqual(item['review']['disposition'], 'editorial_window')
        self.assertIn('追击结束时间未载', item['review']['reason'])
        self.assertEqual(set(item['review']['source_ids']), {'S11', 'S14'})
        self.assertEqual(summary['date_scope_review_stale'], [])

    def test_date_scope_review_does_not_apply_to_previous_source_wording(self):
        with patch.object(historical_initial, 'versions', return_value=[{'version': '1.1.2'}]):
            previous = event_association_summary(LAZIKOU)
        self.assertIsNone(previous['date_scope_differences'][0]['review'])
        self.assertEqual(len(previous['date_scope_review_stale']), 1)

    def test_wanjialing_wuhan_and_xiangjiang_keep_scoped_associations(self):
        w = self.by_battle['抗日战争-万家岭战役-1938.09下旬至1938.10']['event_association']
        u = self.by_battle['抗日战争-武汉会战-1938.06至1938.10']['event_association']
        x = self.by_battle['红军长征-湘江战役-1934.11.25至1934.12.01']['event_association']
        self.assertGreater(w['source_events_with_event_key'], 0)
        self.assertGreater(w['operations_with_unit_ids'], 0)
        self.assertGreater(w['operations_with_unit_scopes'], 0)
        self.assertGreater(u['operations_with_unit_scopes'], 0)
        self.assertGreater(x['operations_with_unit_ids'], 0)
        self.assertEqual(x['operations_with_unit_scopes'], x['latest_operation_count'])
        self.assertEqual(x['operation_scope_gap_count'], 0)

    def test_unknown_coordinates_are_not_promoted(self):
        for row in self.rows:
            association = row['event_association']
            self.assertLessEqual(association['operations_with_position_references'],
                                 association['operations_with_places'])
        summary = event_association_summary('抗日战争-万家岭战役-1938.09下旬至1938.10')
        self.assertGreaterEqual(summary['operations_with_places'], summary['operations_with_position_references'])

    def test_archival_place_audit_uses_the_frozen_reference_points(self):
        battle = '红军长征-湘江战役-1934.11.25至1934.12.01'
        healthy = self.by_battle[battle]['event_association']
        self.assertTrue(healthy['catalog_anchor_matches'])
        with patch.dict(anchors.STRATEGIC_NODES, clear=True):
            checked = event_association_summary(battle)
        self.assertEqual(checked['catalog_anchor_matches'], healthy['catalog_anchor_matches'])
        self.assertEqual(checked['operations_with_catalog_anchor_references'],
                         healthy['operations_with_catalog_anchor_references'])

    def test_catalog_anchor_reference_is_explicit_and_non_deploying(self):
        x = self.by_battle['红军长征-湘江战役-1934.11.25至1934.12.01']['event_association']
        self.assertGreater(x['operations_with_catalog_anchor_references'], 0)
        self.assertTrue(all(item['match'] in {'exact', 'scoped_suffix', 'scoped_alias'}
                            for item in x['catalog_anchor_matches']))
        self.assertTrue(all(item['anchor'].startswith('红军长征-')
                            for item in x['catalog_anchor_matches']))
        w = self.by_battle['抗日战争-万家岭战役-1938.09下旬至1938.10']['event_association']
        self.assertGreater(w['operations_with_catalog_anchor_references'], 0)
        self.assertTrue(any(item['place'] == '万家岭'
                            and item['match'] in {'exact', 'scoped_suffix', 'scoped_alias'}
                            for item in w['catalog_anchor_matches']))
        reunion = self.by_battle['红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22']
        association = reunion['event_association']
        self.assertGreater(association['operations_with_catalog_anchor_references'], 0)
        self.assertTrue(any(item['match'] == 'scoped_alias'
                            for item in association['catalog_anchor_matches']))
        iron = self.by_battle['抗美援朝-第五次战役-1951.04.22至1951.06.10']['event_association']
        self.assertGreaterEqual(iron['operations_with_catalog_anchor_references'], 4)
        iron_matches = iron['catalog_anchor_matches']
        self.assertTrue(any(item['place'] == '涟川山口' and item['match'] == 'scoped_alias'
                            for item in iron_matches))
        self.assertTrue(any(item['place'] == '铁原交通线' and item['match'] == 'scoped_alias'
                            for item in iron_matches))
        self.assertTrue(all(item['anchor'].startswith('抗美援朝-') for item in iron_matches))
        self.assertEqual(iron['event_source'], 'pinned_version')
        self.assertEqual(iron['source_keys_matching_latest_operations'],
                         iron['latest_operation_count'])

    def test_phase_scope_does_not_promote_tactical_positions(self):
        w = self.by_battle['抗日战争-万家岭战役-1938.09下旬至1938.10']
        self.assertGreater(w['event_association']['phase_scopes_with_center'], 0)
        self.assertTrue(w['capabilities']['historical_binding']['phase_scope'])
        self.assertEqual(w['event_association']['operations_with_position_references'], 5)
        self.assertIn('model_scope_limit', w['event_association']['phase_scope_kinds'])

    def test_unit_fact_gap_counts_are_explicit_and_read_only(self):
        for row in self.rows:
            gaps = row['event_association']['fact_gap_counts']
            self.assertEqual(set(gaps), {'personnel', 'equipment', 'position'})
            self.assertEqual(row['event_association']['unit_fact_gap_count'], sum(gaps.values()))
            self.assertGreaterEqual(gaps['personnel'], gaps['position'])
            self.assertGreaterEqual(gaps['equipment'], gaps['position'])

    def test_unit_fact_priority_counts_follow_operation_scope(self):
        w = self.by_battle['抗日战争-万家岭战役-1938.09下旬至1938.10']['event_association']
        self.assertEqual(set(w['unit_fact_priority_counts']), {'P1', 'P2', 'P3'})
        self.assertGreater(w['unit_fact_priority_counts']['P1'], 0)
        self.assertGreater(w['unit_fact_priority_counts']['P2'], 0)
        evidence = w['fact_gap_evidence_scope_counts']
        self.assertEqual(w['source_bound_fact_gap_count'], evidence['participant'])
        self.assertGreater(evidence['reference_only'], 0)
        self.assertEqual(evidence['needs_review'], 0)
        self.assertEqual(sum(evidence.values()), w['units_with_fact_gaps'])

    def test_authored_participation_without_a_frozen_binding_needs_review(self):
        profile = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        version = self.by_battle[profile]['event_association']['latest_source_version']
        definition = historical_initial.definition(profile, version)
        by_id = {row['id']: row for row in unit_fact_review_rows(definition, set())}
        unit = by_id['ww2.cn.division90']
        self.assertEqual((unit['fact_priority'], unit['evidence_scope']), ('P2', 'needs_review'))
        self.assertTrue(any(ref['extent'] == 'elements' for ref in unit['operation_refs']))
        self.assertTrue(all(not ref['replay_bound'] for ref in unit['operation_refs']))

    def test_operation_scope_gaps_are_reported_without_expanding_participation(self):
        w = self.by_battle['抗日战争-万家岭战役-1938.09下旬至1938.10']['event_association']
        self.assertEqual(w['operation_scope_gap_count'], 0)
        self.assertEqual(w['operation_scope_gaps'], [])

    def test_hierarchy_overlap_is_a_review_candidate_not_a_mutation(self):
        w = self.by_battle['抗日战争-万家岭战役-1938.09下旬至1938.10']['event_association']
        self.assertGreater(w['hierarchy_overlap_candidate_count'], 0)
        self.assertTrue(all(item['kind'] == 'parent_child_same_operation'
                            for item in w['hierarchy_overlap_candidates']))
        self.assertEqual(w['hierarchy_overlap_unresolved_count'], 0)
        self.assertTrue(all(item['disposition'] == 'reference_declared'
                            for item in w['hierarchy_overlap_candidates']))

    def test_capability_matrix_separates_code_support_from_history_binding(self):
        w = self.by_battle['抗日战争-万家岭战役-1938.09下旬至1938.10']['capabilities']
        self.assertTrue(all(w['code_support'].values()))
        self.assertTrue(w['historical_binding']['unit_scope'])
        self.assertTrue(w['historical_binding']['coordinate_reference'])
        self.assertTrue(w['executable_template']['campaign_window_registered'])
        self.assertFalse(w['executable_template']['full_campaign_model'])
        self.assertIn('代码存在不等于', w['scope'])

    def test_capability_matrix_covers_every_scenario_without_overclaiming(self):
        for row in self.rows:
            capabilities = row['capabilities']
            self.assertEqual(set(capabilities['code_support']), {
                'multi_axis', 'logistics_network', 'command_chain',
                'contact_and_bounds', 'terrain_and_routes',
                'crossing_network', 'air_operations',
            })
            self.assertTrue(all(capabilities['code_support'].values()), row['battle'])
            self.assertFalse(capabilities['executable_template']['full_campaign_model'],
                             row['battle'])
            self.assertIn('代码存在不等于', capabilities['scope'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
