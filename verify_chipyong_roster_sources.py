"""The interrogation transcriptions are archival leads, not a complete roster."""
import unittest

from gentactix import historical_initial as hi, historical_operations as ho
from gentactix import historical_reviews as hr, history_replay as replay


BATTLE = '抗美援朝-第四次战役-1951.01.25至1951.04.21'
REPORTS = (
    ('kw4-atis2856-115th-roster', '1951-01-13', ['1950-12-24', None]),
    ('kw4-atis3917-376th-account', '1951-03-09', ['1951-02-12', '1951-02-14']),
    ('kw4-atis4085-377th-account', '1951-03-21', ['1951-02-16', '1951-02-23']),
)


class ChipyongRosterSourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = replay.pin(BATTLE, version='1.2.5')
        cls.new = replay.pin(BATTLE, version='1.2.6')

    def test_no_change_to_historical_roster_or_target_rules(self):
        original, candidate = (pack['initial']['definition'] for pack in (self.old, self.new))
        for key in ('units', 'phases', 'coverage'):
            self.assertEqual(original[key], candidate[key])
        guidance = [ho.objective_guidance(dict(row['initial'], phase_id='chipyong_second_night'))
                    for row in (self.old, self.new)]
        self.assertTrue(guidance[0]['sources'])
        self.assertEqual([row['binding']['initial_version'] for row in guidance], ['1.2.5', '1.2.6'])
        self.assertEqual(guidance[0]['binding']['guidance_hash'], guidance[1]['binding']['guidance_hash'])
        self.assertEqual(*({k: v for k, v in row.items() if k != 'binding'} for row in guidance))
        ids = {entry[0] for entry in REPORTS}
        self.assertEqual([e for e in self.new['pack']['events'] if e.get('archive_entry_id') not in ids],
                         self.old['pack']['events'])

    def test_both_parent_reviews_stay_uncertain(self):
        old, new = (pack['initial']['definition'] for pack in (self.old, self.new))
        coverage = hi.direct_children_coverage(new['units'])
        notes = hr.parent_source_reviews(new, coverage=coverage)
        old_notes = hr.parent_source_reviews(old)
        for parent, witnessed in (
            ('kw.cn.corps39', [REPORTS[0][0]]),
            ('kw.cn.corps42', [REPORTS[1][0], REPORTS[2][0]]),
        ):
            with self.subTest(parent=parent):
                self.assertTrue(coverage[parent]['unlisted_membership_unknown'])
                self.assertEqual(hr.parent_review_states(coverage, notes)[parent], 'source_uncertain')
                self.assertEqual([ref['archive_document_id'] for ref in notes[parent]['supplementary_evidence']],
                                 witnessed)
                self.assertFalse(old_notes[parent].get('supplementary_evidence'))

    def test_dates_and_document_links_are_scoped_to_original_accounts(self):
        pack, initial = self.new['pack'], self.new['initial']
        refs = replay._archive_reference_index(pack, initial)
        for i, (identity, issue_date, reported) in enumerate(REPORTS):
            with self.subTest(document=identity):
                cursor, event = next((j, e) for j, e in enumerate(pack['events'])
                                     if e.get('archive_entry_id') == identity)
                self.assertEqual(event['date'], issue_date)
                self.assertNotIn('event_key', event)
                ref = refs[cursor]
                self.assertEqual([row['bounds'] for row in ref['document_reported_dates']],
                                 [[date, date] if date else None for date in reported])
                related = {REPORTS[3-i][0]} if i else set()
                self.assertEqual({row['id'] for row in ref.get('related_documents', [])}, related)


if __name__ == '__main__':
    unittest.main()
