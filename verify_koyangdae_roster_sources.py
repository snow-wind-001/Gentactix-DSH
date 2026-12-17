"""Separate B Company affiliation from temporary command in the fixed archive."""
import copy
import unittest

from backend.main import _native_tool_dispatch
from gentactix import historical_initial as hi, historical_operations as ho
from gentactix import historical_reviews as hr, history_replay as replay


BATTLE = '抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31'
CHN = 'kw.cn.regiment348'
USA = 'kw.us.division3'
ARMY = 'kw7-kelly-cmh-command-scope'
UNIT = 'kw7-kelly-regiment-history-relief'
PERSONNEL = 'kw7-kelly-dpaa-personnel-affiliation'
IDS = {ARMY, UNIT, PERSONNEL}


class KoyangdaeRosterSourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = replay.pin(BATTLE, version='1.2.5')
        cls.new = replay.pin(BATTLE, version='1.2.6')

    def test_comparison_preserves_frames_without_declaring_full_rosters(self):
        before, after = (a['initial']['definition'] for a in (self.old, self.new))
        for field in ('units', 'phases', 'coverage'):
            self.assertEqual(before[field], after[field])
        self.assertEqual([e for e in self.new['pack']['events'] if e.get('archive_entry_id') not in IDS],
                         self.old['pack']['events'])
        old_notes = hr.parent_source_reviews(before)
        coverage = hi.direct_children_coverage(after['units'])
        notes = hr.parent_source_reviews(after, coverage=coverage)
        self.assertEqual({k: v for k, v in old_notes.items() if k not in (CHN, USA)},
                         {k: v for k, v in notes.items() if k not in (CHN, USA)})
        for parent, wanted in [(CHN, [ARMY, UNIT]), (USA, [ARMY, UNIT, PERSONNEL])]:
            self.assertEqual(hr.parent_review_states(coverage, notes)[parent], 'source_uncertain')
            self.assertTrue(coverage[parent]['unlisted_membership_unknown'])
            self.assertEqual([ref['archive_document_id'] for ref in notes[parent]['supplementary_evidence']], wanted)
        self.assertIn('第8连', notes[CHN]['finding'])
        self.assertIn('第1营B连', notes[USA]['finding'])
        self.assertIn('临时受第2营指挥', notes[USA]['finding'])
        a, b = [ho.objective_guidance({**edition['initial'], 'phase_id': 'koyangdae_sep18'})
                for edition in (self.old, self.new)]
        self.assertTrue(a['sources'])
        self.assertEqual(a['binding']['guidance_hash'], b['binding']['guidance_hash'])

    def test_new_documents_are_references_and_not_dated_as_contemporaneous(self):
        for archive, expected in [(self.old, set()), (self.new, IDS)]:
            session = {'war_state': replay.frame_pinned(archive, 0),
                       'product_mode': 'analysis', 'simulation_mode': 'replay'}
            previous = copy.deepcopy(session)
            for role, matches in [('entry', set()), ('reported', expected)]:
                reply = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': {
                    'kind': 'documents', 'query': '1952-09-18', 'date_role': role, 'phase_id': 'campaign_reference',
                }})
                self.assertTrue(reply['ok'] and reply['readonly'], reply)
                self.assertEqual({row['id'] for row in reply['documents']}, matches)
                for doc in reply['documents']:
                    self.assertEqual(doc['precision'], '日期未定')
                    self.assertTrue(doc['reported_date_match'])
                    self.assertNotIn('entry_date_match', doc)
                    event = archive['pack']['events'][doc['entry_number']-1]
                    self.assertNotIn('historical_binding', event)
                    self.assertNotIn('event_key', event)
            self.assertEqual(session, previous)


if __name__ == '__main__':
    unittest.main()
