"""Regression checks for the offline legacy gzip inspection path."""
import base64
import copy
import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path


def envelope(body, version='gentactix-session-v3'):
    wire = json.dumps(body, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    return {'format': version, 'session_gzip': base64.b64encode(gzip.compress(wire)).decode(),
            'session_digest': hashlib.sha256(wire).hexdigest(), 'expanded_bytes': len(wire)}


def archived_body():
    frame = {'id': 'frame-one', 'turn': 1, 'epoch': 0, 'before': {}, 'after': {},
             'recorded_value': -0.0}
    header = {key: frame[key] for key in ('id', 'turn', 'epoch')}
    capsule = {**header, 'trajectory_storage': 'trajectory-capsule-1',
               'index': {**header, 'changes': [], 'decisions': []}, 'checkpoint': envelope(frame)}
    return frame, capsule


class LegacyCheckpointAuditTests(unittest.TestCase):
    def test_v3_v4_decode_the_original_content_not_its_projection(self):
        from tools.qa.legacy_checkpoint_audit import decode_legacy

        frame, capsule = archived_body()
        plain = {'id': 'a' * 12, 'trajectory': [frame]}
        self.assertEqual(decode_legacy(envelope(plain)), plain)
        expanded = decode_legacy(envelope({**plain, 'trajectory': [capsule]}, 'gentactix-session-v4'))
        self.assertEqual(json.dumps(expanded), json.dumps(plain))
        self.assertNotIn('index', expanded['trajectory'][0])

    def test_mismatched_version_identity_hash_and_budget_fail(self):
        from tools.qa.legacy_checkpoint_audit import decode_legacy

        frame, capsule = archived_body()
        boxed = envelope({'trajectory': [capsule]}, 'gentactix-session-v4')
        changed = copy.deepcopy(capsule)
        changed['checkpoint']['session_digest'] = '0' * 64
        cases = [
            envelope({'trajectory': [capsule]}),
            envelope({'trajectory': [frame]}, 'gentactix-session-v4'),
            envelope({'trajectory': [changed]}, 'gentactix-session-v4'),
            envelope({'trajectory': [{**capsule, 'turn': 2, 'index': {**capsule['index'], 'turn': 2}}]},
                     'gentactix-session-v4'),
            {**boxed, 'session_gzip': base64.b64encode(base64.b64decode(boxed['session_gzip']) + b'X').decode()},
            {**boxed, 'session_zlib': 'ambiguous'},
        ]
        for index, corrupted in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(ValueError):
                decode_legacy(corrupted)
        with self.assertRaisesRegex(ValueError, '上限'):
            decode_legacy(boxed, max_bytes=boxed['expanded_bytes'])

    def test_report_distinguishes_lossless_read_from_current_schema(self):
        from tools.qa.legacy_checkpoint_audit import audit

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'archive.json'
            output = Path(folder) / 'export.json'
            source.write_text(json.dumps(envelope({'trajectory': []})))
            before = source.read_bytes()
            report = audit(source, output=output)
            self.assertEqual(report['current_schema'], 'incompatible')
            self.assertTrue(report['decoded'])
            self.assertFalse(output.exists())
            self.assertEqual(source.read_bytes(), before)

    def test_compatible_export_requires_a_new_file_and_roundtrips(self):
        from backend import checkpoint_codec
        from tools.qa.legacy_checkpoint_audit import audit
        from verify_checkpoint_definitions import fixture_session

        session = fixture_session()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'original.json'
            output = Path(folder) / 'export.json'
            source.write_text(json.dumps(envelope(session)))
            original = source.read_bytes()
            report = audit(source, output=output)
            self.assertEqual(report['current_schema'], 'compatible')
            self.assertEqual(checkpoint_codec.decode(json.loads(output.read_bytes())), session)
            before = output.read_bytes()
            for occupied in (output, source):
                with self.assertRaises(FileExistsError):
                    audit(source, output=occupied)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(source.read_bytes(), original)

    def test_read_only_review_preserves_saved_order_and_does_not_guess_missing_data(self):
        from tools.qa.legacy_checkpoint_audit import audit

        frame, _ = archived_body()
        frames = [
            {**frame, 'turn': 3, 'epoch': 1, 'before': {'current_time': '1938-10-07 03:00'},
             'after': {'current_time': '1938-10-07 09:00', 'red_units': [{}], 'blue_units': [],
                       'supply_nodes': []}, 'report': '<script>untrusted</script>'},
            {**frame, 'before': {'current_time': '| 非时间 |'}, 'decisions': []},
        ]
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'original.json'
            review = Path(folder) / 'review.md'
            value = {'turn_count': 3, 'trajectory': frames, 'branch_origin': {'turn': 2},
                     'historical_definition': {'historical_calculation': {'initial': {
                         'profile_id': 'teaching-fixture', 'version': '1.0.0', 'phase_id': 'fixture-start'}}}}
            source.write_text(json.dumps(envelope(value)))
            original = source.read_bytes()
            result = audit(source, review=review)
            self.assertEqual(result['current_schema'], 'incompatible')
            self.assertTrue(result['review_written'])
            self.assertFalse(result['portable_export'])
            text = review.read_text()
            self.assertIn('不能导入续跑', text)
            self.assertIn('旧推演记录，不是历史原始文献', text)
            self.assertLess(text.index('| 1 | 1 | 3 |'), text.index('| 2 | 0 | 1 |'))
            self.assertIn('1938-10-07 03:00', text)
            self.assertIn('teaching-fixture / 1.0.0 · 阶段 fixture-start', text)
            self.assertIn('分支来源回合：2（未加载来源存档）', text)
            self.assertIn('未登记', text)
            self.assertIn('0/1', text)
            self.assertNotIn('<script>', text)
            self.assertNotIn('非时间', text)
            self.assertEqual(source.read_bytes(), original)
            with self.assertRaises(FileExistsError):
                audit(source, review=source)

    def test_review_of_empty_checkpoint_and_damaged_source(self):
        from tools.qa.legacy_checkpoint_audit import audit

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'source.json'
            review = Path(folder) / 'review.md'
            document = envelope({'turn_count': 0, 'trajectory': []})
            source.write_text(json.dumps(document))
            audit(source, review=review)
            self.assertIn('未登记回合轨迹', review.read_text())
            review.unlink()
            source.write_text(json.dumps({**document, 'session_digest': '0' * 64}))
            with self.assertRaisesRegex(ValueError, '摘要'):
                audit(source, review=review)
            self.assertFalse(review.exists())


if __name__ == '__main__':
    unittest.main()
