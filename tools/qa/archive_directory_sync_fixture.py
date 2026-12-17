"""Isolated QA app that can fail the directory sync of one fixed checkpoint."""
import os
from threading import Event

from backend import main, session_store


if not os.environ.get('GENTACTIX_SESSION_DIR') or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
    raise RuntimeError('Use a private session directory and disable the native runtime')

app = main.app
pending_failure = Event()
sync_directory = session_store._sync_archive_directory


@app.post('/__qa/archive-directory-sync-failure')
def arm():
    pending_failure.set()
    return {'armed':True}


def fail_once(directory):
    if pending_failure.is_set():
        pending_failure.clear()
        raise OSError('isolated QA directory sync failure')
    return sync_directory(directory)


session_store._sync_archive_directory = fail_once
