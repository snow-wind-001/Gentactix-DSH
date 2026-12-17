"""Regression checks for the read-only 45-scenario structural health audit."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gentactix import campaign_windows, historical_initial
from tools.qa import campaign_readiness_audit as audit


class ArchiveVersionDifferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bindings = json.loads(audit.ho.OBJECTIVE_BINDINGS_PATH.read_bytes())['profiles']

    def _versions(self, profile, earlier, latest):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == profile)
        old = historical_initial.definition(battle, earlier)
        new = historical_initial.definition(battle, latest)
        return old, new, self.bindings[profile][earlier], self.bindings[profile][latest]

    def test_documentary_appendices_preserve_bound_archive_content(self):
        pairs = [('LM06-maogong', '1.4.1', '1.4.2'), ('LM15-reunion', '1.5.0', '1.5.2'),
                 ('AJ06-wuhan', '1.6.3', '1.6.4')]
        for pair in pairs:
            with self.subTest(profile=pair[0]):
                old, new, old_binding, new_binding = self._versions(*pair)
                before = deepcopy((old, new, old_binding, new_binding))
                result = audit.archive_version_difference(old, new, old_binding, new_binding)
                self.assertEqual(result['change_kind'], 'archive_only')
                self.assertEqual(result['review_fields'], [])
                self.assertIn('archive_entries', result['changed_definition_fields'])
                self.assertEqual((old, new, old_binding, new_binding), before)

    def test_original_records_and_unknown_fields_require_review(self):
        old, new, old_binding, new_binding = self._versions('AJ06-wuhan', '1.6.3', '1.6.4')
        source = next(iter(old['sources']))
        phase = next(row for row in new['phases'] if not row.get('archive_only'))
        unit = new['units'][0]
        changes = (
            ('coverage', new['coverage'], 'strength_complete', True),
            ('phases', phase, 'label', phase['label'] + ' QA 差异'),
            ('units', unit, 'name', unit['name'] + ' QA 差异'),
            ('sources', new['sources'][source], 'title', 'QA 改写已登记出处'),
            ('future_field', new, 'future_field', 'QA 未认识的字段'),
        )
        for field, record, key, value in changes:
            with (self.subTest(field=field), patch.dict(record, {key: value})):
                binding = dict(new_binding, initial_definition_hash=historical_initial.digest(new))
                result = audit.archive_version_difference(old, new, old_binding, binding)
                self.assertEqual(result['change_kind'], 'review_required')
                self.assertEqual(result['review_fields'], [field])

    def test_missing_invalid_or_changed_objective_bindings_require_review(self):
        old, new, old_binding, new_binding = self._versions('LM06-maogong', '1.4.1', '1.4.2')
        for binding in (None, dict(new_binding, initial_definition_hash=old_binding['initial_definition_hash']),
                        dict(new_binding, phases={})):
            with self.subTest(binding=binding is not None):
                result = audit.archive_version_difference(old, new, old_binding, binding)
                self.assertEqual(result['change_kind'], 'review_required')
                self.assertEqual(result['review_fields'], ['objective_bindings'])

    def test_reunion_statistical_citation_keeps_existing_window_phase_pins(self):
        old, new, old_binding, new_binding = self._versions('LM15-reunion', '1.5.0', '1.5.5')
        difference = audit.archive_version_difference(old, new, old_binding, new_binding)
        self.assertEqual(difference['review_fields'], ['phases'])
        before = {row['id']: row for row in old['phases']}
        after = {row['id']: row for row in new['phases']}
        for identity in ('LM15-ganzi-jul1-2', 'LM15-huining-oct9-10', 'LM15-jiangtaibao-oct22'):
            with self.subTest(window=identity):
                pin = campaign_windows.pin(identity, '1.3.0')
                window = pin['definition']
                self.assertEqual(window['historical_initial']['version'], '1.5.0')
                for phase_id in window['phase_ids']:
                    self.assertEqual(before[phase_id], after[phase_id])
                start = window['start_phase_id']
                old_snapshot = historical_initial.initial(old['battle'], start, version='1.5.0')['historical_initial']
                new_snapshot = historical_initial.initial(new['battle'], start, version='1.5.5')['historical_initial']
                self.assertTrue(campaign_windows.validate(old_snapshot, pin))
                with self.assertRaisesRegex(ValueError, '版本|初态'):
                    campaign_windows.validate(new_snapshot, pin)


class CampaignReadinessAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit.audit()
        cls.latest = {row['id']: row for row in cls.report['versions'] if row['is_latest']}
        cls.defaults = {row['id']: row for row in cls.report['versions'] if row['is_default']}

    def test_all_registered_profiles_and_versions_are_scanned(self):
        self.assertEqual(self.report['all_version_count'], len(self.report['versions']))
        self.assertEqual(len(self.latest), 45)
        self.assertEqual(len(self.defaults), 45)

    def test_no_unexpected_template_exception_is_hidden(self):
        self.assertEqual(self.report['unexpected_template_errors'], [])

    def test_second_changsha_versions_use_their_own_sources(self):
        rows = {row['version']: row for row in self.report['versions'] if row['id'] == 'AJ09-changsha2'}
        battle = self.latest['AJ09-changsha2']['battle']
        self.assertEqual(set(rows), {row['version'] for row in historical_initial.versions(battle)})
        for version in ('1.1.0', '1.2.0', '1.2.1'):
            with self.subTest(version=version):
                phase = next(phase for phase in rows[version]['phases'] if phase['id'] == 'dayun_sep7')
                self.assertTrue(phase['template_ready'])
                definition = historical_initial.definition(battle, version)
                binding = phase['objective_guidance']['binding']
                self.assertEqual(binding['initial_version'], version)
                self.assertEqual(binding['initial_definition_hash'], historical_initial.digest(definition))
        legacy = next(phase for phase in rows['1.0.0']['phases'] if phase['id'] == 'dayun_sep7')
        self.assertEqual(legacy['error_type'], 'ValueError')
        self.assertEqual(legacy['error'],
                         '该旧版大云山部队身份及目标来源已勘误；旧事实快照保留，新建请选1.1.0。已冻结计算定义仍可恢复。')

    def test_source_integrity_error_surfaces_before_template_inspection(self):
        battle = self.latest['AJ09-changsha2']['battle']
        with (patch.object(audit.ho, 'objective_guidance',
                           side_effect=audit.ho.GuidanceEvidenceError('QA 版本缺少已登记出处')),
              patch.object(audit.ho, 'configuration_template', side_effect=AssertionError('拒收后仍尝试构建'))):
            row = audit.inspect(battle, '1.2.0')
        for phase in row['phases']:
            self.assertEqual(phase['error_type'], 'GuidanceEvidenceError')
            self.assertIn('已登记出处', phase['objective_guidance_error'])
            self.assertFalse(phase['template_ready'])

    def test_bad_old_version_digest_does_not_hide_under_missing_local_material(self):
        profile = 'AJ09-changsha2'
        battle = self.latest[profile]['battle']
        registry = json.loads(audit.ho.OBJECTIVE_BINDINGS_PATH.read_text(encoding='utf-8'))
        versions = registry['profiles'][profile]
        versions['1.1.0']['initial_definition_hash'] = versions['1.2.0']['initial_definition_hash']
        with TemporaryDirectory() as folder:
            filepath = Path(folder) / 'bindings.json'
            filepath.write_text(json.dumps(registry, ensure_ascii=False), encoding='utf-8')
            with patch.object(audit.ho, 'OBJECTIVE_BINDINGS_PATH', filepath):
                old = audit.inspect(battle, '1.1.0')
                current = audit.inspect(battle, '1.2.0')
        self.assertTrue(any(phase['template_ready'] for phase in current['phases']))
        self.assertTrue(all(phase['error_type'] == 'GuidanceEvidenceError' for phase in old['phases']))
        self.assertTrue(all(not phase['template_ready'] for phase in old['phases']))

    def test_audit_does_not_promote_missing_strength_to_fact(self):
        self.assertEqual(self.report['latest']['non_null_facts']['personnel'], 0)
        self.assertEqual(self.report['latest']['non_null_facts']['equipment'], 0)
        self.assertEqual(self.report['latest']['coverage_all_true'], 0)

    def test_parent_child_coverage_is_reported_without_promoting_partial_children(self):
        wanjialing = self.latest['AJ07-wanjialing']['children_coverage']
        xiangjiang = self.latest['LM01-xiangjiang']['children_coverage']
        self.assertGreater(wanjialing['partial'], 0)
        self.assertGreater(xiangjiang['unknown'], 0)
        self.assertGreater(self.report['latest']['children_coverage']['undeclared'], 0)

    def test_parent_selection_review_matches_exact_excluded_ancestor_set(self):
        for archive in self.latest.values():
            with self.subTest(profile=archive['id']):
                selection = archive['campaign_selection']
                rows = selection['parent_scope_review']
                self.assertEqual([row['parent_id'] for row in rows],
                                 selection['excluded_formation_ancestors'])
                self.assertTrue(all(not row['declared_direct_list_selected'] for row in rows))
        self.assertEqual(len(self.report['coverage_by_profile']), 45)
        self.assertEqual(sum(row['registered_window_ids'] > 0 for row in self.report['coverage_by_profile']), 4)
        self.assertEqual(sum(row['registered_window_versions'] for row in self.report['coverage_by_profile']),
                         len(self.report['registered_windows']))

    def test_registered_parent_detail_counts_only_direct_unique_links(self):
        for archive in self.report['versions']:
            with self.subTest(profile=archive['id'], version=archive['version']):
                parents = archive['registered_parent_coverage']
                child_ids = [u['id'] for row in parents for u in row['registered_direct_children']]
                self.assertEqual(len(child_ids), archive['parent_links'])
                self.assertEqual(len(child_ids), len(set(child_ids)))
                self.assertEqual(len(parents), len({row['parent_id'] for row in parents}))
                for row in parents:
                    if row['coverage_status'] != 'complete':
                        self.assertTrue(row['unlisted_membership_unknown'])

    def test_legacy_missing_coverage_and_sourced_partial_coverage_stay_distinct(self):
        report = [row for row in self.report['versions'] if row['id']=='AJ07-wanjialing']
        old = next(row for row in report if row['version']=='1.0.0')
        latest = self.latest['AJ07-wanjialing']
        parent = next(row for row in old['registered_parent_coverage'] if row['parent_id']=='ww2.cn.warzone9')
        self.assertEqual(parent['coverage_status'], 'undeclared')
        self.assertEqual(parent['coverage_evidence'], [])
        parent = next(row for row in latest['registered_parent_coverage'] if row['parent_id']=='ww2.cn.army66')
        self.assertEqual(parent['coverage_status'], 'partial')
        self.assertEqual([u['id'] for u in parent['registered_direct_children']],
                         ['ww2.cn.division159', 'ww2.cn.division160'])
        self.assertEqual(parent['coverage_evidence'][0]['source_id'], 'WJL_GUO')
        self.assertTrue(parent['unlisted_membership_unknown'])

    def test_template_ready_is_separate_from_process_ready(self):
        wanjialing = self.latest['AJ07-wanjialing']
        self.assertTrue(any(phase['template_ready'] for phase in wanjialing['phases']))
        self.assertTrue(all(not phase['process_ready'] for phase in wanjialing['phases']))
        self.assertTrue(all(phase['process_readiness_missing'] for phase in wanjialing['phases']))
        self.assertEqual(self.report['latest']['process_ready_phases'], 0)

    def test_latest_window_source_lag_is_explicit_and_wanjialing_preserves_its_bindings(self):
        actual = {row['id']: (row['version'], row['bound_initial_version'], row['latest_initial_version'])
                  for row in self.report['window_binding_lag']}
        expected = {}
        for archive in self.latest.values():
            # The public catalogue gives versions in ascending order per window.
            latest_windows = {row['id']: row for row in campaign_windows.catalog(archive['battle'])}
            for identity, window in latest_windows.items():
                bound = window['historical_initial']['version']
                if bound != archive['version']:
                    expected[identity] = (window['version'], bound, archive['version'])
        self.assertEqual(actual, expected)
        wanjialing = self.latest['AJ07-wanjialing']['battle']
        newest = historical_initial.versions(wanjialing)[-1]['version']
        for identity in ('WJL-oct6-10', 'WJL-oct6pm-10'):
            row = next(row for row in self.report['window_binding_lag'] if row['id'] == identity)
            self.assertEqual(row['bound_initial_version'], '2.3.3')
            self.assertEqual(row['latest_initial_version'], newest)
            self.assertEqual(row['change_kind'], 'review_required')
            self.assertEqual(row['review_fields'], ['objective_bindings'])


class ParentSelectionReviewTests(unittest.TestCase):
    def test_one_grandchild_does_not_cover_the_branch_or_its_other_members(self):
        def row(identity, parent, **values):
            return {'id': identity, 'parent_id': parent, 'name': identity,
                    'role': 'formation', 'echelon': 'review-fixture', **values}

        declared = {'status': 'complete', 'covered_child_ids': ['sub-a', 'sub-b', 'sub-c']}
        units = [row('root', None, children_coverage=declared), row('sub-a', 'root'),
                 row('sub-a-1', 'sub-a'), row('sub-b', 'root'), row('sub-c', 'root')]
        before = deepcopy(units)
        report = audit.parent_selection_review(units, ['sub-a-1', 'sub-b'])
        root, sub_a = report
        self.assertEqual(root['coverage_status'], 'complete')
        self.assertEqual(root['direct_children_selected'], ['sub-b'])
        self.assertEqual(root['branches_with_deeper_selections_only'], ['sub-a'])
        self.assertEqual(root['unrepresented_direct_branches'], ['sub-c'])
        self.assertFalse(root['declared_direct_list_selected'])
        self.assertEqual(sub_a['coverage_status'], 'undeclared')
        self.assertFalse(sub_a['declared_direct_list_selected'])
        covered, = audit.parent_selection_review(units, ['sub-a', 'sub-b', 'sub-c'])
        self.assertTrue(covered['declared_direct_list_selected'])
        self.assertEqual(units, before)


if __name__ == '__main__':
    unittest.main()
