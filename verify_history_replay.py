"""Strict source replay never calls a generative or combat executor."""
import copy
import unittest
import os
import tempfile
from unittest.mock import patch

from gentactix import adjudication_lib, historical_initial, historical_reviews, history_replay
from backend import afsim_history


class HistoricalReplayTests(unittest.TestCase):
    def test_iron_order_reception_and_dispatch_remain_separate_source_accounts(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'KW05-fifth')
        older, newer = (history_replay.pin(battle, version=v) for v in ('2.3.6', '2.3.7'))
        expected = {
            'kw05-iron-command-received-may27': [('1951-05-27', 'disjoint')],
            'kw05-iron-order-may28-printed': [('1951-05-28', 'within_phase')],
            'kw05-iron-may27-may28-separate-account': [('1951-05-27', 'disjoint'), ('1951-05-28', 'within_phase')],
        }
        a, b = (archive['initial']['definition'] for archive in (older, newer))
        for key in ('units', 'phases'):
            self.assertEqual(a[key], b[key])
        self.assertEqual(historical_reviews.parent_source_reviews(a), historical_reviews.parent_source_reviews(b))
        old_frames, new_frames = (archive['pack']['events'] for archive in (older, newer))
        self.assertEqual(old_frames, [row for row in new_frames if row.get('archive_entry_id') not in expected])
        self.assertEqual(len(new_frames) - len(old_frames), len(expected))
        event_key = 'KW05-Iron-order-May28-17'
        old_index, new_index = (next(i for i, row in enumerate(frames) if row.get('event_key') == event_key)
                                for frames in (old_frames, new_frames))
        old_view, new_view = (history_replay.preview_pinned(archive, index)
                              for archive, index in ((older, old_index), (newer, new_index)))
        self.assertEqual(old_view['replay']['event'], new_view['replay']['event'])
        self.assertEqual(new_view['replay']['event']['date_label'], '1951-05-28 17时')
        self.assertNotIn('related_documents', old_view['replay'])
        self.assertNotIn('related_phase_events', new_view['replay'])
        self.assertEqual({row['id'] for row in new_view['replay']['related_documents']}, set(expected))
        self.assertEqual({doc['document_id']: [(item['bounds'][0], item['frame_relation']) for item in doc['items']]
                          for doc in new_view['timeline']['related_document_dates']}, expected)

    def test_wanjialing_press_keeps_reception_dates_distinct_from_publication(self):
        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ07-wanjialing')
        older, newer = (history_replay.pin(battle, version=v) for v in ('2.3.13', '2.3.14'))
        old_definition, new_definition = (r['initial']['definition'] for r in (older, newer))
        for key in ('units', 'phases', 'archive_phase_links'):
            self.assertEqual(old_definition[key], new_definition[key])
        self.assertEqual(historical_reviews.parent_source_reviews(old_definition),
                         historical_reviews.parent_source_reviews(new_definition))
        expected = {
            'wjl-xinhua-oct12-nanchang-reception': ('南昌', '1938-10-10', '第3版'),
            'wjl-xinhua-oct12-changsha-reception': ('长沙', '1938-10-11', '第2版'),
        }
        prior_events, current_events = (r['pack']['events'] for r in (older, newer))
        self.assertEqual(prior_events, [e for e in current_events if e.get('archive_entry_id') not in expected])
        world = history_replay.frame_pinned(newer, 0)
        old_world = history_replay.frame_pinned(older, 0)
        for cursor, event in enumerate(current_events):
            identity = event.get('archive_entry_id')
            if identity not in expected:
                continue
            with self.subTest(document=identity):
                location, date, page = expected[identity]
                self.assertEqual(event['date'], '1938-10-12')
                self.assertEqual(event['precision'], '日')
                self.assertNotIn('historical_binding', event)
                self.assertIn(page, event['sources'][0]['locator'])
                preview = history_replay.preview_pinned(newer, cursor)['replay']
                self.assertNotIn('related_phase_events', preview)
                doc, = history_replay.document_observation(world, {'query': identity, 'limit': 1})['documents']
                self.assertEqual(doc['document_reported_dates'][0]['bounds'], [date, date])
                self.assertEqual(doc['document_places'][0]['name'], location)
                self.assertEqual(history_replay.document_observation(old_world, {'query': identity,
                                                                                  'limit': 1})['documents'], [])
        self.assertEqual(len(current_events) - len(prior_events), len(expected))

    def test_phase_chronology_reads_compact_dates_without_guessing_or_changing_frame_precision(self):
        for label, bounds in (
            ('1938-09-11夜至12日 · 1938-09-11夜至12日', ['1938-09-11', '1938-09-12']),
            ('1938-09-17至18日 · 1938-09-17至18日', ['1938-09-17', '1938-09-18']),
            ('1938-09-17至18日', ['1938-09-17', '1938-09-18']),
            ('1938-09-11夜至12日 · 另记14日', None),
            ('1938-09-19至12日', None),
            ('1938-09月中旬，17日前后', None),
            ('1938-02-28夜至29日', None),
        ):
            with self.subTest(label=label):
                self.assertEqual(history_replay._phase_link_day_bounds(label), bounds)
        self.assertIsNone(history_replay.event_day_bounds('1938-09-11夜至12日 · 1938-09-11夜至12日'))

    def test_wuhan_memoir_links_archival_stages_without_transferring_state(self):
        from gentactix import historical_boundaries

        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'AJ06-wuhan')
        earlier, later = (history_replay.pin(battle, version=v) for v in ('1.6.17', '1.6.18'))
        prior, updated = (item['initial']['definition'] for item in (earlier, later))
        for key in ('units', 'phases', 'coverage', 'event_order'):
            self.assertEqual(prior[key], updated[key], key)
        document_id = 'wuhan-song-fujin-shawo-chronology'
        original_events = earlier['pack']['events']
        self.assertEqual(original_events, [e for e in later['pack']['events']
                                           if e.get('archive_entry_id') != document_id])
        self.assertEqual(earlier['pack']['figures'], later['pack']['figures'])
        origin, target = 'WH-Fujin-withdrawal', 'WH-N17-mountain'
        old_positions, new_positions = ({e.get('event_key'): i for i, e in enumerate(archive['pack']['events'])}
                                        for archive in (earlier, later))
        new_world = history_replay.frame_pinned(later, 0)
        snapshot = copy.deepcopy(new_world)
        for event, peer in ((origin, target), (target, origin)):
            with self.subTest(event=event):
                old = history_replay.preview_pinned(earlier, old_positions[event])['replay']
                new = history_replay.preview_pinned(later, new_positions[event])['replay']
                self.assertNotIn('related_phase_events', old)
                link, = new['related_phase_events']
                self.assertEqual(link['id'], peer)
                self.assertEqual(link['cursor'], new_positions[peer])
                self.assertEqual(old['event']['date_label'], new['event']['date_label'])
                self.assertIn('不证明状态继承', link['note'])
                self.assertIn(document_id, {doc['id'] for doc in new['related_documents']})
        doc, = history_replay.document_observation(new_world, {'query': document_id, 'limit': 1})['documents']
        self.assertIn('不能按第36师全建制接续', doc['event'])
        self.assertEqual(doc['document_reported_dates'][0]['bounds'], ['1938-09-11', '1938-09-11'])
        reference = history_replay._archive_reference_index(later['pack'], later['initial'])
        relation, = historical_boundaries.stage_boundaries(
            ['sep2_12_fujinshan', 'northern_sep17_18'], later, reference)
        self.assertEqual((relation['status'], relation['carryover_status']),
                         ('chronology_link', 'not_established_by_archive'))
        reversed_definition = copy.deepcopy(updated)
        edge, = reversed_definition['archive_phase_links']
        edge['earlier_event_id'], edge['later_event_id'] = target, origin
        with self.assertRaisesRegex(ValueError, '前后日期须由固定条目明确区分'):
            history_replay._archive_reference_index(later['pack'], {'definition': reversed_definition})
        self.assertEqual(new_world, snapshot)

    def test_changping_transmitted_figures_preserve_each_chapter_scope(self):
        battle = '长平之战'
        old = history_replay.pin(battle, version='1.2.0')
        archive = history_replay.pin(battle, version='1.2.1')
        self.assertEqual(old['pack']['figures'], [])
        self.assertEqual(archive['pack']['events'], old['pack']['events'])
        self.assertEqual(archive['initial']['definition']['units'], old['initial']['definition']['units'])
        self.assertEqual(archive['initial']['definition']['phases'], old['initial']['definition']['phases'])
        world = history_replay.frame_pinned(archive, 0)
        rows = history_replay.figure_observation(world, {})['figures']
        self.assertEqual([(row['value'], row['sources'][0]['id']) for row in rows],
                         [(400000, 'CP_SHIJI_73'), (240, 'CP_SHIJI_73'),
                          (450000, 'CP_SHIJI_73'), (450000, 'CP_SHIJI_81')])
        self.assertTrue(all(row['evidence_status'] == 'received_text_with_disputes' for row in rows))
        self.assertTrue(all(row['sources'][0]['locator'] and not row['sources'][0]['original_archive_examined']
                            for row in rows))
        self.assertIn('遣还', rows[1]['metric'])
        self.assertIn('斩首与俘获', rows[2]['metric'])
        self.assertIn('所亡', rows[3]['metric'])
        self.assertIn('同属一部《史记》', rows[3]['note'])
        self.assertFalse(world['engagements'])

    def test_figure_link_requires_the_same_locatable_source_in_the_document(self):
        battle = '抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27'
        original = history_replay.pin(battle, version='1.4.6')['pack']
        for change in ('other_document', 'no_locator', 'different_url'):
            pack = copy.deepcopy(original)
            figure = pack['figures'][0]
            if change == 'other_document':
                figure['archive_entry_id'] = 'rhee-statement-on-prisoner-release'
            elif change == 'no_locator':
                figure['source_locator'].clear()
            else:
                figure['sources'][0]['url'] = 'https://example.com/different-document'
            pack['dataset_hash'] = history_replay._digest({key: val for key, val in pack.items()
                                                          if key != 'dataset_hash'})
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '数字与文书.*出处'):
                history_replay._validate_pack(pack)

    def test_preview_checks_figure_content_and_exact_link_against_the_selected_edition(self):
        battle = '抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27'
        original = history_replay.pin(battle, version='1.4.6')
        world = history_replay.frame_pinned(original, 0)
        for change in ({'archive_entry_id': 'armistice-entry-into-effect'}, {'value': 61}):
            snapshot = copy.deepcopy(original)
            pack = snapshot['pack']
            pack['figures'][0].update(change)
            pack['dataset_hash'] = history_replay._digest({key: val for key, val in pack.items()
                                                          if key != 'dataset_hash'})
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '数字.*固定档案'):
                history_replay.preview_pinned(snapshot, 0)
            edited_world = copy.deepcopy(world)
            edited_world['history_replay'].update(
                source_snapshot=pack, dataset_hash=history_replay._pinned_dataset_hash(pack, snapshot['initial']))
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '数字.*固定档案'):
                history_replay.figure_observation(edited_world, {})

    def test_archive_figure_validation_requires_known_unique_citations_and_units(self):
        battle = '抗美援朝-第二次战役-1950.11.07至1950.12.24'
        definition = history_replay.pin(battle, version='1.2.3')['initial']['definition']
        source = next(iter(definition['sources']))
        figure = {'id': 'test-count', 'side': '民众', 'metric': '登记人数', 'value': 0,
                  'qualifier': '人', 'scope': '特定登记窗口', 'note': '该期的登记数据',
                  'evidence_status': 'published_account',
                  'evidence': [{'source_id': source, 'locator': '统计表末行'}]}
        historical_initial.validate_definition({**definition, 'archive_figures': [figure]})
        for invalid in (
            {'value': True}, {'value': None}, {'value': -1}, {'qualifier': ''},
            {'evidence': [{'source_id': 'missing', 'locator': '统计表'}]},
            {'evidence': figure['evidence'] * 2},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                historical_initial.validate_definition({**definition, 'archive_figures': [{**figure, **invalid}]})
        with self.assertRaises(ValueError):
            historical_initial.validate_definition({**definition, 'archive_figures': [figure, figure]})

    def test_korean_humanitarian_figures_are_versioned_and_read_only(self):
        cases = (
            ('抗美援朝-第二次战役-1950.11.07至1950.12.24', '1.2.3', '1.2.4',
             [(91000, '人', None), (14000, '人', None)]),
            ('抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27', '1.4.5', '1.4.6',
             [(60, '天', 'armistice-signing'), (6, '席', 'armistice-signing')]),
        )
        for battle, older, newer, figures in cases:
            with self.subTest(battle=battle):
                previous = history_replay.pin(battle, version=older)
                current = history_replay.pin(battle, version=newer)
                self.assertEqual(history_replay.dataset(battle)['figures'], [])
                self.assertEqual(previous['pack']['figures'], [])
                self.assertEqual(current['pack']['events'], previous['pack']['events'])
                self.assertEqual(current['initial']['definition']['units'], previous['initial']['definition']['units'])
                self.assertEqual(current['initial']['definition']['phases'], previous['initial']['definition']['phases'])
                world = history_replay.frame_pinned(current, 0)
                snapshot = copy.deepcopy(world)
                response = history_replay.figure_observation(world, {})
                self.assertTrue(response['readonly'])
                self.assertEqual([(row['value'], row['qualifier'], row.get('archive_entry_id'))
                                  for row in response['figures']], figures)
                self.assertTrue(all(ref.get('locator') for row in response['figures'] for ref in row['sources']))
                self.assertEqual(world, snapshot)

    def test_seoul_figures_preserve_estimate_and_population_snapshot_scopes(self):
        cases = (
            ('抗美援朝-第三次战役-1950.12.31至1951.01.08', '1.2.3', '1.2.4',
             [('seoul-southbound-estimate', 1000000, '首尔及周边'),
              ('seoul-residents-present-jan4', 133094, '1951年1月4日')]),
            ('抗美援朝-第四次战役-1951.01.25至1951.04.21', '1.2.2', '1.2.3',
             [('seoul-population-apr8', 327705, '1951年4月8日')]),
        )
        for battle, older, newer, expected in cases:
            with self.subTest(battle=battle):
                previous = history_replay.pin(battle, version=older)
                current = history_replay.pin(battle, version=newer)
                self.assertEqual(previous['pack']['figures'], [])
                self.assertEqual(current['pack']['events'], previous['pack']['events'])
                for key in ('units', 'phases'):
                    self.assertEqual(current['initial']['definition'][key], previous['initial']['definition'][key])
                world = history_replay.frame_pinned(current, 0)
                observed = history_replay.figure_observation(world, {})
                for (identity, value, scope), row in zip(expected, observed['figures'], strict=True):
                    self.assertEqual((row['id'], row['value']), (identity, value))
                    self.assertIn(scope, row['scope'])
                    self.assertTrue(row['sources'][0]['locator'])
                    if identity == 'seoul-southbound-estimate':
                        self.assertIn('近', row['metric'])
                        self.assertIn('可能早于发报日', row['note'])
                        self.assertIn('脚注1', row['sources'][0]['locator'])

    def test_1951_relief_and_1952_negotiation_figures_retain_documentary_scope(self):
        cases = (
            ('抗美援朝-第五次战役-1951.04.22至1951.06.10', '2.3.1', '2.3.2',
             [('korea-relief-participating-governments', 43, None),
              ('korea-relief-original-offers-confirmed', 12, None)]),
            ('抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31', '1.2.2', '1.2.4',
             [('panmunjom-sept28-proposals', 3, 'panmunjom-recess-1952-10-08'),
              ('panmunjom-sept28-agreed-recess', 10, None)]),
        )
        for battle, older, newer, expected in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version=older)
                new = history_replay.pin(battle, version=newer)
                self.assertEqual(old['pack']['figures'], [])
                self.assertEqual(new['pack']['events'], old['pack']['events'])
                for key in ('units', 'phases'):
                    self.assertEqual(new['initial']['definition'][key], old['initial']['definition'][key])
                world = history_replay.frame_pinned(new, 0)
                rows = history_replay.figure_observation(world, {})['figures']
                self.assertEqual([(row['id'], row['value'], row.get('archive_entry_id')) for row in rows], expected)
                self.assertTrue(all(cite['locator'] for row in rows for cite in row['sources']))
                self.assertFalse(world['engagements'])
                if battle.startswith('抗美援朝-第五次'):
                    self.assertIn('承诺', rows[0]['note'])
                    self.assertIn('原先提出捐助的13个政府', rows[1]['scope'])
                else:
                    result = history_replay.document_observation(world, {'query': rows[0]['id']})
                    document, = result['documents']
                    self.assertEqual(document['id'], expected[0][2])
                    self.assertEqual(document['related_figures'][0]['figure_id'], expected[0][0])
                    self.assertIn('10月8日复会后的休会另计', rows[1]['note'])
                    self.assertTrue(all('第2项' in row['sources'][0]['locator'] for row in rows))

    def test_korean_relief_and_repatriation_figures_are_versioned_and_qualified(self):
        cases = (
            ('抗美援朝-第一次战役-1950.10.25至1950.11.05', '1.2.3', '1.2.4',
             'korea-relief-advisory-member-states', 5, '个',
             '1950年10月26日', '草案', '第6段', 'KW_UN_E_SR_425'),
            ('抗美援朝-夏秋季防御战役-1951.08.18至1951.10.22', '1.2.2', '1.2.3',
             'korea-civilian-refugees-recommended-release', 350, '人',
             '1951年10月16日', '约350人', '正文首段', 'KW_FRUS_1951_645'),
            ('抗美援朝-上甘岭战役-1952.10.14至1952.11.25', '1.2.2', '1.2.3',
             'india-proposed-neutral-states', 4, '个',
             '1952年11月8日', '转述', '第(2)项', 'KW_FRUS_1952_302'),
        )
        for battle, older, newer, identity, value, unit, date, caution, locator, source in cases:
            with self.subTest(battle=battle):
                old = history_replay.pin(battle, version=older)
                new = history_replay.pin(battle, version=newer)
                self.assertEqual(old['pack']['figures'], [])
                self.assertEqual(new['pack']['events'], old['pack']['events'])
                for key in ('units', 'phases'):
                    self.assertEqual(new['initial']['definition'][key], old['initial']['definition'][key])
                world = history_replay.frame_pinned(new, 0)
                row, = history_replay.figure_observation(world, {'query': identity})['figures']
                self.assertEqual((row['id'], row['value'], row['qualifier']), (identity, value, unit))
                self.assertEqual(row['evidence_status'], 'published_account')
                self.assertIn(date, row['scope'])
                self.assertIn(caution, row['note'])
                cite, = row['sources']
                self.assertEqual(cite['id'], source)
                self.assertIn(locator, cite['locator'])
                self.assertFalse(world['engagements'])

    def test_reception_counts_link_to_the_frozen_designation_record(self):
        battle = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
        older = history_replay.pin(battle, version='1.5.0')
        newer = history_replay.pin(battle, version='1.6.0')
        self.assertEqual(older['pack']['events'], newer['pack']['events'])
        self.assertEqual(older['initial']['definition']['units'], newer['initial']['definition']['units'])
        event, = [e for e in newer['pack']['events'] if e.get('archive_entry_id') == 'districts-designation']
        self.assertTrue(event['date_label'].startswith('1945-08-26'))
        rows = [f for f in newer['pack']['figures'] if f.get('archive_entry_id') == 'districts-designation']
        self.assertEqual([(f['value'], f['qualifier']) for f in rows], [(16, '个'), (100, '处')])
        self.assertTrue(all(f['sources'][0]['url'] == event['sources'][0]['url'] for f in rows))
        response = history_replay.figure_observation(history_replay.frame_pinned(newer, 0), {'query': '受降区'})
        self.assertTrue(any(f.get('archive_entry_id') == 'districts-designation' for f in response['figures']))
        forged = copy.deepcopy(newer['pack'])
        next(f for f in forged['figures'] if f.get('archive_entry_id'))['archive_entry_id'] = 'missing-document'
        forged['dataset_hash'] = history_replay._digest({k: v for k, v in forged.items() if k != 'dataset_hash'})
        with self.assertRaisesRegex(ValueError, '数字与文书关联'):
            history_replay._validate_pack(forged)

    def setUp(self):
        self.battle = '红军长征-湘江战役-1934.11.25至1934.12.01'

    def test_every_battle_has_sourced_frames(self):
        for battle in adjudication_lib.list_battles():
            pack = history_replay.dataset(battle)
            self.assertTrue(pack['events'], battle)
            for event in pack['events']:
                self.assertTrue(event['sources'], battle)
                self.assertTrue(event['precision'])

    def test_unknown_deployment_and_losses_stay_unknown(self):
        world = history_replay.frame(self.battle, 0)
        self.assertEqual(world['red_units'], [])
        self.assertEqual(world['blue_units'], [])
        self.assertNotIn('simulation_clock', world)
        self.assertNotIn('mission', world)
        self.assertNotIn('personnel', world)
        self.assertIn('未载钟点', world['current_time'])

    def test_restore_rejects_edited_event_and_synthetic_units(self):
        world = history_replay.frame(self.battle, 0)
        history_replay.validate(world)
        for edit in ('event', 'unit', 'cursor', 'extra'):
            value = copy.deepcopy(world)
            if edit == 'event': value['history_replay']['event']['event'] = '模型改写'
            if edit == 'unit': value['red_units'] = [{'name': '虚构兵团'}]
            if edit == 'cursor': value['history_replay']['cursor'] = 999
            if edit == 'extra': value['personnel'] = {'casualties': 0}
            with self.assertRaises(ValueError): history_replay.validate(value)

    def test_scene_is_static_source_replay_without_weapons(self):
        world = history_replay.frame(self.battle, 0)
        scene = afsim_history.compile_scene(world)
        self.assertIn('GTXHISTORY|', scene['script'])
        self.assertNotIn('WSF_GROUND_MOVER', scene['script'])
        self.assertNotIn('native_model', scene)
        self.assertEqual(scene['seconds'], 1)

    def test_native_failure_or_cancel_cannot_advance_original(self):
        world = history_replay.frame(self.battle, 0)
        session = {'battle_choice': self.battle, 'war_state': world}
        saved = copy.deepcopy(session)
        with patch('backend.afsim_world.run_scene', side_effect=RuntimeError('AFSIM unavailable')):
            with self.assertRaises(RuntimeError): afsim_history.execute(session, 1)
        self.assertEqual(session, saved)

    def test_open_prompts_do_not_force_historical_outcome(self):
        from gentactix import prompts
        self.assertIn('允许偏离历史', prompts.mode_instruction('open'))
        self.assertNotIn('未载细节标明推演', prompts.mode_instruction('replay'))

    def test_changping_citations_preserve_old_version_and_source_precision(self):
        battle = '长平之战'
        old = history_replay.pin(battle, version='1.1.0')
        current = history_replay.pin(battle, version='1.2.0')
        for field in ('units', 'phases'):
            self.assertEqual(old['initial']['definition'][field], current['initial']['definition'][field])
        self.assertEqual(history_replay.pin(battle)['initial']['version'], '1.0.0')

        old_entries = old['pack']['events'][:10]
        entries = current['pack']['events'][:11]
        self.assertEqual(len(old_entries), 10)
        self.assertEqual(len(entries), 11)
        self.assertFalse(any(c.get('locator') for e in old_entries for c in history_replay.event_citations(e)))
        for entry in entries:
            self.assertIsNone(history_replay.event_day_bounds(entry['date_label']))
            for citation in history_replay.event_citations(entry):
                self.assertTrue(citation.get('url'))
                self.assertTrue(citation.get('locator'))

        duration = entries[8]
        self.assertIn('四十六日', duration['event'])
        self.assertIn('四十余日', duration['event'])
        self.assertEqual({c['id'] for c in history_replay.event_citations(duration)},
                         {'CP_SHIJI_73', 'CP_SHIJI_81'})
        aftermath = history_replay.frame_pinned(current, 10)
        self.assertIn('不能相加', aftermath['history_replay']['event']['event'])
        self.assertNotIn('personnel', aftermath)
        self.assertNotIn('simulation_clock', aftermath)

    def test_wumeng_end_dates_distinguish_two_arrivals_and_later_meeting(self):
        battle = '红军长征-乌蒙山回旋战-1936.02.27至1936.03.28'
        old = history_replay.pin(battle, version='1.1.0')
        current = history_replay.pin(battle, version='1.2.0')
        for field in ('units', 'phases'):
            self.assertEqual(old['initial']['definition'][field], current['initial']['definition'][field])
        self.assertEqual(history_replay.pin(battle)['initial']['version'], '1.0.0')

        def linked_event(archive):
            event, = (event for event in archive['pack']['events'] if event.get('event_key'))
            return event

        self.assertEqual(linked_event(current), linked_event(old))
        events = current['pack']['events']
        self.assertEqual(len(events), len(old['pack']['events']) + 2)
        for event in events:
            self.assertTrue(all(cite.get('url') and cite.get('locator')
                                for cite in history_replay.event_citations(event)))
        closing_dates = (('1936-03-28', None),
                         ('1936-03-29', ['1936-03-29', '1936-03-29']),
                         ('1936-03-30', ['1936-03-30', '1936-03-30']))
        for event, (day, day_bounds) in zip(events[-3:], closing_dates, strict=True):
            self.assertTrue(event['date_label'].startswith(day + ' · '))
            self.assertEqual(history_replay.event_day_bounds(event['date_label']), day_bounds)
            self.assertEqual(event['precision'], '日')
            self.assertNotIn('event_key', event)
            self.assertNotIn('historical_binding', event)
        red_second, red_sixth, follow_up = events[-3:]
        self.assertIn('红二军团', red_second['event'])
        self.assertIn('红六军团', red_sixth['event'])
        self.assertIn('后续事件', follow_up['date_label'])
        self.assertTrue(any('3月2日至29日' in note for note in current['pack']['uncertainties']))

        world = history_replay.frame_pinned(current, len(events) - 1)
        self.assertFalse(world['history_replay']['event_binding_status']['live_deployment'])
        self.assertNotIn('simulation_clock', world)


class ReplayApiTests(unittest.TestCase):
    def setUp(self):
        from backend import main, harness_engine as h
        from fastapi.testclient import TestClient
        self.main, self.h = main, h
        self.temp = tempfile.TemporaryDirectory()
        self.patches = [patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': self.temp.name + '/sessions',
            'GENTACTIX_TRACE_DIR': self.temp.name + '/traces'}),
            patch('tools.afsim.launch.status', return_value={'available': True}),
            patch.object(h, 'enable_afsim_runtime'), patch.object(h, 'NATIVE_RUNTIME', True),
            patch.object(h, 'get_ai_response', side_effect=AssertionError('Planner must not run')),
            patch.object(h, 'get_ai_response_with_retry', side_effect=AssertionError('Generator must not run')),
            patch('backend.afsim_world.run_scene', side_effect=self.execute)]
        for p in self.patches: p.start()
        main._SESSIONS.clear()
        self.client = TestClient(main.app)
        self.request = {'scenario': '严格湘江史料回放', 'battle': '红军长征-湘江战役-1934.11.25至1934.12.01',
                        'execution_backend': 'afsim', 'simulation_mode': 'replay', 'time_step': '30分钟'}

    def tearDown(self):
        self.main._SESSIONS.clear()
        for p in reversed(self.patches): p.stop()
        self.temp.cleanup()

    def execute(self, session, scene, *_args):
        return {}, {'source': 'test_fixture', 'history_token': scene['history_token'],
                    'status': 'completed', 'returncode': 0, 'entity_count': len(scene['entities'])}

    def create(self):
        response = self.client.post('/api/sessions', json=self.request)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['session_id']

    def test_historical_only_native_route_and_source_frames(self):
        self.assertEqual(self.client.post('/api/sessions', json={**self.request, 'execution_backend': 'narrative'}).status_code, 422)
        sid = self.create()
        url = '/api/sessions/' + sid
        result = self.client.post(url + '/init')
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['war_state']['red_units'], [])
        self.assertIn('严格史料事件重现', result.json()['scenario'])
        total = result.json()['war_state']['history_replay']['total']
        for i in range(total - 1):
            result = self.client.post(url + '/next', json={'expected_turn': i})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()['war_state']['history_replay']['cursor'], i + 1)
        result = self.client.post(url + '/next', json={'expected_turn': total - 1})
        self.assertEqual(result.status_code, 409)
        self.assertEqual(self.main._SESSIONS[sid]['turn_count'], total - 1)

    def test_commands_stale_clicks_and_counterfactual_cannot_rewrite_history(self):
        sid = self.create(); url = '/api/sessions/' + sid
        self.assertEqual(self.client.post(url + '/init').status_code, 200)
        saved = copy.deepcopy(self.main._SESSIONS[sid]['war_state'])
        self.assertEqual(self.client.post(url + '/next', json={'expected_turn': 0, 'instruction': '改为全歼敌军'}).status_code, 422)
        self.assertEqual(self.client.post(url + '/next', json={'expected_turn': 1}).status_code, 409)
        self.assertEqual(self.client.post(url + '/counterfactual', json={'turn': 1}).status_code, 409)
        self.assertEqual(self.main._SESSIONS[sid]['war_state'], saved)
        self.assertEqual(self.client.post(url + '/next', json={'expected_turn': 0}).status_code, 200)
        self.assertEqual(self.client.post(url + '/next', json={'expected_turn': 0}).status_code, 409)

    def test_native_failure_is_atomic(self):
        sid = self.create(); url = '/api/sessions/' + sid
        self.assertEqual(self.client.post(url + '/init').status_code, 200)
        saved = copy.deepcopy(self.main._SESSIONS[sid]['war_state'])
        with patch('backend.afsim_world.run_scene', side_effect=RuntimeError('failed')):
            self.assertEqual(self.client.post(url + '/next', json={'expected_turn': 0}).status_code, 502)
        self.assertEqual(self.main._SESSIONS[sid]['war_state'], saved)


if __name__ == '__main__':
    unittest.main()
