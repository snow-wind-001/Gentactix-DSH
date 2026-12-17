import copy
import unittest
from unittest.mock import patch

from backend import checkpoint_codec, session_store


class ReaderMemoryTests(unittest.TestCase):
    @staticmethod
    def fixture():
        pinned = {'pack': {'a': [1, -0.0], 'b': '史料'},
                  'initial': {'version': 'fixed', 'definition': {'label': '封存'}}}

        def world(cursor):
            return {'history_replay': {'source_snapshot': copy.deepcopy(pinned['pack']), 'cursor': cursor},
                    'historical_initial': copy.deepcopy(pinned['initial']), 'note': [cursor]}

        return {'history_source_only': True, 'source_replay_snapshot': pinned,
                'trajectory': [{'before': None, 'after': world(0)},
                               {'before': world(0), 'after': world(1)}],
                'war_state': world(1), 'last_war_state': world(0)}

    def test_compaction_preserves_wire_and_shares_only_pinned_sources(self):
        session = self.fixture()
        original = checkpoint_codec._wire(session)
        session_store.share_reader_sources(session)
        session_store.share_reader_sources(session)
        self.assertEqual(checkpoint_codec._wire(session), original)
        other = self.fixture()
        session_store.share_reader_sources(other)
        pinned = session['source_replay_snapshot']
        self.assertIsNot(pinned['pack'], other['source_replay_snapshot']['pack'])
        self.assertIsNot(pinned['initial'], other['source_replay_snapshot']['initial'])
        frames = [session['war_state'], session['last_war_state'], session['trajectory'][0]['after'],
                  session['trajectory'][1]['before'], session['trajectory'][1]['after']]
        for frame in frames:
            self.assertIs(frame['history_replay']['source_snapshot'], pinned['pack'])
            self.assertIs(frame['historical_initial'], pinned['initial'])
        self.assertEqual(len({id(frame) for frame in frames}), len(frames))
        frames[0]['note'].append(20)
        self.assertEqual(frames[-1]['note'], [1])

    def test_order_type_and_signed_zero_variants_are_not_coalesced(self):
        alternatives = ({'b': '史料', 'a': [1, -0.0]}, {'a': [1.0, -0.0], 'b': '史料'},
                        {'a': [True, -0.0], 'b': '史料'}, {'a': [1, 0.0], 'b': '史料'})
        for alternate in alternatives:
            with self.subTest(wire=checkpoint_codec._wire(alternate)):
                session = self.fixture()
                replay = session['war_state']['history_replay']
                self.assertEqual(replay['source_snapshot'], alternate)
                replay['source_snapshot'] = alternate
                original = checkpoint_codec._wire(session)
                session_store.share_reader_sources(session)
                self.assertIs(replay['source_snapshot'], alternate)
                self.assertEqual(checkpoint_codec._wire(session), original)

    def test_new_commit_leaves_borrowed_prior_rows_untouched(self):
        session = self.fixture()
        prior = session['trajectory'][0]['after']
        original_pack = prior['history_replay']['source_snapshot']
        prior_wire = checkpoint_codec._wire(prior)
        session_store.share_reader_sources(session, latest_only=True)
        self.assertIs(prior['history_replay']['source_snapshot'], original_pack)
        self.assertEqual(checkpoint_codec._wire(prior), prior_wire)
        self.assertIs(session['trajectory'][1]['after']['history_replay']['source_snapshot'],
                      session['source_replay_snapshot']['pack'])

    def test_shared_signature_streams_both_blocks_with_canonical_order(self):
        session = self.fixture()
        session_store.share_reader_sources(session)
        pinned = session['source_replay_snapshot']
        pinned['pack']['text'] = '公开文书' * 8000
        pinned['initial']['text'] = '登记' * 12000
        # This equal-looking copy is not the same JSON and cannot use the block.
        alternate = {**pinned['pack'], 'a': [True, 0.0]}
        session['trajectory'][0]['after']['history_replay']['source_snapshot'] = alternate
        expected = checkpoint_codec._sha(checkpoint_codec._wire(session))
        with patch.object(checkpoint_codec, '_sha', side_effect=AssertionError('Expected streamed substitutions')):
            self.assertEqual(checkpoint_codec.capture_reading_signature(session), expected)
        self.assertEqual(checkpoint_codec.capture_reading_wire(session)[0], checkpoint_codec._wire(session))

    def test_signature_fallback_and_finite_checks_remain_strict(self):
        session = self.fixture()
        session_store.share_reader_sources(session)
        pinned = session['source_replay_snapshot']
        pinned['pack']['text'] = '公开史料' * 8000
        session['fixture_note'] = '__gentactix_frozen_source_pack__'
        wire = checkpoint_codec._wire(session)
        self.assertEqual(checkpoint_codec.capture_reading_wire(session), (wire, None))
        self.assertEqual(checkpoint_codec.capture_reading_signature(session), checkpoint_codec._sha(wire))
        del session['fixture_note']
        for location in (session, pinned['pack']):
            with self.subTest(shared_block=location is pinned['pack']):
                location['invalid'] = float('inf')
                with self.assertRaises(ValueError):
                    checkpoint_codec.capture_reading_signature(session)
                del location['invalid']

    def test_editable_session_is_unchanged_and_no_initial_is_supported(self):
        session = self.fixture()
        session['history_source_only'] = False
        frame = session['war_state']['history_replay']
        old_pack = frame['source_snapshot']
        session_store.share_reader_sources(session)
        self.assertIs(frame['source_snapshot'], old_pack)
        session['history_source_only'] = True
        session['source_replay_snapshot']['initial'] = None
        for world in (session['war_state'], session['last_war_state'], session['trajectory'][0]['after'],
                      session['trajectory'][1]['before'], session['trajectory'][1]['after']):
            del world['historical_initial']
        original = checkpoint_codec._wire(session)
        session_store.share_reader_sources(session)
        self.assertIs(frame['source_snapshot'], session['source_replay_snapshot']['pack'])
        self.assertEqual(checkpoint_codec._wire(session), original)


if __name__ == '__main__':
    unittest.main()
