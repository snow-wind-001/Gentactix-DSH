"""Protect documentary QA from artificial provider-retry failures."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.qa.desktop_documentary_launch_reopen import verify
from tools.qa.live_documentary_desktop_reopen import (
    CONNECTION_TEST, FIRST_ENTRY_BOUNDARY, FIRST_ENTRY_QUESTION, cancelled_advance_body_proven,
    documentary_stage, model_call_totals, relay_denial, run,
)


class DocumentaryRelayTests(unittest.TestCase):
    def test_first_launch_relay_only_accepts_connection_or_the_selected_document(self):
        read_only = ' '.join((FIRST_ENTRY_QUESTION, FIRST_ENTRY_BOUNDARY, '发布对日最后一战声明', '受降总览'))
        self.assertEqual(documentary_stage(CONNECTION_TEST, True), 'connection')
        self.assertEqual(documentary_stage(read_only, True), 'first-documentary')
        for marker in (FIRST_ENTRY_QUESTION, FIRST_ENTRY_BOUNDARY, '发布对日最后一战声明', '受降总览'):
            self.assertIsNone(documentary_stage(read_only.replace(marker, ''), True))
        self.assertIsNone(documentary_stage(read_only, False))

    def test_first_launch_rejects_a_seeded_archive_before_connecting(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, 'starts from the empty library'):
                run(root/'output', None, root/'0123456789ab.json', first_launch=True)
            self.assertFalse((root/'output').exists())

    def test_cancel_advance_relay_requires_the_public_document_and_read_only_prompt(self):
        read_only = ' '.join((FIRST_ENTRY_QUESTION, FIRST_ENTRY_BOUNDARY, '终战诏书', '受降总览'))
        self.assertEqual(documentary_stage(read_only, False, True), 'advance')
        for marker in (FIRST_ENTRY_QUESTION, FIRST_ENTRY_BOUNDARY, '终战诏书', '受降总览'):
            self.assertIsNone(documentary_stage(read_only.replace(marker, ''), False, True))
        self.assertIsNone(documentary_stage(CONNECTION_TEST, False, True))

    def test_cancel_advance_requires_a_seeded_archive(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)/'output'
            with self.assertRaisesRegex(ValueError, 'requires only --archive'):
                run(out, None, None, first_launch=True, advance_cancel=True)
            self.assertFalse(out.exists())

    def test_lost_cancel_reply_requires_advance_probe(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)/'output'
            with self.assertRaisesRegex(ValueError, 'requires --cancel-advance'):
                run(out,None,None,drop_cancel_ack=True)
            self.assertFalse(out.exists())

    def test_cancelled_body_allows_completed_retrieval_before_the_cut(self):
        retrieval=dict(stage='advance',finish='tool_calls',doneSeen=True,bodySeen=False)
        cut=dict(stage='advance',bodySeen=True,doneSeen=False,cutAfterBody=True)
        observed=dict(interruptedCalls=[retrieval,cut],interruptionReleased=True,blockedAfterInterruption=0)
        self.assertTrue(cancelled_advance_body_proven(observed))
        self.assertTrue(cancelled_advance_body_proven({**observed,'interruptedCalls':[cut]}))
        for invalid in ({'interruptedCalls':[cut,cut]}, {'interruptedCalls':[cut,retrieval]},
                        {'interruptedCalls':[retrieval,{**cut,'doneSeen':True}]},
                        {'interruptedCalls':[retrieval,{**cut,'relayError':'TimeoutError'}]},
                        {'blockedAfterInterruption':1}):
            with self.subTest(invalid=invalid):
                self.assertFalse(cancelled_advance_body_proven({**observed,**invalid}))

    def test_focus_check_requires_first_launch_before_connecting(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)/'output'
            with self.assertRaisesRegex(ValueError, 'requires --first-launch'):
                run(out, None, None, check_first_focus=True)
            self.assertFalse(out.exists())

    def test_tool_continuations_do_not_use_a_second_step_budget(self):
        for turns in (0, 1, 4, 7):
            with self.subTest(turns=turns):
                self.assertIsNone(relay_denial(False,[{'finish':'tool_calls'}]*turns))

    def test_no_concurrent_or_post_completion_retry_is_forwarded(self):
        for prior in ({}, {'finish':'stop'}, {'finish':'length'}):
            with self.subTest(prior=prior):
                self.assertEqual(relay_denial(False,[prior]),'postFinishDenied')

    def test_cold_recovery_never_forwards_model_calls(self):
        for prior in ([],[{'finish':'tool_calls'}],[{'finish':'stop'}]):
            with self.subTest(prior=prior):
                self.assertEqual(relay_denial(True,prior),'coldDenied')

    def test_call_totals_include_the_forwarded_cut_but_not_blocked_retries(self):
        self.assertEqual(model_call_totals({'calls':[{}]*4}), {'upstreamCalls':4})
        self.assertEqual(model_call_totals({'calls':[{}]*4,'interruptedCalls':[{}]*2,'blockedAfterInterruption':5}),
                         {'upstreamCalls':6,'upstreamInterruptedAttemptCalls':2,'upstreamAfterExplicitRetryCalls':4})

    def test_bundle_cannot_silently_run_the_source_fixture_backend(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, 'one packaged desktop'):
                verify(root / 'output', None, annotations=True, bundled=root / 'desktop')
            self.assertFalse((root / 'output').exists())

    def test_live_bundle_requires_the_frozen_backend_and_app_asar(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            desktop = root / 'gentactix-dsh'
            desktop.touch()
            (root / 'resources').mkdir()
            with self.assertRaisesRegex(ValueError, 'with a frozen backend'):
                verify(root / 'output', None, annotations=True, bundled=desktop, live={'model': 'fixture'})
            self.assertFalse((root / 'output').exists())

    def test_installed_live_target_cannot_be_combined_with_source_or_bundle(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for frontend, bundle in ((root / 'dist', None), (None, root / 'bundle')):
                with self.subTest(frontend=frontend, bundle=bundle):
                    with self.assertRaisesRegex(ValueError, 'one packaged desktop'):
                        verify(root / 'output', frontend, annotations=True, live={'model':'fixture'},
                               bundled=bundle, appimage_launcher=root / 'launch.sh')
                    self.assertFalse((root / 'output').exists())

    def test_installed_live_target_requires_an_executable_launcher(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            launcher = root / 'launch.sh'
            launcher.touch(mode=0o600)
            with self.assertRaisesRegex(ValueError, 'executable launcher'):
                verify(root / 'output', None, annotations=True, live={'model':'fixture'}, appimage_launcher=launcher)
            self.assertFalse((root / 'output').exists())

    def test_non_checkpoint_file_fails_before_connecting_to_cc_switch(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            exported = root / 'download.json'
            exported.write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '12-character session ID'):
                run(root / 'output', None, exported)
            self.assertFalse((root / 'output').exists())

if __name__=='__main__':
    unittest.main()
