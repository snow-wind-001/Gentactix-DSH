"""The June ending evidence is a versioned historical reading, not a new result."""
import json
import unittest

from gentactix import historical_operations, historical_version_review, history_replay


BATTLE = '抗美援朝-第五次战役-1951.04.22至1951.06.10'
NEW_IDS = {'kw05-iron-s2196-jun11', 'kw05-iron-s2246-area-scope'}


class IronConclusionSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = history_replay.pin(BATTLE, version='2.3.7')
        cls.new = history_replay.pin(BATTLE, version='2.3.8')
        cls.refs = history_replay._archive_reference_index(cls.new['pack'], cls.new['initial'])

    def test_existing_events_and_unit_facts_are_not_revised(self):
        old = self.old['initial']['definition']
        new = self.new['initial']['definition']
        for field in ('phases', 'units', 'event_order', 'coverage'):
            self.assertEqual(old[field], new[field], field)
        before = self.old['pack']['events']
        after = self.new['pack']['events']
        self.assertEqual([event for event in after if event.get('archive_entry_id') not in NEW_IDS], before)
        self.assertEqual({event['archive_entry_id'] for event in after
                          if event.get('archive_entry_id') in NEW_IDS}, NEW_IDS)

    def test_publication_dates_and_reported_matters_remain_separate(self):
        events = self.new['pack']['events']
        docs = {e.get('archive_entry_id'): (i, e) for i, e in enumerate(events)}
        for doc, stamp, dates in [('kw05-iron-s2196-jun11', '1951-06-13', ['1951-06-11']),
                                  ('kw05-iron-s2246-area-scope', '1951-07-17', ['1951-06-11', '1951-06-12'])]:
            cursor, event = docs[doc]
            self.assertEqual(event['date'], stamp)
            self.assertEqual(event['date_label'], f'{stamp} · 未载钟点')
            self.assertNotIn('event_key', event)
            self.assertEqual([r['bounds'] for r in self.refs[cursor]['document_reported_dates']],
                             [[date, date] for date in dates])
        june11 = next(i for i, e in enumerate(events) if e.get('event_key') == 'KW05-Iron-new-line-Jun11')
        june12 = next(i for i, e in enumerate(events) if e.get('event_key') == 'KW05-Iron-withdraw-Jun12')
        self.assertTrue(NEW_IDS.issubset({r['id'] for r in self.refs[june11]['related_documents']}))
        self.assertTrue(any(r['id'] == 'kw05-iron-s2246-area-scope' and '同日异事' in r['note']
                            for r in self.refs[june12]['related_documents']))

    def test_pinned_absence_is_explicit_without_changing_unrelated_registration(self):
        registry = json.loads(historical_operations.OBJECTIVE_BINDINGS_PATH.read_bytes())
        editions = registry['profiles']['KW05-fifth']
        bound, latest = [p['initial']['definition'] for p in (self.old, self.new)]
        version = historical_version_review.archive_version_difference(bound, latest, editions['2.3.7'], editions['2.3.8'])
        rows = {row['phase_id']: row for row in historical_version_review.archive_objective_records(
            bound, latest, editions, version['objective_binding_validation'])}
        self.assertEqual((rows['iron_blockade']['bound'], rows['iron_blockade']['latest']),
                         ('not_registered', 'explicit_unavailable'))
        self.assertIn('尚缺适用于同一阶段', rows['iron_blockade']['latest_reason'])
        self.assertEqual(editions['2.3.7']['phases']['gloster_final_morning'],
                         editions['2.3.8']['phases']['gloster_final_morning'])


if __name__ == '__main__':
    unittest.main()
