"""Stop the Electron-owned API when its private launcher pipe closes."""
import logging
import os
import signal
import stat
import threading

_LOG = logging.getLogger('uvicorn.error')


def _wait_for_launcher():
    try:
        while os.read(0, 4096):
            pass
    except OSError:
        pass  # A broken pipe, like EOF, no longer has a desktop owner.
    _LOG.info('Desktop launcher disconnected, shutting down local API')
    os.kill(os.getpid(), signal.SIGTERM)


def watch_desktop_lifetime():
    if os.environ.get('GENTACTIX_DESKTOP_LIFELINE') != 'stdin':
        return
    mode = os.fstat(0).st_mode
    # Node can use a socket pair in place of a POSIX pipe. Never read from
    # a terminal or ordinary stdin when a managed launch is misconfigured.
    if not (stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)):
        raise RuntimeError('Managed desktop backend requires a launcher pipe on stdin')
    threading.Thread(name='desktop-lifeline', target=_wait_for_launcher, daemon=True).start()
