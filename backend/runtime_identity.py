"""Expose loaded source identity so a healthy old process cannot pass deployment QA."""
from datetime import datetime, timezone
import hashlib
import os
import re
import stat
from pathlib import Path
from threading import Lock
from time import time_ns

ROOT = Path(__file__).resolve().parent.parent
_SOURCE_FOLDERS = ('backend', 'gentactix', 'plugins')
_SOURCE_SUFFIXES = ('.py', '.json', '.yml', '.mjs')
_FRESH_STAT_NS = 2_000_000_000
_LOCK = Lock()
_cache = None


def _scan_error(error):
    raise error


def _source_manifest(root):
    entries = []
    for folder in _SOURCE_FOLDERS:
        directory = root / folder
        try:
            if not stat.S_ISDIR(directory.stat().st_mode):
                continue
        except FileNotFoundError:
            continue  # Some packaged builds omit one of these trees.
        for parent, _, names in os.walk(directory, onerror=_scan_error, followlinks=False):
            for name in names:
                if not name.endswith(_SOURCE_SUFFIXES) or name in _SOURCE_SUFFIXES:
                    continue
                path = Path(parent) / name
                info = path.stat()
                if stat.S_ISREG(info.st_mode):
                    entries.append((path.relative_to(root), (info.st_dev, info.st_ino, info.st_mode,
                                    info.st_size, info.st_mtime_ns, info.st_ctime_ns)))
    return tuple(sorted(entries))


def source_revision():
    global _cache
    root = ROOT
    # Cheap stat scans catch adds, removals and replacements without re-reading
    # every source file. Keep the existing content digest, including its order.
    with _LOCK:
        for _ in range(2):
            try:
                scan_started = time_ns()
                manifest = _source_manifest(root)
                if _cache is not None and _cache[:2] == (root, manifest):
                    return _cache[2]
                digest = hashlib.sha256()
                for path, _ in manifest:
                    digest.update(str(path).encode())
                    digest.update((root / path).read_bytes())
                if _source_manifest(root) != manifest:
                    continue
            except FileNotFoundError:
                continue  # A file can disappear between directory scan and stat/read.
            revision = digest.hexdigest()[:16]
            # Some filesystems give rapid same-size edits identical stat values.
            # Don't cache a digest computed near a file's last recorded write.
            fresh = any(max(info[-2:]) >= scan_started - _FRESH_STAT_NS for _, info in manifest)
            _cache = None if fresh else (root, manifest, revision)
            return revision
    raise OSError('Source paths changed or were unreadable during version verification')


def _available_revision():
    try:
        return source_revision()
    except OSError:
        return None


LOADED_REVISION = _available_revision()
STARTED_AT = datetime.now(timezone.utc).isoformat()
LAUNCH_ID = os.environ.get('GENTACTIX_BACKEND_LAUNCH_ID', '')


def status():
    disk = _available_revision()
    state = 'unavailable' if disk is None or LOADED_REVISION is None else (
        'changed' if disk != LOADED_REVISION else 'current')
    # Existing deployment gates use this boolean to refuse unverified builds.
    # The UI uses revision_status to distinguish unknown from a confirmed update.
    return {'loaded_revision': LOADED_REVISION, 'disk_revision': disk,
            'restart_required': state != 'current', 'revision_status': state,
            'pid': os.getpid(), 'started_at': STARTED_AT,
            **({'launch_id':LAUNCH_ID} if re.fullmatch(r'[0-9a-f]{32}', LAUNCH_ID) else {})}
