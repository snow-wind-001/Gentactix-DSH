"""Isolated development-only gate for the fixed-reader browser cancellation check."""
import os
import re
from threading import Event, Lock
from typing import Literal

from fastapi import HTTPException
from backend import main, session_store


if not os.environ.get('GENTACTIX_SESSION_DIR') or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0':
    raise RuntimeError('Use an isolated session directory and disable the native runtime')

app = main.app
_commit = session_store.commit_source_reading
_gate_lock = Lock()
_holds = {}


@app.post('/__qa/archive-hold/{session_id}')
def hold(session_id: str, phase: Literal['checkpoint', 'publish', 'replace'] = 'checkpoint', before_launch: bool = False):
    current = main._SESSIONS.get(session_id)
    if not (current and current.get('history_source_only')) and not (
            current is None and before_launch and phase == 'publish' and re.fullmatch(r'[a-f0-9]{12}',session_id)):
        raise HTTPException(404, 'fixed archive required')
    with _gate_lock:
        _holds[session_id] = (Event(), Event(), phase)  # release, reached, point
    return {'held': True}


@app.get('/__qa/archive-hold/{session_id}')
def hold_status(session_id: str):
    with _gate_lock:
        gate = _holds.get(session_id)
        return {'held': gate is not None, 'reached': bool(gate and gate[1].is_set())}


@app.delete('/__qa/archive-hold/{session_id}')
def release(session_id: str):
    with _gate_lock:
        gate = _holds.pop(session_id, None)
    if gate:
        gate[0].set()
    return {'released': gate is not None}


def _checkpoint(candidate, **kwargs):
    with _gate_lock:
        gate = _holds.get(candidate['id'])

    def wait_for_release():
        gate[1].set()
        if not gate[0].wait(30):
            raise OSError('QA checkpoint hold timed out')
    if gate:
        if gate[2] == 'checkpoint':
            wait_for_release()
        else:
            publish = kwargs.get('publish')

            def hold_publish(action):
                if gate[2] == 'replace' and publish is not None:
                    def deferred_replace():
                        wait_for_release()  # Inside the cancellation/publication gate.
                        action()
                    publish(deferred_replace)
                    return
                wait_for_release()  # fsync has completed, the named checkpoint is still old.
                if publish is None:
                    action()
                else:
                    publish(action)
            kwargs['publish'] = hold_publish
    return _commit(candidate, **kwargs)


session_store.commit_source_reading = _checkpoint
