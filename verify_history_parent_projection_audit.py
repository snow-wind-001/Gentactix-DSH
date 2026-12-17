"""Regression coverage for archived parent-citation projection auditing."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from gentactix import historical_initial, historical_reviews, history_replay
from tools.qa import history_parent_projection_audit as audit


class ParentProjectionAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = 'AJ17-cheqiao'
        cls.parent = 'ww2.cn.new4_division3'
        cls.registry = historical_reviews.read_parent_source_reviews()[cls.profile]
        cls.battle = next(row['battle'] for row in historical_initial.catalog()
                          if row['profile_id'] == cls.profile)
        cls.archives = {v: history_replay.pin(cls.battle, version=v) for v in ('1.4.6', '1.4.7', '1.4.8')}

    def test_prior_editions_open_only_their_own_documents(self):
        rows = [(self.battle, self.profile, version, None, version == '1.4.8', archive['initial']['definition'])
                for version, archive in self.archives.items()]
        report = audit.audit_inventory(rows, registry={self.profile: self.registry})
        self.assertEqual(report['errors'], [])
        self.assertEqual([row['archive_links_checked'] for row in report['editions']], [2, 5, 7])
        self.assertEqual(report['summary']['passed_editions'], 3)

    def test_rejects_later_document_added_to_older_reader_response(self):
        index = history_replay.parent_review_index
        later = self.archives['1.4.8']
        digest = history_replay._pinned_dataset_hash(later['pack'], later['initial'])
        extra = index(later, digest)['entries'][self.parent]['supplementary_evidence'][-1]

        def leak(archive, digest):
            result = index(archive, digest)
            result['entries'][self.parent]['supplementary_evidence'].append(extra)
            return result

        with patch.object(history_replay, 'parent_review_index', side_effect=leak):
            with self.assertRaisesRegex(ValueError, '编制出处接口.*本版登记'):
                audit.verify_archive(self.archives['1.4.6'], self.registry['1.4.6'])

    def test_rejects_wrong_document_locator_even_with_matching_id(self):
        preview = history_replay.preview_pinned

        def wrong(archive, cursor):
            result = preview(archive, cursor)
            event = result['replay']['event']
            for source in event['sources']:
                source['locator'] = '不相关的页码'
            return result

        with patch.object(history_replay, 'preview_pinned', side_effect=wrong):
            with self.assertRaisesRegex(ValueError, '文书预览.*出处'):
                audit.verify_archive(self.archives['1.4.8'], self.registry['1.4.8'])

    def test_rejects_missing_frozen_document_in_reference(self):
        archive = deepcopy(self.archives['1.4.8'])
        identity = self.registry['1.4.8']['parents'][self.parent]['archive_evidence'][-1]['archive_document_id']
        archive['pack']['events'] = [row for row in archive['pack']['events']
                                     if row.get('archive_entry_id') != identity]
        with self.assertRaisesRegex(ValueError, '封存文书.*没有唯一条号'):
            audit.verify_archive(archive, self.registry['1.4.8'])

    def test_rejects_native_roster_omitting_a_review_while_browser_retains_it(self):
        observe = history_replay.observation

        def omit(world, **kwargs):
            result = observe(world, **kwargs)
            for row in result['units']:
                row.get('subordinate_coverage', {}).pop('source_scope_review', None)
            return result

        with patch.object(history_replay, 'observation', side_effect=omit):
            with self.assertRaisesRegex(ValueError, '编制观察.*本版登记'):
                audit.verify_archive(self.archives['1.4.8'], self.registry['1.4.8'])

    def test_shared_source_pack_does_not_imply_shared_parent_reviews(self):
        profile = 'LM02-wujiang'
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == profile)
        old, new = (history_replay.pin(battle, version=v) for v in ('1.1.3', '1.1.4'))
        registry = historical_reviews.read_parent_source_reviews()[profile]
        left, right = (audit.verify_archive(archive, registry.get(archive['initial']['version']))
                       for archive in (old, new))
        self.assertEqual(left['source_pack_hash'], right['source_pack_hash'])
        self.assertNotEqual(left['dataset_hash'], right['dataset_hash'])
        self.assertEqual(left['parent_notes_checked'], 0)
        self.assertGreater(left['unreviewed_parents_checked'], 0)
        self.assertGreater(right['parent_notes_checked'], 0)


if __name__ == '__main__':
    unittest.main()
