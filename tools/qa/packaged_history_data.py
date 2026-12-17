"""Compare packaged historical reader JSON and teaching Markdown with the source tree."""

import argparse
import json
from pathlib import Path
from types import CodeType

ROOT = Path(__file__).resolve().parents[2]
COLLECTIONS = ('historical_initial', 'history_replay/frozen')
READER_REGISTRIES = (
    'historical_objective_bindings.json',
    'history_replay/independent_source_reviews.json',
    'history_replay/parent_source_reviews.json',
    'history_replay/phase_date_scope_reviews.json',
)
READER_MODULES = (
    'gentactix.history_replay',
    'gentactix.historical_initial',
    'backend.main',
    'backend.session_store',
    'backend.checkpoint_codec',
    'backend.documentary_receipts',
    'backend.documentary_reviews',
    'backend.documentary_text',
)


def check(source, candidate):
    if source.resolve() == candidate.resolve():
        raise ValueError('source and candidate data directories coincide')
    issues = []
    count = 0
    registry = json.loads((source / 'history_replay/frozen/index.json').read_text(encoding='utf-8'))
    catalog = json.loads((source / 'historical_initial/index.json').read_text(encoding='utf-8'))
    for row in catalog['profiles']:
        profile, version = row['id'], row['default_version']
        if version not in registry['profiles'].get(profile, {}):
            issues.append(f'unregistered catalog default {profile}/{version}')
    referenced = {collection: set() for collection in COLLECTIONS}
    for profile, versions in registry['profiles'].items():
        for version, entry in versions.items():
            referenced['historical_initial'].add(Path(profile) / f'{version}.json')
            referenced['history_replay/frozen'].add(Path(entry['pack_hash'] + '.json'))
    for collection in COLLECTIONS:
        expected = source / collection
        actual = candidate / collection
        if not (expected / 'index.json').is_file():
            raise ValueError(f'missing reference index: {expected}')
        paths = {p.relative_to(expected) for p in expected.rglob('*.json')}
        for name in sorted(referenced[collection] - paths):
            issues.append(f'missing indexed reference {collection}/{name}')
        shipped = {p.relative_to(actual) for p in actual.rglob('*.json')}
        count += len(paths)
        for name in sorted(paths | shipped):
            path = f'{collection}/{name}'
            if name not in shipped:
                issues.append(f'missing {path}')
            elif name not in paths:
                issues.append(f'unexpected {path}')
            elif (actual / name).read_bytes() != (expected / name).read_bytes():
                issues.append(f'changed {path}')
    for name in READER_REGISTRIES:
        expected = source / name
        actual = candidate / name
        if not expected.is_file():
            raise ValueError(f'missing reference registry: {expected}')
        if not actual.is_file():
            issues.append(f'missing {name}')
        elif actual.read_bytes() != expected.read_bytes():
            issues.append(f'changed {name}')
    return count + len(READER_REGISTRIES), issues


def check_corpus(source, candidate):
    """Check all shipped Markdown, including supplementary cards in subdirectories."""
    if source.resolve() == candidate.resolve():
        raise ValueError('source and candidate corpus directories coincide')
    expected = {p.relative_to(source) for p in source.rglob('*.md') if p.is_file()}
    if not expected:
        raise ValueError(f'missing reference Markdown corpus: {source}')
    shipped = {p.relative_to(candidate) for p in candidate.rglob('*.md') if p.is_file()}
    issues = []
    for name in sorted(expected | shipped):
        if name not in shipped:
            issues.append(f'missing corpus/{name}')
        elif name not in expected:
            issues.append(f'unexpected corpus/{name}')
        elif (source / name).read_bytes() != (candidate / name).read_bytes():
            issues.append(f'changed corpus/{name}')
    return len(expected), issues


def check_frozen_reader(executable, source_root):
    """Inspect the fixed-source reader in a trusted local PyInstaller artifact."""
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(executable)).open_embedded_archive('PYZ.pyz')
    return check_reader_modules(archive, source_root)


def check_reader_modules(archive, source_root):
    issues = []
    for module in READER_MODULES:
        if module not in archive.toc:
            issues.append(f'missing frozen module {module}')
            continue
        try:
            code = archive.extract(module)
        except (ValueError, EOFError):
            issues.append(f'unreadable frozen module {module}; inspect with the Python environment used to build it')
            continue
        if not isinstance(code, CodeType):
            issues.append(f'invalid frozen module {module}')
            continue
        path = source_root.joinpath(*module.split('.')).with_suffix('.py')
        reference = compile(path.read_bytes(), code.co_filename, 'exec', dont_inherit=True, optimize=0)
        if reference != code:
            issues.append(f'changed frozen module {module}')
    return issues


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path, help='data directory extracted from the candidate')
    parser.add_argument('--source', type=Path, default=ROOT / 'data')
    parser.add_argument('--frozen-reader', type=Path,
                        help='inspect the bundled executable using its Python build environment')
    args = parser.parse_args()
    count, issues = check(args.source, args.candidate)
    print(f'Historical reader data: {count} reference files, {len(issues)} differences')
    corpus_count, corpus_issues = check_corpus(args.source.parent / 'corpus', args.candidate.parent / 'corpus')
    print(f'Teaching Markdown: {corpus_count} reference files, {len(corpus_issues)} differences')
    code_issues = []
    if args.frozen_reader:
        code_issues = check_frozen_reader(args.frozen_reader, args.source.parent)
        print(f'Frozen history reader: {len(READER_MODULES)} reference modules, {len(code_issues)} differences')
    for issue in issues + corpus_issues + code_issues:
        print(issue)
    raise SystemExit(bool(issues or corpus_issues or code_issues))
