"""Check Wuhan's read-only source dates without changing earlier editions."""

import unittest

from gentactix import historical_initial as hi, history_replay as replay


class WuhanHuangchuanArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        battle = next(row['battle'] for row in hi.catalog() if row['profile_id'] == 'AJ06-wuhan')
        cls.old, cls.new = (replay.pin(battle, version=version) for version in ('1.6.21', '1.6.22'))
        cls.electric = 'wh-huangchuan-telegram-sep22-facsimile'
        cls.journal = 'wh-huangchuan-shawo-wartime-public-sep28'
        cls.frames = {row['archive_entry_id']: idx for idx, row in enumerate(cls.new['pack']['events'])
                      if row.get('archive_entry_id')}

    def doc(self, identity):
        return replay.preview_pinned(self.new, self.frames[identity])['replay']

    def test_original_dates_preserve_report_time_and_digit_uncertainty(self):
        catalog = self.doc('wh-huangchuan-telegram-sep22')
        self.assertNotIn('document_reported_dates', catalog)
        facsimile = self.doc(self.electric)
        self.assertEqual(facsimile['event']['date'], '1938-09-22')
        rows = facsimile['document_reported_dates']
        self.assertEqual([row['bounds'] for row in rows], [['1938-09-16'] * 2, None])
        self.assertTrue(all(row['kind'] == 'reported' for row in rows))
        self.assertIn('銑日', rows[0]['source_date_label'])
        self.assertIn('不作精确日期', rows[1]['scope'])
        self.assertIn(self.electric, {row['id'] for row in catalog['related_documents']})

    def test_journal_imprint_and_two_distinct_observations(self):
        item = self.doc(self.journal)
        self.assertEqual(item['event']['date'], '1938-09-28')
        rows = item['document_reported_dates']
        self.assertEqual([row['bounds'] for row in rows], [['1938-09-17'] * 2, ['1938-09-19'] * 2])
        self.assertIn('潢川', rows[0]['scope'])
        self.assertIn('沙窝', rows[1]['scope'])
        state = replay.frame_pinned(self.new, 0)
        result = replay.document_observation(state, {'kind': 'documents', 'query': '1938-09-19',
                                                      'date_role': 'reported', 'limit': 8})
        match, = [doc for doc in result['documents'] if doc['id'] == self.journal]
        self.assertEqual(match['entry_number'], self.frames[self.journal] + 1)
        self.assertTrue(match['reported_date_match'])
        self.assertEqual(state['history_replay']['cursor'], 0)

    def test_entry_dates_not_accepted_as_dates_reported_in_document(self):
        state = replay.frame_pinned(self.new, 0)
        for identity, day in [(self.electric, '1938-09-22'), (self.journal, '1938-09-28')]:
            args = {'kind': 'documents', 'query': day, 'limit': 8}
            with self.subTest(document=identity):
                entry = replay.document_observation(state, {**args, 'date_role': 'entry'})
                reported = replay.document_observation(state, {**args, 'date_role': 'reported'})
                self.assertIn(identity, {row['id'] for row in entry['documents']})
                self.assertNotIn(identity, {row['id'] for row in reported['documents']})

    def test_only_archival_reference_changes(self):
        old_d, new_d = (a['initial']['definition'] for a in (self.old, self.new))
        for field in ('units', 'phases', 'coverage', 'archive_phase_links', 'archive_figures'):
            self.assertEqual(old_d[field], new_d[field])
        latest = self.new['pack']['events']
        self.assertEqual(self.old['pack']['events'], [e for e in latest if e.get('archive_entry_id') not in
                                                     (self.electric, self.journal)])
        for target, source in [('WH-N17-plain', self.electric), ('WH-Shawo-later-contact', self.journal)]:
            cursor, = [n for n, row in enumerate(latest) if row.get('historical_binding', {}).get('operation_id') == target]
            record = replay.preview_pinned(self.new, cursor)['replay']
            link, = [link for link in record['related_documents'] if link['id'] == source]
            self.assertEqual(link['relation'], 'comparison')


if __name__ == '__main__':
    unittest.main()
