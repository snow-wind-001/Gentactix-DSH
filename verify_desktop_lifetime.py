"""Validate the opt-in desktop ownership pipe without stopping the test process."""
import os
from pathlib import Path
import signal
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import desktop_lifetime
from tools.qa.desktop_exit_lifecycle import alive, process_stat


class DesktopLifetimeTests(unittest.TestCase):
    def test_standalone_api_does_not_watch_stdin(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(os, 'fstat') as inspect:
            desktop_lifetime.watch_desktop_lifetime()
        inspect.assert_not_called()

    def test_managed_process_accepts_pipe_or_socket_but_not_ordinary_input(self):
        with patch.dict(os.environ, GENTACTIX_DESKTOP_LIFELINE='stdin'):
            for kind in (stat.S_IFIFO, stat.S_IFSOCK):
                with self.subTest(kind=kind), \
                     patch.object(os, 'fstat', return_value=SimpleNamespace(st_mode=kind)), \
                     patch.object(desktop_lifetime.threading, 'Thread') as thread:
                    desktop_lifetime.watch_desktop_lifetime()
                    self.assertTrue(thread.call_args.kwargs['daemon'])
                    thread.return_value.start.assert_called_once()
            for kind in (stat.S_IFCHR, stat.S_IFREG):
                with self.subTest(kind=kind), \
                     patch.object(os, 'fstat', return_value=SimpleNamespace(st_mode=kind)):
                    with self.assertRaisesRegex(RuntimeError, 'launcher pipe'):
                        desktop_lifetime.watch_desktop_lifetime()

    def test_eof_closes_the_managed_api(self):
        with patch.object(os, 'read', side_effect=[b'ignored', b'']) as read, \
             patch.object(os, 'kill') as finish:
            desktop_lifetime._wait_for_launcher()
            self.assertEqual(read.call_count, 2)
            finish.assert_called_once_with(os.getpid(), signal.SIGTERM)

    def test_broken_pipe_also_closes_the_managed_api(self):
        with patch.object(os, 'read', side_effect=ConnectionResetError), patch.object(os, 'kill') as finish:
            desktop_lifetime._wait_for_launcher()
            finish.assert_called_once_with(os.getpid(), signal.SIGTERM)


class DesktopExitProbeTests(unittest.TestCase):
    def test_process_disappearing_before_or_during_procfs_read_is_terminal(self):
        for failure in (FileNotFoundError, ProcessLookupError):
            with self.subTest(failure=failure), patch.object(Path, 'read_text', side_effect=failure):
                self.assertIsNone(process_stat(12345))
                self.assertFalse(alive(12345,'456'))

    def test_probe_does_not_treat_a_permission_error_as_process_exit(self):
        with patch.object(Path, 'read_text', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                process_stat(12345)


if __name__ == '__main__':
    unittest.main()
