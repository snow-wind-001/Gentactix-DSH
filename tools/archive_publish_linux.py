"""Publish a completed desktop export under a new name on Linux."""
import ctypes
import errno
import json
import os
import re
import stat
import sys
from contextlib import ExitStack


_STAGE = re.compile(r'\.gentactix-export-[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\.tmp\Z')
_RENAME_NOREPLACE = 1


def publish(pending, destination):
    # The desktop passes one of its two same-volume staging layouts. There
    # is no overwrite mode and the operation is not exposed over IPC or HTTP.
    if (pending == destination or not all(os.path.isabs(name) and os.path.normpath(name) == name
                                          for name in (pending, destination))):
        raise OSError(errno.EINVAL, 'Unexpected backup paths')
    source_dir, source_name = os.path.split(pending)
    destination_dir, destination_name = os.path.split(destination)
    if source_dir == destination_dir and _STAGE.fullmatch(source_name):
        private_stage = None
    elif source_name == 'archive.json' and os.path.dirname(source_dir) == destination_dir and _STAGE.fullmatch(os.path.basename(source_dir)):
        private_stage = os.path.basename(source_dir)
    else:
        raise OSError(errno.EINVAL, 'Unexpected backup staging location')

    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        raise OSError(errno.ENOSYS, 'Atomic new-file publication is not available') from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as opened:
        directory_fd = os.open(destination_dir, flags)
        opened.callback(os.close, directory_fd)
        source_fd = directory_fd
        if private_stage is not None:
            source_fd = os.open(private_stage, flags, dir_fd=directory_fd)
            opened.callback(os.close, source_fd)
        if not stat.S_ISREG(os.stat(source_name, dir_fd=source_fd, follow_symlinks=False).st_mode):
            raise OSError(errno.EINVAL, 'Expected a completed regular backup file')
        if rename(source_fd, os.fsencode(source_name), directory_fd, os.fsencode(destination_name), _RENAME_NOREPLACE):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))


def main(arguments):
    if len(arguments) != 2:
        print('{"error":"EINVAL"}')
        return
    try:
        publish(*arguments)
    except OSError as error:
        # Do not return private paths to the desktop or its logs.
        print(json.dumps({'error':errno.errorcode.get(error.errno,'EIO')}))
    else:
        print('{"ok":true}')


if __name__ == '__main__':
    main(sys.argv[1:])
