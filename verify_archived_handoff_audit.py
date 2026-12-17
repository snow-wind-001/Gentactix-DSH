"""Read-only inspection of saved stage handoffs, independent of runtime support."""
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gentactix.missions import digest
from verify_legacy_checkpoint_audit import envelope


def pair():
    unit = {'historical_unit_id': 'historical', 'calculation_unit_id': 'record-1',
            'personnel': {'current': 7, 'casualties': 2},
            'equipment': [{'id': 'A', 'available': 1}], 'logistics': {'food': 3}}
    depot = {'id': 'depot', 'stock': 2}
    world = {'red_units': [unit], 'blue_units': [], 'supply_nodes': [depot],
             'combined_arms': {'depots': {'red': {'food': 4}}},
             'mission': {'turn': 2, 'status': 'completed'}, 'current_time': '1938-10-07 03:00',
             'historical_initial': {'phase_id': 'phase-a'}}
    key, basis = digest(world), 'historical-phase-continuity-4'
    source = {'id': 'source', 'turn_count': 2, 'trajectory': [], 'war_state': world}
    target = {'id': 'target', 'turn_count': 0, 'trajectory': [], 'war_state': copy.deepcopy(world),
              'branch_origin': {'session_id': 'source', 'turn': 2, 'world_version': key, 'basis': basis},
              'historical_definition': {'phase_continuation': {'version': basis, 'source_hash': key,
                                                                'source': copy.deepcopy(world)}}}
    target['war_state'].update(mission={'turn': 0, 'status': 'active'},
                               historical_initial={'phase_id': 'phase-b'},
                               phase_handoff={'version': basis, 'source_hash': key,
                                              'from_phase': 'phase-a', 'to_phase': 'phase-b', 'entered': [],
                                              'exited': [], 'carried': [{'team': 'red', 'id': 'record-1',
                                                                        'current': 7, 'casualties': 2}]})
    return source, target


def bind_archive(session, *, profile='archive', edition='1.0.0'):
    facts = session['war_state']['historical_initial']
    definition = {'id': profile, 'version': edition, 'phases': [{'id': 'phase-a'}, {'id': 'phase-b'}]}
    facts.update(profile_id=profile, version=edition, definition=definition, definition_hash=digest(definition))


def refresh_parent_receipt(source, target):
    world = source['war_state']
    binding = target['historical_definition']['phase_continuation']
    binding['source'] = copy.deepcopy(world)
    key = digest(world)
    binding['source_hash'] = target['war_state']['phase_handoff']['source_hash'] = key
    target['branch_origin']['world_version'] = key


class ArchivedHandoffTests(unittest.TestCase):
    def test_phase_addresses_need_edition_and_profile_not_just_phase_id(self):
        from tools.qa.archived_handoff_audit import compare_handoff

        source, target = pair()
        self.assertEqual(compare_handoff(source, target)['archive_relation'], 'unverified_archive_binding')
        bind_archive(source)
        bind_archive(target)
        refresh_parent_receipt(source, target)
        self.assertEqual(compare_handoff(source, target)['archive_relation'], 'different_phases_same_edition')
        target['war_state']['historical_initial']['phase_id'] = 'phase-a'
        target['war_state']['phase_handoff']['to_phase'] = 'phase-a'
        self.assertEqual(compare_handoff(source, target)['archive_relation'], 'same_archive_phase')
        bind_archive(target, edition='1.0.1')
        self.assertEqual(compare_handoff(source, target)['archive_relation'], 'different_archive_edition')
        bind_archive(target, profile='unrelated')
        self.assertEqual(compare_handoff(source, target)['archive_relation'], 'different_archive_profile')
        target['war_state']['historical_initial']['definition_hash'] = '0' * 64
        with self.assertRaisesRegex(ValueError, '档案定义摘要'):
            compare_handoff(source, target)

    def test_equal_blank_account_payloads_do_not_count_as_checked_ledgers(self):
        from tools.qa.archived_handoff_audit import compare_handoff

        for field, invalid in (('equipment', [{}]), ('logistics', {}), ('logistics', {'food': None}),
                               ('personnel', {'current': -1, 'casualties': 2})):
            with self.subTest(field=field, invalid=invalid):
                source, target = pair()
                for session in (source, target):
                    session['war_state']['red_units'][0][field] = copy.deepcopy(invalid)
                refresh_parent_receipt(source, target)
                report = compare_handoff(source, target)
                self.assertEqual(report['status'], 'unverified_records')
                self.assertEqual(report['carried_accounts'][field], 0)
                self.assertEqual(report['unverified_accounts'][field], 1)

    def test_explicit_empty_equipment_and_zero_inventory_are_not_missing(self):
        from tools.qa.archived_handoff_audit import compare_handoff

        source, target = pair()
        for session in (source, target):
            unit = session['war_state']['red_units'][0]
            unit.update(equipment=[], logistics={'food': 0})
        refresh_parent_receipt(source, target)
        result = compare_handoff(source, target)
        self.assertEqual(result['status'], 'records_match')
        self.assertEqual(result['unverified_accounts'], {})
        self.assertEqual(result['carried_accounts']['equipment'], 1)
        self.assertEqual(result['carried_accounts']['logistics'], 1)

    def test_matching_records_are_proven_without_opening_a_session(self):
        from tools.qa.archived_handoff_audit import compare_handoff

        source, target = pair()
        before = copy.deepcopy((source, target))
        report = compare_handoff(source, target)
        self.assertEqual(report['status'], 'records_match')
        self.assertEqual(report['carried_accounts'], dict.fromkeys(('personnel', 'equipment', 'logistics'), 1))
        self.assertEqual(report['supply_nodes'], 1)
        self.assertEqual(report['tasks'], 'not_checked')
        self.assertFalse(report['historical_state_verified'])
        self.assertTrue(report['distinct_archive_phase_ids'])
        self.assertEqual((source, target), before)
        target['war_state']['historical_initial']['phase_id'] = 'phase-a'
        target['war_state']['phase_handoff']['to_phase'] = 'phase-a'
        self.assertFalse(compare_handoff(source, target)['distinct_archive_phase_ids'])

    def test_rejects_wrong_parent_digest_time_and_non_initial_checkpoint(self):
        from tools.qa.archived_handoff_audit import compare_handoff

        for problem in ('origin', 'nested_source', 'clock', 'later_turn', 'phase'):
            source, target = pair()
            if problem == 'origin':
                target['branch_origin']['session_id'] = 'a-different-parent'
            if problem == 'nested_source':
                target['historical_definition']['phase_continuation']['source']['red_units'] = []
            if problem == 'clock':
                target['war_state']['current_time'] = '1938-10-07 03:01'
            if problem == 'later_turn':
                target['trajectory'] = [{'turn': 1}]
            if problem == 'phase':
                target['war_state']['phase_handoff']['to_phase'] = 'unrelated'
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                compare_handoff(source, target)

    def test_detects_bad_ledgers_missing_fields_and_dual_identity(self):
        from tools.qa.archived_handoff_audit import compare_handoff

        for problem, field in (('reset', 'personnel'), ('absent', 'equipment'), ('bool', 'logistics'),
                               ('node', 'supply_nodes'), ('depot', 'depots'), ('report', 'personnel_summary')):
            source, target = pair()
            world = target['war_state']
            unit = world['red_units'][0]
            if problem == 'reset':
                unit['personnel']['current'] += 2
            if problem == 'absent':
                del unit['equipment']
            if problem == 'bool':
                unit['logistics']['food'] = True  # Use a source value of 1 so Python equality is not sufficient.
                source['war_state']['red_units'][0]['logistics']['food'] = 1
                binding = target['historical_definition']['phase_continuation']
                binding['source']['red_units'][0]['logistics']['food'] = 1
                binding['source_hash'] = world['phase_handoff']['source_hash'] = digest(source['war_state'])
                target['branch_origin']['world_version'] = binding['source_hash']
            if problem == 'node':
                world['supply_nodes'][0]['stock'] = 5
            if problem == 'depot':
                del world['combined_arms']['depots']
            if problem == 'report':
                world['phase_handoff']['carried'][0]['casualties'] = 0
            with self.subTest(problem=problem):
                report = compare_handoff(source, target)
                if problem in ('absent', 'bool', 'depot'):
                    self.assertEqual(report['status'], 'unverified_records')
                    self.assertIn(field, report['unverified_accounts'])
                else:
                    self.assertEqual(report['status'], 'differences_found')
                    self.assertIn(field, report['differences'])
        source, target = pair()
        target['war_state']['red_units'] *= 2
        with self.assertRaisesRegex(ValueError, '重复'):
            compare_handoff(source, target)

    def test_cli_reads_both_files_without_overwriting(self):
        from tools.qa.legacy_checkpoint_audit import audit_handoff

        source, target = pair()
        with TemporaryDirectory() as tmp:
            before, after = (Path(tmp) / name for name in ('source.json', 'target.json'))
            for path, session in ((before, source), (after, target)):
                path.write_text(json.dumps(envelope(session)), encoding='utf-8')
            snapshots = [path.read_bytes() for path in (before, after)]
            report = audit_handoff(before, after)
            self.assertEqual(report['status'], 'records_match')
            self.assertEqual([path.read_bytes() for path in (before, after)], snapshots)

    def test_cli_gate_wont_accept_same_phase_or_another_edition(self):
        from tools.qa.legacy_checkpoint_audit import main

        for relation, code in (('same_archive_phase', 1), ('different_archive_edition', 1),
                               ('different_phases_same_edition', 0), ('unverified_archive_binding', 1)):
            with self.subTest(relation=relation), TemporaryDirectory() as tmp:
                source, target = pair()
                if relation != 'unverified_archive_binding':
                    bind_archive(source)
                    bind_archive(target, edition='1.0.1' if relation == 'different_archive_edition' else '1.0.0')
                    refresh_parent_receipt(source, target)
                if relation == 'same_archive_phase':
                    target['war_state']['historical_initial']['phase_id'] = 'phase-a'
                    target['war_state']['phase_handoff']['to_phase'] = 'phase-a'
                before, after = (Path(tmp) / name for name in ('source.json', 'target.json'))
                for path, session in ((before, source), (after, target)):
                    path.write_text(json.dumps(envelope(session)), encoding='utf-8')
                snapshots = [path.read_bytes() for path in (before, after)]
                with (patch('sys.argv', ['archive-audit', str(before), '--handoff-to', str(after),
                                         '--require-different-archive-phase']),
                      redirect_stdout(io.StringIO()) as output):
                    self.assertEqual(main(), code)
                result = json.loads(output.getvalue())
                self.assertEqual(result['status'], 'records_match')
                self.assertEqual(result['archive_relation'], relation)
                self.assertEqual(result['distinct_phase_check_passed'], code == 0)
                self.assertEqual([path.read_bytes() for path in (before, after)], snapshots)

    def test_report_separates_entrants_exit_archives_and_identity_changes(self):
        from tools.qa.archived_handoff_audit import compare_handoff

        source, target = pair()
        left, right = source['war_state'], target['war_state']
        left['blue_units'].append({**left['red_units'][0], 'calculation_unit_id': 'exit'})
        right['blue_units'].append({'historical_unit_id': 'entrant'})
        binding = target['historical_definition']['phase_continuation']
        binding['source'] = copy.deepcopy(left)
        summary = right['phase_handoff']
        summary['source_hash'] = binding['source_hash'] = target['branch_origin']['world_version'] = digest(left)
        summary['entered'] = [{'team': 'blue', 'id': 'entrant'}]
        summary['exited'] = [{'team': 'blue', 'id': 'exit', **{
            field: copy.deepcopy(left['blue_units'][0][field])
            for field in ('personnel', 'equipment', 'logistics')}}]
        result = compare_handoff(source, target)
        self.assertEqual(result['status'], 'records_match')
        self.assertEqual(result['entered_units_not_compared'], 1)
        self.assertEqual(result['exited_archive_accounts']['equipment'], 1)
        summary['exited'][0]['equipment'].clear()
        self.assertEqual(compare_handoff(source, target)['differences'], {'exited_equipment': 1})
        summary['entered'].clear()
        with self.assertRaisesRegex(ValueError, '单位范围'):
            compare_handoff(source, target)

        source, target = pair()
        target['war_state']['red_units'][0]['historical_unit_id'] = 'different-historical-identity'
        with self.assertRaisesRegex(ValueError, '档案身份'):
            compare_handoff(source, target)


if __name__ == '__main__':
    unittest.main()
