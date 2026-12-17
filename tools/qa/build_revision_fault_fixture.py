"""Isolated live HTTP fixture for version-check degradation. Never package it."""
import os
from pathlib import Path
from threading import Lock
from typing import Literal


_session_dir = Path(os.environ.get('GENTACTIX_SESSION_DIR', '')).resolve()
if (not _session_dir.parent.name.startswith('gtx-build-health-')
        or _session_dir.name != 'sessions'
        or os.environ.get('GENTACTIX_NATIVE_RUNTIME') != '0'):
    raise RuntimeError('Use a gtx-build-health-* temporary directory and disable native runtime')

from backend import main, runtime_identity


app = main.app
_sources = _session_dir.parent / 'fixture-source'
_probe = _sources / 'backend' / 'probe.py'
_lock = Lock()
_current = b'fixture source v1\n'
_probe.parent.mkdir(parents=True, exist_ok=True)
_probe.unlink(missing_ok=True)
_probe.write_bytes(_current)
runtime_identity.ROOT = _sources
runtime_identity.LOADED_REVISION = runtime_identity.source_revision()


@app.post('/__qa/build-revision/{mode}')
def set_revision(mode: Literal['current', 'changed', 'unavailable']):
    with _lock:
        _probe.unlink(missing_ok=True)
        if mode == 'unavailable':
            _probe.symlink_to(_probe.with_name('absent.py'))
        else:
            content = _current if mode == 'current' else b'fixture source v2\n'
            _probe.write_bytes(content)
    return {'mode': mode}
