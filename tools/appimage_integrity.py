"""SHA-256 sidecars shared by the Linux packager and user installer."""

import hashlib
import os
from pathlib import Path
import re
import tempfile


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def checksum_path(image):
    return image.with_suffix(image.suffix+'.sha256')


def read_image_checksum(image):
    sidecar = checksum_path(image)
    try:
        with sidecar.open(encoding='utf-8') as stream:
            line = stream.read(4097)
    except FileNotFoundError:
        return None
    except UnicodeError as exc:
        raise ValueError('Invalid AppImage SHA-256 sidecar') from exc
    match = re.fullmatch(r'([0-9a-fA-F]{64})(?: [ *]([^\r\n]+))?\r?\n?',line)
    if len(line)>4096 or match is None or match[2] not in (None,image.name):
        raise ValueError('Invalid AppImage SHA-256 sidecar or package name mismatch')
    return match[1].lower()


def snapshot_appimages(release):
    entries = {}
    for image in release.glob('*.AppImage'):
        if image.is_file() and not image.is_symlink():
            stamp = image.stat()
            entries[image] = (stamp.st_dev,stamp.st_ino,stamp.st_size,stamp.st_mtime_ns,stamp.st_ctime_ns)
    return entries


def write_appimage_checksums(release, before):
    """Only publish sidecars for artifacts written by this build."""
    for image, stamp in sorted(snapshot_appimages(release).items()):
        if before.get(image) == stamp:
            continue
        digest = sha256_file(image)
        # Refuse a concurrently replaced artifact rather than stamp the wrong bytes.
        current = image.stat()
        if (current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns,current.st_ctime_ns)!=stamp:
            raise RuntimeError(f'AppImage changed while writing its checksum: {image.name}')
        target = checksum_path(image)
        fd, name = tempfile.mkstemp(prefix='.gtx-appimage-checksum-',dir=release)
        staged = Path(name)
        try:
            with os.fdopen(fd,'w',encoding='ascii') as stream:
                stream.write(digest+'\n')
            staged.chmod(0o644)
            staged.replace(target)
        finally:
            staged.unlink(missing_ok=True)
        print(f'AppImage SHA-256: {target}')
