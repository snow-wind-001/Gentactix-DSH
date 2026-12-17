"""A small filesystem for native export QA without filling the host disk."""
import atexit
import ctypes
import os
from pathlib import Path


class PrivateExportVolume:
    _flags = 2 | 4 | 8  # nosuid, nodev, noexec

    def __init__(self, folder, limit_mib=64):
        self.folder = Path(folder)
        self.mounted = False
        ids = []
        for kind in ('uid', 'gid'):
            mapping = Path(f'/proc/self/{kind}_map').read_text().split()
            if len(mapping) != 3 or mapping[0] != '0' or mapping[2] != '1' or int(mapping[1]) == 0:
                raise RuntimeError('Start this probe in an isolated namespace mapped from a regular user')
            ids.append(int(mapping[1]))
        if os.geteuid() != 0 or not self.folder.is_dir() or any(self.folder.iterdir()) or os.path.ismount(self.folder):
            raise RuntimeError('The probe must mount its own empty profile directory inside the test namespace')
        self.uid, self.gid = ids
        self._libc = ctypes.CDLL(None, use_errno=True)
        self._libc.mount.argtypes = [ctypes.c_char_p]*3 + [ctypes.c_ulong, ctypes.c_char_p]
        self._libc.umount.argtypes = [ctypes.c_char_p]
        self._set_size(limit_mib, initial=True)
        self.mounted = True
        atexit.register(self.close)

    def _set_size(self, size, *, initial=False):
        options = f'size={size}M' + (',mode=0700' if initial else '')
        status = self._libc.mount(b'qa-archive-volume' if initial else None,
                                  os.fsencode(self.folder), b'tmpfs' if initial else None,
                                  self._flags | (0 if initial else 32), options.encode('ascii'))
        if status:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))

    def expand(self):
        if not self.mounted:
            raise RuntimeError('The test volume is no longer mounted')
        self._set_size(64)

    def constrain(self):
        if not self.mounted:
            raise RuntimeError('The test volume is no longer mounted')
        self._set_size(12)

    def desktop_prefix(self):
        # Keep the real desktop non-root. Chromium still starts its sandbox.
        return ['unshare', '--user', f'--map-user={self.uid}', f'--map-group={self.gid}']

    def close(self):
        if not self.mounted:
            return
        if self._libc.umount(os.fsencode(self.folder)):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        self.mounted = False
