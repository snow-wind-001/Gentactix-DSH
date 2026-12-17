"""Independent process receipts must agree with the saved archival reading."""
from copy import deepcopy
import unittest


class HistoryArchiveColdReadTests(unittest.TestCase):
    def test_cold_projection_binds_version_cursor_and_contents(self):
        from tools.qa.history_archive_cold_read import cold_projection

        replay = {'dataset_hash': 'reader-scope', 'cursor': 1}
        snapshot = {'turn_count': 1, 'history_timeline': {'stage': '只读档案'},
                    'war_state': {'historical_initial': {'version': '1.0.1'}, 'history_replay': replay}}
        preview = {'committed_cursor': 1, 'readonly': True, 'replay': deepcopy(replay), 'timeline': {}}
        projection = cold_projection(snapshot, preview)
        self.assertEqual((projection['version'], projection['source_hash'], projection['cursor']),
                         ('1.0.1', 'reader-scope', 1))
        changed = deepcopy(snapshot)
        changed['history_timeline']['stage'] = '另一个阶段'
        self.assertNotEqual(cold_projection(changed, preview)['reading_digest'], projection['reading_digest'])
        for change in ({'committed_cursor': 2}, {'readonly': False}, {'replay': {'dataset_hash': 'other', 'cursor': 1}}):
            with self.subTest(change=change), self.assertRaisesRegex(AssertionError, '位置|版本|只读'):
                cold_projection(snapshot, {**preview, **change})

    def test_cold_receipt_rejects_same_pid_incomplete_checks_and_modified_checkpoint(self):
        from tools.qa.history_archive_cold_read import validate_cold_receipt

        wanted = {'version': '1.0.1', 'cursor': 1, 'source_hash': 'scope',
                  'reading_digest': 'reading', 'preview_digest': 'preview'}
        receipt = {'pid': 202, 'initial_memory_empty': True, 'reading': wanted, 'checkpoint_unchanged': True,
                   'other_version_rejected': True, 'other_source_hash': 'previous',
                   'dsh_calls': 0, 'afsim_calls': 0, 'editable_source_calls': 0, 'current_anchor_calls': 0}
        self.assertEqual(validate_cold_receipt(receipt, wanted, 101, 'previous'), receipt)
        for key, value in (('pid', 101), ('pid', True), ('initial_memory_empty', False),
                           ('reading', {**wanted, 'cursor': 0}), ('checkpoint_unchanged', False),
                           ('other_source_hash', 'scope'), ('other_version_rejected', False),
                           ('afsim_calls', 1), ('dsh_calls', False)):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                validate_cold_receipt({**receipt, key: value}, wanted, 101, 'previous')
        with self.assertRaisesRegex(AssertionError, '没有登记'):
            validate_cold_receipt(receipt, wanted, 101, 'previous', require_catalogue=True)
        for registration in ('eager', 'deferred'):
            listed = {**receipt, 'startup_registry': registration, 'startup_listed': True}
            self.assertEqual(validate_cold_receipt(listed, wanted, 101, 'previous', require_catalogue=True), listed)
            with self.assertRaisesRegex(AssertionError, '存档列表'):
                validate_cold_receipt({**listed, 'startup_listed': False}, wanted, 101, 'previous')


if __name__ == '__main__':
    unittest.main()
