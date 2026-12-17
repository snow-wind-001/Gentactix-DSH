"""Test newly linked historical narratives without admitting stage carryover."""
from copy import deepcopy
import unittest

from gentactix import historical_boundaries as boundaries, historical_operations as ho
from gentactix import historical_reviews as hr, history_replay as replay


BATTLE = '抗日战争-万家岭战役-1938.09下旬至1938.10'
PHASES = ['oct6_orders', 'oct7_attack', 'oct8_counterattacks', 'oct9_final_orders', 'oct10_attacks']
PAIRS = [('WJL-Oct6-orders', 'WJL-Oct7-shibao'), ('WJL-Oct7-changling', 'WJL-Oct8-zhanggu'),
         ('WJL-Oct9-orders', 'WJL-Oct10-74')]


class WanjialingSourceSequenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bound, cls.previous, cls.new = (replay.pin(BATTLE, version=version)
                                            for version in ('2.3.3', '2.3.14', '2.3.15'))

    def test_archive_and_review_records_are_preserved(self):
        before, after = (edition['initial']['definition'] for edition in (self.previous, self.new))
        for key in before.keys() - {'version', 'archive_phase_links'}:
            self.assertEqual(before[key], after[key], key)
        self.assertEqual(self.previous['pack'], self.new['pack'])
        self.assertNotEqual(self.previous['initial']['definition_hash'], self.new['initial']['definition_hash'])
        self.assertEqual(hr.parent_source_reviews(before), hr.parent_source_reviews(after))
        previous_dates, new_dates = (hr.read_phase_date_reviews(edition['initial'])
                                     for edition in (self.previous, self.new))
        self.assertTrue(previous_dates)
        self.assertEqual(list(previous_dates.values()), list(new_dates.values()))
        previous, new = (ho.objective_guidance({**edition['initial'], 'phase_id': 'oct7_attack'})
                         for edition in (self.previous, self.new))
        self.assertIsNotNone(previous)
        self.assertEqual(previous['binding']['guidance_hash'], new['binding']['guidance_hash'])

    def test_only_the_three_directly_sourced_boundaries_receive_archival_links(self):
        for edition in (self.bound, self.previous, self.new):
            with self.subTest(version=edition['initial']['version']):
                refs = replay._archive_reference_index(edition['pack'], edition['initial'])
                result = boundaries.stage_boundaries(PHASES, edition, refs)
                actual = [(link['from']['operation_id'], link['to']['operation_id'])
                          for boundary in result for link in boundary['chronology_links']]
                self.assertEqual(actual, PAIRS if edition is self.new else [])
                self.assertEqual(result[2]['status'], 'registered_order_only')
                self.assertTrue(all(b['carryover_status'] == 'not_established_by_archive' for b in result))

    def test_each_link_opens_both_unchanged_source_frames(self):
        events = {e['event_key']: i for i, e in enumerate(self.new['pack']['events']) if 'event_key' in e}
        for earlier, later in PAIRS:
            for start, target, relation in [(earlier, later, 'later'), (later, earlier, 'earlier')]:
                with self.subTest(start=start, target=target):
                    old = replay.preview_pinned(self.previous, events[start])['replay']
                    new = replay.preview_pinned(self.new, events[start])['replay']
                    self.assertEqual(old['event'], new['event'])
                    self.assertNotIn('related_phase_events', old)
                    link, = [row for row in new['related_phase_events'] if row['id'] == target]
                    self.assertEqual(link['cursor'], events[target])
                    self.assertEqual(link['phase']['relation'], relation)
                    self.assertEqual(link['sources'][0]['id'], 'WJL_GUO')

    def test_readonly_event_lookup_lists_the_same_link_and_preserves_state(self):
        from backend.main import _native_tool_dispatch

        session = {'war_state': replay.frame_pinned(self.new, 0),
                   'product_mode': 'analysis', 'simulation_mode': 'replay'}
        before = deepcopy(session)
        for earlier, later in PAIRS:
            result = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history',
                'args': {'kind': 'events', 'query': earlier}})
            self.assertTrue(result['ok'] and result['readonly'], result)
            event, = [row for row in result['events'] if row['event_key'] == earlier]
            link, = [row for row in event['related_phase_events'] if row['id'] == later]
            self.assertEqual(link['sources'][0]['id'], 'WJL_GUO')
            self.assertEqual(link['phase']['relation'], 'later')
        self.assertEqual(session, before)

    def test_october_ninth_telegram_is_not_a_reported_october_ninth_event(self):
        before, after = (replay.pin(BATTLE, version=v) for v in ('2.3.16', '2.3.17'))
        identity = 'wjl-drnh-yu-telegram-oct9'
        prior = before['initial']['definition']
        latest = after['initial']['definition']
        for key in ('phases', 'units', 'archive_phase_links'):
            self.assertEqual(prior[key], latest[key], key)
        self.assertEqual(before['pack']['events'], [e for e in after['pack']['events']
                                                   if e.get('archive_entry_id') != identity])
        world = replay.frame_pinned(after, 0)
        doc, = replay.document_observation(world, {'query': identity})['documents']
        self.assertEqual(doc['date_label'], '1938-10-09 · 未载钟点')
        dated, = doc['document_reported_dates']
        self.assertEqual(dated['source_date_label'], '七日晚')
        self.assertEqual(dated['bounds'], ['1938-10-07', '1938-10-07'])
        self.assertEqual(dated['sources'][0]['id'], 'WJL_DRNH_YU_1009_IMAGE')
        for day, role, expected in [('1938-10-07', 'reported', True), ('1938-10-08', 'reported', False),
                                     ('1938-10-09', 'reported', False), ('1938-10-09', 'entry', True)]:
            page = replay.document_observation(world, {'query': day, 'date_role': role, 'limit': 8})
            self.assertIsNone(page['next_args'])
            self.assertEqual(any(row['id'] == identity for row in page['documents']), expected, (day, role))
        event, = replay.event_observation(world, {'query': 'WJL-Oct8-zhanggu'})['events']
        link, = [row for row in event['related_documents'] if row['id'] == identity]
        self.assertEqual(link['relation'], 'comparison')
        date_group, = [row for row in event['related_document_dates'] if row['document_id'] == identity]
        self.assertEqual([item['frame_relation'] for item in date_group['items']], ['disjoint'])
        result = boundaries.stage_boundaries(PHASES, after, replay._archive_reference_index(after['pack'], after['initial']))
        self.assertEqual(result[2]['status'], 'registered_order_only')
        self.assertTrue(all(b['carryover_status'] == 'not_established_by_archive' for b in result))


if __name__ == '__main__':
    unittest.main()
