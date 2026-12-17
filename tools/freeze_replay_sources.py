"""Register source packs for new archive versions or verify the sealed catalog."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gentactix import historical_initial, historical_reviews, history_replay
from tools.qa.history_review_continuity import candidate_omissions


def _publish_json(path, value, *, indent=None):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, indent=indent,
                      separators=(',', ':') if indent is None else None)
            stream.write('\n')
            stream.close()
            temporary.chmod(0o644)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def check_seal_catalogue_profiles(registry, catalogue_ids):
    """Publication indexes cannot silently include archives the catalogue cannot address."""
    if unlisted := registry['profiles'].keys() - set(catalogue_ids):
        raise ValueError(f'{min(unlisted)} 的封存登记不在历史初态目录')


def _register(*, check):
    directory = history_replay.FROZEN_SOURCE_DIR
    index = directory / 'index.json'
    if index.exists() or check:
        registry = history_replay._read_frozen_registry()
    else:
        registry = {'format': history_replay.FROZEN_SOURCE_FORMAT, 'profiles': {}}
    profiles = registry['profiles']
    catalogue = [row for row in historical_initial.catalog() if row['status'] == 'profiled']
    check_seal_catalogue_profiles(registry, [row['profile_id'] for row in catalogue])
    pending_reviews = {
        (profile, version): edition
        for profile, versions in historical_reviews.read_parent_source_reviews().items()
        for version, edition in versions.items()
    }
    pending_phase_dates = {}
    for profile, versions in historical_reviews.read_phase_date_review_registry().items():
        if not isinstance(versions, dict):
            raise ValueError(f'{profile} 的阶段日期复核版本登记格式错误')
        pending_phase_dates.update({(profile, version): notes for version, notes in versions.items()})
    registered, packs, added = 0, set(), {}
    encountered = set()
    for row in catalogue:
        battle, profile = row['battle'], row['profile_id']
        definitions = sorted((historical_initial.DATA_ROOT / profile).glob('*.json'),
                             key=lambda item: historical_initial.version_sort_key(item.stem))
        if not definitions:
            raise ValueError(f'{profile} 缺少历史初态版本文件')
        versions = profiles.get(profile, {})
        if not isinstance(versions, dict):
            raise ValueError(f'{profile} 的封存版本索引非法')
        candidates = {path.stem for path in definitions if path.stem not in versions} if not check else set()
        editions = []
        for path in definitions:
            version = path.stem
            try:
                initial = historical_initial.initial(battle, version=version)['historical_initial']
            except ValueError as exc:
                raise ValueError(f'{profile}/{version} 初态不可登记：{exc}') from exc
            review = pending_reviews.pop((profile, version), None)
            if review is not None:
                try:
                    historical_reviews.resolve_parent_source_reviews(initial['definition'], review)
                except ValueError as exc:
                    raise ValueError(f'{profile}/{version} 编制复核不可登记：{exc}') from exc
            pack = history_replay._frozen_pack(battle, initial, registry)
            if pack is None:
                if check:
                    raise ValueError(f'{profile}/{version} 缺少封存登记')
                try:
                    historical_initial.validate_definition(initial['definition'], require_complete_child_lists=True)
                except ValueError as exc:
                    raise ValueError(f'{profile}/{version} 初态不可登记：{exc}') from exc
                pack = history_replay._author_pack(battle, initial)
                profiles.setdefault(profile, {})[version] = {
                    'definition_hash': initial['definition_hash'], 'pack_hash': pack['dataset_hash'],
                }
                added[pack['dataset_hash']] = pack
            phase_notes = {}
            if (profile, version) in pending_phase_dates:
                phase_notes = pending_phase_dates.pop((profile, version))
                try:
                    history_replay.validate_phase_date_reviews(initial, pack, phase_notes)
                except ValueError as exc:
                    raise ValueError(f'{profile}/{version} 阶段日期复核不可登记：{exc}') from exc
            if candidates:
                editions.append(({'initial': initial, 'pack': pack}, phase_notes,
                                 review['parents'] if review else {}))
            packs.add(pack['dataset_hash'])
            encountered.add((profile, version))
            registered += 1
        if candidates and (omissions := candidate_omissions(editions, candidates)):
            detail = []
            for omission in omissions:
                address = '/'.join(omission[key] for key in (
                    'phase_id', 'event_id', 'earlier_event_id', 'later_event_id',
                    'parent_id', 'document_id', 'source_id') if key in omission)
                detail.append(f"{profile}/{omission['to_version']}/{address} 缺少 {omission['from_version']} "
                              "已登记且范围未变的复核意见或出处")
            raise ValueError('；'.join(detail))
    for profile, versions in profiles.items():
        if not isinstance(versions, dict) or any((profile, version) not in encountered for version in versions):
            raise ValueError(f'{profile} 的封存登记缺少可读的初态定义')
    if pending_reviews:
        profile, version = min(pending_reviews)
        raise ValueError(f'{profile}/{version} 的编制复核登记缺少可读的初态定义')
    if pending_phase_dates:
        profile, version = min(pending_phase_dates)
        raise ValueError(f'{profile}/{version} 的阶段日期复核登记缺少可读的初态定义')
    if added:
        directory.mkdir(parents=True, exist_ok=True)
        for checksum, pack in added.items():
            path = directory / (checksum + '.json')
            if path.exists():
                if json.loads(path.read_text(encoding='utf-8')) != pack:
                    raise ValueError(f'拒绝覆盖现有封存包 {checksum}')
            else:
                _publish_json(path, pack)
        _publish_json(index, registry, indent=2)
    return {'profiles': len(profiles), 'versions': registered, 'distinct_packs': len(packs)}


def run(*, check):
    if check:
        return _register(check=True)
    directory = history_replay.FROZEN_SOURCE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / '.register-lock'
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise ValueError('封存目录已有登记任务') from exc
    try:
        return _register(check=False)
    finally:
        lock.rmdir()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify existing seals without editing files')
    try:
        print(json.dumps(run(check=parser.parse_args().check), ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.exit(1, f'{exc}\n')
