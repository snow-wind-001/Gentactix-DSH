"""Regression coverage for an independent sealed document-date audit."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from gentactix import historical_initial, history_replay
from tools.qa import history_document_date_audit as audit


class DocumentDateAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        battle = next(row['battle'] for row in historical_initial.catalog() if row['profile_id'] == 'AJ06-wuhan')
        cls.old, cls.new = (history_replay.pin(battle, version=v) for v in ('1.6.21', '1.6.22'))
        cls.document = 'wh-huangchuan-telegram-sep22-facsimile'

    def test_source_additions_are_checked_in_their_own_edition(self):
        old, new = (audit.verify_archive(archive) for archive in (self.old, self.new))
        self.assertEqual(new['date_records_checked'] - old['date_records_checked'], 4)
        self.assertEqual(new['unknown_date_records'] - old['unknown_date_records'], 1)
        self.assertEqual(new['documents_checked'] - old['documents_checked'], 2)

    def test_two_readers_agreeing_on_a_missing_row_still_fails(self):
        preview, find = history_replay.preview_pinned, history_replay.document_observation

        def drop(row):
            if (row.get('archive_entry_id') or row.get('id')) == self.document:
                row.pop('document_reported_dates', None)

        def preview_drop(archive, cursor):
            result = preview(archive, cursor)
            row = result['replay']
            if row['event'].get('archive_entry_id') == self.document:
                row.pop('document_reported_dates')
            return result

        def find_drop(world, args):
            result = find(world, args)
            for row in result['documents']:
                drop(row)
            return result

        with (patch.object(history_replay, 'preview_pinned', side_effect=preview_drop),
              patch.object(history_replay, 'document_observation', side_effect=find_drop)):
            with self.assertRaisesRegex(ValueError, '文书预览.*所述日期'):
                audit.verify_archive(self.new)

    def test_filing_date_search_must_not_borrow_reported_date_matches(self):
        find = history_replay.document_observation

        def swap(world, args):
            if args.get('query') == '1938-09-16' and args.get('date_role') == 'entry':
                swapped = find(world, {**args, 'date_role': 'reported'})
                return {**swapped, 'date_role': 'entry'}
            return find(world, args)

        with patch.object(history_replay, 'document_observation', side_effect=swap):
            with self.assertRaisesRegex(ValueError, '1938-09-16.*entry'):
                audit.verify_archive(self.new)

    def test_old_projection_must_not_gain_future_date_annotations(self):
        preview = history_replay.preview_pinned
        cursor = next(n for n, row in enumerate(self.new['pack']['events'])
                      if row.get('archive_entry_id') == self.document)
        newer_dates = preview(self.new, cursor)['replay']['document_reported_dates']

        def leak(archive, cursor):
            result = preview(archive, cursor)
            if result['replay']['event'].get('archive_entry_id') == 'wh-huangchuan-telegram-sep22':
                result['replay']['document_reported_dates'] = deepcopy(newer_dates)
            return result

        with patch.object(history_replay, 'preview_pinned', side_effect=leak):
            with self.assertRaisesRegex(ValueError, '文书预览.*所述日期'):
                audit.verify_archive(self.old)

    def test_probe_days_cover_singletons_interval_edges_and_interior(self):
        days = audit.probe_days({'1920-02-29', '1938-09', '1997'},
                                [('1938-02-27', '1938-03-06'), ('1938-04-14', '1938-04-14')])
        self.assertTrue({'1920-02-29', '1938-02-26', '1938-02-27', '1938-03-02',
                         '1938-03-06', '1938-03-07', '1938-04-14'} <= set(days))
        self.assertEqual(days, sorted(set(days)))
        self.assertNotIn('1938-09-01', days)
        self.assertNotIn('1997-01-01', days)


if __name__ == '__main__':
    unittest.main()
