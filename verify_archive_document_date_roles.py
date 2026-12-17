"""Validate strict document date searches on native read-only dispatch."""
import copy
import unittest

from backend.main import _native_tool_dispatch
from gentactix import history_replay as replay


BATTLE = '抗日战争-全面反攻与受降总览-1945.08至1945.09'
SECTION = 'taiwan_reception_designation_and_report'
PHOTO = 'taipei-surrender-ceremony-1025'
REPORT = 'chenyi-ceremony-report-1026'


def session_for(battle=BATTLE, version='1.6.10'):
    return {'product_mode': 'analysis', 'simulation_mode': 'replay',
            'war_state': replay.frame_pinned(replay.pin(battle, version=version), 0)}


def query(session, **args):
    return _native_tool_dispatch({'session': session},
                                 {'tool': 'retrieve_history', 'args': {'kind': 'documents', **args}})


class ArchiveDocumentDateRoleTests(unittest.TestCase):
    def test_document_issue_day_and_day_described_find_different_records(self):
        session = session_for()
        saved = copy.deepcopy(session)
        initial = {'query': '1945-10-25', 'phase_id': SECTION}
        broad = query(session, **initial)
        self.assertEqual([r['id'] for r in broad['documents']], [PHOTO, REPORT])
        self.assertEqual(broad['view_version'], replay._digest({
            'dataset_hash': broad['dataset_hash'], 'query': initial['query'], 'limit': 4,
            'phase_id': SECTION, 'search_version': 'reported-date-range-1'}))
        for date_role, identity, match_key, non_match in (
            ('entry', PHOTO, 'entry_date_match', 'reported_date_match'),
            ('reported', REPORT, 'reported_date_match', 'entry_date_match'),
        ):
            with self.subTest(date_role=date_role):
                hits = query(session, **initial, date_role=date_role)
                self.assertTrue(hits['ok'] and hits['readonly'], hits)
                self.assertEqual(hits['date_role'], date_role)
                self.assertNotEqual(hits['view_version'], broad['view_version'])
                hit, = hits['documents']
                self.assertEqual(hit['id'], identity)
                self.assertTrue(hit[match_key])
                self.assertNotIn(non_match, hit)
        self.assertEqual(query(session, query='1945-10-26', date_role='reported')['documents'], [])
        self.assertEqual(query(session, query='1945-12-01', date_role='entry')['documents'], [])
        self.assertEqual(session, saved)

    def test_page_token_cannot_mix_date_roles_versions_phases_or_queries(self):
        session = session_for()
        first = query(session, query='１９４５－０９－０３', date_role='entry', limit=1)
        self.assertTrue(first['ok'], first)
        self.assertEqual(first['total'], 2)
        continuation = first['next_args']
        self.assertEqual(continuation['date_role'], 'entry')
        second = query(session, **continuation)
        self.assertTrue(second['ok'], second)
        self.assertIsNone(second['next_args'])
        self.assertEqual([first['documents'][0]['id'], second['documents'][0]['id']],
                         ['reception-arrangements-dispatch-0903', 'taiwan-penghu-designation-0903'])
        for args in ({**continuation, 'date_role': 'reported'},
                     {**continuation, 'phase_id': SECTION},
                     {**continuation, 'query': '1945-10-25'},
                     {key: value for key, value in continuation.items() if key != 'date_role'}):
            with self.subTest(args=args):
                rejected = query(session, **args)
                self.assertFalse(rejected['ok'])
                self.assertIn('检索条件已变化', rejected['error'])
        older = session_for(version='1.6.9')
        self.assertFalse(query(older, **continuation)['ok'])
        self.assertEqual(query(older, query='1945-10-25', date_role='reported')['documents'], [])

    def test_invalid_date_roles_never_fall_back_to_live_or_broad_history(self):
        archive = session_for()
        for extra in ({'date_role': 'entry'}, {'query': '1945-02-30', 'date_role': 'entry'},
                      {'query': '1945-10-25', 'date_role': 'nope'},
                      {'query': '1945-10-25', 'date_role': None},
                      {'query': '1945-10-25', 'date_role': 'entry', 'kind': 'events'},
                      {'query': '1945-10-25', 'date_role': 'entry', 'kind': 'figures'},
                      {'query': '1945-10-25', 'date_role': 'entry', 'kind': None}):
            with self.subTest(extra=extra):
                response = query(archive, **extra)
                self.assertFalse(response['ok'], response)
                self.assertTrue(response['readonly'])
                self.assertIn('日期口径', response['error'])
        other_mode = {**archive, 'product_mode': 'historical', 'simulation_mode': 'open'}
        self.assertFalse(query(other_mode, query='1945-10-25', date_role='entry')['ok'])

    def test_a_planned_date_remains_a_plan_in_the_result(self):
        archive = session_for('抗日战争-武汉会战-1938.06至1938.10', '1.6.18')
        response = query(archive, query='1938-10-25', date_role='reported', limit=8)
        self.assertTrue(response['ok'], response)
        planned, = [d for d in response['documents'] if d['id'] == 'wh-hankou-civil-report-oct25']
        self.assertEqual(planned['reported_date_match_kinds'], ['planned'])
        self.assertTrue(planned['document_reported_dates'][0]['sources'])


if __name__ == '__main__':
    unittest.main()
