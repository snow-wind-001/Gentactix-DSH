"""Regression checks for the all-edition read-only chronology audit."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from gentactix import historical_initial, history_replay
from tools.qa import history_chronology_projection_audit as audit


class ChronologyProjectionTests(unittest.TestCase):
    def setUp(self):
        self.profile = 'AJ04-xuzhou'
        self.battle = next(row['battle'] for row in historical_initial.catalog()
                           if row['profile_id'] == self.profile)
        self.versions = ('1.3.6', '1.3.7', '1.3.8')
        self.archives = [history_replay.pin(self.battle, version=v) for v in self.versions]
        self.endpoints = {'AJ04-XUZHOU-taierzhuang-opening-Mar24-28', 'XZ-Lanling-Apr01'}

    def test_published_editions_keep_distinct_frame_addresses_and_no_future_links(self):
        rows = [(self.battle, self.profile, version, None, i == 2, archive['initial']['definition'])
                for i, (version, archive) in enumerate(zip(self.versions, self.archives))]
        result = audit.audit_inventory(rows)
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['summary']['authored_links'], 2)
        self.assertEqual(result['summary']['directed_links'], 4)
        self.assertEqual(result['summary']['absence_checks'], 2)
        _, old_projection = audit.expected_projection(self.archives[1]['initial']['definition'],
                                                      self.archives[1]['pack']['events'])
        _, new_projection = audit.expected_projection(self.archives[2]['initial']['definition'],
                                                      self.archives[2]['pack']['events'])
        self.assertEqual(sorted(old_projection), [8, 10])
        self.assertEqual(sorted(new_projection), [10, 12])

    def test_rejects_wrong_target_and_phase_direction_in_preview(self):
        preview = history_replay.preview_pinned
        for field, value in (('cursor', 0), ('phase', {'id': 'wrong', 'label': '错', 'relation': 'earlier'}),
                             ('sources', [])):
            def corrupt(archive, cursor):
                data = preview(archive, cursor)
                data['replay']['related_phase_events'][0][field] = value
                return data
            with self.subTest(field=field), patch.object(history_replay, 'preview_pinned', side_effect=corrupt):
                with self.assertRaisesRegex(ValueError, '史料预览.*本版登记不一致'):
                    audit.verify_archive(self.archives[-1], self.endpoints)

    def test_reused_pack_does_not_erase_edition_specific_relations(self):
        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'LM10-jialing')
        old, new = (history_replay.pin(battle, version=v) for v in ('1.3.6', '1.3.7'))
        self.assertEqual(old['pack'], new['pack'])
        earlier, later = (audit.verify_archive(archive, set()) for archive in (old, new))
        self.assertEqual(earlier['source_pack_hash'], later['source_pack_hash'])
        self.assertNotEqual(earlier['dataset_hash'], later['dataset_hash'])
        self.assertEqual(later['directed_links'] - earlier['directed_links'], 2)
        self.assertGreater(later['endpoints_checked'], 0)

    def test_old_retrieval_cannot_borrow_newer_relation(self):
        retrieve = history_replay.event_observation
        _, projection = audit.expected_projection(self.archives[-1]['initial']['definition'],
                                                  self.archives[-1]['pack']['events'])
        leaked = next(iter(projection.values()))

        def corrupt(world, query):
            result = retrieve(world, query)
            for row in result['events']:
                if row['source_operation_id'] == query['query']:
                    row['related_phase_events'] = leaked
            return result

        with patch.object(history_replay, 'event_observation', side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, '事件检索.*本版登记不一致'):
                audit.verify_archive(self.archives[0], self.endpoints)

    def test_rejects_relation_attached_to_unrelated_frame(self):
        original = self.archives[-1]
        references = deepcopy(history_replay._validate_pinned_references(original['pack'], original['initial']))
        link = next(entry['related_phase_events'] for entry in references.values()
                    if entry.get('related_phase_events'))
        references.setdefault(0, {})['related_phase_events'] = link
        with patch.object(history_replay, '_validate_pinned_references', return_value=references):
            with self.assertRaisesRegex(ValueError, '封存索引 第 1 条'):
                audit.verify_archive(original, self.endpoints)

    def test_readonly_tool_wrapper_keeps_chronology_in_the_replay_mode(self):
        from backend.agent_tools import exec_retrieve_history

        archive = self.archives[-1]
        pack, initial = archive['pack'], archive['initial']
        digest = history_replay._pinned_dataset_hash(pack, initial)
        state = {'historical_initial': initial, 'history_replay': {
            'version': history_replay.PINNED_VERSION, 'cursor': 0, 'source_snapshot': pack, 'dataset_hash': digest,
        }}
        endpoint = 'XZ-Lanling-Apr01'
        session = {'product_mode': 'analysis', 'simulation_mode': 'replay', 'war_state': state}
        reply = exec_retrieve_history(session, {'kind': 'events', 'query': endpoint, 'limit': 8})
        self.assertTrue(reply['ok'] and reply['readonly'])
        row, = [item for item in reply['events'] if item['source_operation_id'] == endpoint]
        links, = row['related_phase_events']
        self.assertEqual(links['phase']['relation'], 'earlier')
        outside = exec_retrieve_history({**session, 'simulation_mode': 'open'}, {'kind': 'events', 'query': endpoint})
        self.assertFalse(outside['ok'])
        self.assertNotIn('events', outside)
        self.assertEqual(state['history_replay']['cursor'], 0)


if __name__ == '__main__':
    unittest.main()
