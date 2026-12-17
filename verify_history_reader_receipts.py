"""Evidence for a partial or stale source-reader run must not count as full coverage."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


def records():
    item = {'document_id': 'doc-1', 'cursor': 1, 'items': []}
    seal = {'A': {'version': '1.1.0', 'prior_version': '1.0.0', 'source_hash': 'state-A',
                  'prior_source_hash': 'state-A-prior',
                  'pack_hash': 'pack-A', 'frames': 3, 'document_ids': ['doc-1'],
                  'dates': {'event-1': {'entry_number': 1, 'operation_id': 'event-1', 'comparisons': [item]}}}}
    evidence = {'expected_battles': 1, 'expected_editions': 1, 'battles': [
        {'battle': 'A', 'version': '1.1.0', 'other_version': '1.0.0', 'source_hash': 'state-A',
         'pack_hash': 'pack-A', 'passed': True, 'frames': 3, 'previews': 3, 'midpoint_restore': True,
         'terminal_restore': True, 'other_version_preview_rejected': True,
         'checkpoint_format': 'gentactix-session-v2', 'checkpoint_bytes': 4096,
         'native_documents_verified': ['doc-1'], 'native_document_pages': 1,
         'document_date_events': [{'entry_number': 1, 'operation_id': 'event-1', 'comparisons': [deepcopy(item)]}]}],
        'dsh_calls': 0, 'afsim_calls': 0, 'editable_source_calls': 0, 'current_anchor_calls': 0}
    return seal, evidence


def rolling_records():
    seal, baseline = records()
    old, = baseline['battles']
    changed = deepcopy(old)
    changed.update(version='1.2.0', other_version='1.1.0', source_hash='state-A2', pack_hash='pack-A2')
    stable = deepcopy(old)
    stable.update(battle='B', source_hash='state-B', pack_hash='pack-B')
    baseline['battles'].append(stable)
    baseline.update(expected_battles=2, expected_editions=2)
    seal['B'] = {**deepcopy(seal['A']), 'source_hash': 'state-B', 'pack_hash': 'pack-B',
                 'older_versions': ('1.0.0',)}
    seal['A'].update(version='1.2.0', prior_version='1.1.0', source_hash='state-A2', pack_hash='pack-A2',
                     prior_source_hash='state-A', older_versions=('1.0.0', '1.1.0'))
    delta = {**deepcopy(baseline), 'expected_battles': 1, 'expected_editions': 1, 'battles': [changed]}
    return seal, baseline, delta


def cold_rolling_records():
    seal, baseline, delta = rolling_records()
    for row, start, peer in zip([*baseline['battles'], *delta['battles']],
                                (100, 200, 300), ('state-A-prior', 'state-A-prior', 'state-A')):
        row['other_source_hash'] = peer
        row['process_restores'] = [{
            'pid': start + cursor, 'initial_memory_empty': True, 'checkpoint_unchanged': True,
            'other_source_hash': peer, 'other_version_rejected': True,
            'reading': {'version': row['version'], 'source_hash': row['source_hash'], 'cursor': cursor,
                        'reading_digest': 'a' * 64, 'preview_digest': 'b' * 64},
            'dsh_calls': 0, 'afsim_calls': 0, 'editable_source_calls': 0, 'current_anchor_calls': 0,
        } for cursor in (1, 2)]
    return seal, baseline, delta


class HistoryReaderReceiptTests(unittest.TestCase):
    def test_incremental_cold_coverage_uses_only_valid_current_proofs(self):
        from tools.qa.history_reader_receipts import verify_latest_batches

        seal, baseline, delta = cold_rolling_records()
        original = deepcopy((seal, baseline, delta))
        report = verify_latest_batches([baseline, delta, delta], seal, cold_process=True)
        self.assertEqual(report['cold_process_checks'],
                         {'archives': 2, 'distinct_processes': 4, 'midpoints': 2, 'terminal_frames': 2})
        self.assertEqual({row['battle']: row['receipt_batch'] for row in report['archives']}, {'A': 3, 'B': 1})
        self.assertEqual(report['receipt_batches'], {'count': 3, 'stale_rows': 1, 'overlapping_current_rows': 1})
        self.assertEqual({p['pid'] for row in report['archives'] for p in row['process_restores']},
                         {201, 202, 301, 302})
        self.assertEqual((seal, baseline, delta), original)

    def test_valid_duplicate_cannot_hide_an_invalid_current_cold_receipt(self):
        from tools.qa.history_reader_receipts import verify_latest_batches

        for alter, reason in (
            (lambda row: row.pop('process_restores'), '数量'),
            (lambda row: row.pop('other_source_hash'), '错版摘要'),
            (lambda row: row['process_restores'][0]['reading'].update(cursor=2), '位置'),
            (lambda row: row['process_restores'][0].update(initial_memory_empty=False), '内存'),
            (lambda row: row['process_restores'][0].update(pid=201), '标识重复'),
        ):
            seal, baseline, delta = cold_rolling_records()
            bad = deepcopy(delta)
            alter(bad['battles'][0])
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                batches = [baseline, bad, delta] if reason != '标识重复' else [baseline, bad]
                verify_latest_batches(batches, seal, cold_process=True)

    def test_incremental_cli_can_require_independent_processes_in_every_batch(self):
        import io
        import json
        from contextlib import redirect_stdout
        from tools.qa import history_reader_receipts as receipts

        seal, baseline, delta = cold_rolling_records()
        with TemporaryDirectory() as folder:
            old, new = (Path(folder)/name for name in ('base.json', 'delta.json'))
            old.write_text(json.dumps(baseline))
            new.write_text(json.dumps(delta))
            with (patch.object(receipts, 'sealed_inventory', return_value=seal),
                  patch('sys.argv', ['receipts', '--reuse-unchanged', '--cold-process', str(old), str(new)]),
                  redirect_stdout(io.StringIO()) as out):
                self.assertEqual(receipts.main(), 0)
            report = json.loads(out.getvalue())
        self.assertEqual(report['receipt_files'], [str(old), str(new)])
        self.assertEqual(report['cold_process_checks']['distinct_processes'], 4)

    def test_new_unreadable_definition_is_not_hidden_by_the_reader_catalogue(self):
        from gentactix import historical_initial
        from tools.qa.history_reader_receipts import _version_pair

        registered = {'1.1.0': {}, '1.2.0': {}}
        with TemporaryDirectory() as location, patch.object(historical_initial, 'DATA_ROOT', Path(location)):
            profile = Path(location) / 'profile-a'
            profile.mkdir()
            for version in registered:
                (profile / (version + '.json')).touch()
            self.assertEqual(_version_pair('profile-a', registered), ('1.2.0', '1.1.0'))
            (profile / '1.3.0.json').write_text('{')
            with self.assertRaisesRegex(ValueError, '未封存或缺少定义'):
                _version_pair('profile-a', registered)

    def test_full_report_records_both_restore_checks_and_does_not_change_inputs(self):
        from tools.qa.history_reader_receipts import verify_complete_receipts

        seal, evidence = records()
        snapshot = deepcopy((seal, evidence))
        report = verify_complete_receipts(evidence, seal)
        self.assertEqual(report['totals'], {'archives': 1, 'frames': 3, 'previews': 3, 'restores': 2,
                                           'wrong_version_rejections': 1, 'documents': 1, 'document_pages': 1,
                                           'date_event_checks': 1})
        self.assertEqual((seal, evidence), snapshot)

    def test_reject_partial_duplicate_stale_and_wrong_scope(self):
        from tools.qa.history_reader_receipts import verify_complete_receipts

        cases = (
            ('数量', lambda data: data['battles'].clear()),
            ('重复', lambda data: data['battles'].extend(deepcopy(data['battles']))),
            ('版本', lambda data: data['battles'][0].update(version='1.0.0')),
            ('摘要', lambda data: data['battles'][0].update(source_hash='same-pack-but-wrong-definition')),
            ('摘要', lambda data: data['battles'][0].update(pack_hash='different-pack')),
            ('调用', lambda data: data.update(dsh_calls=1)),
            ('调用', lambda data: data.update(afsim_calls=False)),
        )
        for reason, corrupt in cases:
            seal, evidence = records()
            corrupt(evidence)
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                verify_complete_receipts(evidence, seal)

    def test_reject_missing_date_or_restore_and_wrong_native_document(self):
        from tools.qa.history_reader_receipts import verify_complete_receipts

        for field, changed, reason in (
            ('previews', 2, '帧'), ('midpoint_restore', False, '恢复'),
            ('terminal_restore', 1, '恢复'), ('other_version_preview_rejected', False, '错版'),
            ('native_documents_verified', ['not-doc-1'], '文书'), ('native_document_pages', 2, '分页'),
            ('document_date_events', [], '日期'),
            ('document_date_events', [{'operation_id': 'event-1', 'entry_number': 2, 'comparisons': []}], '日期'),
            ('checkpoint_format', None, '检查点'),
            ('checkpoint_bytes', 0, '检查点'),
            ('checkpoint_bytes', True, '检查点'),
        ):
            seal, evidence = records()
            evidence['battles'][0][field] = changed
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                verify_complete_receipts(evidence, seal)

    def test_wrong_version_guard_requires_exact_peer_digest_when_reported(self):
        from tools.qa.history_reader_receipts import verify_complete_receipts

        seal, evidence = records()
        row, = evidence['battles']
        self.assertEqual(verify_complete_receipts(evidence, seal)['peer_checks'], {'legacy_version_only': 1})
        for digest in ('pack-A', 'state-A', None):
            with self.subTest(digest=digest), self.assertRaisesRegex(ValueError, '错版.*摘要'):
                row['other_source_hash'] = digest
                verify_complete_receipts(evidence, seal)
        row['other_source_hash'] = 'state-A-prior'
        report = verify_complete_receipts(evidence, seal)
        self.assertEqual(report['peer_checks'], {'exact_prior_digest': 1})
        self.assertEqual(report['archives'][0]['verification']['checkpoint_format'], 'gentactix-session-v2')

    def test_current_peer_digest_evidence_is_not_replaced_by_legacy_duplicate(self):
        from tools.qa.history_reader_receipts import verify_latest_batches

        seal, baseline, legacy = rolling_records()
        exact = deepcopy(legacy)
        exact['battles'][0]['other_source_hash'] = 'state-A'
        report = verify_latest_batches([baseline, exact, legacy], seal)
        self.assertEqual({row['battle']: row['receipt_batch'] for row in report['archives']}, {'A': 2, 'B': 1})
        self.assertEqual(report['peer_checks'], {'exact_prior_digest': 1, 'legacy_version_only': 1})

    def test_cold_coverage_requires_exact_midpoint_and_terminal_receipts(self):
        from tools.qa.history_reader_receipts import verify_cold_process_receipts

        seal, evidence = records()
        battle, = evidence['battles']
        battle['other_source_hash'] = 'state-A-prior'
        reads = [{
            'pid': 100 + cursor, 'initial_memory_empty': True, 'checkpoint_unchanged': True,
            'other_source_hash': 'state-A-prior', 'other_version_rejected': True,
            'reading': {'version': '1.1.0', 'source_hash': 'state-A', 'cursor': cursor,
                        'reading_digest': 'a' * 64, 'preview_digest': 'b' * 64},
            'dsh_calls': 0, 'afsim_calls': 0, 'editable_source_calls': 0, 'current_anchor_calls': 0,
        } for cursor in (1, 2)]
        battle['process_restores'] = reads
        report = verify_cold_process_receipts(evidence, seal)
        self.assertEqual(report['cold_process_checks'],
                         {'archives': 1, 'distinct_processes': 2, 'midpoints': 1, 'terminal_frames': 1})

        cases = (
            lambda row: row.pop('process_restores'),
            lambda row: row['process_restores'].pop(),
            lambda row: row['process_restores'][1]['reading'].update(cursor=1),
            lambda row: row['process_restores'][1]['reading'].update(source_hash='state-A-prior'),
            lambda row: row['process_restores'][1]['reading'].update(preview_digest='not-a-digest'),
            lambda row: row['process_restores'][1].update(pid=101),
            lambda row: row['process_restores'][1].update(checkpoint_unchanged=False),
            lambda row: row['process_restores'][1].update(editable_source_calls=1),
            lambda row: row['process_restores'][1].update(other_source_hash='state-A'),
            lambda row: row.pop('other_source_hash'),
        )
        for alter in cases:
            tampered = deepcopy(evidence)
            alter(tampered['battles'][0])
            with self.subTest(alter=alter), self.assertRaisesRegex(ValueError, '独立进程'):
                verify_cold_process_receipts(tampered, seal)

    def test_current_batches_reuse_only_matching_archives_and_count_overlaps_once(self):
        from tools.qa.history_reader_receipts import verify_latest_batches

        seal, baseline, delta = rolling_records()
        original = deepcopy((seal, baseline, delta))
        report = verify_latest_batches([baseline, delta, delta], seal)
        self.assertEqual(report['totals']['archives'], 2)
        self.assertEqual(report['totals']['frames'], 6)
        self.assertEqual({row['battle']: row['receipt_batch'] for row in report['archives']}, {'A': 3, 'B': 1})
        self.assertEqual(report['receipt_batches'], {'count': 3, 'stale_rows': 1, 'overlapping_current_rows': 1})
        self.assertEqual((seal, baseline, delta), original)

    def test_older_batch_cannot_fill_a_missing_current_receipt(self):
        from tools.qa.history_reader_receipts import verify_latest_batches

        seal, baseline, delta = rolling_records()
        with self.assertRaisesRegex(ValueError, r'缺少当前版回执.*A.*1\.2\.0'):
            verify_latest_batches([baseline], seal)
        with self.assertRaisesRegex(ValueError, r'缺少当前版回执.*B.*1\.1\.0'):
            verify_latest_batches([delta], seal)

    def test_each_batch_must_be_complete_read_only_and_use_known_identities(self):
        from tools.qa.history_reader_receipts import verify_latest_batches

        cases = (
            ('未完成', lambda batch: batch.update(expected_editions=2)),
            ('重复', lambda batch: batch['battles'].extend(deepcopy(batch['battles']))),
            ('调用', lambda batch: batch.update(dsh_calls=1)),
            ('范围', lambda batch: batch['battles'][0].update(battle='C')),
            ('版本', lambda batch: batch['battles'][0].update(version='9.9.9')),
            ('未通过', lambda batch: batch['battles'][0].update(passed=False)),
        )
        for reason, corrupt in cases:
            seal, baseline, delta = rolling_records()
            extra = deepcopy(delta)
            corrupt(extra)
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                verify_latest_batches([baseline, delta, extra], seal)

    def test_later_good_batch_cannot_hide_a_bad_current_receipt(self):
        from tools.qa.history_reader_receipts import verify_latest_batches

        for field, value, reason in (('other_version', '1.0.0', '版本'), ('source_hash', 'old', '摘要'),
                                     ('previews', 2, '帧'), ('terminal_restore', False, '恢复'),
                                     ('native_documents_verified', [], '文书'), ('document_date_events', [], '日期')):
            seal, baseline, delta = rolling_records()
            corrupt = deepcopy(delta)
            corrupt['battles'][0][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                verify_latest_batches([baseline, corrupt, delta], seal)


if __name__ == '__main__':
    unittest.main()
