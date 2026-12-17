"""Offline checks for review retention across separately sealed editions."""
import copy
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gentactix import historical_initial, historical_reviews, history_replay
from tools import freeze_replay_sources
from tools.qa import history_review_continuity as audit


def edition(version, *, note=True):
    source = {'title': '刊本', 'url': 'https://example.org/book'}
    cite = {'source_id': 'BOOK', 'locator': 'p. 20'}
    phase = {'id': 'phase-a', 'date': {'label': '1938-10-10', 'evidence': [cite]},
             'operations': [{'id': 'event-a', 'date': {'label': '1938-10-09至1938-10-10'},
                             'evidence': [cite]}]}
    event = {'event_key': 'event-a', 'historical_binding': {'phase_id': 'phase-a'},
             'date_label': '1938-10-09至1938-10-10', 'event': '原文'}
    initial = {'profile_id': 'archive-a', 'version': version, 'definition_hash': 'definition-'+version,
               'definition': {'phases': [phase], 'sources': {'BOOK': source}, 'units': []}}
    pack = {'dataset_hash': 'pack-'+version, 'events': [event]}
    basis = historical_reviews.phase_date_review_basis(initial, pack['dataset_hash'], phase, phase['operations'][0])
    reviews = {basis: {'disposition': 'preceding_event', 'reason': '保留原报道范围', 'evidence': [cite]}} if note else {}
    return {'initial': initial, 'pack': pack}, reviews


class ReviewContinuityTests(unittest.TestCase):
    def test_release_audit_handles_chronology_even_without_any_roster_or_date_notes(self):
        profile, first, latest = 'LM01-xiangjiang', '1.7.6', '1.7.7'
        row = next(row for row in historical_initial.catalog() if row['profile_id'] == profile)
        old = history_replay.pin(row['battle'], version=first)
        new = copy.deepcopy(old)
        new['initial']['version'] = latest
        removed = new['initial']['definition']['archive_phase_links'].pop()
        registry = {'profiles': {profile: {first: {}, latest: {}}}}
        with (TemporaryDirectory() as folder,
              patch.object(history_replay, '_read_frozen_registry', return_value=registry),
              patch.object(history_replay, 'pin', side_effect=lambda battle, version: {first: old, latest: new}[version]),
              patch.object(historical_reviews, 'read_parent_source_reviews', return_value={}),
              patch.object(historical_reviews, 'read_phase_date_review_registry', return_value={})):
            output = Path(folder)/'report.json'
            with patch('sys.argv', ['history_review_continuity.py', '--check-latest', '--output', str(output)]):
                self.assertEqual(audit.main(), 1)
            result = json.loads(output.read_text())
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['summary']['latest_missing_unchanged_phase_archive_links'], 1)
        failure, = [r for r in result['phase_archive_link_comparisons'] if r['status'] == 'missing_unchanged_phase_link']
        self.assertEqual((failure['earlier_event_id'], failure['later_event_id']),
                         (removed['earlier_event_id'], removed['later_event_id']))

    def test_publication_rejects_missing_chronology_and_does_not_write_a_seal(self):
        profile, previous, new_version = 'LM01-xiangjiang', '1.7.6', '1.7.7'
        row = next(row for row in historical_initial.catalog() if row['profile_id'] == profile)
        archive = history_replay.pin(row['battle'], version=previous)
        baseline = archive['initial']['definition']
        source_file = historical_initial.DATA_ROOT / profile / (previous+'.json')
        digest = archive['pack']['dataset_hash']
        pack_file = history_replay.FROZEN_SOURCE_DIR / (digest+'.json')
        binding = history_replay._read_frozen_registry()['profiles'][profile][previous]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            definitions, sealed = root/'profiles', root/'sealed'
            (definitions/profile).mkdir(parents=True)
            sealed.mkdir()
            copyfile(source_file, definitions/profile/source_file.name)
            copyfile(pack_file, sealed/pack_file.name)
            index = sealed/'index.json'
            index.write_text(json.dumps({'format': history_replay.FROZEN_SOURCE_FORMAT,
                                          'profiles': {profile: {previous: binding}}}))
            before = {p.name: p.read_bytes() for p in sealed.iterdir()}
            new_definition = {**copy.deepcopy(baseline), 'version': new_version}
            missing = new_definition['archive_phase_links'].pop()
            # Simulate the independent citation being added to the editable
            # history card. The prior sealed edition must not read this card.
            supplemental = 'UNRELATED_REVIEW'
            corpus = copy.deepcopy(history_replay.dataset(row['battle']))
            added = {'id': supplemental, 'title': '另载范围', 'url': 'https://example.org/scope', 'locator': '补注'}
            frame = next(e for e in corpus['events'] if e.get('event_key') == missing['earlier_event_id'])
            frame['sources'].append(added)
            candidate = definitions/profile/(new_version+'.json')
            candidate.write_text(json.dumps(new_definition, ensure_ascii=False))
            with (patch.object(historical_initial, 'DATA_ROOT', definitions),
                  patch.object(historical_initial, 'catalog', return_value=[row]),
                  patch.object(history_replay, 'FROZEN_SOURCE_DIR', sealed),
                  patch.object(history_replay, 'dataset', return_value=corpus),
                  patch.object(historical_reviews, 'read_parent_source_reviews', return_value={}),
                  patch.object(historical_reviews, 'read_phase_date_review_registry', return_value={})):
                with self.assertRaisesRegex(ValueError, f"{missing['earlier_event_id']}/{missing['later_event_id']}"):
                    freeze_replay_sources.run(check=False)
                self.assertEqual({p.name: p.read_bytes() for p in sealed.iterdir()}, before)
                new_definition['archive_phase_links'].append(missing)
                candidate.write_text(json.dumps(new_definition, ensure_ascii=False))
                self.assertEqual(freeze_replay_sources.run(check=False)['versions'], 2)
                recovered = history_replay.pin(row['battle'], version=new_version)
                frame = next(e for e in recovered['pack']['events'] if e.get('event_key') == missing['earlier_event_id'])
                self.assertIn(added, frame['sources'])
                self.assertEqual(recovered['initial']['definition']['archive_phase_links'],
                                 archive['initial']['definition']['archive_phase_links'])
                self.assertEqual(freeze_replay_sources.run(check=True)['versions'], 2)

    def test_chronology_baseline_uses_the_cited_source_not_the_citation_list(self):
        profile, version = 'AJ04-xuzhou', '1.3.7'
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == profile)
        old = history_replay.pin(battle, version=version)
        newer = copy.deepcopy(old)
        newer['initial']['version'] = '1.3.8'
        definition = newer['initial']['definition']
        link, = definition.pop('archive_phase_links')
        source, = {item['source_id'] for item in link['evidence']}
        by_id = {event.get('event_key'): event for event in newer['pack']['events']}
        changed = by_id[link['earlier_event_id']]
        changed['sources'].append({'id': 'OTHER', 'url': 'https://example.org/other', 'locator': 'p. 4'})
        changed.setdefault('source_locator', {})['OTHER'] = 'p. 4'
        kept = copy.deepcopy(newer)
        kept['initial']['definition']['archive_phase_links'] = [link]
        report, = audit.compare_phase_archive_links([old, newer])
        self.assertEqual(report['status'], 'missing_unchanged_phase_link')
        self.assertEqual(audit.candidate_omissions([(a, {}, {}) for a in (old, newer)], {'1.3.8'}), [report])
        retained, = audit.compare_phase_archive_links([old, kept])
        self.assertEqual(retained['status'], 'retained')
        before = copy.deepcopy(newer)
        updated = copy.deepcopy(newer)
        updated_frame = next(e for e in updated['pack']['events'] if e.get('event_key') == link['earlier_event_id'])
        next(ref for ref in updated_frame['sources'] if ref['id'] == source)['locator'] = '勘误页段'
        revised, = audit.compare_phase_archive_links([old, updated])
        self.assertEqual(revised['status'], 'evidence_changed')
        self.assertEqual(newer, before)

    def test_chronology_gate_preserves_sources_even_after_unrelated_appendix_and_two_omissions(self):
        profile, version = 'LM01-xiangjiang', '1.7.6'
        battle = next(row['battle'] for row in audit.historical_initial.catalog() if row['profile_id'] == profile)
        old = history_replay.pin(battle, version=version)
        later = copy.deepcopy(old)
        later['initial']['version'] = '1.7.7'
        later['pack']['events'].insert(0, {'archive_entry_id': 'unrelated-appendix'})
        later['pack']['dataset_hash'] = 'new-pack-with-one-extra-record'
        removed = later['initial']['definition']['archive_phase_links'].pop()
        followup = copy.deepcopy(later)
        followup['initial']['version'] = '1.7.8'
        results = audit.candidate_omissions([(a, {}, {}) for a in (old, later, followup)], {'1.7.8'})
        missing, = results
        self.assertEqual((missing['earlier_event_id'], missing['later_event_id']),
                         (removed['earlier_event_id'], removed['later_event_id']))
        self.assertEqual((missing['from_version'], missing['to_version']), (version, '1.7.8'))
        self.assertEqual(missing['status'], 'missing_unchanged_phase_link')
        self.assertEqual(missing['to_entry_numbers'], [i+1 for i in missing['from_entry_numbers']])
        self.assertEqual(missing['source_id'], 'XJ_NJ2016_YHT')
        self.assertTrue(missing['source_locators'])
        revised = copy.deepcopy(followup)
        changed_frame = next(row for row in revised['pack']['events'] if row.get('event_key') == removed['later_event_id'])
        changed_frame['event'] += '（原文另有勘误）'
        report = audit.compare_phase_archive_links([old, revised])
        self.assertEqual(next(r['status'] for r in report if r['later_event_id'] == removed['later_event_id']),
                         'evidence_changed')
        self.assertEqual(audit.candidate_omissions([(a, {}, {}) for a in (old, revised)], {'1.7.8'}), [])

    def test_removing_one_source_while_leaving_a_link_is_reported(self):
        profile, version = 'LM15-reunion', '1.5.12'
        battle = next(row['battle'] for row in audit.historical_initial.catalog() if row['profile_id'] == profile)
        old = copy.deepcopy(history_replay.pin(battle, version=version))
        definition = old['initial']['definition']
        link = definition['archive_phase_links'][-1]
        definition['sources']['OTHER'] = {'title': '另刊', 'url': 'https://example.org/other'}
        link['evidence'].append({'source_id': 'OTHER', 'locator': 'p. 3'})
        new = copy.deepcopy(old)
        new['initial']['version'] = '1.5.13'
        new['initial']['definition']['archive_phase_links'][-1]['evidence'].pop()
        missing, = audit.candidate_omissions([(a, {}, {}) for a in (old, new)], {'1.5.13'})
        self.assertEqual((missing['source_id'], missing['source_locators']), ('OTHER', ['p. 3']))
        self.assertEqual(missing['later_event_id'], link['later_event_id'])

    def test_candidate_gate_does_not_retroactively_block_a_sealed_omission(self):
        old, old_reviews = edition('1.0.0')
        already_sealed, _ = edition('1.1.0', note=False)
        followup, followup_reviews = edition('1.2.0')
        editions = [(old, old_reviews, {}), (already_sealed, {}, {}), (followup, followup_reviews, {})]
        self.assertEqual(audit.candidate_omissions(editions, {'1.2.0'}), [])
        missing, = audit.candidate_omissions(editions, {'1.1.0', '1.2.0'})
        self.assertEqual((missing['event_id'], missing['from_version'], missing['to_version']),
                         ('event-a', '1.0.0', '1.1.0'))
        changed, _ = edition('1.2.1', note=False)
        changed['pack']['events'][0]['event'] = '范围订正，原意见不能等同于新版意见'
        self.assertEqual(audit.candidate_omissions([*editions, (changed, {}, {})], {'1.2.1'}), [])

    def test_new_appendix_does_not_remove_the_need_for_the_unchanged_review(self):
        old, old_reviews = edition('1.0.0')
        new, no_reviews = edition('1.1.0', note=False)
        new['pack']['events'].insert(0, {'archive_entry_id': 'unrelated-new-document'})
        before = copy.deepcopy(new)
        later, later_reviews = edition('1.2.0')
        lost, preserved = audit.compare_editions([(old, old_reviews), (new, no_reviews), (later, later_reviews)])
        self.assertEqual([lost['status'], preserved['status']], ['missing_unchanged_review', 'retained'])
        self.assertEqual(lost['from_version'], '1.0.0')
        self.assertEqual(lost['to_version'], '1.1.0')
        self.assertEqual(lost['to_entry_number'], 2)
        self.assertNotEqual(lost['from_review_key'], lost['to_review_key'])
        self.assertEqual(preserved['from_version'], '1.0.0')
        self.assertEqual(new, before)

    def test_changed_or_absent_basis_must_not_reuse_the_prior_review(self):
        old, reviews = edition('1.0.0')
        untouched, _ = edition('1.1.0', note=False)
        for label, change, want in (
            ('source locator', lambda a: a['initial']['definition']['sources']['BOOK'].update(url='https://example.org/revised'),
             'evidence_changed'),
            ('original frame', lambda a: a['pack']['events'][0].update(event='改文'), 'evidence_changed'),
            ('phase date', lambda a: a['initial']['definition']['phases'][0]['date'].update(label='1938-10-11'),
             'evidence_changed'),
            ('removed', lambda a: a['pack']['events'].clear(), 'bound_event_missing'),
        ):
            with self.subTest(label=label):
                new = copy.deepcopy(untouched)
                change(new)
                report, = audit.compare_editions([(old, reviews), (new, {})])
                self.assertEqual(report['status'], want)

    def test_latest_publication_does_not_omit_any_applicable_registered_review(self):
        report = audit.audit_catalog()
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['summary']['latest_missing_unchanged_reviews'], 0)
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_reviews'], 0)
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_archive_links'], 0)
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_external_links'], 0)
        self.assertEqual(report['summary']['latest_missing_unchanged_phase_archive_links'], 0)
        self.assertGreater(report['summary']['comparison_count'], 0)
        self.assertGreater(report['summary']['parent_comparison_count'], 0)
        self.assertGreater(report['summary']['parent_archive_link_comparison_count'], 0)
        self.assertGreater(report['summary']['parent_external_link_comparison_count'], 0)
        self.assertGreater(report['summary']['phase_archive_link_comparison_count'], 0)

    def test_check_detects_missing_review_on_new_wanjialing_seal(self):
        identity = 'AJ07-wanjialing'
        versions = ('2.3.13', '2.3.14')
        sealed = history_replay._read_frozen_registry()
        fixture = {**sealed, 'profiles': {identity: {v: sealed['profiles'][identity][v] for v in versions}}}
        notes = historical_reviews.read_phase_date_review_registry()[identity][versions[0]]
        old_parents = historical_reviews.read_parent_source_reviews()[identity][versions[0]]
        with (TemporaryDirectory() as directory,
              patch.object(history_replay, '_read_frozen_registry', return_value=fixture),
              patch.object(historical_reviews, 'read_parent_source_reviews',
                           return_value={identity: {versions[0]: old_parents}}),
              patch.object(historical_reviews, 'read_phase_date_review_registry',
                           return_value={identity: {versions[0]: notes}})):
            output = Path(directory) / 'reviews.json'
            with patch('sys.argv', ['history_review_continuity.py', '--check-latest', '--output', str(output)]):
                self.assertEqual(audit.main(), 1)
            report = json.loads(output.read_bytes())
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['summary']['latest_missing_unchanged_reviews'], 1)
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_reviews'], len(old_parents['parents']))
        row, = report['comparisons']
        self.assertEqual(row['phase_id'], 'oct10_attacks')
        self.assertEqual(row['from_version'], versions[0])
        self.assertEqual(row['to_version'], versions[1])
        self.assertEqual(row['status'], 'missing_unchanged_review')

    def test_parent_review_retention_uses_original_scope_and_document(self):
        profile = 'AJ07-wanjialing'
        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        archives = [history_replay.pin(battle, version=version) for version in ('2.3.13', '2.3.14')]
        original = historical_reviews.read_parent_source_reviews()[profile]['2.3.13']['parents']
        records = audit.compare_parent_editions([(archives[0], original), (archives[1], {})])
        self.assertEqual({r['parent_id'] for r in records}, set(original))
        self.assertTrue(all(r['status'] == 'missing_unchanged_review' for r in records))
        revised = copy.deepcopy(archives[1])
        revised['initial']['definition']['sources']['WJL_GUO119_DIGITAL_REVIEW']['url'] = 'https://example.org/revised'
        changed = audit.compare_parent_editions([(archives[0], original), (revised, {})])
        army = next(r for r in changed if r['parent_id'] == 'ww2.cn.army66')
        self.assertEqual(army['status'], 'evidence_changed')

    def test_cli_rejects_lost_document_even_when_parent_note_and_seal_still_pass(self):
        profile, parent = 'KW04-fourth', 'kw.us.division2'
        versions = ('1.2.5', '1.2.6')
        sealed = history_replay._read_frozen_registry()
        registry = {**sealed, 'profiles': {profile: {v: sealed['profiles'][profile][v] for v in versions}}}
        actual = historical_reviews.read_parent_source_reviews()[profile]
        notes = {v: copy.deepcopy(actual[v]) for v in versions}
        witnesses = notes[versions[1]]['parents'][parent].pop('archive_evidence')
        self.assertTrue(witnesses)
        with (TemporaryDirectory() as directory,
              patch.object(history_replay, '_read_frozen_registry', return_value=registry),
              patch.object(historical_reviews, 'read_parent_source_reviews', return_value={profile: notes}),
              patch.object(historical_reviews, 'read_phase_date_review_registry', return_value={})):
            output = Path(directory) / 'reviews.json'
            with patch('sys.argv', ['history_review_continuity.py', '--check-latest', '--output', str(output)]):
                self.assertEqual(audit.main(), 1)
            report = json.loads(output.read_bytes())
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_reviews'], 0)
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_archive_links'], len(witnesses))
        missing = [r for r in report['parent_archive_link_comparisons']
                   if r['status'] == 'missing_unchanged_archive_link']
        self.assertEqual({(r['parent_id'], r['document_id'], r['source_id']) for r in missing},
                         {(parent, w['archive_document_id'], w['source_id']) for w in witnesses})
        self.assertTrue(all(r['from_version'] == versions[0] and r['to_version'] == versions[1]
                            and r['source_locator'] for r in missing))

    def test_a_link_is_checked_until_restored_but_a_changed_witness_is_not_a_silent_loss(self):
        profile, parent = 'KW04-fourth', 'kw.us.division2'
        battle = '抗美援朝-第四次战役-1951.01.25至1951.04.21'
        old, next_ = (history_replay.pin(battle, version=v) for v in ('1.2.5', '1.2.6'))
        all_notes = historical_reviews.read_parent_source_reviews()[profile]
        note = all_notes['1.2.5']['parents'][parent]
        witness = note['archive_evidence'][0]
        absent = {parent: {key: value for key, value in note.items() if key != 'archive_evidence'}}

        def candidate(version):
            archive = copy.deepcopy(next_)
            archive['initial']['version'] = version
            return archive

        amended = candidate('1.2.8')
        source = amended['initial']['definition']['sources'][witness['source_id']]
        source['url'] = 'https://example.org/updated-edition'
        expanded = candidate('1.2.9')
        definition = expanded['initial']['definition']
        unit = next(u for u in definition['units'] if u['id'] == parent)
        unit['children_coverage']['scope'] += '（范围另核）'
        restored = candidate('1.2.10')
        editions = [(old, {parent: note}), (next_, absent), (candidate('1.2.7'), absent),
                    (amended, absent), (expanded, absent), (restored, {parent: note})]
        records = [r for r in audit.compare_parent_archive_links(editions)
                   if r['document_id'] == witness['archive_document_id']]
        self.assertEqual([r['status'] for r in records], ['missing_unchanged_archive_link',
                         'missing_unchanged_archive_link', 'evidence_changed', 'evidence_changed', 'retained'])
        self.assertTrue(all(r['from_version'] == '1.2.5' for r in records))

    def test_cli_rejects_lost_external_reference_even_when_parent_note_retained(self):
        profile, parent = 'LM13-jinsha1936', 'lm.red.command26'
        versions = ('1.5.2', '1.5.3')
        seals = history_replay._read_frozen_registry()
        registered = {**seals, 'profiles': {profile: {v: seals['profiles'][profile][v] for v in versions}}}
        original = historical_reviews.read_parent_source_reviews()[profile]
        notes = {v: copy.deepcopy(original[v]) for v in versions}
        removed = notes[versions[1]]['parents'][parent]['external_evidence'].pop()
        with (TemporaryDirectory() as directory,
              patch.object(history_replay, '_read_frozen_registry', return_value=registered),
              patch.object(historical_reviews, 'read_parent_source_reviews', return_value={profile: notes}),
              patch.object(historical_reviews, 'read_phase_date_review_registry', return_value={})):
            path = Path(directory) / 'review.json'
            with patch('sys.argv', ['history_review_continuity.py', '--check-latest', '--output', str(path)]):
                self.assertEqual(audit.main(), 1)
            report = json.loads(path.read_bytes())
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_reviews'], 0)
        self.assertEqual(report['summary']['latest_missing_unchanged_parent_external_links'], 1)
        record, = [r for r in report['parent_external_link_comparisons']
                   if r['status'] == 'missing_unchanged_external_link']
        self.assertEqual((record['parent_id'], record['source_id'], record['source_locator']),
                         (parent, removed['id'], removed['locator']))

    def test_external_link_counts_only_exact_url_on_same_parent_as_frozen_promotion(self):
        profile, parent = 'KW04-fourth', 'kw.us.division2'
        battle = '抗美援朝-第四次战役-1951.01.25至1951.04.21'
        versions = ('1.2.3', '1.2.4')
        first, second = (history_replay.pin(battle, version=v) for v in versions)
        notes = historical_reviews.read_parent_source_reviews()[profile]
        earlier, later = ({parent: notes[v]['parents'][parent]} for v in versions)
        record, = [r for r in audit.compare_parent_external_links([(first, earlier), (second, later)])
                   if r['source_id'] == 'KW4_US_GO49']
        self.assertEqual(record['status'], 'promoted_to_frozen_reference')
        self.assertEqual(record['matched_reference']['document_id'], 'kw4-go49-chipyong-citation')
        altered = copy.deepcopy(second)
        altered['initial']['definition']['sources']['KW4_US_GO49']['url'] = 'https://example.org/different'
        record, = [r for r in audit.compare_parent_external_links([(first, earlier), (altered, later)])
                   if r['source_id'] == 'KW4_US_GO49']
        self.assertEqual(record['status'], 'missing_unchanged_external_link')
        other_parent = next(key for key in notes[versions[1]]['parents'] if key != parent)
        only_other = {other_parent: {**notes[versions[1]]['parents'][other_parent],
                       'archive_evidence': later[parent]['archive_evidence']}}
        record, = [r for r in audit.compare_parent_external_links([(first, earlier), (second, only_other)])
                   if r['source_id'] == 'KW4_US_GO49']
        self.assertEqual(record['status'], 'missing_unchanged_external_link')

    def test_outpost_kelly_review_restores_official_pdf_without_new_facts(self):
        battle = '抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31'
        profile = 'KW07-counter1952'
        old, latest = (history_replay.pin(battle, version=v) for v in ('1.2.6', '1.2.7'))
        self.assertEqual(old['pack'], latest['pack'])
        previous = historical_reviews.read_parent_source_reviews()[profile]
        for identity in ('kw.cn.regiment348', 'kw.us.division3'):
            original, current = (previous[v]['parents'][identity] for v in ('1.2.6', '1.2.7'))
            ref, = current['external_evidence']
            self.assertEqual(ref['id'], 'KW7_CMH_KELLY')
            self.assertTrue(current['source_uncertain'])
            self.assertEqual({k: v for k, v in current.items() if k != 'external_evidence'}, original)


if __name__ == '__main__':
    unittest.main()
