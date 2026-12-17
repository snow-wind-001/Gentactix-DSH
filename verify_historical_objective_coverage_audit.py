"""Read-only objective coverage audit regressions."""
import copy
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gentactix import historical_initial as hi, historical_operations as operations, history_replay
from gentactix.historical_version_review import archive_objective_records, sealed_comparison, window_phase_difference
from tools.qa.historical_objective_coverage_audit import compare_objective_editions, main


class ObjectiveCoverageAuditTests(unittest.TestCase):
    def test_http_projection_rejects_goal_leaks_and_wrong_window_base(self):
        from tools.qa.historical_objective_projection_audit import check_projection

        old = {'version': '1.0.0', 'phases': [{'id': 'a', 'label': '旧资料'}]}
        new = {'version': '1.1.0', 'phases': [{'id': 'a', 'label': '新资料'}]}
        pins = {'1.0.0': {'phases': {'a': {'unavailable_reason': '旧版勘误'}}},
                '1.1.0': {'phases': {'a': {'guidance': {'test': '摘要专用'}}}}}
        row = {'phase_id': 'a', 'bound': 'explicit_unavailable', 'bound_reason': '旧版勘误',
               'latest': 'registered'}
        response = {'battle': '资料', 'bound_version': '1.0.0', 'latest_readable_version': '1.1.0',
                    'unreadable_newer_versions': [], 'readonly': True,
                    'objective_binding_validation': {'bound': 'valid', 'latest': 'valid'},
                    'window_scope': {'window_id': 'w', 'window_version': '1.0.0',
                                     'objective_records': [row]}}
        window = {'id': 'w', 'version': '1.0.0', 'phase_ids': ['a']}
        self.assertEqual(check_projection(response, '资料', old, new, pins, window=window), [row])
        for change in (
            {'bound_version': '1.1.0'},
            {'window_scope': []},
            {'window_scope': {**response['window_scope'], 'window_version': '1.1.0'}},
            {'window_scope': {**response['window_scope'], 'objective_records': 1}},
            {'window_scope': {**response['window_scope'], 'objective_records': [{**row, 'bound': 'registered'}]}},
            {'window_scope': {**response['window_scope'], 'objective_records': [{**row, 'guidance': '不能返回'}]}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_projection({**response, **change}, '资料', old, new, pins, window=window)

    def test_http_projection_matches_removed_phase_and_changed_label(self):
        from tools.qa.historical_objective_projection_audit import check_projection

        old = {'version': '1.0.0', 'phases': [{'id': 'a', 'label': '旧名'}, {'id': 'b', 'label': '已移除'}]}
        new = {'version': '1.1.0', 'phases': [{'id': 'a', 'label': '新名'}, {'id': 'c', 'label': '附录',
                                                                        'archive_only': True}]}
        row = {'phase_id': 'a', 'label': '旧名', 'bound_label': '旧名', 'latest_label': '新名',
               'bound': 'not_registered', 'latest': 'not_registered'}
        removed = {'phase_id': 'b', 'label': '已移除', 'bound': 'not_registered', 'latest': 'phase_missing'}
        response = {'battle': '资料', 'bound_version': '1.0.0', 'latest_readable_version': '1.1.0',
                    'unreadable_newer_versions': [], 'readonly': True,
                    'objective_binding_validation': {'bound': 'valid', 'latest': 'valid'},
                    'archive_objective_records': [row, removed]}
        pins = {version: {'phases': {}} for version in ('1.0.0', '1.1.0')}
        self.assertEqual(check_projection(response, '资料', old, new, pins), [row, removed])
        response['archive_objective_records'] = [{**row, 'label': '新名'}, removed]
        with self.assertRaises(ValueError):
            check_projection(response, '资料', old, new, pins)

    def test_sealed_comparison_does_not_put_new_phase_name_on_an_old_record(self):
        battle = next(row['battle'] for row in hi.catalog() if row['profile_id'] == 'LM06-maogong')
        result = sealed_comparison(battle, '1.0.0')
        record, = (r for r in result['archive_objective_records'] if r['phase_id'] == 'right_column_grassland')
        self.assertEqual(record['label'], '右路军穿越草地至班佑')
        self.assertEqual(record['bound_label'], record['label'])
        self.assertEqual(record['latest_label'], '右路军穿越草地至巴西')
        self.assertTrue(result['readonly'])

    def test_window_phase_labels_keep_the_bound_caption_when_the_latest_renames_it(self):
        window = {'id': 'w', 'version': '0', 'phase_ids': ['a'], 'start_phase_id': 'a'}
        before = {'phases': [{'id': 'a', 'label': 'old name'}]}
        after = {'phases': [{'id': 'a', 'label': 'new name'}]}
        actual, = window_phase_difference(window, before, after)['declared_phases']
        self.assertEqual(actual, {'id': 'a', 'label': 'old name', 'status': 'changed',
                                  'bound_label': 'old name', 'latest_label': 'new name'})

    def setUp(self):
        self.phase = {'id': 'stage-a', 'label': '归档阶段'}
        source = {'title': '文书', 'url': 'https://example.org/source'}
        self.definition = {'phases': [self.phase], 'sources': {'SRC': source}}
        self.reference = {'source_hashes': {'SRC': hi.digest(source)}, 'guidance': {}}

    def test_same_phase_and_same_source_omission_is_reported(self):
        new = copy.deepcopy(self.definition)
        new['sources']['UNRELATED'] = {'title': '本版新增附录'}
        editions = [
            ('1.0.0', self.definition, {'stage-a': self.reference}),
            ('1.1.0', new, {}),
            ('1.2.0', new, {}),
        ]
        before = copy.deepcopy(editions)
        rows = compare_objective_editions(editions)
        self.assertEqual([r['status'] for r in rows],
                         ['registered', 'unchanged_scope_missing', 'unchanged_scope_missing'])
        self.assertEqual(rows[-1]['prior_review_version'], '1.0.0')
        self.assertEqual(rows[-1]['same_scope_source_ids'], ['SRC'])
        self.assertTrue(rows[-1]['is_latest'])
        self.assertEqual(editions, before)

    def test_changed_scope_and_explicit_unavailability_are_distinct(self):
        changed = copy.deepcopy(self.definition)
        changed['sources']['SRC']['title'] += '修订'
        stages = [
            ('1.0.0', self.definition, {'stage-a': {'unavailable_reason': '已知勘误'}}),
            ('1.1.0', self.definition, {'stage-a': self.reference}),
            ('1.2.0', changed, {}),
            ('1.3.0', self.definition, {'stage-a': {'unavailable_reason': '明确资料边界'}}),
        ]
        rows = compare_objective_editions(stages)
        self.assertEqual([r['status'] for r in rows],
                         ['explicit_unavailable', 'registered', 'changed_scope_not_registered', 'explicit_unavailable'])
        self.assertEqual(rows[0]['unavailable_reason'], '已知勘误')
        self.assertNotIn('same_scope_source_ids', rows[2])
        self.assertEqual(rows[3]['unavailable_reason'], '明确资料边界')

    def test_archival_row_does_not_confuse_added_or_removed_phase_with_missing_registration(self):
        appendix = {'id': 'appendix', 'label': '附录', 'archive_only': True}
        before = {'version': 'old', 'phases': [{'id': 'old_only', 'label': '旧版阶段'}, appendix]}
        after = {'version': 'new', 'phases': [{'id': 'new_only', 'label': '新版阶段'}, appendix]}
        pins = {'old': {'phases': {'old_only': {'unavailable_reason': '仅保留勘误'}}}}
        a, b = archive_objective_records(before, after, pins, {'bound': 'valid', 'latest': 'missing_or_invalid'})
        self.assertEqual(a, {'phase_id': 'old_only', 'label': '旧版阶段', 'bound': 'explicit_unavailable',
                             'latest': 'phase_missing', 'bound_reason': '仅保留勘误'})
        self.assertEqual(b, {'phase_id': 'new_only', 'label': '新版阶段', 'bound': 'phase_missing',
                             'latest': 'registry_invalid'})

    def test_four_disputed_objectives_record_explicit_limits_without_editing_frames(self):
        profiles = {row['profile_id']: row['battle'] for row in hi.catalog()}
        registry = operations.objective_profiles(json.loads(operations.OBJECTIVE_BINDINGS_PATH.read_bytes()))
        cases = (
            ('AJ07-wanjialing', '1.7.0', '2.3.17', '2.3.18', {'oct6_orders': '命令'}),
            ('AJ06-wuhan', '1.3.0', '1.6.18', '1.6.19', {'northern_sep17_18': '两方向'}),
            ('LM15-reunion', '1.1.0', '1.5.10', '1.5.11',
             {'huining_assembly': '到达与庆祝', 'jiangtaibao_meeting': '不同地点'}),
        )
        for profile, prior, current, revised, gaps in cases:
            with self.subTest(profile=profile):
                old, new = (history_replay.pin(profiles[profile], version=v) for v in (current, revised))
                self.assertEqual(old['pack'], new['pack'])
                self.assertEqual({**old['initial']['definition'], 'version': revised}, new['initial']['definition'])
                books = registry[profile]
                self.assertEqual({phase: record for phase, record in books[revised]['phases'].items()
                                  if phase not in gaps}, books[current]['phases'])
                diff = archive_objective_records(old['initial']['definition'], new['initial']['definition'], books,
                                                 {'bound': 'valid', 'latest': 'valid'})
                for phase, fragment in gaps.items():
                    address = {**new['initial'], 'phase_id': phase}
                    self.assertIsNone(operations.objective_guidance({**old['initial'], 'phase_id': phase}))
                    self.assertIn('guidance', books[prior]['phases'][phase])  # Earlier evidence is kept.
                    with self.assertRaisesRegex(operations.GuidanceUnavailable, fragment):
                        operations.objective_guidance(address)
                    row, = [row for row in diff if row['phase_id'] == phase]
                    self.assertEqual((row['bound'], row['latest']), ('not_registered', 'explicit_unavailable'))
                    self.assertIn(fragment, row['latest_reason'])

    def test_cli_gate_checks_candidate_or_latest_and_still_writes_report(self):
        rows = [
            {'profile_id': 'A', 'version': '1.0.0', 'phase_id': 'one', 'is_latest': False,
             'status': 'unchanged_scope_missing', 'prior_review_version': '0.9.0'},
            {'profile_id': 'A', 'version': '2.0.0', 'phase_id': 'one', 'is_latest': True,
             'status': 'explicit_unavailable'},
            {'profile_id': 'B', 'version': '1.0.0', 'phase_id': 'two', 'is_latest': False,
             'status': 'registered'},
            {'profile_id': 'B', 'version': '2.0.0', 'phase_id': 'two', 'is_latest': True,
             'status': 'unchanged_scope_missing', 'prior_review_version': '1.0.0'},
        ]
        sample = {'summary': {}, 'rows': rows}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root / 'source.json', root / 'output.json'
            source.write_text('{}')
            with (patch('tools.qa.historical_objective_coverage_audit.audit_catalog', return_value=sample),
                  patch('gentactix.historical_operations.OBJECTIVE_BINDINGS_PATH', source)):
                for options, code, addresses in [
                    ([], 0, []),
                    (['--check-latest'], 1, ['B/2.0.0/two']),
                    (['--check-edition', 'A/2.0.0'], 0, []),
                    (['--check-edition', 'A/1.0.0'], 1, ['A/1.0.0/one']),
                    (['--check-edition', 'B/2.0.0', '--check-edition', 'A/1.0.0'], 1,
                     ['A/1.0.0/one', 'B/2.0.0/two']),
                ]:
                    with self.subTest(options=options), contextlib.redirect_stdout(io.StringIO()), \
                            contextlib.redirect_stderr(io.StringIO()) as errors:
                        self.assertEqual(main(['--output', str(output), *options]), code)
                        self.assertEqual([line.split()[0] for line in errors.getvalue().splitlines()], addresses)
                        self.assertEqual(json.loads(output.read_text()), sample)
                output.unlink()
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                    main(['--output', str(output), '--check-edition', 'A/9.9.9'])
                self.assertEqual(error.exception.code, 2)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
