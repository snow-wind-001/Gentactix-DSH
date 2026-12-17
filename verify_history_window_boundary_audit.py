"""Offline checks for the sealed classroom archive boundary inventory."""
import csv
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gentactix import campaign_windows, historical_initial, history_replay
from tools.qa import history_window_boundary_audit as audit


class BoundaryAuditTests(unittest.TestCase):
    def test_cheqiao_reported_twentieth_regiment_does_not_backdate_local_event(self):
        from gentactix import historical_reviews

        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id'] == 'AJ17-cheqiao')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.4.7', '1.4.8'))
        locality = 'cq-zhuweizi-twentieth-regiment-2021'
        object_history = 'cq-zhuweizi-red-first-company-2020'
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                                if e.get('archive_entry_id') not in {locality, object_history}])
        for field in ('phases', 'units', 'archive_phase_links', 'archive_context_links'):
            self.assertEqual(old['initial']['definition'].get(field), new['initial']['definition'].get(field))
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        record = {e['archive_entry_id']: refs[i]['document_reported_dates'] for i, e in enumerate(new['pack']['events'])
                  if e.get('archive_entry_id') in {locality, object_history}}
        self.assertEqual([r['bounds'] for r in record[locality]], [['1944-03-04', '1944-03-04']])
        self.assertEqual([r['bounds'] for r in record[object_history]], [['1944-02-07', '1944-02-07'], None])
        self.assertIn('大顺集', record[object_history][0]['scope'])
        self.assertEqual(record[object_history][1]['source_date_label'], '而后')
        editions = historical_reviews.read_parent_source_reviews()['AJ17-cheqiao']
        before, after = [editions[v]['parents']['ww2.cn.new4_division3'] for v in ('1.4.7','1.4.8')]
        self.assertEqual(after['archive_evidence'][:len(before['archive_evidence'])], before['archive_evidence'])
        self.assertEqual({r['archive_document_id'] for r in after['archive_evidence'][len(before['archive_evidence']):]},
                         {locality, object_history})
        self.assertTrue(after['source_uncertain'])
        self.assertIn('后出材料指向第20团', after['finding'])

    def test_cheqiao_planned_regiments_do_not_change_actual_roster(self):
        from gentactix import historical_reviews

        profile, parent = 'AJ17-cheqiao', 'ww2.cn.new4_division3'
        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id'] == profile)
        old, new = (history_replay.pin(battle, version=edition) for edition in ('1.4.6', '1.4.7'))
        docs = {'cq-seventh-brigade-two-regiments-plan', 'cq-su-memoir-third-division-account',
                'cq-ye-memoir-seventh-brigade-account'}
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                                if e.get('archive_entry_id') not in docs])
        for field in ('phases', 'units', 'archive_phase_links', 'archive_context_links'):
            self.assertEqual(old['initial']['definition'].get(field), new['initial']['definition'].get(field))
        editions = historical_reviews.read_parent_source_reviews()[profile]
        before, after = [editions[v]['parents'][parent] for v in ('1.4.6','1.4.7')]
        self.assertEqual(after['archive_evidence'][:len(before['archive_evidence'])], before['archive_evidence'])
        self.assertEqual({row['archive_document_id'] for row in after['archive_evidence'][len(before['archive_evidence']):]}, docs)
        self.assertIn('第19、20团', after['finding'])
        self.assertIn('未证实两个团都实际到场', after['finding'])
        self.assertTrue(after['source_uncertain'])
        current, previous = (history_replay.frame_pinned(archive, 0) for archive in (new, old))
        for identity in docs:
            row, = history_replay.document_observation(current, {'query': identity})['documents']
            dates = row['document_reported_dates']
            self.assertEqual(row['id'], identity)
            self.assertEqual(dates[0]['kind'], 'planned' if identity.endswith('-plan') else 'reported')
            self.assertIsNone(dates[0]['bounds'])
            self.assertFalse(history_replay.document_observation(previous, {'query': identity})['documents'])

    def test_cheqiao_contemporary_witnesses_separate_subjects_and_dates(self):
        battle = next(x['battle'] for x in historical_initial.catalog() if x['profile_id'] == 'AJ17-cheqiao')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.4.5', '1.4.6'))
        expected = {
            'cq-mar08-telegram-facsimile': ('1944-03-08', ['1944-03-06'], ['新四军']),
            'cq-march-division-report-withdrawal': (None, ['1944-03-06', '1944-03-07'], ['新四军', '多个据点']),
            'cq-march-seventh-staff-report': (None, ['1944-03-06'], ['第七团']),
            'cq-1976-letter-summary-provenance': ('1976-09-08', ['1944-03-07'], ['整理稿']),
        }
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                                if e.get('archive_entry_id') not in expected])
        for field in ('phases', 'units', 'archive_phase_links'):
            self.assertEqual(old['initial']['definition'].get(field), new['initial']['definition'].get(field))
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        docs = {event['archive_entry_id']: (cursor, event) for cursor, event in enumerate(new['pack']['events'])
                if event.get('archive_entry_id') in expected}
        self.assertEqual(set(docs), set(expected))
        for identity, (cursor, event) in docs.items():
            date, days, scopes = expected[identity]
            rows = refs[cursor]['document_reported_dates']
            self.assertEqual(event['date'], date)
            self.assertEqual([row['bounds'] for row in rows], [[day, day] for day in days])
            self.assertTrue(all(scope in row['scope'] for scope, row in zip(scopes, rows)))
            self.assertTrue(all(not source['original_archive_examined'] for row in rows for source in row['sources']))
        for day, identifiers in (
            ('0306', set(expected) - {'cq-1976-letter-summary-provenance'}),
            ('0307', set(expected) - {'cq-march-seventh-staff-report'}),
        ):
            cursor, = [i for i, e in enumerate(new['pack']['events'])
                       if e.get('event_key') == f'AJ17-CHEQIAO-garrison-departure-{day}']
            shown = history_replay.preview_pinned(new, cursor)['replay']
            links = [link for link in shown['related_documents'] if link['id'] in expected]
            self.assertEqual({link['id'] for link in links}, identifiers)
            self.assertTrue(all(link['relation'] == 'comparison' for link in links))
        row, = [row for row in audit.catalog_stage_boundary_rows(new, refs)
                if row.get('reciprocal_date_alternatives')]
        self.assertEqual(row['carryover_status'], 'not_established_by_archive')
        self.assertFalse(row['chronology_links'])

    def test_xuzhou_catalogue_dates_do_not_fill_the_march_stage_gap(self):
        battle = next(x['battle'] for x in historical_initial.catalog() if x['profile_id'] == 'AJ04-xuzhou')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.3.8', '1.3.9'))
        documents = {'xz-warzone5-five-volumes-catalogue', 'xz-feb03-illustrated-history-scope',
                     'xz-march28-li-catalogue-outside-city'}
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                                if e.get('archive_entry_id') not in documents])
        for field in ('phases', 'units', 'archive_phase_links'):
            self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        for identity, wanted in (('XZ-Warzone5-Feb06-Orders', documents - {'xz-march28-li-catalogue-outside-city'}),
                                 ('AJ04-XUZHOU-taierzhuang-opening-Mar24-28', {'xz-march28-li-catalogue-outside-city'})):
            cursor, = [i for i, event in enumerate(new['pack']['events']) if event.get('event_key') == identity]
            matches = {row['id']: row for row in refs[cursor]['related_documents'] if row['id'] in documents}
            self.assertEqual(set(matches), wanted)
            for doc in matches.values():
                self.assertEqual(doc['relation'], 'comparison')
                self.assertFalse(doc['sources'][0]['original_archive_examined'])
        document_frames = {event['archive_entry_id']: (i, event) for i, event in enumerate(new['pack']['events'])
                           if event.get('archive_entry_id') in documents}
        expectations = {'xz-warzone5-five-volumes-catalogue': (None, None),
                        'xz-feb03-illustrated-history-scope': ('2026-06-07', ['1938-02-03', '1938-02-03']),
                        'xz-march28-li-catalogue-outside-city': ('1938-03-28', None)}
        self.assertEqual(set(document_frames), set(expectations))
        for doc, (cursor, event) in document_frames.items():
            record, = refs[cursor]['document_reported_dates']
            self.assertEqual((event['date'], record['bounds']), expectations[doc])
        world, older = (history_replay.frame_pinned(archive, 0) for archive in (new, old))
        for doc in documents:
            shown, = history_replay.document_observation(world, {'query': doc})['documents']
            self.assertEqual(shown['id'], doc)
            self.assertFalse(shown['sources'][0]['original_archive_examined'])
            self.assertFalse(history_replay.document_observation(older, {'query': doc})['documents'])
        for day, role, doc in (('1938-02-03', 'reported', 'xz-feb03-illustrated-history-scope'),
                               ('2026-06-07', 'entry', 'xz-feb03-illustrated-history-scope'),
                               ('1938-03-28', 'entry', 'xz-march28-li-catalogue-outside-city')):
            with self.subTest(day=day, role=role):
                def matches(date_role):
                    return {row['id'] for row in history_replay.document_observation(world, {
                        'query': day, 'date_role': date_role})['documents']}
                self.assertIn(doc, matches(role))
                self.assertNotIn(doc, matches('entry' if role == 'reported' else 'reported'))
        self.assertEqual(world['history_replay']['cursor'], 0)
        pair, = [row for row in audit.catalog_stage_boundary_rows(new, refs)
                 if (row['from']['phase_id'], row['to']['phase_id']) == ('campaign_opening', 'taierzhuang_opening')]
        self.assertFalse(pair['chronology_links'])
        self.assertEqual(pair['carryover_status'], 'not_established_by_archive')

    def test_jialing_roster_changes_do_not_prove_first_march_regiment(self):
        from gentactix import historical_reviews

        profile = 'LM10-jialing'
        battle = next(x['battle'] for x in historical_initial.catalog() if x['profile_id'] == profile)
        old, new = (history_replay.pin(battle, version=v) for v in ('1.3.7', '1.3.8'))
        formation, recollection = 'jl-li-tianhuan-formation-review', 'jl-li-tianhuan-crossing-review'
        local = {formation, recollection}
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events'] if e.get('archive_entry_id') not in local])
        for field in ('phases', 'units', 'archive_phase_links'):
            self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])
        reviews = historical_reviews.read_parent_source_reviews()[profile]
        before, after = (reviews[v]['parents']['jl.red.div88'] for v in ('1.3.7', '1.3.8'))
        self.assertTrue(after['source_uncertain'])
        self.assertEqual(after['external_evidence'], before['external_evidence'])
        self.assertEqual(after['supplementary_evidence'], before['supplementary_evidence'])
        self.assertEqual({x['archive_document_id'] for x in after['archive_evidence']}, local)
        bound = history_replay._validate_pinned_references(new['pack'], new['initial'])
        entries = {e['archive_entry_id']: (i,e) for i, e in enumerate(new['pack']['events'])
                   if e.get('archive_entry_id') in local}
        self.assertEqual(set(entries), local)
        for identity, (cursor, event) in entries.items():
            with self.subTest(document=identity):
                self.assertEqual(event['date'], '1945-02-01')
                self.assertEqual(event['date_label'], '1945-02-01 · 未载钟点')
                preview = history_replay.preview_pinned(new, cursor)['replay']
                self.assertEqual(preview['event']['date_label'], event['date_label'])
                self.assertEqual(preview['document_reported_dates'], bound[cursor]['document_reported_dates'])
        formation_rows = bound[entries[formation][0]]['document_reported_dates']
        self.assertEqual([x['bounds'] for x in formation_rows], [['1933-06-01', '1933-06-30'], None])
        self.assertEqual(formation_rows[-1]['source_date_label'], '后来')
        self.assertIn('集中', formation_rows[-1]['scope'])
        recollection_rows = bound[entries[recollection][0]]['document_reported_dates']
        self.assertEqual([x['bounds'] for x in recollection_rows], [['1935-03-28', '1935-03-28'], None])
        self.assertEqual(recollection_rows[-1]['source_date_label'], '第二天')
        self.assertIn('未列', recollection_rows[0]['scope'])

    def test_xuzhou_opening_dates_do_not_turn_an_order_into_its_execution(self):
        battle = next(x['battle'] for x in historical_initial.catalog() if x['profile_id'] == 'AJ04-xuzhou')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.3.7', '1.3.8'))
        document, feb_document = 'xz-su-2015-periodization', 'xz-feb10-suntongxuan-secondary-reading'
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events']
                                               if e.get('archive_entry_id') not in {document, feb_document}])
        for field in ('phases', 'units'):
            self.assertEqual(old['initial']['definition'][field], new['initial']['definition'][field])
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        earlier = {'XZ-Group22-January-Transfer', 'XZ-Warzone5-Feb06-Orders'}
        later = 'AJ04-XUZHOU-taierzhuang-opening-Mar24-28'
        self.assertEqual(old['initial']['definition']['archive_phase_links'],
                         new['initial']['definition']['archive_phase_links'])
        pair, = [row for row in audit.catalog_stage_boundary_rows(new, refs)
                 if (row['from']['phase_id'], row['to']['phase_id']) == ('campaign_opening', 'taierzhuang_opening')]
        self.assertEqual(pair['chronology_links'], [])
        self.assertEqual(pair['carryover_status'], 'not_established_by_archive')
        frames = {e.get('event_key'): i for i, e in enumerate(new['pack']['events'])}
        reference_frames = {e['archive_entry_id']: i for i, e in enumerate(new['pack']['events'])
                            if e.get('archive_entry_id') in {document, feb_document}}
        for key in earlier | {later}:
            linked, = [r for r in refs[frames[key]]['related_documents'] if r['id'] == document]
            self.assertEqual(linked['relation'], 'comparison')
            self.assertTrue(any(x['cursor'] == frames[key] for x in refs[linked['cursor']]['related_context']))
        bounds = {identity: [r['bounds'] for r in refs[cursor]['document_reported_dates']]
                  for identity, cursor in reference_frames.items()}
        self.assertEqual(bounds[document], [['1938-03-14', '1938-04-15'], ['1938-04-16', '1938-06-09']])
        self.assertEqual(bounds[feb_document], [['1938-02-10', '1938-02-10']])
        feb_cursor = frames['XZ-Warzone5-Feb06-Orders']
        self.assertEqual(new['pack']['events'][feb_cursor]['date_label'], '1938-02-06')
        self.assertEqual([link['cursor'] for link in refs[reference_frames[feb_document]]['related_context']], [feb_cursor])

    def test_dushu_part_of_day_accounts_do_not_establish_a_clock_boundary(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'LM09-red25')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.6.8', '1.6.9'))
        people, xinhua = 'red25-dushu-people-time-reading', 'red25-dushu-xinhua-time-reading'
        ids = {people, xinhua}
        self.assertEqual(old['pack']['events'], [e for e in new['pack']['events'] if e.get('archive_entry_id') not in ids])
        before, after = (a['initial']['definition'] for a in (old, new))
        for immutable_field in ('phases', 'units', 'archive_phase_links'):
            self.assertEqual(before.get(immutable_field), after.get(immutable_field))
        ref = history_replay._validate_pinned_references(new['pack'], new['initial'])
        frames = {e.get('event_key'): cursor for cursor, e in enumerate(new['pack']['events'])}
        for key in ('LM09-RED25-dushu-first-contact-1126', 'LM09-RED25-dushu-evening-breakout-1126'):
            context = {doc['id']: doc for doc in ref[frames[key]]['related_documents'] if doc['id'] in ids}
            self.assertEqual(set(context), ids)
            self.assertNotIn('relation', context[people])
            self.assertEqual(context[xinhua]['relation'], 'comparison')
            for doc_id in ids:
                self.assertTrue(any(x['cursor'] == frames[key] for x in ref[context[doc_id]['cursor']]['related_context']))
            dates = ref[context[people]['cursor']]['document_reported_dates']
            self.assertEqual([d['source_date_label'] for d in dates], ['13时', '14点', '黄昏', '入夜后'])
            self.assertIsNone(dates[-1]['bounds'])
            self.assertIsNone(ref[context[xinhua]['cursor']]['document_reported_dates'][-1]['bounds'])
        older_references = history_replay._validate_pinned_references(old['pack'], old['initial'])
        self.assertEqual(audit.catalog_chronology_rows(old, older_references), audit.catalog_chronology_rows(new, ref))
        pair, = [row for row in audit.catalog_stage_boundary_rows(new, ref)
                 if (row['from']['phase_id'], row['to']['phase_id']) == ('dushu_first_contact', 'dushu_evening')]
        self.assertEqual(pair['chronology_links'], [])
        self.assertEqual(pair['carryover_status'], 'not_established_by_archive')

    def test_jialing_two_dated_records_do_not_order_the_parallel_crossings(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'LM10-jialing')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.3.6', '1.3.7'))
        self.assertEqual(old['pack'], new['pack'])
        prior, current = (a['initial']['definition'] for a in (old, new))
        self.assertEqual({k: v for k, v in current.items() if k != 'archive_phase_links'},
                         {k: v for k, v in {**prior, 'version': '1.3.7'}.items() if k != 'archive_phase_links'})
        self.assertEqual(current['archive_phase_links'][:-1], prior['archive_phase_links'])
        earlier, later = 'LM10-JIALING-yuankou-0329', 'LM10-JIALING-langzhong-0331'
        references = history_replay._validate_pinned_references(new['pack'], new['initial'])
        linked, = [link for link in audit.catalog_chronology_rows(new, references)
                   if link['from']['operation_id'] == earlier and link['to']['operation_id'] == later]
        self.assertEqual(linked['catalog_relation'], 'neighbor_forward')
        self.assertEqual(linked['carryover_status'], 'not_established_by_archive')
        self.assertEqual([ref['id'] for ref in linked['sources']], ['JL_PEOPLE2025'])
        self.assertEqual(linked['to']['date_label'], '1935-03-31')
        rows = audit.catalog_stage_boundary_rows(new, references)
        pair = {(row['from']['phase_id'], row['to']['phase_id']): row for row in rows}
        self.assertEqual(pair[('tazishan_opening', 'yuankou_opening')]['chronology_links'], [])
        matched, = pair[('yuankou_opening', 'jianxikou_langzhong')]['chronology_links']
        self.assertEqual(matched['to']['operation_id'], later)
        self.assertEqual(pair[('yuankou_opening', 'jianxikou_langzhong')]['archival_date_relation'], 'overlap')

    def test_pingxingguan_day_level_links_keep_the_cross_midnight_frame_separate(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'AJ03-pingxingguan')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.1.6', '1.1.7'))
        self.assertEqual(old['pack'], new['pack'])
        self.assertEqual({k: v for k, v in new['initial']['definition'].items() if k != 'archive_phase_links'},
                         {**old['initial']['definition'], 'version': '1.1.7'})
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        links = audit.catalog_chronology_rows(new, refs)
        self.assertEqual({(x['from']['operation_id'], x['to']['operation_id']) for x in links}, {
            (key, 'AJ03-PINGXINGGUAN-QIAOGOU-ground-0925') for key in (
                'PXG-preparation-meeting-Sep23', 'PXG-preparation-ranzhuang-Sep23', 'PXG-preparation-survey-Sep24')})
        self.assertTrue(all(row['carryover_status'] == 'not_established_by_archive' and
                            [ref['id'] for ref in row['sources']] == ['PXG_DEPLOY'] for row in links))
        overnight = next(i for i, row in enumerate(new['pack']['events'])
                         if row.get('event_key') == 'PXG-preparation-night-Sep24-25')
        self.assertFalse(refs.get(overnight, {}).get('related_phase_events'))
        old_refs = history_replay._validate_pinned_references(old['pack'], old['initial'])
        self.assertEqual(audit.catalog_chronology_rows(old, old_refs), [])
        from gentactix.historical_reviews import read_phase_date_reviews
        prior, revised = (read_phase_date_reviews(archive['initial']) for archive in (old, new))
        self.assertEqual(len(prior), 1)
        self.assertEqual(list(prior.values()), list(revised.values()))
        self.assertNotEqual(prior.keys(), revised.keys())

    def test_second_campaign_cross_front_dates_do_not_become_a_handover(self):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'KW02-second')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.2.6', '1.2.7'))
        self.assertEqual(old['pack'], new['pack'])
        definition = new['initial']['definition']
        self.assertEqual({k: v for k, v in definition.items() if k != 'archive_phase_links'},
                         {**old['initial']['definition'], 'version': '1.2.7'})
        start, end = 'KW02-SAMSORI-blocking-Nov29', 'KW02-CHOSIN-xinxing-Nov30-evening'
        for archive, scope in ((old, 'both_have_frames'), (new, 'direct_archive_reference')):
            refs = history_replay._validate_pinned_references(archive['pack'], archive['initial'])
            row, = (pair for pair in audit.catalog_stage_boundary_rows(archive, refs)
                    if pair['from']['phase_id'] == 'samsori_blocking')
            self.assertEqual(row['to']['phase_id'], 'chosin_east_nov30')
            self.assertEqual(row['evidence_scope'], scope)
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
        record, = audit.catalog_chronology_rows(new, refs)
        self.assertEqual((record['from']['operation_id'], record['to']['operation_id']), (start, end))
        self.assertEqual(record['catalog_relation'], 'neighbor_forward')
        self.assertEqual([source['id'] for source in record['sources']], ['KW2_CN'])
        self.assertIn('不核定具体钟点', record['note'])
        self.assertIn('不构成两线接替', record['note'])

    def test_cheqiao_reciprocal_date_accounts_do_not_enter_the_chronology_queue(self):
        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id'] == 'AJ17-cheqiao')
        archive = history_replay.pin(battle, version='1.4.5')
        refs = history_replay._validate_pinned_references(archive['pack'], archive['initial'])
        rows = audit.catalog_stage_boundary_rows(archive, refs)
        left, right = 'core_march5_6', 'core_march5_7'
        def pair(records):
            return next(r for r in records if (r['from']['phase_id'], r['to']['phase_id']) == (left, right))
        row = pair(rows)
        evidence = row['reciprocal_date_alternatives']
        self.assertEqual([evidence[side]['date']['label'] for side in ('from','to')],
                         ['1944-03-06 · 晨','1944-03-07'])
        for side, other in (('from','to'), ('to','from')):
            self.assertEqual(evidence[side]['cites_alternative']['label'], evidence[other]['date']['label'])
            self.assertTrue(all(e.get('url') and e.get('locator') for e in evidence[side]['cites_alternative']['evidence']))
            self.assertEqual(evidence[side]['entry_number'], row[side]['bound_entries'][0]['entry_number'])
        self.assertEqual(row['carryover_status'],'not_established_by_archive')
        self.assertFalse(row['chronology_links'])
        identity = {key:'fixture' for key in audit._REVIEW_IDENTITY}
        report = {**identity,'boundaries':rows,'status':'review_boundaries','chronology_records':[]}
        self.assertFalse(any((r['from_phase'],r['to_phase'])==(left,right)
                             for r in audit.catalog_chronology_review_queue([report])))
        reverse_refs = deepcopy(refs)
        reverse_refs.setdefault(evidence['to']['entry_number']-1, {}).setdefault('related_phase_events', []).append({
            'cursor':evidence['from']['entry_number']-1, 'phase':{'relation':'later','id':left},
            'id':evidence['from']['operation_id'], 'sources':[], 'note':'fixture',
        })
        self.assertNotIn('reciprocal_date_alternatives', pair(audit.catalog_stage_boundary_rows(archive, reverse_refs)))
        for change in ('one_way','different_place','different_unit','different_kind'):
            candidate = deepcopy(archive)
            op = next(p['operations'][0] for p in candidate['initial']['definition']['phases'] if p['id']==right)
            if change == 'one_way': op.pop('date_variants')
            if change == 'different_place': op['places'][0]['name'] = '其他地点'
            if change == 'different_unit': op['unit_ids'] = ['different']
            if change == 'different_kind': op['kind'] = 'different'
            with self.subTest(change=change):
                result = pair(audit.catalog_stage_boundary_rows(candidate, refs))
                self.assertNotIn('reciprocal_date_alternatives', result)
                queue = audit.catalog_chronology_review_queue([{**report,'boundaries':[result]}])
                self.assertEqual(queue[0]['review_action'], 'confirm_date_and_scope')

    def test_red25_cross_year_citation_is_not_a_continuous_handover(self):
        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id'] == 'LM09-red25')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.6.7', '1.6.8'))
        self.assertNotEqual(old['pack']['dataset_hash'], new['pack']['dataset_hash'])
        def without_new_sources(pack):
            fields = {k: v for k, v in pack.items() if k not in ('dataset_hash', 'events')}
            return {**fields, 'events': [
                {**e, 'sources': [s for s in e['sources']
                                  if s.get('id') not in {'RED25_HENAN_TIMELINE', 'RED25_STUDY_TIMELINE'}]}
                for e in pack['events']
            ]}
        self.assertEqual(without_new_sources(old['pack']), without_new_sources(new['pack']))
        def indexed(a):
            refs = history_replay._validate_pinned_references(a['pack'], a['initial'])
            return {(r['from']['operation_id'], r['to']['operation_id']): r
                    for r in audit.catalog_chronology_rows(a, refs)}
        a, b = indexed(old), indexed(new)
        self.assertEqual({key: b[key] for key in a}, a)
        link, = b.keys() - a.keys()
        self.assertEqual(link, ('LM09-RED25-dushu-evening-breakout-1126', 'LM09-RED25-yongping-reunion-0916'))
        self.assertEqual(b[link]['catalog_relation'], 'neighbor_forward')
        self.assertEqual(b[link]['carryover_status'], 'not_established_by_archive')
        self.assertEqual({s['id'] for s in b[link]['sources']}, {'RED25_HENAN_TIMELINE', 'RED25_STUDY_TIMELINE'})
        self.assertIn('15日先到', b[link]['note'])
        self.assertIn('16日会合', b[link]['note'])
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        gaps = {r['from']['phase_id']: r for r in audit.catalog_stage_boundary_rows(new, refs)}
        self.assertEqual(gaps['dushu_first_contact']['chronology_links'], [])
        self.assertEqual(gaps['dushu_first_contact']['archival_date_relation'], 'overlap')

    def test_xiangjiang_late_dates_keep_column_and_follow_on_scopes_separate(self):
        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id'] == 'LM01-xiangjiang')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.7.6', '1.7.7'))
        self.assertEqual(old['pack'], new['pack'])
        def by_event(archive):
            refs = history_replay._validate_pinned_references(archive['pack'], archive['initial'])
            return {(r['from']['operation_id'], r['to']['operation_id']): r
                    for r in audit.catalog_chronology_rows(archive, refs)}

        previous, current = by_event(old), by_event(new)
        self.assertEqual({key: current[key] for key in previous}, previous)
        arrival = ('LM01-Nov29-jiaoshanpu-combat', 'LM01-Nov30-division1-main-arrival')
        passage = ('LM01-Nov30-column2-crossing', 'LM01-Dec1-corps9-crossing')
        self.assertEqual(current.keys() - previous.keys(), {arrival, passage})
        self.assertIn('不是主力已到', current[arrival]['note'])
        self.assertIn('不等于全军同期过江', current[passage]['note'])
        self.assertTrue(all(current[r]['carryover_status'] == 'not_established_by_archive' for r in (arrival, passage)))
        self.assertTrue(all(current[r]['sources'][0]['id']=='XJ_GX' for r in (arrival, passage)))

    def test_xiangjiang_xinxu_dates_keep_parallel_places_and_later_notice_separate(self):
        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id'] == 'LM01-xiangjiang')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.7.7', '1.7.8'))
        self.assertEqual(old['pack'], new['pack'])
        previous = old['initial']['definition']
        current = new['initial']['definition']
        self.assertEqual({k: v for k, v in current.items() if k != 'archive_phase_links'},
                         {k: ('1.7.8' if k == 'version' else v) for k, v in previous.items()
                          if k != 'archive_phase_links'})
        self.assertEqual(current['archive_phase_links'][:len(previous['archive_phase_links'])],
                         previous['archive_phase_links'])
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        records = {(r['from']['operation_id'], r['to']['operation_id']): r
                   for r in audit.catalog_chronology_rows(new, refs)}
        opening = 'LM01-XJ-xinxu-opening-Nov28'
        morning, notice = 'LM01-XJ-guanghuapu-opening-Nov30-morning', 'LM01-Nov30-xinxu-withdrawal'
        early_guanghuapu = 'LM01-Nov28-guanghuapu-defense'
        for start in (opening, early_guanghuapu):
            row = records[(start, morning)]
            self.assertEqual([x['id'] for x in row['sources']], ['XJ_GX'])
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
        self.assertIn('并行', records[(opening, morning)]['note'])
        self.assertIn('不同截面', records[(early_guanghuapu, morning)]['note'])
        self.assertNotIn((opening, notice), records)
        self.assertNotIn((morning, notice), records)

    def test_wanjialing_added_date_links_do_not_rewrite_the_fixed_archive(self):
        battle = next(r['battle'] for r in historical_initial.catalog() if r['profile_id'] == 'AJ07-wanjialing')
        old, new = (history_replay.pin(battle, version=v) for v in ('2.3.24', '2.3.25'))
        self.assertEqual(old['pack'], new['pack'])
        by_version = [audit.catalog_chronology_rows(a, history_replay._validate_pinned_references(
            a['pack'], a['initial'])) for a in (old, new)]
        def key(row):
            return row['from']['operation_id'], row['to']['operation_id']
        previous, current = ({key(r): r for r in rows} for rows in by_version)
        self.assertEqual({k: current[k] for k in previous}, previous)
        expected = {
            ('WJL-WU1940-Oct3-control', 'WJL-WU1940-Oct4-control'): 'WU1940_90',
            ('WJL-WU1940-Oct4-control', 'WJL-WU1940-Oct6-defense'): 'WU1940_90',
            ('WJL-Oct10-74', 'WJL-Oct12-redeployment'): 'WJL_GUO',
        }
        self.assertEqual(current.keys() - previous.keys(), expected.keys())
        for identity, source in expected.items():
            row = current[identity]
            self.assertEqual(row['catalog_relation'], 'neighbor_forward')
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
            self.assertEqual([ref['id'] for ref in row['sources']], [source])
        self.assertIn('另记5日', current[('WJL-WU1940-Oct4-control', 'WJL-WU1940-Oct6-defense')]['note'])
        self.assertIn('不是统一结束日', current[('WJL-Oct10-74', 'WJL-Oct12-redeployment')]['note'])

    def test_xiangjiang_daily_column_references_do_not_extend_to_unverified_handoffs(self):
        battle = next(x['battle'] for x in historical_initial.catalog() if x['profile_id'] == 'LM01-xiangjiang')
        old = history_replay.pin(battle, version='1.7.5')
        new = history_replay.pin(battle, version='1.7.6')
        self.assertEqual(old['pack'], new['pack'])
        expected = ['LM01-Nov25-westward-order', *[f'LM01-Nov{d}-column-march' for d in range(26, 30)]]
        refs = history_replay._validate_pinned_references(new['pack'], new['initial'])
        pairs = audit.catalog_chronology_rows(new, refs)
        self.assertEqual([(link['from']['operation_id'], link['to']['operation_id']) for link in pairs],
                         list(zip(expected, expected[1:])))
        self.assertTrue(all(row['catalog_relation'] == 'neighbor_forward'
                            and row['carryover_status'] == 'not_established_by_archive' for row in pairs))
        self.assertTrue(all(len(row['sources']) == 1 and row['sources'][0]['id'] == 'XJ_NJ2016_YHT'
                            for row in pairs))
        self.assertEqual(audit.catalog_chronology_rows(
            old, history_replay._validate_pinned_references(old['pack'], old['initial'])), [])

    def test_review_queue_uses_frozen_citations_and_never_counts_reverse_links_as_missing(self):
        def stage(key, number, source_url=None):
            return {'phase_id': key, 'label': key, 'date': {'label': key},
                    'bound_entries': [{'entry_number': number, 'operation_id': key+'-op',
                                       'date_label': f'1938-07-{number:02d}', 'sources': [
                                           {'url': source_url, 'locator': f'p. {number}'}
                                       ] if source_url else []}]}

        def pair(left, right, relation, scope='both_have_frames'):
            return {'from': left, 'to': right, 'archival_date_relation': relation,
                    'evidence_scope': scope, 'chronology_links': [], 'shared_context_documents': [],
                    'same_resource_document_leads': [], 'carryover_status': 'not_established_by_archive'}

        a, b = stage('a', 1, 'https://example.org/edition.pdf#page=5'), stage(
            'b', 2, 'https://example.org/edition.pdf#page=6')
        c, d, e = (stage(k, n) for n, k in enumerate(('c', 'd', 'e'), 3))
        f = stage('f', 6, 'https://example.org/edition.pdf?edition=2#page=5')
        g = stage('g', 7, 'https://example.org/edition.pdf?edition=3#page=6')
        archive = {'battle': 'Archive', 'profile_id': 'example', 'source_version': '1.2.3',
                   'source_definition_hash': 'definition', 'source_pack_hash': 'pack',
                   'status': 'review_boundaries', 'boundaries': [
                       pair(c, d, 'overlap'), pair(b, c, 'later'), pair(a, b, 'later'),
                       pair(d, e, 'earlier'), pair(a, e, 'later', 'contextual_reference'),
                       pair(f, g, 'later'),
                   ], 'chronology_records': [
                       {'from': d, 'to': c, 'catalog_relation': 'neighbor_reverse'},
                   ]}
        result = audit.catalog_chronology_review_queue([archive])
        self.assertEqual([(r['from_phase'], r['to_phase'], r['review_action']) for r in result], [
            ('a', 'b', 'compare_shared_sources'), ('b', 'c', 'seek_direct_source'),
            ('f', 'g', 'seek_direct_source'), ('d', 'e', 'confirm_date_and_scope')])
        self.assertEqual(result[0]['shared_frame_resources'], [{
            'resource_url': 'https://example.org/edition.pdf',
            'from': [{'entry_number': 1, 'operation_id': 'a-op',
                      'sources': [{'url': 'https://example.org/edition.pdf#page=5', 'locator': 'p. 1'}]}],
            'to': [{'entry_number': 2, 'operation_id': 'b-op',
                    'sources': [{'url': 'https://example.org/edition.pdf#page=6', 'locator': 'p. 2'}]}],
        }])
        self.assertEqual(result[0]['source_definition_hash'], 'definition')
        self.assertEqual(result[0]['forward_source_leads'], [{
            'kind': 'frame_citations', 'resource_url': 'https://example.org/edition.pdf',
            'from': {'entry_number': 1, 'sources': [{'url': 'https://example.org/edition.pdf#page=5', 'locator': 'p. 1'}]},
            'to': {'entry_number': 2, 'sources': [{'url': 'https://example.org/edition.pdf#page=6', 'locator': 'p. 2'}]},
        }])
        self.assertTrue(all(not row['forward_source_leads'] for row in result[1:]))
        self.assertEqual(result[2]['shared_frame_resources'], [])
        self.assertTrue(all(r['carryover_status'] == 'not_established_by_archive' for r in result))

    def test_review_queue_keeps_stage_date_order_separate_from_fixed_entries(self):
        def stage(phase_id, phase_date, dates):
            return {'phase_id': phase_id, 'label': phase_id, 'date': {'label': phase_date},
                    'bound_entries': [{'entry_number': number, 'operation_id': f'e-{number}', 'date_label': date,
                                       'sources': [{'url': 'https://example.org/book', 'locator': str(number)}]}
                                      for number, date in dates]}

        left = stage('a', '1938-07-02', [(1, '1938-07-03')])
        right = stage('b', '1938-07-03', [(3, '1938-07-03'), (4, '1938-07-02'), (5, '不详')])
        boundary = {'from': left, 'to': right, 'archival_date_relation': 'later',
                    'evidence_scope': 'both_have_frames', 'chronology_links': [], 'shared_context_documents': [],
                    'same_resource_document_leads': [], 'carryover_status': 'not_established_by_archive'}
        archive = {'battle': 'Archive', 'profile_id': 'example', 'source_version': '1.0.0',
                   'source_definition_hash': 'definition', 'source_pack_hash': 'pack',
                   'status': 'review_boundaries', 'boundaries': [boundary], 'chronology_records': []}
        row, = audit.catalog_chronology_review_queue([archive])
        self.assertEqual(row['review_action'], 'confirm_date_and_scope')
        self.assertEqual(row['frame_date_pair_counts'], {'forward': 0, 'reverse': 1, 'overlap': 1, 'incomparable': 1})
        self.assertEqual(row['forward_frame_candidates'], [])
        left['bound_entries'] = stage('a', '1938-07-02', [(1, '1938-07-01')])['bound_entries']
        row, = audit.catalog_chronology_review_queue([archive])
        self.assertEqual(row['review_action'], 'compare_shared_sources')
        self.assertEqual(row['frame_date_pair_counts'], {'forward': 2, 'reverse': 0, 'overlap': 0, 'incomparable': 1})
        self.assertEqual(row['forward_frame_candidates'], [
            {'from_entry_number': 1, 'to_entry_number': 3}, {'from_entry_number': 1, 'to_entry_number': 4}])
        boundary['archival_date_relation'] = 'overlap'
        row, = audit.catalog_chronology_review_queue([archive])
        self.assertEqual(row['review_action'], 'confirm_date_and_scope')
        self.assertEqual([(lead['from']['entry_number'], lead['to']['entry_number'])
                          for lead in row['forward_source_leads']], [(1, 3), (1, 4)])
        self.assertEqual(row['carryover_status'], 'not_established_by_archive')

    def test_review_csv_is_catalog_only_and_cannot_overwrite_another_output(self):
        with TemporaryDirectory() as directory:
            path = str(Path(directory)/'report')
            for args in (['--output', path, '--review-csv', path+'-2'],
                         ['--catalog-stages', '--output', path, '--review-csv', path]):
                with (patch('sys.argv', ['audit', *args]), self.assertRaises(SystemExit) as stop):
                    audit.main()
                self.assertEqual(stop.exception.code, 2)
            self.assertFalse(Path(path).exists())

    def test_review_queue_shared_clues_must_match_the_forward_frames(self):
        phases = [{'id': name, 'label': name, 'date': {'label': day}}
                  for name, day in (('left', '1938-10-01'), ('right', '1938-10-02'))]
        events = [{'historical_binding': {'phase_id': phase, 'operation_id': f'e{number}'},
                   'date_label': day, 'sources': []}
                  for number, phase, day in ((1, 'left', '1938-10-01'),
                                             (2, 'left', '1938-10-03'),
                                             (3, 'right', '1938-10-02'))]
        for identity, page in (('a', 4), ('b', 5)):
            events.append({'archive_entry_id': identity, 'sources': [
                {'id': identity, 'url': f'https://example.org/book.pdf#page={page}', 'locator': str(page)}
            ]})
        archive = {'initial': {'definition': {'phases': phases}}, 'pack': {'events': events},
                   'battle': 'Archive', 'profile_id': 'example', 'source_version': '1.0.0',
                   'source_definition_hash': 'definition', 'source_pack_hash': 'pack',
                   'status': 'review_boundaries', 'chronology_records': []}
        doc_a = {'id': 'a', 'cursor': 3, 'sources': events[3]['sources']}
        doc_b = {'id': 'b', 'cursor': 4, 'sources': events[4]['sources']}
        events[4]['sources'] = [*doc_b['sources'], {
            'id': 'unlinked', 'url': 'https://example.org/book.pdf#page=8', 'locator': 'p. 8',
        }]
        other_address = {**doc_a, 'sources': [
            {'id': 'other', 'url': 'https://example.org/another-book', 'locator': 'p. 1'}
        ]}

        def review(attachments):
            references = {number - 1: {'related_documents': [link]} for number, link in attachments.items()}
            rows = audit.catalog_stage_boundary_rows(archive, references)
            row, = audit.catalog_chronology_review_queue([{**archive, 'boundaries': rows}])
            self.assertEqual(row['forward_frame_candidates'], [{'from_entry_number': 1, 'to_entry_number': 3}])
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
            return row

        comparison = {**doc_a, 'relation': 'comparison'}
        for attachments in ({1: doc_a, 3: comparison}, {1: comparison, 3: doc_a}, {2: doc_a, 3: doc_a},
                            {2: doc_a, 3: doc_b}, {1: doc_a, 3: {**doc_b, 'relation': 'comparison'}},
                            {1: doc_a, 3: other_address}):
            with self.subTest(attachments=attachments):
                row = review(attachments)
                self.assertEqual(row['review_action'], 'seek_direct_source')
                self.assertEqual(row['forward_source_leads'], [])
        for attachments in ({1: doc_a, 3: doc_a}, {1: doc_a, 3: doc_b}, {1: doc_a, 2: doc_b, 3: doc_a}):
            with self.subTest(attachments=attachments):
                row = review(attachments)
                self.assertEqual(row['review_action'], 'compare_shared_sources')
                right = attachments[3]
                kind = 'shared_document' if right['id'] == 'a' else 'distinct_documents_same_resource'
                lead, = row['forward_source_leads']
                self.assertEqual(lead, {
                    'kind': kind, 'resource_url': 'https://example.org/book.pdf',
                    'from': {'entry_number': 1, 'document_id': 'a', 'document_entry_number': 4,
                             'sources': doc_a['sources']},
                    'to': {'entry_number': 3, 'document_id': right['id'], 'document_entry_number': right['cursor'] + 1,
                           'sources': right['sources']},
                })
        shared, = review({1: doc_a, 3: comparison})['shared_context_documents']
        self.assertEqual(shared['from_links'], [{'entry_number': 1, 'relations': ['shared_source'],
                                                 'shared_source_resources': ['https://example.org/book.pdf'],
                                                 'shared_source_citations': {'https://example.org/book.pdf': doc_a['sources']}}])
        self.assertEqual(shared['to_links'], [{'entry_number': 3, 'relations': ['comparison'],
                                               'shared_source_resources': []}])
        record = {'id': 'same', 'url': 'https://example.org/shared.pdf', 'locator': 'p. 8'}
        events[1]['sources'] = events[2]['sources'] = [record]
        self.assertEqual(review({})['review_action'], 'seek_direct_source')
        events[0]['sources'] = [record]
        self.assertEqual(review({})['review_action'], 'compare_shared_sources')

    def test_pinned_wanjialing_and_wuhan_cross_source_documents_stay_visible(self):
        cases = (
            ('AJ07-wanjialing', '2.3.26', {
                ('oct1_div90_local', 'oct2_encirclement'): ('shared_source', 'comparison'),
                ('oct2_encirclement', 'oct3_div90_local'): ('comparison', 'shared_source'),
            }),
            ('AJ06-wuhan', '1.6.21', {
                ('northern_sep17_18', 'oct1_6_div90_local'): ('comparison', 'comparison'),
            }),
        )
        for identity, version, expected in cases:
            with self.subTest(identity=identity, version=version):
                battle = next(x['battle'] for x in historical_initial.catalog() if x['profile_id'] == identity)
                archive = history_replay.pin(battle, version=version)
                references = history_replay._validate_pinned_references(archive['pack'], archive['initial'])
                rows = audit.catalog_chronology_review_queue([{
                    'battle': battle, 'profile_id': identity, 'source_version': version,
                    'source_definition_hash': archive['initial']['definition_hash'],
                    'source_pack_hash': archive['pack']['dataset_hash'], 'status': 'review_boundaries',
                    'boundaries': audit.catalog_stage_boundary_rows(archive, references),
                    'chronology_records': audit.catalog_chronology_rows(archive, references),
                }])
                by_pair = {(row['from_phase'], row['to_phase']): row for row in rows}
                for pair_id, roles in expected.items():
                    row = by_pair[pair_id]
                    self.assertEqual(row['review_action'], 'seek_direct_source')
                    doc, = row['shared_context_documents']
                    for side, role in zip(('from', 'to'), roles):
                        self.assertEqual({r for link in doc[side+'_links'] for r in link['relations']}, {role})

    def test_reunion_july_organization_and_october_huining_have_versioned_chronology(self):
        profile = next(row for row in historical_initial.catalog() if row['profile_id'] == 'LM15-reunion')
        old, new = (history_replay.pin(profile['battle'], version=v) for v in ('1.5.11', '1.5.12'))
        self.assertEqual(old['pack'], new['pack'])
        wanted = ('second_front_formation', 'huining_assembly')
        earlier, later = 'LM15-Jul5-organization', 'LM15-Oct9-huining-arrival'
        for archive, scope in ((old, 'both_have_frames'), (new, 'direct_archive_reference')):
            refs = history_replay._validate_pinned_references(archive['pack'], archive['initial'])
            row, = (row for row in audit.catalog_stage_boundary_rows(archive, refs)
                    if tuple(row[side]['phase_id'] for side in ('from', 'to')) == wanted)
            self.assertEqual(row['evidence_scope'], scope)
            self.assertEqual(row['archival_date_relation'], 'later')
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
            if archive is old:
                self.assertEqual(row['chronology_links'], [])
                continue
            by_event = {event.get('historical_binding', {}).get('operation_id'): cursor
                        for cursor, event in enumerate(archive['pack']['events'])}
            for src, dst, direction in ((earlier, later, 'later'), (later, earlier, 'earlier')):
                link, = (link for link in refs[by_event[src]]['related_phase_events'] if link['id'] == dst)
                self.assertEqual(link['cursor'], by_event[dst])
                self.assertEqual(link['phase']['relation'], direction)
                self.assertEqual(link['sources'][0]['id'], 'LM15_CPC_CENTENARY_CHRONOLOGY')
                self.assertIn('不证明', link['note'])

    def test_archive_link_is_not_resource_carryover_and_local_incident_is_not_a_link(self):
        phases = [{"id": name, "label": name, "date": {"label": date}, "operations": [
            {"id": operation, "transitions": [{"id": incident}] if incident else []},
        ]} for name, date, operation, incident in (
            ('a', '1938-10-06', 'a1', 'administrative-change'),
            ('b', '1938-10-07', 'b1', None),
            ('c', '1938-10-08', 'c1', None),
        )]
        citation = {'id': 'source', 'title': 'Published overview', 'locator': 'p. 3', 'url': 'https://example.org'}
        events = [{'historical_binding': {'phase_id': phase['id'], 'operation_id': phase['operations'][0]['id']},
                   'date_label': phase['date']['label'], 'sources': [{**citation, 'evidence_type': 'fixture'}]}
                  for phase in phases]
        archive = {'initial': {'definition': {'phases': phases}}, 'pack': {'events': events}}
        references = {0: {'related_phase_events': [
            {'id': 'b1', 'cursor': 1, 'phase': {'id': 'b', 'relation': 'later'}, 'sources': [citation], 'note': 'chronology'},
            {'id': 'c1', 'cursor': 2, 'phase': {'id': 'c', 'relation': 'later'}, 'sources': [citation], 'note': 'non-adjacent'},
        ]}}
        first, second = audit.stage_boundaries(['a', 'b', 'c'], archive, references)
        self.assertEqual([link['to']['entry_number'] for link in first['chronology_links']], [2])
        self.assertEqual(first['chronology_links'][0]['sources'], [citation])
        self.assertEqual(first['from']['bound_entries'][0]['sources'], [citation])
        self.assertEqual(first['from']['single_event_changes'], [{'id': 'administrative-change', 'operation_id': 'a1',
                                                                'entry_number': 1}])
        self.assertEqual(second['chronology_links'], [])
        self.assertEqual([first['status'], second['status']], ['chronology_link', 'registered_order_only'])
        self.assertTrue(all(row['carryover_status'] == 'not_established_by_archive' for row in (first, second)))

    def test_same_day_and_unavailable_frames_never_become_citations(self):
        phases = [{'id': name, 'label': name, 'date': {'label': '1938-10-06'},
                   'operations': [{'id': name, 'transitions': [{'id': name + '-incident'}]}]}
                  for name in ('first', 'second')]
        archive = {'initial': {'definition': {'phases': phases}}, 'pack': {'events': []}}
        row, = audit.stage_boundaries(['first', 'second'], archive, {})
        self.assertEqual(row['status'], 'registered_order_only')
        self.assertEqual(row['from']['bound_entries'], [])
        self.assertIsNone(row['to']['single_event_changes'][0]['entry_number'])

    def test_catalog_pairs_keep_reference_roles_and_date_scopes_separate(self):
        phases = [
            {'id': 'reference', 'label': '累计参考', 'date': {'label': '1938.10.01至1938.10.10'}},
            {'id': 'part-a', 'label': '分段一', 'date': {'label': '1938-10-05至1938-10-07'}},
            {'id': 'doc', 'label': '附录', 'date': {'label': '1938-10-06'}, 'archive_only': True},
            {'id': 'part-b', 'label': '分段二', 'date': {'label': '1938-10-07至1938-10-08'}},
            {'id': 'undated', 'label': '未载分段', 'date': {'label': '待考'}},
        ]
        events = [{'historical_binding': {'phase_id': phase_id, 'operation_id': phase_id + '-e'},
                   'date_label': date, 'sources': []} for phase_id, date in (
            ('part-a', '1938-10-06'), ('part-b', '1938-10-08'))]
        archive = {'initial': {'definition': {'phases': phases}}, 'pack': {'events': events}}
        rows = audit.catalog_stage_boundary_rows(archive, {})
        self.assertEqual([(row['from']['phase_id'], row['to']['phase_id']) for row in rows],
                         [('reference', 'part-a'), ('part-a', 'part-b'), ('part-b', 'undated')])
        self.assertEqual([row['evidence_scope'] for row in rows],
                         ['contextual_reference', 'both_have_frames', 'one_has_frames'])
        self.assertEqual([row['archival_date_relation'] for row in rows],
                         ['overlap', 'overlap', 'incomparable'])
        self.assertTrue(all(row['carryover_status'] == 'not_established_by_archive' for row in rows))
        self.assertEqual(rows[1]['chronology_links'], [])

    def test_catalog_shared_document_is_not_a_chronology_link(self):
        phases = [{'id': name, 'label': name, 'date': {'label': day}}
                  for name, day in (('west', '1950-11-29'), ('east', '1950-11-30'))]
        events = [{'historical_binding': {'phase_id': phase['id'], 'operation_id': phase['id'] + '-e'},
                   'date_label': phase['date']['label'], 'sources': []} for phase in phases]
        archive = {'initial': {'definition': {'phases': phases}},
                   'pack': {'events': events + [{'archive_entry_id':'regional-overview'}]}}
        references = {0: {'related_documents': [{'id': 'regional-overview', 'cursor': 2},
                                                {'id': 'one-sided', 'cursor': 3}]},
                      1: {'related_documents': [{'id': 'regional-overview', 'cursor': 2}]}}
        pair, = audit.catalog_stage_boundary_rows(archive, references)
        self.assertEqual(pair['shared_context_documents'], [{'document_id': 'regional-overview', 'entry_number': 3,
                                                            'from_entries': [1], 'to_entries': [2],
                                                            'from_links': [{'entry_number': 1, 'relations': ['shared_source'],
                                                                            'shared_source_resources': []}],
                                                            'to_links': [{'entry_number': 2, 'relations': ['shared_source'],
                                                                          'shared_source_resources': []}]}])
        self.assertEqual(pair['chronology_links'], [])
        self.assertEqual(pair['evidence_scope'], 'both_have_frames')
        self.assertEqual(pair['carryover_status'], 'not_established_by_archive')
        self.assertEqual(audit.catalog_chronology_rows(archive, references), [])

    def test_catalog_same_pdf_different_pages_are_one_resource_not_one_document(self):
        phases = [{'id': key, 'label': key, 'date': {'label': date}} for key, date in (
            ('a', '1938-10-08'), ('b', '1938-10-09'))]
        events = [{'historical_binding': {'phase_id': p['id'], 'operation_id': p['id'] + '-event'},
                   'date_label': p['date']['label'], 'sources': []} for p in phases]

        def citation(url, locator):
            return {'id': 'source', 'title': '刊本', 'locator': locator, 'url': url}

        pdf = 'https://example.org/history.pdf?edition=1940'
        docs = (
            ('chapter-a', [citation(pdf + '#page=63', '印本第34—35页'),
                           citation('https://example.org/book.html#first', '第一节')]),
            ('chapter-b', [citation(pdf + '#page=70', '印本第41、43—45页'),
                           citation('https://example.org/book.html#second', '第二节')]),
            ('later-edition', [citation('https://example.org/history.pdf?edition=1960#page=70', '再版第70页')]),
            ('unlocated', [citation(pdf + '#page=63', '')]),
        )
        events.extend({'archive_entry_id': identity, 'sources': sources} for identity, sources in docs)
        archive = {'initial': {'definition': {'phases': phases}}, 'pack': {'events': events}}
        references = {0: {'related_documents': [{'id': 'chapter-a', 'cursor': 2}]},
                      1: {'related_documents': [{'id': 'chapter-b', 'cursor': 3},
                                                {'id': 'later-edition', 'cursor': 4},
                                                {'id': 'unlocated', 'cursor': 5}]}}
        pair, = audit.catalog_stage_boundary_rows(archive, references)
        lead, = pair['same_resource_document_leads']
        self.assertEqual(lead['resource_url'], pdf)
        self.assertEqual(lead['match_types'], ['pdf_page_locator'])
        for side, doc, cursor, frame, page in (('from', 'chapter-a', 3, [1], 63),
                                                ('to', 'chapter-b', 4, [2], 70)):
            entry, = lead[side]
            self.assertEqual((entry['document_id'], entry['entry_number'], entry['linked_from_entries']),
                             (doc, cursor, frame))
            self.assertEqual(entry['sources'][0]['url'], f'{pdf}#page={page}')
        self.assertEqual(pair['shared_context_documents'], [])
        self.assertEqual(pair['chronology_links'], [])
        self.assertEqual(pair['carryover_status'], 'not_established_by_archive')
        references[1] = references[0]
        exact_doc, = audit.catalog_stage_boundary_rows(archive, references)
        self.assertFalse(exact_doc['same_resource_document_leads'])
        self.assertTrue(exact_doc['shared_context_documents'])

        # A repeated exact URL is also one resource even if both records
        # cite distinct sections rather than recognized PDF page fragments.
        article = 'https://example.org/catalogue.html#volume'
        events[2]['sources'] = [citation(article, '馆藏条目一')]
        events[3]['sources'] = [citation(article, '馆藏条目二')]
        references[1] = {'related_documents': [{'id': 'chapter-b', 'cursor': 3}]}
        exact_url, = audit.catalog_stage_boundary_rows(archive, references)
        same_resource, = exact_url['same_resource_document_leads']
        self.assertEqual((same_resource['resource_url'], same_resource['match_types']), (article, ['exact_url']))
        self.assertEqual([same_resource[side][0]['sources'][0]['locator'] for side in ('from', 'to')],
                         ['馆藏条目一', '馆藏条目二'])

    def test_catalog_chronology_keeps_non_neighbors_and_appendices_without_reverse_duplicates(self):
        phases = [{'id': name, 'label': name, 'date': {'label': day}, **metadata}
                  for name, day, metadata in (
                      ('a', '1938-09-05', {}), ('d', '1938-09-18', {}),
                      ('c', '1938-09-13', {}), ('a-doc', '1938-09-07', {'archive_only': True}))]
        pack = {'events': [{'historical_binding': {'phase_id': p['id'], 'operation_id': p['id'] + '-event'},
                            'date_label': p['date']['label']} for p in phases]}
        archive = {'initial': {'definition': {'phases': phases}}, 'pack': pack}
        citation = {'id': 'source', 'locator': '第3页', 'url': 'https://example.org'}

        def reference(cursor, relation):
            phase = phases[cursor]['id']
            return {'id': phase + '-event', 'cursor': cursor, 'phase': {'id': phase, 'relation': relation},
                    'note': '有出处的先后记述', 'sources': [citation]}

        references = {0: {'related_phase_events': [reference(1, 'later'), reference(2, 'later'),
                                                    reference(3, 'later')]},
                      1: {'related_phase_events': [reference(0, 'earlier'), reference(2, 'earlier')]},
                      2: {'related_phase_events': [reference(0, 'earlier'), reference(1, 'later')]}}
        rows = audit.catalog_chronology_rows(archive, references)
        found = {(row['from']['phase_id'], row['to']['phase_id']): row for row in rows}
        self.assertEqual(len(found), len(rows))
        self.assertEqual({key: row['catalog_relation'] for key, row in found.items()}, {
            ('a', 'd'): 'neighbor_forward', ('a', 'c'): 'non_neighbor', ('a', 'a-doc'): 'appendix',
            ('c', 'd'): 'neighbor_reverse',
        })
        self.assertTrue(all(row['sources'] == [citation] and
                            row['carryover_status'] == 'not_established_by_archive' for row in rows))
        self.assertEqual(found[('a', 'c')]['to']['entry_number'], 3)

    def test_chronology_conflict_uses_exact_entries_and_keeps_citations(self):
        def edge(left, right):
            def entry(number):
                return {'entry_number': number, 'operation_id': f'op-{number}',
                        'phase_id': {1: 'a', 4: 'a'}.get(number, f'p-{number}')}
            return {'from': entry(left), 'to': entry(right),
                    'sources': [{'id': f'source-{left}-{right}'}]}

        edges = [edge(1, 2), edge(2, 3), edge(3, 1), edge(3, 4), edge(5, 6), edge(6, 5)]
        conflicts = audit.catalog_chronology_conflicts(edges)
        self.assertEqual([group['entries'] for group in conflicts], [[1, 2, 3], [5, 6]])
        self.assertEqual([group['records'] for group in conflicts], [edges[:3], edges[4:]])
        self.assertEqual(audit.catalog_chronology_conflicts([edge(1, 2), edge(2, 4)]), [])

    def test_catalog_audit_writes_conflicting_records_even_when_it_fails(self):
        conflicts = [{'entries': [1, 2], 'records': []}]
        row = {'battle': '示例史料', 'status': 'review_boundaries', 'source_version': '1.1.0',
               'boundaries': [], 'phases': ['a', 'b'], 'appendix_count': 0,
               'chronology_records': [], 'chronology_conflicts': conflicts}
        with TemporaryDirectory() as temp:
            output = Path(temp) / 'catalog.json'
            with (patch.object(audit, 'audit_archive_catalog', return_value=[row]),
                  patch('sys.argv', ['history_window_boundary_audit.py', '--catalog-stages',
                                    '--output', str(output)])):
                self.assertEqual(audit.main(), 1)
            report = json.loads(output.read_text())
        self.assertEqual(report['summary']['chronology_conflict_groups'], 1)
        self.assertEqual(report['summary']['unavailable_archives'], 0)
        self.assertEqual(report['battles'][0]['chronology_conflicts'], conflicts)

    def test_all_authored_catalog_links_export_with_fixed_frame_addresses(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / 'catalog.json'
            csv_out = Path(temp) / 'chronology.csv'
            pair_csv = Path(temp) / 'pairs.csv'
            review_csv = Path(temp) / 'review.csv'
            with patch('sys.argv', ['history_window_boundary_audit.py', '--catalog-stages',
                                    '--output', str(output), '--chronology-csv', str(csv_out),
                                    '--csv', str(pair_csv), '--review-csv', str(review_csv)]):
                self.assertEqual(audit.main(), 0)
            report = json.loads(output.read_text())
            with csv_out.open(encoding='utf-8-sig', newline='') as stream:
                records = list(csv.DictReader(stream))
            with pair_csv.open(encoding='utf-8-sig', newline='') as stream:
                catalog_csv = list(csv.DictReader(stream))
                pairs = {(row['battle'], row['from_phase'], row['to_phase']):
                         json.loads(row['same_resource_document_leads']) for row in catalog_csv}
            with review_csv.open(encoding='utf-8-sig', newline='') as stream:
                review = list(csv.DictReader(stream))
        self.assertEqual(pairs, {(b['battle'], row['from']['phase_id'], row['to']['phase_id']):
                         row['same_resource_document_leads'] for b in report['battles'] for row in b['boundaries']})
        self.assertEqual(report['summary']['pairs_with_same_resource_document_leads'], sum(map(bool, pairs.values())))
        wanjialing = pairs[('抗日战争-万家岭战役-1938.09下旬至1938.10', 'oct8_counterattacks', 'oct9_final_orders')]
        self.assertTrue(any('pdf_page_locator' in lead['match_types'] and
                            'wjl-wu1940-army66-oct8-oct9' in {d['document_id'] for d in lead['from']} and
                            'wjl-wu1940-army74-oct8-oct9' in {d['document_id'] for d in lead['to']}
                            for lead in wanjialing))
        expected = set()
        expected_review = {}
        classified = set()
        for profile in report['battles']:
            archive = history_replay.pin(profile['battle'], version=profile['source_version'])
            linked_pairs = {frozenset((r['from']['phase_id'], r['to']['phase_id']))
                            for r in profile['chronology_records']}
            for pair in profile['boundaries']:
                ids = tuple(pair[side]['phase_id'] for side in ('from', 'to'))
                if pair.get('reciprocal_date_alternatives'):
                    classified.add((profile['profile_id'], *ids))
                if (pair['evidence_scope'] == 'both_have_frames' and frozenset(ids) not in linked_pairs
                        and not pair.get('reciprocal_date_alternatives')):
                    expected_review[(profile['profile_id'], *ids)] = (profile, pair, archive['pack'])
            for ref in archive['initial']['definition'].get('archive_phase_links', []):
                expected.add((profile['battle'], profile['source_version'], archive['pack']['dataset_hash'],
                              ref['earlier_event_id'], ref['later_event_id']))
            raw_rows = profile['chronology_records']
            for row in raw_rows:
                for side in ('from', 'to'):
                    entry = row[side]
                    frame = archive['pack']['events'][entry['entry_number'] - 1]
                    self.assertEqual(entry['date_label'], frame['date_label'])
                    self.assertEqual(frame['historical_binding']['operation_id'], entry['operation_id'])
        self.assertEqual(classified,{('AJ17-cheqiao','core_march5_6','core_march5_7')})
        self.assertEqual(report['summary']['pairs_with_reciprocal_date_alternatives'],len(classified))
        visible, = [json.loads(row['reciprocal_date_alternatives']) for row in catalog_csv
                    if row['reciprocal_date_alternatives'] != 'null']
        self.assertIn('撤离日期',visible['from']['cites_alternative']['scope'])
        self.assertEqual(len(review), len(expected_review))
        for row in review:
            profile, pair, pack = expected_review.pop((row['profile_id'], row['from_phase'], row['to_phase']))
            self.assertEqual(row['source_definition_hash'], profile['source_definition_hash'])
            self.assertEqual(row['source_pack_hash'], pack['dataset_hash'])
            self.assertEqual(row['carryover_status'], 'not_established_by_archive')
            for side in ('from', 'to'):
                entries = json.loads(row[side+'_entries'])
                self.assertEqual(entries, pair[side]['bound_entries'])
                for entry in entries:
                    frame = pack['events'][entry['entry_number'] - 1]
                    self.assertEqual(entry['operation_id'], frame['historical_binding']['operation_id'])
                    self.assertEqual(entry['date_label'], frame['date_label'])
            counts = json.loads(row['frame_date_pair_counts'])
            candidates = json.loads(row['forward_frame_candidates'])
            leads = json.loads(row['forward_source_leads'])
            self.assertEqual(sum(counts.values()), len(pair['from']['bound_entries']) * len(pair['to']['bound_entries']))
            self.assertEqual(counts['forward'], len(candidates))
            if row['review_action'] != 'confirm_date_and_scope':
                self.assertTrue(candidates)
            for candidate in candidates:
                before, after = (pack['events'][candidate[side+'_entry_number']-1] for side in ('from', 'to'))
                bounds = [history_replay._phase_link_day_bounds(event['date_label']) for event in (before, after)]
                self.assertLess(bounds[0][1], bounds[1][0])
            for lead in leads:
                self.assertIn({side+'_entry_number': lead[side]['entry_number'] for side in ('from', 'to')}, candidates)
                for side in ('from', 'to'):
                    position = lead[side]
                    self.assertTrue(position['sources'])
                    self.assertTrue(all(source['locator'] and audit._document_resource_url(source['url']) == lead['resource_url']
                                        for source in position['sources']))
                    if lead['kind'] != 'frame_citations':
                        document = pack['events'][position['document_entry_number'] - 1]
                        self.assertEqual(document['archive_entry_id'], position['document_id'])
            if row['review_action'] == 'compare_shared_sources':
                self.assertTrue(leads)
            elif row['review_action'] == 'seek_direct_source':
                self.assertFalse(leads)
        self.assertFalse(expected_review)
        self.assertEqual({(row['battle'], row['source_version'], row['source_pack_hash'],
                           row['from_event'], row['to_event']) for row in records}, expected)
        self.assertEqual(len(records), len(expected))
        self.assertEqual(report['summary']['chronology_record_count'], len(records))
        self.assertEqual(report['summary']['chronology_conflict_groups'], 0)
        self.assertTrue(all(row['carryover_status'] == 'not_established_by_archive' for row in records))
        self.assertTrue(any(row['from_event'] == 'WH-Fujin-withdrawal' and row['to_event'] == 'WH-N17-mountain'
                            and row['catalog_relation'] == 'non_neighbor' for row in records))

    def test_two_windows_from_one_archive_do_not_double_count_source_pairs(self):
        boundary = {'from': {'phase_id': 'a'}, 'to': {'phase_id': 'b'},
                    'chronology_links': [], 'carryover_status': 'not_established_by_archive'}
        a = {'window_id': 'one', 'status': 'review_boundaries', 'phase_ids': ['a', 'b'],
             'boundaries': [boundary], 'source_definition_hash': 'same-definition'}
        one = {'profile_id': 'profile', 'windows': [a, {**a, 'window_id': 'two'}]}
        self.assertEqual(audit.summarize([one])['declared_boundary_count'], 2)
        self.assertEqual(audit.summarize([one])['distinct_bound_source_pairs'], 1)
        one['windows'][1]['source_definition_hash'] = 'other-definition'
        self.assertEqual(audit.summarize([one])['distinct_bound_source_pairs'], 2)

    def test_newer_archive_evidence_stays_separate_from_the_original_window(self):
        phases = [{'id': key, 'label': key, 'date': {'label': date}} for key, date in (
            ('a', '1938-10-06'), ('other', '1938-10-07'), ('b', '1938-10-08'))]
        events = [{'historical_binding': {'phase_id': p['id'], 'operation_id': p['id'] + '-event'},
                   'date_label': p['date']['label'], 'sources': []} for p in phases] + [{'archive_entry_id': 'doc'}]
        archive = {'initial': {'definition': {'phases': phases}}, 'pack': {'events': events}}
        citation = {'id': 'source', 'locator': 'p. 3', 'url': 'https://example.org'}
        direct = {'id': 'b-event', 'cursor': 2, 'phase': {'id': 'b', 'relation': 'later'},
                  'sources': [citation], 'note': 'newly cited'}
        doc = {'id': 'doc', 'cursor': 3}
        old = {'from': {'phase_id': 'a'}, 'to': {'phase_id': 'b'}, 'chronology_links': []}
        before = json.dumps(old)
        same_order = audit.compare_latest_boundary(old, archive, {
            0: {'related_phase_events': [direct], 'related_documents': [doc]}, 2: {'related_documents': [doc]},
        })
        self.assertEqual(same_order['status'], 'later_archive_direct_reference')
        self.assertEqual(same_order['direct_references'][0]['to']['entry_number'], 3)
        self.assertEqual(same_order['shared_documents'][0]['entry_number'], 4)
        self.assertEqual(same_order['reverse_references'], [])
        reverse = audit.compare_latest_boundary({'from': old['to'], 'to': old['from']}, archive, {
            0: {'related_phase_events': [direct]},
        })
        self.assertEqual(reverse['status'], 'later_archive_reverse_reference')
        self.assertEqual(reverse['reverse_references'][0]['from']['operation_id'], 'a-event')
        shared = audit.compare_latest_boundary(old, archive, {
            0: {'related_documents': [doc]}, 2: {'related_documents': [doc]},
        })
        self.assertEqual(shared['status'], 'later_archive_shared_context')
        missing = audit.compare_latest_boundary({**old, 'to': {'phase_id': 'omitted'}}, archive, {})
        self.assertEqual(missing['status'], 'phase_not_in_later_archive')
        self.assertEqual(missing['missing_phases'], ['omitted'])
        self.assertTrue(all(test['carryover_status'] == 'not_established_by_archive'
                            for test in [same_order, reverse, shared, missing]))
        self.assertEqual(json.dumps(old), before)

    def test_optional_window_comparison_does_not_change_primary_report(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            command = ['history_window_boundary_audit.py', '--all-window-versions', '--output', str(root/'old')]
            with patch('sys.argv', command):
                self.assertEqual(audit.main(), 0)
            with patch('sys.argv', command[:-1] + [str(root/'new'), '--latest-comparison', str(root/'compare')]):
                self.assertEqual(audit.main(), 0)
            self.assertEqual((root/'old').read_bytes(), (root/'new').read_bytes())
            primary = json.loads((root/'old').read_bytes())
            result = json.loads((root/'compare').read_bytes())
        expected = {(x['window_id'], x['window_version'], y['from']['phase_id'], y['to']['phase_id'])
                    for b in primary['battles'] for x in b['windows'] for y in x['boundaries']}
        rows = result['boundaries']
        self.assertEqual({(r['window_id'], r['window_version'], r['from_phase'], r['to_phase'])
                          for r in rows}, expected)
        self.assertEqual(len(rows), len(expected))
        self.assertTrue(all(r['carryover_status'] == 'not_established_by_archive' for r in rows))

    def test_real_windows_use_the_window_bound_version_and_include_single_phase(self):
        rows = audit.audit_windows()
        catalog = historical_initial.catalog()
        self.assertEqual(len(rows), len(catalog))
        indices = {x['battle']: x for x in rows}
        for item in catalog:
            battle = item['battle']
            expected = {}
            for version in campaign_windows.catalog(battle):
                expected[version['id']] = version
            windows = indices[battle]['windows']
            self.assertEqual(set(expected), {w['window_id'] for w in windows})
            for window in windows:
                identity = window['window_id']
                expected_version = expected[identity]['version']
                definition = campaign_windows.pin(identity, expected_version)['definition']
                archive = history_replay.pin(battle, version=definition['historical_initial']['version'])
                self.assertEqual(window['source_version'], archive['initial']['version'])
                self.assertEqual(window['source_pack_hash'], archive['pack']['dataset_hash'])
                self.assertEqual(window['phase_ids'], definition['phase_ids'])
                self.assertEqual([(r['from']['phase_id'], r['to']['phase_id']) for r in window['boundaries']],
                                 list(zip(definition['phase_ids'], definition['phase_ids'][1:])))
                self.assertEqual(window['status'], 'review_boundaries' if window['boundaries'] else 'single_phase')
        total = audit.summarize(rows)
        self.assertGreater(total['declared_boundary_count'], 0)
        self.assertGreater(total['single_phase_window_count'], 0)
        self.assertGreater(total['battles_without_window'], 0)

    def test_unreadable_archive_is_reported_without_falling_back(self):
        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        source = next(row for row in campaign_windows.catalog(battle) if row['id'] == 'WJL-oct6-10')
        with patch.object(history_replay, 'pin', side_effect=ValueError('missing fixed archive')) as pin:
            window = audit.audit_window(battle, source)
        self.assertEqual(window['status'], 'source_unavailable')
        self.assertEqual(window['boundaries'], [])
        self.assertEqual(window['source_version'], source['historical_initial']['version'])
        self.assertIsNone(window['source_pack_hash'])
        pin.assert_called_once_with(battle, version=window['source_version'])

    def test_catalog_audit_keeps_a_broken_latest_seal_visible(self):
        profile = {'battle': '示例史料', 'profile_id': 'sample'}
        registry = {'profiles': {'sample': {'1.1.0': {}, '1.2.0': {}}}}
        with (patch.object(historical_initial, 'catalog', return_value=[profile]),
              patch.object(history_replay, '_read_frozen_registry', return_value=registry),
              patch.object(history_replay, 'pin', side_effect=ValueError('损坏')) as pin):
            row, = audit.audit_archive_catalog()
        pin.assert_called_once_with('示例史料', version='1.2.0')
        self.assertEqual(row['source_version'], '1.2.0')
        self.assertEqual(row['status'], 'source_unavailable')
        self.assertEqual(row['boundaries'], [])

    def test_all_window_editions_are_covered_without_switching_their_archive(self):
        with patch.object(audit, 'audit_window', wraps=audit.audit_window) as inspect:
            all_editions = audit.audit_windows(all_versions=True)
        rows = [entry for battle in all_editions for entry in battle['windows']]
        expected = {(path.parent.name, path.stem) for path in campaign_windows.DATA_ROOT.glob('*/*.json')}
        self.assertEqual({(row['window_id'], row['window_version']) for row in rows}, expected)
        self.assertEqual(len(rows), len(expected))
        self.assertEqual(inspect.call_count, len(expected))
        self.assertTrue(all(row['source_definition_hash'] == campaign_windows.load(row['window_id'],
                            row['window_version'])['historical_initial']['definition_hash'] for row in rows))


if __name__ == '__main__':
    unittest.main()
