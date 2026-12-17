"""Acceptance cases for archive figure, filing period and source agreement."""
import copy
import unittest


class ArchiveFigureProjectionAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from gentactix import historical_initial, history_replay

        battle = next(row['battle'] for row in historical_initial.catalog()
                      if row['profile_id'] == 'AJ07-wanjialing')
        cls.snapshot = history_replay.pin(battle, version='2.3.20')

    def check(self, corrupt=None, limit=4):
        from backend.main import _native_tool_dispatch
        from tools.qa.history_figure_projection_audit import verify_archive_figures

        def dispatch(session, args):
            result = _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})
            if corrupt is not None:
                corrupt(session, args, result)
            return result

        before = copy.deepcopy(self.snapshot)
        verdict = verify_archive_figures(self.snapshot, dispatch, limit=limit)
        self.assertEqual(self.snapshot, before)
        return verdict

    def test_checks_all_records_and_does_not_touch_snapshot(self):
        audit = self.check()
        self.assertEqual(audit['counts']['figures'], 12)
        self.assertEqual(audit['counts']['figure_pages'], 3)
        self.assertEqual(audit['counts']['linked_figures'], 10)
        self.assertEqual(audit['counts']['measurement_periods'], 4)
        self.assertEqual(audit['counts']['documents_with_figures'], 2)

    def test_wrong_values_locators_and_archives_are_rejected(self):
        for field, change, reason in (
            ('value', lambda row: row.update(value=None), '数值'),
            ('citation', lambda row: row['sources'][0].update(locator='未核出处'), '出处'),
            ('archive_entry_id', lambda row: row.update(archive_entry_id='other-document'), '文书'),
            ('measurement_period', lambda row: row.update(measurement_period={'period': {'label': '错误日期'}}), '统计期间'),
        ):
            def corrupt(_, args, receipt):
                if args['kind'] == 'figures' and not args.get('offset'):
                    change(receipt['figures'][0])

            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                self.check(corrupt)

    def test_partial_pagination_and_wrong_index_are_rejected(self):
        def drop(_, args, receipt):
            if args['kind'] == 'figures':
                receipt['next_args'] = None

        def wrong_version(_, args, receipt):
            if args['kind'] == 'figures':
                receipt['profile_version'] = '2.3.19'

        def wrong_id(_, args, receipt):
            if args['kind'] == 'documents':
                receipt['documents'][0]['id'] = 'wrong-document'

        for corrupt, reason in ((drop, '分页'), (wrong_version, '版本'), (wrong_id, '文书')):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.check(corrupt)

    def test_related_statistics_and_periods_must_stay_complete(self):
        def wrong_count(_, args, receipt):
            if args['kind'] == 'documents':
                for row in receipt['documents']:
                    if row['id'] == 'wjl-jacar-106-personnel-returns':
                        row['related_figure_count'] = len(row['related_figures']) - 1

        def truncated_list(_, args, receipt):
            if args['kind'] == 'documents':
                for row in receipt['documents']:
                    if row['id'] == 'wjl-jacar-106-personnel-returns':
                        row['related_figures'] = row['related_figures'][:2]

        def reordered_list(_, args, receipt):
            if args['kind'] == 'documents':
                for row in receipt['documents']:
                    if row['id'] == 'wjl-jacar-106-personnel-returns':
                        row['related_figures'] = list(reversed(row['related_figures']))

        def truncated_periods(_, args, receipt):
            if args['kind'] == 'documents':
                for row in receipt['documents']:
                    if row['id'] == 'wjl-guo-period-statistics':
                        row['measurement_periods'] = row['measurement_periods'][:2]

        for corrupt, reason in ((wrong_count, '关联数字'), (truncated_list, '关联数字'),
                                (reordered_list, '关联数字'), (truncated_periods, '统计期间')):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.check(corrupt)

    def test_one_document_page_keeps_all_linked_statistics_and_periods(self):
        audit = self.check(limit=1)
        self.assertEqual(audit['counts']['figure_pages'], 12)
        self.assertEqual(audit['counts']['document_pages'], 25)
        self.assertEqual(audit['counts']['linked_figures'], 10)
        self.assertEqual(audit['counts']['measurement_periods'], 4)
        self.assertEqual(audit['counts']['documents_with_figures'], 2)

    def test_in_memory_mutation_is_not_readonly(self):
        def corrupt(session, args, _):
            if args['kind'] == 'figures':
                session['war_state']['situation_report'] = 'unexpected edit'
        with self.assertRaisesRegex(ValueError, '改变.*会话'):
            self.check(corrupt)


if __name__ == '__main__':
    unittest.main()
