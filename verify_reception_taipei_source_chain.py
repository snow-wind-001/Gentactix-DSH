"""Check the distinction between 1945 surrender notices, ceremony, and report."""
import unittest

from gentactix import historical_operations as ho, history_replay as replay


BATTLE = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
FIRST = 'zhijiang-first-memorandum-0821'
APPOINTMENT = 'taiwan-penghu-designation-0903'
PHOTO = 'taipei-surrender-ceremony-1025'
REPORT = 'chenyi-ceremony-report-1026'
DISPATCH = 'reception-arrangements-dispatch-0903'
SECTION = 'taiwan_reception_designation_and_report'
DATES = {FIRST: '1945-08-21', APPOINTMENT: '1945-09-03',
         PHOTO: '1945-10-25', REPORT: '1945-10-26'}


class ReceptionTaipeiSourceChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = replay.pin(BATTLE, version='1.6.9')
        cls.new = replay.pin(BATTLE, version='1.6.10')
        cls.refs = replay._archive_reference_index(cls.new['pack'], cls.new['initial'])
        cls.entries = {event['archive_entry_id']: (i, event)
                       for i, event in enumerate(cls.new['pack']['events']) if 'archive_entry_id' in event}

    def test_archive_appendix_does_not_change_prior_frames_or_executable_stages(self):
        before, after = (entry['initial']['definition'] for entry in (self.old, self.new))
        self.assertEqual(before['units'], after['units'])
        self.assertEqual(before['coverage'], after['coverage'])
        self.assertEqual(*([phase for phase in state['phases'] if not phase.get('archive_only')]
                           for state in (before, after)))
        appendix, = [phase for phase in after['phases'] if phase['id'] == SECTION]
        self.assertTrue(appendix['archive_only'])
        self.assertEqual(appendix['archive_document_ids'], [APPOINTMENT, PHOTO, REPORT])
        self.assertEqual([e for e in self.new['pack']['events'] if e.get('archive_entry_id') not in DATES],
                         self.old['pack']['events'])
        previous, current = [ho.objective_guidance({**row['initial'], 'phase_id': 'zhangjiakou_aug20'})
                             for row in (self.old, self.new)]
        self.assertTrue(previous['sources'])
        self.assertEqual(previous['binding']['guidance_hash'], current['binding']['guidance_hash'])

    def test_dates_do_not_turn_notices_or_retrospective_times_into_activity(self):
        for identity, date in DATES.items():
            with self.subTest(identity=identity):
                _, event = self.entries[identity]
                self.assertEqual(event['date'], date)
                self.assertNotIn('event_key', event)
                self.assertNotIn('historical_binding', event)
        self.assertEqual(self.entries[DISPATCH][1]['date'], self.entries[APPOINTMENT][1]['date'])
        ref = self.refs[self.entries[REPORT][0]]
        self.assertEqual([d['bounds'] for d in ref['document_reported_dates']],
                         [['1945-10-24'] * 2, ['1945-10-25'] * 2])
        self.assertIn('重庆时间', ref['document_reported_dates'][1]['scope'])

    def test_each_chain_edge_connects_two_real_document_references_bidirectionally(self):
        for first, second in [
            ('zhijiang-consultation', FIRST), (FIRST, 'districts-designation'),
            ('districts-designation', APPOINTMENT), (DISPATCH, APPOINTMENT),
            (APPOINTMENT, PHOTO), (PHOTO, REPORT),
        ]:
            for start, end in ((first, second), (second, first)):
                with self.subTest(start=start, end=end):
                    related = self.refs[self.entries[start][0]]['related_documents']
                    found, = [link for link in related if link['id'] == end]
                    self.assertEqual(found['cursor'], self.entries[end][0])
                    self.assertTrue(found['note'])


if __name__ == '__main__':
    unittest.main()
