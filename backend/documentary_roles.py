"""Only resume a documentary role whose last run reached its archive commit."""

import hashlib
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


_TOKEN = re.compile(r'[0-9a-f]{32}\Z')


def _state_path(home, role):
    name = hashlib.sha256(role.encode('utf-8')).hexdigest() + '.json'
    return Path(home) / 'gentactix-documentary-role-state' / name


def _read(path):
    try:
        with path.open(encoding='utf-8') as file:
            data = json.load(file)
    except (FileNotFoundError, ValueError):
        return None
    if (not isinstance(data, dict) or type(data.get('committed')) is not bool
            or any(not isinstance(data.get(key), str) or not _TOKEN.fullmatch(data[key])
                   for key in ('generation', 'attempt'))):
        return None
    return data


def _sync_directory(path):
    if sys.platform.startswith('linux'):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _store(path, data):
    fd, staging = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            json.dump(data, file, separators=(',', ':'))
            file.flush()
            os.fsync(file.fileno())
        os.replace(staging, path)
        _sync_directory(path.parent)
    finally:
        Path(staging).unlink(missing_ok=True)


@dataclass(frozen=True)
class _RoleRun:
    path: Path
    generation: str
    attempt: str

    def confirm(self):
        pending = self._state(committed=False)
        if _read(self.path) == pending:
            _store(self.path, self._state(committed=True))

    def _state(self, *, committed):
        return {'generation': self.generation, 'attempt': self.attempt, 'committed': committed}


def begin(home, role):
    """Under the archive writer lock, persist pending *before* DSH sees the prompt.

    A failed/cancelled run can still be in the DSH transcript, even after restart.
    Pending or unknown state gets a new journal, not a resume of the last one.
    The original journal is left untouched and the archive still owns the dialogue.
    """
    path = _state_path(home, role)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _sync_directory(path.parent.parent)
    saved = _read(path)
    generation = saved['generation'] if saved and saved['committed'] else uuid4().hex
    run = _RoleRun(path, generation, uuid4().hex)
    _store(path, run._state(committed=False))
    return f'{role}-t{generation}', run
