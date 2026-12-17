"""The fixed reader shares only current expanded-archive work, not old results."""
from concurrent.futures import Future, ThreadPoolExecutor
import hashlib
from threading import Event
import unittest
from unittest.mock import patch

from backend import checkpoint_codec, session_store


class ExpandedArchiveOverlapTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id':'a'*12,'history_source_only':True,'turn_count':2,'war_state':{'text':'first'}}
        self.binding = 'registered-archive'

    def download(self, session=None, binding=None):
        session = self.source if session is None else session
        binding = self.binding if binding is None else binding
        return session_store.expanded_archive_download(session,binding,lambda: session['war_state']['text'])

    def test_overlap_shares_bytes_and_digest_and_later_request_rebuilds(self):
        entered, release, joined = Event(), Event(), Event()

        class ObservableFuture(Future):
            def result(self, timeout=None):
                joined.set()
                return super().result(timeout)

        def encode(document, _):
            entered.set()
            self.assertTrue(release.wait(5))
            return document.encode()

        with patch.object(session_store,'Future',ObservableFuture), \
                patch.object(checkpoint_codec,'encode_expanded_archive_download',side_effect=encode) as writer, \
                ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self.download)
            try:
                self.assertTrue(entered.wait(5))
                second = executor.submit(self.download,self.source.copy())
                self.assertTrue(joined.wait(5))
            finally:
                release.set()
            a,b = first.result(5),second.result(5)
            self.assertEqual(a,(b'first',hashlib.sha256(b'first').hexdigest()))
            self.assertIs(a,b)
            self.assertEqual(writer.call_count,1)
            self.assertEqual(self.download(),a)
            self.assertEqual(writer.call_count,2)

    def test_replacement_contents_and_other_registration_do_not_join_old_export(self):
        entered, release = Event(), Event()
        old_binding = self.binding

        def encode(document, _):
            if document=='first' and not entered.is_set():
                entered.set()
                self.assertTrue(release.wait(5))
            return document.encode()

        with patch.object(checkpoint_codec,'encode_expanded_archive_download',side_effect=encode) as writer, \
                ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self.download)
            try:
                self.assertTrue(entered.wait(5))
                replacement = {**self.source,'war_state':{'text':'replacement at same cursor'}}
                other = executor.submit(self.download,replacement,old_binding)
                self.assertEqual(other.result(4)[0],b'replacement at same cursor')
                other = executor.submit(self.download,self.source,'another-registration')
                self.assertEqual(other.result(4)[0],b'first')
                self.assertFalse(first.done())
            finally:
                release.set()
            self.assertEqual(first.result(5)[0],b'first')
            self.assertEqual(writer.call_count,3)

    def test_encoder_failure_is_not_cached(self):
        with patch.object(checkpoint_codec,'encode_expanded_archive_download',
                          side_effect=[OSError('fixture download failure'),b'ok']) as writer:
            with self.assertRaisesRegex(OSError,'fixture download failure'):
                self.download()
            self.assertEqual(self.download()[0],b'ok')
            self.assertEqual(writer.call_count,2)


if __name__=='__main__':
    unittest.main()
