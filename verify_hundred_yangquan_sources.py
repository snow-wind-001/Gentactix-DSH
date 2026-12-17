"""Read-only Yangquan evidence does not imply a Mount Shinao roster."""
import unittest

from gentactix import historical_initial as hi, historical_reviews as hr, history_replay as replay


BATTLE = '抗日战争-百团大战-1940.08.20至1941.01.24'
PARENT = 'ww2.jp.independent_brigade4'
BOOK = 'bt-jp15-battalion-history-aug1940'
STAFF = 'bt-jp15-staff-1940-dec31'
REGION = 'bt-ehime-yangquan-garrison-scope'


class HundredYangquanSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = replay.pin(BATTLE, version='1.1.5')
        cls.new = replay.pin(BATTLE, version='1.1.6')

    def test_reading_does_not_change_registered_units_or_existing_frames(self):
        old, new = (row['initial']['definition'] for row in (self.old, self.new))
        for key in ('units', 'phases', 'coverage'):
            self.assertEqual(old[key], new[key])
        coverage = hi.direct_children_coverage(new['units'])
        notes = hr.parent_source_reviews(new, coverage=coverage)
        self.assertTrue(coverage[PARENT]['unlisted_membership_unknown'])
        self.assertEqual(hr.parent_review_states(coverage, notes)[PARENT], 'source_uncertain')
        self.assertEqual([ref['archive_document_id'] for ref in notes[PARENT]['supplementary_evidence']
                          if 'archive_document_id' in ref], [BOOK, STAFF, REGION])
        self.assertEqual([row['id'] for row in coverage[PARENT]['registered_direct_children']],
                         ['ww2.jp.independent_battalion15'])
        self.assertEqual([e for e in self.new['pack']['events'] if e.get('archive_entry_id') not in {BOOK, STAFF, REGION}],
                         self.old['pack']['events'])

    def test_battalion_history_staff_date_and_publication_date_stay_distinct(self):
        pack, initial = self.new['pack'], self.new['initial']
        events = pack['events']
        refs = replay._archive_reference_index(pack, initial)
        for identity, date, ranges in (
            (BOOK, None, [['1940-08-20', '1940-08-25'], ['1940-08-26', '1940-08-27']]),
            (STAFF, '1940-12-31', [['1940-12-31', '1940-12-31']]),
            (REGION, '1988-02-29', [['1940-08-01', '1940-08-31']]),
        ):
            with self.subTest(identity=identity):
                cursor, event = next((i, e) for i, e in enumerate(events) if e.get('archive_entry_id') == identity)
                self.assertEqual(event['date'], date)
                self.assertNotIn('event_key', event)
                self.assertEqual([entry['bounds'] for entry in refs[cursor]['document_reported_dates']], ranges)
        cursor = next(i for i, e in enumerate(events) if e.get('archive_entry_id') == BOOK)
        self.assertEqual({r['id'] for r in refs[cursor]['related_documents']}, {STAFF, REGION})


if __name__ == '__main__':
    unittest.main()
