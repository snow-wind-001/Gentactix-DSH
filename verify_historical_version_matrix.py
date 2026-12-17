"""Verify every immutable historical snapshot and its derived objective binding."""
import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gentactix import historical_initial as history
from gentactix import historical_operations as operations
from gentactix import historical_reviews, history_replay
from tools import freeze_replay_sources


ROOT = Path(__file__).resolve().parent


class HistoricalVersionMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {row["profile_id"]: row for row in history.catalog()
                    if row.get("profile_id")}
        cls.bindings = json.loads(
            (ROOT / "data" / "historical_objective_bindings.json").read_text(
                encoding="utf-8"))["profiles"]

    def test_every_indexed_version_and_phase_can_be_materialized(self):
        count = 0
        for profile_id, row in self.rows.items():
            profile_dir = ROOT / "data" / "historical_initial" / profile_id
            for path in sorted(profile_dir.glob("*.json")):
                with self.subTest(profile=profile_id, version=path.stem):
                    definition = history.definition(row["battle"], path.stem)
                    for phase in definition["phases"]:
                        with self.subTest(phase=phase["id"]):
                            value = history.initial(row["battle"], phase["id"], version=path.stem)
                            snapshot = value["historical_initial"]
                            self.assertEqual(snapshot["profile_id"], profile_id)
                            self.assertEqual(snapshot["version"], path.stem)
                            self.assertEqual(snapshot["phase_id"], phase["id"])
                            self.assertEqual(value["current_time"], phase["date"]["label"])
                            count += 1
        self.assertGreaterEqual(count, 350)

    def test_objective_bindings_are_pinned_to_the_same_definition(self):
        for profile_id, versions in self.bindings.items():
            with self.subTest(profile=profile_id):
                self.assertIn(profile_id, self.rows)
            row = self.rows[profile_id]
            for version, binding in versions.items():
                with self.subTest(profile=profile_id, version=version):
                    definition = history.definition(row["battle"], version)
                    self.assertEqual(binding["initial_definition_hash"],
                                     history.digest(definition))
                    for phase_id, phase_binding in binding.get("phases", {}).items():
                        snapshot = history.initial(row["battle"], phase_id,
                                                   version=version)["historical_initial"]
                        if "unavailable_reason" in phase_binding:
                            with self.assertRaises(operations.GuidanceUnavailable) as unavailable:
                                operations.objective_guidance(snapshot)
                            self.assertEqual(str(unavailable.exception), phase_binding["unavailable_reason"])
                            continue
                        guidance = operations.objective_guidance(snapshot)
                        self.assertEqual(guidance["binding"], {
                            "initial_version": version,
                            "initial_definition_hash": history.digest(definition),
                            "guidance_hash": history.digest(phase_binding),
                        })
                        self.assertEqual(guidance["sources"], [
                            {**definition["sources"][ref["source_id"]],
                             "id": ref["source_id"], "locator": ref["locator"]}
                            for ref in phase_binding["guidance"]["evidence"]
                        ])

    def test_every_definition_has_a_binding_and_each_registered_phase_exists(self):
        self.assertEqual(set(self.bindings), set(self.rows))
        for profile_id, versions in self.bindings.items():
            row = self.rows[profile_id]
            known = {path.stem for path in
                     (ROOT / "data" / "historical_initial" / profile_id).glob("*.json")}
            self.assertEqual(set(versions), known)
            for version, binding in versions.items():
                phase_ids = {phase["id"] for phase in
                             history.definition(row["battle"], version)["phases"]}
                self.assertTrue(set(binding.get("phases", {})) <= phase_ids)

    def test_catalog_versions_follow_numeric_order_without_changing_default(self):
        scenario = self.rows['AJ09-changsha2']
        battle = scenario['battle']
        original = history.definition(battle, '1.2.0')
        with TemporaryDirectory() as temp:
            folder = Path(temp) / scenario['profile_id']
            folder.mkdir()
            for version in ('1.2.0', '1.9.0', '1.10.0'):
                (folder / (version + '.json')).write_text(
                    json.dumps({**original, 'version': version}), encoding='utf-8')
            with (patch.object(history, 'DATA_ROOT', Path(temp)),
                  patch.object(history, 'catalog', return_value=[{**scenario, 'version': '1.2.0'}])):
                versions = history.versions(battle)
        self.assertEqual([row['version'] for row in versions], ['1.2.0', '1.9.0', '1.10.0'])
        self.assertEqual([row['version'] for row in versions if row['default']], ['1.2.0'])

    def test_coverage_editions_preserve_sources_and_require_existing_membership_evidence(self):
        from collections import Counter

        editions = (
            ('AJ20-reception', '1.6.0', '1.6.1', {'partial': 1}),
            ('AJ15-jizhong', '1.1.0', '1.1.1', {'partial': 4, 'unknown': 6}),
            ('LM13-jinsha1936', '1.5.0', '1.5.1', {'partial': 3}),
            ('LM14-zhiluo', '1.3.0', '1.3.1', {'partial': 1, 'unknown': 1}),
            ('LM10-jialing', '1.3.0', '1.3.1', {'partial': 3, 'unknown': 2}),
            ('KW01-first', '1.2.1', '1.2.2', {'partial': 8, 'unknown': 12}),
            ('AJ03-pingxingguan', '1.1.0', '1.1.1', {'partial': 4, 'unknown': 3}),
            ('LM04-jinsha1935', '1.3.1', '1.3.2', {'partial': 1}),
            ('KW02-second', '1.2.1', '1.2.2', {'partial': 4, 'unknown': 2}),
            ('KW03-third', '1.2.1', '1.2.2', {'partial': 1}),
            ('KW04-fourth', '1.2.1', '1.2.2', {'partial': 4}),
            ('KW06-autumn1951', '1.2.1', '1.2.2', {'partial': 3}),
            ('KW07-counter1952', '1.2.1', '1.2.2', {'partial': 3, 'unknown': 1}),
            ('KW08-sangganling', '1.2.1', '1.2.2', {'partial': 4}),
            ('KW09-summer1953', '1.4.1', '1.4.2', {'partial': 5}),
            ('AJ05-taierzhuang', '1.1.0', '1.1.1', {'partial': 2, 'unknown': 1}),
            ('AJ02-taiyuan', '1.1.0', '1.1.1', {'partial': 1}),
            ('AJ04-xuzhou', '1.3.0', '1.3.1', {'partial': 2, 'unknown': 1}),
            ('AJ16-counter1944', '1.1.0', '1.1.1', {'partial': 1}),
            ('AJ11-kunlun', '1.1.0', '1.1.1', {'partial': 1}),
            ('AJ01-shanghai', '1.1.0', '1.1.1', {'partial': 1}),
            ('AJ18-xiangxi', '1.1.0', '1.1.1', {'partial': 3}),
            ('AJ14-hundred', '1.1.0', '1.1.1', {'partial': 2}),
            ('AJ08-changsha1', '1.2.0', '1.2.1', {'partial': 1}),
            ('AJ19-burma', '1.1.0', '1.1.1', {'partial': 1}),
            ('AJ13-hengyang', '1.1.0', '1.1.1', {'partial': 2}),
            ('AJ17-cheqiao', '1.4.0', '1.4.1', {'partial': 1, 'unknown': 1}),
            ('LM07-baozuo', '1.3.0', '1.3.1', {'partial': 3, 'unknown': 3}),
            ('LM02-wujiang', '1.1.3', '1.1.4', {'unknown': 1}),
        )
        for profile, prior_version, version, expected in editions:
            with self.subTest(profile=profile):
                battle = self.rows[profile]['battle']
                old = history_replay.pin(battle, version=prior_version)
                new = history_replay.pin(battle, version=version)
                self.assertEqual(old['pack'], new['pack'])
                a, b = old['initial']['definition'], new['initial']['definition']
                for key in ('sources', 'phases'):
                    self.assertEqual(a[key], b[key])
                counts = Counter()
                for prior, revised in zip(a['units'], b['units'], strict=True):
                    if prior == revised:
                        continue
                    unchanged = dict(revised)
                    declaration = unchanged.pop('children_coverage')
                    self.assertEqual(prior, unchanged)
                    existing = [unit for unit in a['units'] if unit['parent_id'] == prior['id']]
                    self.assertTrue(existing)
                    supported = {(ref['source_id'], ref['locator'])
                                 for unit in [prior, *existing] for ref in unit['evidence']}
                    self.assertTrue(all((ref['source_id'], ref['locator']) in supported
                                        for ref in declaration['evidence']))
                    self.assertTrue(declaration['scope'])
                    counts[declaration['status']] += 1
                self.assertEqual(counts, expected)
                self.assertFalse(b['coverage']['order_of_battle_complete'])

    def test_latest_archives_declare_coverage_for_parents_with_registered_children(self):
        for profile, row in self.rows.items():
            battle = row['battle']
            latest = history.versions(battle)[-1]['version']
            units = history.definition(battle, latest)['units']
            for parent_id, coverage in history.direct_children_coverage(units).items():
                if not coverage['registered_direct_children']:
                    continue
                with self.subTest(profile=profile, version=latest, parent=parent_id):
                    self.assertNotEqual(coverage['coverage_status'], 'undeclared')
                    self.assertTrue(coverage['coverage_scope'])
                    self.assertTrue(coverage['coverage_evidence'])

    def test_first_campaign_coverage_revision_requires_explicit_remainders(self):
        from gentactix import campaign_scope

        battle = self.rows['KW01-first']['battle']
        for phase in ('liangshuidong_opening', 'unsan_evening'):
            with self.subTest(phase=phase):
                old = history.initial(battle, phase, version='1.2.1')['historical_initial']
                new = history.initial(battle, phase, version='1.2.2')['historical_initial']
                previous = operations.configuration_template(old)
                current = operations.configuration_template(new)
                coverage = current.pop('oob_coverage')
                self.assertEqual(current, previous)
                self.assertEqual(len(coverage['remainders']), 3)
                self.assertTrue(all(row['policy'] is None for row in coverage['remainders'].values()))
                campaign_scope.validate_local(old, previous)
                with self.assertRaisesRegex(ValueError, '显式余部声明'):
                    campaign_scope.validate_local(new, previous)
                for row in coverage['remainders'].values():
                    row['policy'] = 'covered_by_children'
                with self.assertRaisesRegex(ValueError, '下级完整度未确证'):
                    campaign_scope.validate_local(new, {**current, 'oob_coverage': coverage})

    def test_seal_check_reports_an_invalid_unregistered_definition(self):
        row = self.rows['AJ09-changsha2']
        with TemporaryDirectory() as temp:
            folder = Path(temp) / row['profile_id']
            folder.mkdir()
            (folder / '9.0.0.json').write_text('{}', encoding='utf-8')
            registry = {'format': history_replay.FROZEN_SOURCE_FORMAT, 'profiles': {}}
            with (patch.object(history, 'DATA_ROOT', Path(temp)),
                  patch.object(history, 'catalog', return_value=[row]),
                  patch.object(history_replay, '_read_frozen_registry', return_value=registry)):
                with self.assertRaisesRegex(ValueError, 'AJ09-changsha2/9\\.0\\.0.*历史初态档案格式非法'):
                    freeze_replay_sources.run(check=True)

    def test_archive_gates_reject_an_unlisted_profile_even_if_it_has_no_versions(self):
        from tools import pin_historical_objectives as publisher

        profile = 'AJ09-changsha2'
        row = self.rows[profile]
        known = history_replay._read_frozen_registry()['profiles'][profile]
        binding = {'format': 'historical-objective-bindings-1', 'profiles': {profile: self.bindings[profile]}}
        for versions in ({}, {'1.0.0': known['1.0.0']}):
            with self.subTest(versions=versions), TemporaryDirectory() as temp:
                root = Path(temp)
                index = root / 'index.json'
                seal = {'format': history_replay.FROZEN_SOURCE_FORMAT,
                        'profiles': {profile: known, 'archive-not-in-catalogue': versions}}
                index.write_text(json.dumps(seal), encoding='utf-8')
                for checksum in {entry['pack_hash'] for entry in known.values()}:
                    name = f'{checksum}.json'
                    (root / name).write_bytes((history_replay.FROZEN_SOURCE_DIR / name).read_bytes())
                before = {path.name: path.read_bytes() for path in root.iterdir()}
                with (patch.object(history, 'catalog', return_value=[row]),
                      patch.object(history_replay, 'FROZEN_SOURCE_DIR', root),
                      patch.object(historical_reviews, 'read_parent_source_reviews', return_value={}),
                      patch.object(historical_reviews, 'read_phase_date_review_registry', return_value={})):
                    for action in (lambda: freeze_replay_sources.run(check=False),
                                   lambda: freeze_replay_sources.run(check=True),
                                   lambda: publisher.check_registry(binding)):
                        with self.assertRaisesRegex(ValueError, r'archive-not-in-catalogue.*不在.*目录'):
                            action()
                self.assertEqual({path.name: path.read_bytes() for path in root.iterdir()}, before)

    def test_archive_gate_requires_a_definition_file_for_each_catalogued_archive(self):
        row = self.rows['AJ09-changsha2']
        empty = {'format': history_replay.FROZEN_SOURCE_FORMAT, 'profiles': {}}
        with TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / 'frozen'
            with (patch.object(history, 'DATA_ROOT', root / 'profiles'),
                  patch.object(history, 'catalog', return_value=[row]),
                  patch.object(history_replay, 'FROZEN_SOURCE_DIR', output),
                  patch.object(history_replay, '_read_frozen_registry', return_value=empty),
                  patch.object(historical_reviews, 'read_parent_source_reviews', return_value={}),
                  patch.object(historical_reviews, 'read_phase_date_review_registry', return_value={})):
                for check in (True, False):
                    with self.assertRaisesRegex(ValueError, r'AJ09-changsha2.*缺少.*初态.*文件'):
                        freeze_replay_sources.run(check=check)
            self.assertEqual(list(output.iterdir()), [])

    def test_changsha_guidance_requires_all_evidence_in_the_version_source_hashes(self):
        battle = self.rows['AJ09-changsha2']['battle']
        snapshot = history.initial(battle, 'dayun_sep7', version='1.1.0')['historical_initial']
        actual = operations.objective_guidance(snapshot)
        self.assertEqual(actual['binding']['initial_version'], '1.1.0')
        self.assertEqual(actual['sources'][0]['id'], 'DAYUN_PUBLISHER')

        for defect in ('wrong_source', 'missing_hash', 'missing_locator'):
            registry = {'format': 'historical-objective-bindings-1', 'profiles': copy.deepcopy(self.bindings)}
            row = registry['profiles']['AJ09-changsha2']['1.1.0']['phases']['dayun_sep7']
            evidence = row['guidance']['evidence'][0]
            if defect == 'wrong_source':
                evidence['source_id'] = 'NOT_IN_FROZEN_VERSION'
            elif defect == 'missing_hash':
                del row['source_hashes'][evidence['source_id']]
            else:
                del evidence['locator']
            with self.subTest(defect=defect), patch.object(Path, 'read_text', return_value=json.dumps(registry)):
                with self.assertRaisesRegex(ValueError, '目标资料.*出处'):
                    operations.objective_guidance(snapshot)

    def test_new_seal_rejects_complete_child_claim_before_publishing(self):
        row = self.rows['AJ07-wanjialing']
        definition = history.definition(row['battle'], '2.3.3')
        version = '9.0.0'
        definition['version'] = version
        parent = next(u for u in definition['units'] if u['id'] == 'ww2.cn.army66')
        parent['children_coverage']['status'] = 'complete'
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            profiles = directory / 'profiles'
            folder = profiles / row['profile_id']
            folder.mkdir(parents=True)
            (folder / (version + '.json')).write_text(json.dumps(definition, ensure_ascii=False),
                                                      encoding='utf-8')
            output = directory / 'frozen'
            with (patch.object(history, 'DATA_ROOT', profiles),
                  patch.object(history, 'catalog', return_value=[{**row, 'version': version}]),
                  patch.object(history_replay, 'FROZEN_SOURCE_DIR', output),
                  patch.object(history_replay, '_author_pack', side_effect=AssertionError('不应生成封存包'))):
                with self.assertRaisesRegex(ValueError, 'AJ07-wanjialing/9.0.0.*完整.*直属下级'):
                    freeze_replay_sources.run(check=False)
            self.assertEqual(list(output.iterdir()), [])

    def test_seal_publication_and_check_reject_reviews_from_the_wrong_document(self):
        profile = 'LM15-reunion'
        version = '1.5.3'
        row = self.rows[profile]
        archive = history_replay.pin(row['battle'], version=version)
        valid = {profile: {version: historical_reviews.read_parent_source_reviews()[profile][version]}}
        invalid = copy.deepcopy(valid)
        evidence = invalid[profile][version]['parents']['re.red.division73']['archive_evidence'][0]
        evidence['archive_document_id'] = 'reunion-reg1-oct17'
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'initial' / profile
            source.mkdir(parents=True)
            (source / f'{version}.json').write_text(json.dumps(archive['initial']['definition']), encoding='utf-8')
            output = root / 'frozen'
            phase_notes = root / 'phase-notes.json'
            phase_notes.write_text(json.dumps({
                'format': historical_reviews.PHASE_DATE_REVIEW_FORMAT, 'profiles': {},
            }), encoding='utf-8')
            with (patch.object(history, 'DATA_ROOT', source.parent),
                  patch.object(history, 'catalog', return_value=[row]),
                  patch.object(history_replay, 'FROZEN_SOURCE_DIR', output),
                  patch.object(historical_reviews, 'PHASE_DATE_REVIEW_PATH', phase_notes),
                  patch.object(history_replay, '_author_pack', return_value=archive['pack']) as author):
                with patch.object(historical_reviews, 'read_parent_source_reviews', return_value=invalid):
                    with self.assertRaisesRegex(ValueError, 'LM15-reunion/1\\.5\\.3.*同版文书'):
                        freeze_replay_sources.run(check=False)
                author.assert_not_called()
                self.assertEqual(list(output.iterdir()), [])
                with patch.object(historical_reviews, 'read_parent_source_reviews', return_value=valid):
                    self.assertEqual(freeze_replay_sources.run(check=False)['versions'], 1)
                    self.assertEqual(freeze_replay_sources.run(check=True)['versions'], 1)
                published = {p: p.read_bytes() for p in output.iterdir()}
                with patch.object(historical_reviews, 'read_parent_source_reviews', return_value=invalid):
                    with self.assertRaisesRegex(ValueError, 'LM15-reunion/1\\.5\\.3.*同版文书'):
                        freeze_replay_sources.run(check=True)
                self.assertEqual({p: p.read_bytes() for p in output.iterdir()}, published)

                orphan = {profile: {**valid[profile], '9.0.0': valid[profile][version]}}
                with patch.object(historical_reviews, 'read_parent_source_reviews', return_value=orphan):
                    with self.assertRaisesRegex(ValueError, 'LM15-reunion/9\\.0\\.0.*缺少可读.*初态'):
                        freeze_replay_sources.run(check=True)
                self.assertEqual({p: p.read_bytes() for p in output.iterdir()}, published)

    def test_new_seal_does_not_publish_candidate_missing_a_review_reference(self):
        profile, parent = 'LM13-jinsha1936', 'lm.red.command26'
        prior, candidate, followup = '1.5.2', '1.5.3', '1.5.4'
        row = self.rows[profile]
        old, new = (history_replay.pin(row['battle'], version=v) for v in (prior, candidate))
        versions = historical_reviews.read_parent_source_reviews()[profile]
        previous = {profile: {prior: versions[prior]}}
        later_definition = {**new['initial']['definition'], 'version': followup}
        staged = {profile: {prior: versions[prior], candidate: versions[candidate], followup: {
            **versions[candidate], 'initial_definition_hash': history.digest(later_definition),
        }}}
        incomplete = copy.deepcopy(staged)
        removed = incomplete[profile][candidate]['parents'][parent]['external_evidence'].pop()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'initial' / profile
            folder.mkdir(parents=True)
            output = root / 'frozen'

            def write_version(value):
                name = value['version']
                (folder / f'{name}.json').write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

            write_version(old['initial']['definition'])
            with (patch.object(history, 'DATA_ROOT', folder.parent),
                  patch.object(history, 'catalog', return_value=[row]),
                  patch.object(history_replay, 'FROZEN_SOURCE_DIR', output),
                  patch.object(historical_reviews, 'read_phase_date_review_registry', return_value={})):
                with patch.object(historical_reviews, 'read_parent_source_reviews', return_value=previous):
                    self.assertEqual(freeze_replay_sources.run(check=False)['versions'], 1)
                published = {p.name: p.read_bytes() for p in output.iterdir()}
                write_version(new['initial']['definition'])
                write_version(later_definition)
                with patch.object(historical_reviews, 'read_parent_source_reviews', return_value=incomplete):
                    with self.assertRaisesRegex(ValueError, rf'{profile}/1\.5\.3.*{removed["id"]}'):
                        freeze_replay_sources.run(check=False)
                self.assertEqual({p.name: p.read_bytes() for p in output.iterdir()}, published)
                self.assertNotIn(new['pack']['dataset_hash'] + '.json', published)
                with patch.object(historical_reviews, 'read_parent_source_reviews', return_value=staged):
                    self.assertEqual(freeze_replay_sources.run(check=False)['versions'], 3)
                    self.assertEqual(freeze_replay_sources.run(check=True)['versions'], 3)
                self.assertEqual((output / (old['pack']['dataset_hash'] + '.json')).read_bytes(),
                                 published[old['pack']['dataset_hash'] + '.json'])

    def test_seal_requires_phase_date_notes_to_match_the_bound_version_and_event(self):
        profile = 'AJ07-wanjialing'
        version = '2.3.4'
        row = self.rows[profile]
        archive = history_replay.pin(row['battle'], version=version)
        initial = archive['initial']
        valid = historical_reviews.read_phase_date_reviews(initial)
        wrong_key, = historical_reviews.read_phase_date_reviews({**initial, 'version': '2.3.3'})
        note, = valid.values()
        contained_phase, contained_operation = next(
            (phase, operation)
            for phase in initial['definition']['phases']
            for operation in phase.get('operations', [])
            if history_replay.phase_event_date_comparison(phase, operation)['relation'] == 'within_phase'
        )
        contained_key = historical_reviews.phase_date_review_basis(
            initial, archive['pack']['dataset_hash'], contained_phase, contained_operation)
        unrelated = {key: {**value, 'evidence': [{'source_id': 'GEO', 'locator': '地名索引'}]}
                     for key, value in valid.items()}
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'initial' / profile
            source.mkdir(parents=True)
            (source / f'{version}.json').write_text(json.dumps(initial['definition']), encoding='utf-8')
            output = root / 'frozen'
            notes = root / 'phase-date-reviews.json'

            def write_notes(edition, *, registered_version=version):
                notes.write_text(json.dumps({'format': 'phase-date-scope-reviews-1',
                                             'profiles': {profile: {registered_version: edition}}}), encoding='utf-8')

            with (patch.object(history, 'DATA_ROOT', source.parent),
                  patch.object(history, 'catalog', return_value=[row]),
                  patch.object(history_replay, 'FROZEN_SOURCE_DIR', output),
                  patch.object(history_replay, '_author_pack', return_value=archive['pack']),
                  patch.object(historical_reviews, 'read_parent_source_reviews', return_value={}),
                  patch.object(historical_reviews, 'PHASE_DATE_REVIEW_PATH', notes)):
                write_notes({wrong_key: note})
                with self.assertRaisesRegex(ValueError, r'AJ07-wanjialing/2\.3\.4.*阶段日期复核.*未匹配'):
                    freeze_replay_sources.run(check=False)
                self.assertEqual(list(output.iterdir()), [])
                write_notes({contained_key: note})
                with self.assertRaisesRegex(ValueError, r'阶段日期复核须对应日期范围不一致'):
                    freeze_replay_sources.run(check=False)
                self.assertEqual(list(output.iterdir()), [])

                write_notes(None)
                with self.assertRaisesRegex(ValueError, r'阶段日期复核版本登记格式错误'):
                    freeze_replay_sources.run(check=False)
                self.assertEqual(list(output.iterdir()), [])

                write_notes(valid)
                self.assertEqual(freeze_replay_sources.run(check=False)['versions'], 1)
                self.assertEqual(freeze_replay_sources.run(check=True)['versions'], 1)
                published = {p: p.read_bytes() for p in output.iterdir()}
                write_notes(unrelated)
                with self.assertRaisesRegex(ValueError, r'AJ07-wanjialing/2\.3\.4.*阶段日期复核.*出处'):
                    freeze_replay_sources.run(check=True)
                self.assertEqual(history_replay.pin(row['battle'], version=version), archive)
                self.assertEqual({p: p.read_bytes() for p in output.iterdir()}, published)

                write_notes(valid, registered_version='9.0.0')
                with self.assertRaisesRegex(ValueError, r'AJ07-wanjialing/9\.0\.0.*阶段日期复核.*缺少可读'):
                    freeze_replay_sources.run(check=True)
                self.assertEqual({p: p.read_bytes() for p in output.iterdir()}, published)

    def test_corrupt_objective_registration_is_distinct_from_unavailable_guidance(self):
        battle = self.rows['AJ09-changsha2']['battle']
        snapshot = history.initial(battle, 'dayun_sep7', version='1.1.0')['historical_initial']
        for defect, message in (
            ('invalid_json', '登记.*不可读'),
            ('missing_version', '目标资料尚未绑定'),
            ('wrong_version_hash', '目标资料与完整历史初态内容不一致'),
            ('missing_phase_map', '阶段登记'),
            ('bad_phase_entry', '阶段登记'),
            ('bad_unavailable_reason', '缺载说明'),
            ('no_profile', '目标资料.*字段'),
            ('bad_team', '目标资料.*字段'),
            ('bad_scope', '目标资料.*字段'),
            ('bad_limits', '目标资料.*字段'),
        ):
            registry = {'format': 'historical-objective-bindings-1', 'profiles': copy.deepcopy(self.bindings)}
            versions = registry['profiles']['AJ09-changsha2']
            version = versions['1.1.0']
            if defect == 'missing_version':
                del versions['1.1.0']
            elif defect == 'wrong_version_hash':
                version['initial_definition_hash'] = versions['1.2.0']['initial_definition_hash']
            elif defect == 'missing_phase_map':
                del version['phases']
            elif defect == 'bad_phase_entry':
                version['phases']['dayun_sep7'] = None
            elif defect == 'bad_unavailable_reason':
                version['phases']['dayun_sep7'] = {'unavailable_reason': 0}
            elif defect == 'no_profile':
                del version['phases']['dayun_sep7']['guidance']['profile']
            elif defect == 'bad_team':
                version['phases']['dayun_sep7']['guidance']['team'] = 'unknown'
            elif defect == 'bad_scope':
                version['phases']['dayun_sep7']['guidance']['scope_note'] = '  '
            elif defect == 'bad_limits':
                version['phases']['dayun_sep7']['guidance']['not_covered'] = '范围缺载'
            raw = '{' if defect == 'invalid_json' else json.dumps(registry)
            with self.subTest(defect=defect), patch.object(Path, 'read_text', return_value=raw):
                with self.assertRaisesRegex(operations.GuidanceEvidenceError, message):
                    operations.objective_guidance(snapshot)

    def test_objective_check_rejects_broken_existing_pins_without_writing(self):
        from tools import pin_historical_objectives as publisher

        row = self.rows['AJ09-changsha2']
        profile = row['profile_id']
        versions = self.bindings[profile]
        for defect, message in (
            ('extra_version_key', 'AJ09-changsha2/1.1.0.*登记格式'),
            ('bad_phase', 'AJ09-changsha2/1.1.0.*未知阶段'),
            ('missing_label', 'AJ09-changsha2/1.1.0/dayun_sep7.*字段'),
            ('missing_source', 'AJ09-changsha2/1.1.0/dayun_sep7.*出处'),
        ):
            data = {'format': 'historical-objective-bindings-1', 'profiles': {profile: copy.deepcopy(versions)}}
            phases = data['profiles'][profile]['1.1.0']['phases']
            binding = phases['dayun_sep7']
            if defect == 'extra_version_key':
                data['profiles'][profile]['1.1.0']['unverified_note'] = '多余字段'
            elif defect == 'bad_phase':
                phases['no_such_phase'] = binding
            elif defect == 'missing_label':
                del binding['guidance']['objective_label']
            else:
                binding['source_hashes'].clear()
            original = json.dumps(data, ensure_ascii=False).encode()
            with self.subTest(defect=defect), TemporaryDirectory() as temp:
                path = Path(temp) / 'data' / 'historical_objective_bindings.json'
                path.parent.mkdir()
                (path.parent / 'historical_objectives.json').write_bytes(
                    (ROOT / 'data' / 'historical_objectives.json').read_bytes())
                path.write_bytes(original)
                with (patch.object(publisher, 'ROOT', Path(temp)),
                      patch.object(operations, 'OBJECTIVE_BINDINGS_PATH', path),
                      patch.object(history, 'catalog', return_value=[row]),
                      patch('sys.argv', ['pin_historical_objectives.py', '--check'])):
                    with self.assertRaisesRegex((ValueError, SystemExit), message):
                        publisher.main()
                self.assertEqual(path.read_bytes(), original)

    def test_objective_check_does_not_hide_an_unreadable_unpinned_archive(self):
        from tools import pin_historical_objectives as publisher

        record = self.rows['AJ09-changsha2']
        profile = record['profile_id']
        registry = {'format': 'historical-objective-bindings-1', 'profiles': {profile: self.bindings[profile]}}
        with TemporaryDirectory() as temporary:
            directory = Path(temporary) / profile
            directory.mkdir()
            for path in (history.DATA_ROOT / profile).glob('*.json'):
                (directory / path.name).write_bytes(path.read_bytes())
            (directory / '99.0.0.json').write_text('{', encoding='utf-8')
            with (patch.object(history, 'DATA_ROOT', Path(temporary)),
                  patch.object(history, 'catalog', return_value=[record]),
                  self.assertRaisesRegex(ValueError, r'AJ09-changsha2/99\.0\.0.*不可读')):
                publisher.check_registry(registry)

    def test_objective_check_rejects_a_missing_or_wrong_source_seal(self):
        from tools import pin_historical_objectives as publisher

        record = self.rows['AJ09-changsha2']
        profile = record['profile_id']
        registry = {'format': 'historical-objective-bindings-1', 'profiles': {profile: self.bindings[profile]}}
        original = history_replay._read_frozen_registry()
        for defect, message in (
            ('missing', r'AJ09-changsha2/1\.1\.0.*缺少封存'),
            ('wrong_version', r'AJ09-changsha2/1\.1\.0.*初态摘要不一致'),
        ):
            seals = copy.deepcopy(original)
            versions = seals['profiles'][profile]
            if defect == 'missing':
                del versions['1.1.0']
            else:
                versions['1.1.0'] = versions['1.2.0']
            with (self.subTest(defect=defect), patch.object(history, 'catalog', return_value=[record]),
                  patch.object(history_replay, '_read_frozen_registry', return_value=seals),
                  self.assertRaisesRegex(ValueError, message)):
                publisher.check_registry(registry)

    def test_objective_gate_rejects_the_wrong_source_without_changing_archive_replay(self):
        from gentactix.historical_version_review import sealed_comparison
        from tools import pin_historical_objectives as publisher

        row = self.rows['AJ09-changsha2']
        battle, profile = row['battle'], row['profile_id']
        registry = {'format': 'historical-objective-bindings-1',
                    'profiles': {profile: copy.deepcopy(self.bindings[profile])}}
        before = history_replay.pin(battle, version='1.1.0')
        preview = history_replay.preview_pinned(before, 0)
        registry['profiles'][profile]['1.1.0']['phases']['dayun_sep7']['source_hashes'] = {'not_this_edition': '0' * 64}
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / 'objective_pins.json'
            original = json.dumps(registry, ensure_ascii=False).encode()
            path.write_bytes(original)
            with (patch.object(history, 'catalog', return_value=[row]),
                  patch.object(operations, 'OBJECTIVE_BINDINGS_PATH', path)):
                with self.assertRaisesRegex(ValueError, r'AJ09-changsha2/1\.1\.0/dayun_sep7.*出处'):
                    publisher.check_registry(registry)
                summary = sealed_comparison(battle, '1.1.0')
                self.assertEqual(summary['objective_binding_validation'],
                                 {'bound': 'missing_or_invalid', 'latest': 'valid'})
                self.assertEqual(history_replay.preview_pinned(history_replay.pin(battle, version='1.1.0'), 0),
                                 preview)
            self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
