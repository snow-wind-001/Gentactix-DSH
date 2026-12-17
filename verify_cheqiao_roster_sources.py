"""Historical comparison of Cheqiao coordination and an earlier roster witness."""
import unittest

from gentactix import historical_initial as hi, historical_reviews as hr, history_replay as replay


BATTLE = '抗日战争-车桥战役-1944.03.05至1944.03.06'
PARENT = 'ww2.cn.new4_division3'
EARLIER_TABLE = 'cq-third-division-seventh-brigade-1941-table'
COORDINATION = 'cq-third-division-1944-coordination'
UNNAMED = 'cq-local-1944-two-unnamed-regiments'


class CheqiaoRosterSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = replay.pin(BATTLE, version='1.4.4')
        cls.new = replay.pin(BATTLE, version='1.4.5')

    def test_archival_witness_does_not_reclassify_roster_or_presence(self):
        old, new = (row['initial']['definition'] for row in (self.old, self.new))
        for key in ('units', 'phases', 'coverage'):
            self.assertEqual(old[key], new[key])
        coverage = hi.direct_children_coverage(new['units'])
        notes = hr.parent_source_reviews(new, coverage=coverage)
        self.assertTrue(coverage[PARENT]['unlisted_membership_unknown'])
        self.assertEqual(hr.parent_review_states(coverage, notes)[PARENT], 'source_uncertain')
        self.assertEqual([r['archive_document_id'] for r in notes[PARENT]['supplementary_evidence']],
                         [EARLIER_TABLE, COORDINATION])
        self.assertIn('不能倒填1944', notes[PARENT]['finding'])
        self.assertTrue(hr.parent_source_reviews(old)[PARENT]['supplementary_evidence'][0]['external'])

    def test_reported_dates_are_not_current_phase_dates(self):
        pack, initial = self.new['pack'], self.new['initial']
        events = pack['events']
        ref = replay._archive_reference_index(pack, initial)
        new_ids = {EARLIER_TABLE, COORDINATION, UNNAMED}
        self.assertEqual([e for e in events if e.get('archive_entry_id') not in new_ids], self.old['pack']['events'])
        for identity, date, bounds in [
            (EARLIER_TABLE, None, ['1941-07-20', '1941-08-20']),
            (COORDINATION, '2024-11-08', ['1944-03-05', '1944-03-06']),
            (UNNAMED, '2024-08-08', None),
        ]:
            with self.subTest(identity=identity):
                cursor, event = next((i, e) for i, e in enumerate(events) if e.get('archive_entry_id') == identity)
                self.assertEqual(event['date'], date)
                self.assertNotIn('event_key', event)
                record, = ref[cursor]['document_reported_dates']
                self.assertEqual(record['bounds'], bounds)
        cursor = next(i for i, e in enumerate(events) if e.get('archive_entry_id') == UNNAMED)
        self.assertEqual({row['id'] for row in ref[cursor]['related_documents']}, {EARLIER_TABLE, COORDINATION})


if __name__ == '__main__':
    unittest.main()
