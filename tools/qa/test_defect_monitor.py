"""Isolated checks with synthetic file changes. No live project state is replaced."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.qa import defect_monitor as monitor


class MonitorTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root/'docs/qa-monitor'
        self.out.mkdir(parents=True)
        self.qa = self.root/'.cache/qa'
        self.qa.mkdir(parents=True)
        self.clock = datetime(2026, 12, 17, 7, 30, tzinfo=monitor.TZ)
        self.src = self.root/'verify_sample.py'
        self.src.write_text('pass')
        self.log = self.qa/'verify_sample.log'
        self.log.write_text('Ran 1 test\nOK\n')
        (self.out/'WORKLIST.md').write_text(''.join(
            f'| {key} | ✅ | 检查 | verify_sample.py |\n' for key in sorted(monitor.EXPECTED)))
        self.proof = {'O1':dict(label='检查', verified=True, sources={self.src.name:monitor.sha(self.src)},
                                 receipts={self.log.name:monitor.sha(self.log)})}
        (self.out/'evidence.json').write_text(json.dumps(self.proof))

    def scan(self):
        name, notices = monitor.audit(self.root,self.clock)
        self.clock += timedelta(minutes=30)
        report = (self.out/name).read_text()
        self.assertEqual(report, (self.out/'latest.md').read_text())
        return report, notices

    def test_missing_evidence_and_changed_source_never_pass(self):
        first, notices = self.scan()
        self.assertIn('| O1 | ✅',first)
        self.assertIn('| O2 | ⚪',first)
        self.assertTrue(any('C1' in a for a in notices))
        second, notices = self.scan()
        self.assertFalse(notices)
        self.src.write_text('pass # modified')
        third, _ = self.scan()
        self.assertIn('O1 ✅ → 🟡',third)
        self.assertIn('旧证据待复测', third)
        self.assertEqual(len(list(self.out.glob('20*.md'))),3)
        self.assertNotEqual(first,second)
        self.assertEqual(first, sorted(self.out.glob('20*.md'))[0].read_text())

    def test_new_failure_and_missing_receipt_survive_later_scans(self):
        self.scan()
        self.log.write_text('FAILED (failures=1)\nprivate detail')
        report, alerts = self.scan()
        self.assertTrue(alerts)
        self.assertNotIn('private detail',report)
        self.assertIn('| O1 | 🟡',report)
        self.log.unlink()
        report, _ = self.scan()
        self.assertIn('| O1 | 🟡',report)
        self.assertIn('verify_sample.log',(self.out/'ALERTS.md').read_text())

    def test_registry_must_keep_all_original_items(self):
        (self.out/'WORKLIST.md').write_text('')
        with self.assertRaises(ValueError):
            self.scan()

    def test_interrupted_scan_keeps_last_good_state_and_alerts_until_recovery(self):
        self.scan()
        path = self.qa/'defect-monitor/state.json'
        baseline = path.read_bytes()
        evidence = self.out/'evidence.json'
        evidence.write_text('private malformed data')
        for attempt in range(2):
            (name, alerts), complete = monitor.run_audit(self.root, self.clock)
            self.clock += timedelta(minutes=30)
            self.assertFalse(complete)
            self.assertEqual(bool(alerts), attempt == 0)
            self.assertEqual(path.read_bytes(), baseline)
            self.assertIn('本轮审核未完成', (self.out/'latest.md').read_text())
            self.assertNotIn('private', (self.out/name).read_text())
            self.assertIn('C1', (self.out/'ALERTS.md').read_text())
        evidence.write_text(json.dumps(self.proof))
        self.src.write_text('pass # changed during outage')
        report, _ = self.scan()
        self.assertIn('O1 ✅ → 🟡', report)
        self.assertNotIn('本轮审核未完成', (self.out/'ALERTS.md').read_text())

    def test_date_proof_tracks_additions_removals_and_changed_input_bytes(self):
        key = 'data/historical_initial'
        folder = self.root/key/'series'
        folder.mkdir(parents=True)
        original = folder/'1.json'
        original.write_text('{}')
        registry = self.out/'WORKLIST.md'
        registry.write_text(registry.read_text().replace('| O1 | ✅ | 检查 |', f'| O1 | ✅ | 检查 | {key} '))
        self.proof['O1']['sources'][key] = monitor.historical_input_digest(self.root/key)
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        self.assertIn('| O1 | ✅', self.scan()[0])
        extra = folder/'2.json'
        extra.write_text('{}')
        self.assertIn('| O1 | 🟡', self.scan()[0])
        extra.unlink()
        self.assertIn('| O1 | ✅', self.scan()[0])
        original.write_text('{"changed": true}')
        self.assertIn('| O1 | 🟡', self.scan()[0])
        original.unlink()
        self.assertIn('| O1 | 🟡', self.scan()[0])

    def test_storage_growth_uses_only_direct_regular_file_sizes(self):
        jobs = self.root/'vendor/afsim/local/afsim/workspace/jobs'
        one = jobs/'one'
        one.mkdir(parents=True)
        (one/'events.evt').write_text('private trace')
        (one/'alias').symlink_to(one/'events.evt')
        (jobs/'link').symlink_to(one, target_is_directory=True)
        first, _ = self.scan()
        self.assertIn('额外事件日志 1 份（首次测量）',first)
        self.assertNotIn('private trace',first)
        two = jobs/'two'
        two.mkdir()
        (two/'events.evt').write_bytes(b'x' * 2**20)
        second, _ = self.scan()
        self.assertIn('额外事件日志 2 份（+1）',second)
        self.assertIn('1.00 MiB（+1.00 MiB）',second)
        self.assertEqual(monitor.storage_state(self.root)['job_bytes'], 2**20+13)
        self.assertEqual((one/'events.evt').read_text(),'private trace')
        jobs.rename(jobs.with_name('detached'))
        third, _ = self.scan()
        self.assertIn('未能完整测量',third)
        self.assertNotIn('额外事件日志 0 份',third)

    def test_free_space_warning_and_repeated_incident(self):
        sample = {'total':100*2**30,'free':4*2**30}
        with patch.object(monitor,'storage_state',return_value=sample):
            self.assertIn('可用空间低于 5%',self.scan()[0])
            sample['free'] = 2**30
            self.assertTrue(any('不足 2 GiB' in alert for alert in self.scan()[1]))
            self.assertFalse(self.scan()[1])
            sample['free'] = 10*2**30
            self.assertNotIn('不足 2 GiB', self.scan()[0])
            sample['free'] = 0
            self.assertTrue(self.scan()[1])

    def test_new_registration_and_manual_review_even_without_file_change(self):
        self.scan()
        with (self.out/'WORKLIST.md').open('a') as file:
            file.write('| N99 | 🟡 | 新问题 | verify_sample.py |\n')
        self.proof['O1']['verified'] = False
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        report, _ = self.scan()
        self.assertIn('新增登记 N99 🟡 新问题',report)
        self.assertIn('人工复核记录变更 O1',report)
        report, _ = self.scan()
        self.assertIn('新增登记 无',report)
        self.assertIn('人工复核记录变更 无',report)

    def test_red_flag_and_failed_unified_run(self):
        self.scan()
        (self.root/'-').touch()
        (self.qa/'results.json').write_text(json.dumps({'results':[{'name':'verify_sample','exit_code':1}]}))
        report, alerts = self.scan()
        self.assertTrue(alerts)
        self.assertIn('| O8 | 🔴',report)
        self.assertIn('| O1 | 🟡',report)
        self.assertIn('统一回执失败 verify_sample',report)

    def test_failed_unified_row_requires_review_after_replacement(self):
        self.scan()
        path = self.qa/'results.json'
        path.write_text(json.dumps({'results':[{'name':'verify_sample','exit_code':1}]}))
        self.scan()
        path.unlink()
        report, _ = self.scan()
        self.assertIn('| O1 | 🟡', report)
        path.write_text(json.dumps({'results':[{'name':'verify_sample','exit_code':0}]}))
        report, _ = self.scan()
        self.assertIn('| O1 | 🟡', report)
        self.assertIn('统一回执曾失败，复测待核 verify_sample', report)
        self.proof['O1']['receipts'][path.name] = monitor.sha(path)
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        report, _ = self.scan()
        self.assertIn('O1 🟡 → ✅', report)

    def test_node_exit_and_nested_results_flag_only_new_files(self):
        self.scan()
        group = self.qa/'monitor-test'
        group.mkdir()
        (group/'node.log').write_text('Error [ERR_HTTP_HEADERS_SENT]: private content\nNode.js v22.20.0\n')
        (group/'result.json').write_text(json.dumps({'results':[{'exit_code':124}]}))
        (group/'clean.json').write_text('{}')
        report, alerts = self.scan()
        self.assertIn('新增失败线索 monitor-test/node.log、monitor-test/result.json',report)
        self.assertNotIn('private content', report)
        self.assertEqual(len(alerts),2)
        self.assertFalse(self.scan()[1])

    def test_registered_failure_is_never_accepted_as_success(self):
        self.log.write_text('FAILED (failures=1)\n')
        self.proof['O1']['receipts'][self.log.name] = monitor.sha(self.log)
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        report, notices = self.scan()
        self.assertIn('| O1 | 🟡',report)
        self.assertTrue(any('verify_sample.log' in notice for notice in notices))

    def test_registration_cannot_turn_empty_or_unreadable_output_into_a_pass(self):
        self.scan()
        for name, data in [('empty.log', b'  \n'), ('bad.json', b'{"passed":'),
                           ('blank.json', b'{}'), ('scalar.json', b'null')]:
            with self.subTest(name=name):
                path = self.qa/name
                path.write_bytes(data)
                self.proof['O1']['receipts'] = {name:monitor.sha(path)}
                (self.out/'evidence.json').write_text(json.dumps(self.proof))
                report, _ = self.scan()
                self.assertIn('| O1 | 🟡',report)

    def test_reviewed_subcase_failure_outside_candidate_globs(self):
        path = self.qa/'custom-receipt.json'
        path.write_text(json.dumps({'results':[{'passed':False}]}))
        self.proof['O1']['receipts'] = {path.name:monitor.sha(path)}
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        report, _ = self.scan()
        self.assertIn('| O1 | 🟡',report)

    def assert_not_verified(self, name, data):
        path = self.qa/name
        path.write_text(data)
        self.proof['O1']['receipts'] = {name:monitor.sha(path)}
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        report, _ = self.scan()
        self.assertIn('| O1 | 🟡', report)
        self.assertIn(name, (self.out/'ALERTS.md').read_text())

    def test_empty_skipped_and_unfinished_result_sets(self):
        for rows in [[], [None], [{}], [{'name':'no result'}], [{'exit_code':None}], [{'exit_code':False}],
                     [{'exit_code':0,'unittest_skipped':1}], [{'status':'skipped'}],
                     [{'status':'running'}], [{'passed':None}]]:
            with self.subTest(rows=rows):
                self.assert_not_verified('review.json', json.dumps({'passed':True,'results':rows}))

    def test_nested_browser_runs_cannot_hide_failures(self):
        for case in [{'pageErrors':['exception']}, {'passed':False}, {'status':'FAILED'}]:
            with self.subTest(case=case):
                self.assert_not_verified('browser.json', json.dumps(
                    {'passed':True,'runs':[{'cases':[{'results':[case]}]}]}))

    def test_ambiguous_success_and_errors_cannot_clear_an_issue(self):
        for outcome in [{'passed':'false'}, {'passed':0}, {'errors':['timeout']},
                        {'status':'incomplete'}, {'status':' FAILED '}, {'unittest_cases':0}]:
            with self.subTest(outcome=outcome):
                self.assert_not_verified('nested.json',json.dumps(
                    {'passed': True, 'cases':[dict(exit_code=0, **outcome)]}))

    def test_metadata_or_start_only_log_cannot_prove_execution(self):
        for name, data in [('meta.json','{"name":"sample"}'), ('start.log','starting tests'),
                           ('trace.txt','starting tests'), ('partial.log','Ran 3 tests in 0.1s\n')]:
            with self.subTest(name=name):
                self.assert_not_verified(name, data)

    def test_unread_oversize_result_is_not_a_pass(self):
        self.assert_not_verified('large.log', 'FAILED (errors=1)\n' + 'x'*8_000_001)

    def test_pytest_failure_or_zero_tests_are_not_success(self):
        for text in ['FAILED sample.py::test_a - AssertionError\n',
                     '=== 1 failed, 1 passed in 0.1s ===', '=== 1 skipped in 0.1s ===',
                     'no tests ran in 0.01s']:
            with self.subTest(text=text):
                self.assert_not_verified('pytest.log',text)

    def test_invalid_unified_exit_code_does_not_clear_earlier_failure(self):
        path = self.qa/'results.json'
        self.scan()
        for code in (1, False, 0.0, 0):
            with self.subTest(code=repr(code)):
                path.write_text(json.dumps({'results':[{'name':'verify_sample','exit_code':code}]}))
                self.proof['O1']['receipts'][path.name] = monitor.sha(path)
                (self.out/'evidence.json').write_text(json.dumps(self.proof))
                report, _ = self.scan()
                self.assertIn('| O1 | ✅' if type(code) is int and code == 0 else '| O1 | 🟡',report)
                if code is False or type(code) is float:
                    self.assertIn('统一回执失败 verify_sample',report)

    def test_unified_receipt_loss_stays_visible_until_restored(self):
        path = self.qa/'results.json'
        data = json.dumps({'results':[{'name':'verify_sample','exit_code':0}]})
        path.write_text(data)
        self.scan()
        path.unlink()
        self.assertTrue(self.scan()[1])
        report, notices = self.scan()
        self.assertIn('统一回执已移除',report)
        self.assertFalse(notices)
        path.write_text('{"results":')
        self.assertIn('统一回执无法解析', (self.scan()[0]))
        path.write_text(data)
        report, _ = self.scan()
        self.assertNotIn('统一回执无法解析', report)
        self.assertNotIn('统一回执已移除', report)

    def test_unittest_zero_or_skipped_cases_do_not_prove_a_pass(self):
        for result in ['Ran 0 tests in 0.01s\n\nOK', 'Ran 2 tests in 0.01s\n\nOK (skipped=2)',
                       'Ran 1 test in 0.01s\n\nOK (expected failures=1)']:
            with self.subTest(result=result):
                self.assert_not_verified('sample.log', result)

    def test_failure_before_last_64kb_of_reviewed_log(self):
        self.assert_not_verified('combined.log', 'FAILED (failures=1)\n' + 'info\n'*14000 +
                                 'Ran 1 test in 0.01s\n\nOK\n')

    def test_reproduction_cannot_overrule_a_contradictory_pass(self):
        self.log.write_text('FAILED (failures=1)\n')
        self.proof['O1']['receipts'][self.log.name] = monitor.sha(self.log)
        self.proof['O1']['reproductions'] = dict(self.proof['O1']['receipts'])
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        report, _ = self.scan()
        self.assertIn('| O1 | 🟡',report)
        self.assertIn('verify_sample.log',(self.out/'ALERTS.md').read_text())

    def test_repeated_failure_in_same_file_notifies_once_per_digest(self):
        self.scan()
        self.log.write_text('FAILED (errors=1)\n')
        self.assertTrue(self.scan()[1])
        self.assertFalse(self.scan()[1])
        self.log.write_text('FAILED (errors=2)\n')
        self.assertTrue(self.scan()[1])

    def test_incomplete_verbose_unittest_log_is_not_a_pass(self):
        self.scan()
        self.log.write_text('test_one (cases.Suite) ... ok\ntest_two (cases.Suite) ... ')
        self.proof['O1']['receipts'][self.log.name] = monitor.sha(self.log)
        (self.out/'evidence.json').write_text(json.dumps(self.proof))
        report, notices = self.scan()
        self.assertIn('| O1 | 🟡',report)
        self.assertTrue(notices)

    def test_typescript_and_browser_runner_errors_are_reported(self):
        self.scan()
        group = self.qa/'monitor-browser'
        group.mkdir()
        (group/'typecheck.log').write_text('src/File.vue(187,44): error TS2339: details\n')
        (group/'browser.log').write_text('### Error\nError: ReferenceError\n')
        report, notices = self.scan()
        self.assertEqual(len(notices),2)
        self.assertIn('monitor-browser/browser.log',report)
        self.assertIn('monitor-browser/typecheck.log',report)


if __name__=='__main__':
    unittest.main()
