"""The full-catalog QA rejects mismatches between native lookup and the reader."""

import copy
import unittest

from tools.qa.history_source_replay_audit import _compare_native_document


class SourceReplayDocumentAuditTests(unittest.TestCase):
    def test_document_comparison_covers_frozen_dates_and_citations(self):
        cite = {'id': 'stable-source', 'url': 'https://example.org/doc', 'locator': '第2页',
                'title': '文书'}
        dates = [{'kind': 'reported', 'bounds': ['1938-10-06', '1938-10-06'],
                  'scope': '记述范围', 'sources': [cite]}]
        event = {'archive_entry_id': 'doc-a', 'date_label': '2022-01-03 · 未载钟点',
                 'precision': '日', 'event': '原文', 'sources': [cite]}
        native = {k: event[k] for k in ('date_label', 'precision', 'event', 'sources')}
        native.update(id='doc-a', entry_number=2, document_reported_dates=dates,
                      document_reference_phases=[{'phase_id': 'read-only-ref'}])
        reader = {'replay': {'cursor': 1, 'event': event, 'document_reported_dates': dates},
                  'timeline': {'document_reference_phases': native['document_reference_phases']}}
        _compare_native_document(native, reader)
        for field, mutate in (
            ('date_label', lambda d: d.update(date_label='1938-10-06')),
            ('sources', lambda d: d['sources'][0].update(locator='第9页')),
            ('document_reported_dates', lambda d: d.pop('document_reported_dates')),
            ('document_reference_phases', lambda d: d.pop('document_reference_phases')),
        ):
            with self.subTest(field=field):
                wrong = copy.deepcopy(native)
                mutate(wrong)
                with self.assertRaisesRegex(AssertionError, field):
                    _compare_native_document(wrong, reader)


if __name__ == '__main__':
    unittest.main()
