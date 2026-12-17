"""Compare the fixed reader payload across Linux formats without installing them."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import tarfile


def is_reader_file(name):
    return name in ('app.asar', 'backend/gentactix-backend') or name.startswith((
        'backend/_internal/data/', 'backend/_internal/corpus/'))


def digest(stream):
    state = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        state.update(chunk)
    return state.hexdigest()


def directory_payload(root):
    result = {}
    for path in root.rglob('*'):
        name = path.relative_to(root).as_posix()
        if path.is_file() and is_reader_file(name):
            with path.open('rb') as stream:
                result[name] = digest(stream)
    return result


def archive_payload(reader):
    result = {}
    for entry in reader:
        parts = PurePosixPath(entry.name).parts
        if not entry.isfile() or 'resources' not in parts:
            continue
        name = '/'.join(parts[parts.index('resources') + 1:])
        if not is_reader_file(name):
            continue
        if name in result:
            raise ValueError(f'duplicate reader file: {name}')
        with reader.extractfile(entry) as stream:
            result[name] = digest(stream)
    return result


def candidate_payload(path):
    if path.is_dir():
        return directory_payload(path)
    if path.suffix == '.deb':
        with subprocess.Popen(['dpkg-deb', '--fsys-tarfile', str(path)], stdout=subprocess.PIPE) as process:
            with tarfile.open(fileobj=process.stdout, mode='r|') as reader:
                result = archive_payload(reader)
            # Drain padding after the end marker before waiting for the decoder.
            while process.stdout.read(1024 * 1024):
                pass
            if process.wait() != 0:
                raise ValueError('could not read Debian package payload')
            return result
    if path.name.endswith('.tar.gz'):
        with tarfile.open(path, mode='r|gz') as reader:
            return archive_payload(reader)
    raise ValueError('expected extracted resources, .deb, or .tar.gz')


def compare(expected, actual):
    return sorted(name for name in expected.keys() | actual.keys() if expected.get(name) != actual.get(name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path, help='resources directory of the tested unpacked Electron candidate')
    parser.add_argument('candidates', type=Path, nargs='+', help='extracted AppImage resources, .deb, or .tar.gz')
    args = parser.parse_args()
    reference = directory_payload(args.reference)
    if not {'app.asar', 'backend/gentactix-backend'}.issubset(reference) or not any(
            name.startswith('backend/_internal/data/') for name in reference) or not any(
            name.startswith('backend/_internal/corpus/') for name in reference):
        parser.error('reference missing app.asar, frozen backend, historical data, or corpus')
    failed = False
    for path in args.candidates:
        issues = compare(reference, candidate_payload(path))
        failed |= bool(issues)
        print(json.dumps({'candidate': str(path), 'reference_files': len(reference),
                          'differences': issues}, ensure_ascii=False))
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
