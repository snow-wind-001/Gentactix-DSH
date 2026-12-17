"""A wrong-edition preview probe must distinguish isolation from a broken reader."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


def response(code, payload):
    return SimpleNamespace(status_code=code, is_success=200 <= code < 300,
                           text=str(payload), json=lambda: payload)


class ArchivePeerPreviewTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.checkpoint = Path(temporary.name) / 'checkpoint.json'
        self.checkpoint.write_bytes(b'untouched archive checkpoint')
        self.current = 'a' * 64
        self.previous = 'b' * 64
        self.event = {'event': 'archival reading fixture'}
        self.rejected = response(409, {'detail': '史料版本已变化，请重新打开查找'})
        self.previews = {'readonly': True, 'committed_cursor': 0,
                         'replay': {'cursor': 0, 'dataset_hash': self.current, 'event': self.event}}

    def verify(self, client):
        from tools.qa.history_source_replay_audit import _check_peer_preview

        return _check_peer_preview(client, '/api/sessions/temporary', self.checkpoint,
                                   self.current, self.previous, self.event)

    def test_wrong_edition_is_rejected_and_expected_edition_still_reads(self):
        client = Mock()
        client.get.side_effect = [self.rejected, response(200, self.previews)]
        self.assertTrue(self.verify(client)['checkpoint_unchanged'])
        self.assertEqual([call.kwargs['params']['dataset_hash'] for call in client.get.call_args_list],
                         [self.previous, self.current])

    def test_unrelated_conflict_or_broken_reader_does_not_pass(self):
        for wrong, correct in ((response(409, {'detail': '未初始化'}), response(200, self.previews)),
                               (self.rejected, response(409, {'detail': '未初始化'})),
                               (self.rejected, response(200, {**self.previews, 'committed_cursor': 1}))):
            with self.subTest(wrong=wrong, correct=correct):
                client = Mock()
                client.get.side_effect = [wrong, correct]
                with self.assertRaises(AssertionError):
                    self.verify(client)

    def test_either_preview_mutating_the_checkpoint_fails_even_if_size_matches(self):
        for mutating_lookup in (self.previous, self.current):
            self.checkpoint.write_bytes(b'old')
            client = Mock()

            def query(_path, *, params):
                digest = params['dataset_hash']
                if digest == mutating_lookup:
                    self.checkpoint.write_bytes(b'new')
                return self.rejected if digest == self.previous else response(200, self.previews)

            client.get.side_effect = query
            with self.subTest(digest=mutating_lookup), self.assertRaisesRegex(AssertionError, '检查点'):
                self.verify(client)

    def test_peer_only_result_is_not_a_complete_replay_receipt(self):
        from tools.qa.history_reader_receipts import _batch_records

        receipt = {'scope': 'sealed_history_peer_preview_only', 'battles': [{'battle': 'A'}],
                   'expected_battles': 1, 'expected_editions': 1, 'dsh_calls': 0, 'afsim_calls': 0,
                   'editable_source_calls': 0, 'current_anchor_calls': 0}
        with self.assertRaisesRegex(ValueError, '范围.*完整回放'):
            _batch_records(receipt)

    def test_isolation_coverage_rejects_stale_or_partial_receipts(self):
        from copy import deepcopy
        from tools.qa.history_reader_receipts import verify_peer_previews

        receipt = {'scope': 'sealed_history_peer_preview_only', 'expected_battles': 1,
                   'expected_editions': 1, 'dsh_calls': 0, 'afsim_calls': 0,
                   'editable_source_calls': 0, 'current_anchor_calls': 0, 'battles': [
                       {'battle': 'A', 'version': '1.1.0', 'other_version': '1.0.0',
                        'source_hash': 'state-now', 'other_source_hash': 'state-prior',
                        'pack_hash': 'same-pack', 'other_pack_hash': 'same-pack', 'passed': True,
                        'other_version_preview_rejected': True, 'correct_version_preview_accepted': True,
                        'checkpoint_unchanged': True}]}
        expected = {'A': {'version': '1.1.0', 'prior_version': '1.0.0',
                          'source_hash': 'state-now', 'prior_source_hash': 'state-prior',
                          'pack_hash': 'same-pack', 'prior_pack_hash': 'same-pack'}}
        summary = verify_peer_previews(receipt, expected)
        self.assertEqual(summary['same_pack_distinct_editions'], 1)
        self.assertEqual(summary['verified_archives'], 1)
        self.assertNotIn('frames', summary)
        for field, value in (('other_version', '0.1.0'), ('other_pack_hash', 'wrong-pack'),
                             ('other_source_hash', 'state-now'), ('correct_version_preview_accepted', False),
                             ('checkpoint_unchanged', 1)):
            data = deepcopy(receipt)
            data['battles'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_peer_previews(data, expected)
        with self.assertRaisesRegex(ValueError, '范围'):
            verify_peer_previews(receipt, {**expected, 'B': expected['A']})
