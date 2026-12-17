"""Freeze editorial task guidance per historical version; existing pins stay immutable."""
import argparse
import copy
from functools import lru_cache
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gentactix import historical_initial as hi
from gentactix import historical_operations as operations
from gentactix import history_replay
from tools.freeze_replay_sources import _publish_json, check_seal_catalogue_profiles


def check_registry(value, *, verify_source_seals=True):
    """Audit objective pins against stored editions and, for release QA, their replay seals."""
    profiles = operations.objective_profiles(value)
    expected = {row['profile_id']: row for row in hi.catalog() if row['status'] == 'profiled'}
    if set(profiles) != set(expected):
        raise ValueError('目标资料档案列表与初态目录不一致')
    source_registry = history_replay._read_frozen_registry() if verify_source_seals else None
    read_pack = lru_cache(maxsize=8)(history_replay._read_sealed_pack)
    checked = 0
    for identity, catalog_row in expected.items():
        records = profiles[identity]
        if not isinstance(records, dict):
            raise ValueError(f'{identity} 目标资料版本登记格式非法')
        versions = {path.stem for path in (hi.DATA_ROOT / identity).glob('*.json')}
        if not versions:
            raise ValueError(f'{identity} 缺少历史初态版本文件')
        if missing := set(records) - versions:
            version = min(missing, key=hi.version_sort_key)
            raise ValueError(f'{identity}/{version} 已登记目标资料但缺少初态文件')
        for version in sorted(versions, key=hi.version_sort_key):
            address = f'{identity}/{version}'
            try:
                # hi.versions() intentionally hides unreadable editions for UI
                # selection. Release QA must examine the actual archive files.
                definition, digest = hi._definition_from_catalog_row(catalog_row, version, with_digest=True)
            except ValueError as exc:
                raise ValueError(f'{address} 初态不可读或不合法：{exc}') from exc
            if version not in records:
                raise ValueError(f'{address} 缺少目标资料版本登记')
            record = records[version]
            if (not isinstance(record, dict) or set(record) != {'initial_definition_hash', 'phases'}
                    or not isinstance(record['phases'], dict)):
                raise ValueError(f'{address} 目标资料的阶段登记格式非法')
            if record.get('initial_definition_hash') != digest:
                raise ValueError(f'{address} 目标资料与完整历史初态内容不一致')
            snapshot = {'profile_id': identity, 'version': version, 'definition': definition,
                        'definition_hash': digest}
            for phase in record['phases']:
                try:
                    operations.objective_guidance({**snapshot, 'phase_id': phase}, registry=value)
                except operations.GuidanceUnavailable:
                    # Preserve an explicit correction for a version that lacks an applicable source.
                    pass
                except operations.GuidanceEvidenceError as exc:
                    raise ValueError(f'{address}/{phase} {exc}') from exc
            if source_registry is not None:
                try:
                    pack = history_replay._frozen_pack(catalog_row['battle'], snapshot, source_registry,
                                                       read_pack=read_pack)
                    if pack is None:
                        raise ValueError('缺少封存来源包登记')
                except ValueError as exc:
                    raise ValueError(f'{address} 封存来源包不可用：{exc}') from exc
            checked += 1
        if source_registry is not None:
            registered = source_registry['profiles'][identity]
            if orphaned := set(registered) - versions:
                version = min(orphaned, key=hi.version_sort_key)
                raise ValueError(f'{identity}/{version} 已封存来源包但缺少初态文件')
    if source_registry is not None:
        check_seal_catalogue_profiles(source_registry, expected)
    return checked


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    path=ROOT/'data/historical_objective_bindings.json'
    value=json.loads(path.read_text()) if path.exists() else {'format':'historical-objective-bindings-1','profiles':{}}
    if args.check:
        print(f'Validated {check_registry(value)} historical objective version pins')
        return
    current=json.loads((ROOT/'data/historical_objectives.json').read_text())['profiles']
    missing=[]
    for profile in hi.catalog():
        versions=value['profiles'].setdefault(profile['profile_id'],{})
        for version in hi.versions(profile['battle']):
            key=version['version']
            if key in versions:continue
            missing.append(profile['profile_id']+'/'+key)
            d=hi.definition(profile['battle'],key);phases={}
            for phase in d['phases']:
                row=current.get(d['id'],{}).get(phase['id'])
                if row is None:continue
                ids={e['source_id'] for e in row['evidence']}
                if ids-set(d['sources']):
                    if (d['id'],key,phase['id'])!=('AJ09-changsha2','1.0.0','dayun_sep7'):
                        raise ValueError('目标引用来源缺失，必须人工登记勘误范围：'+d['id']+'/'+key)
                    phases[phase['id']]={'unavailable_reason':'该旧版大云山部队身份及目标来源已勘误；旧事实快照保留，新建请选1.1.0。已冻结计算定义仍可恢复。'}
                else:
                    phases[phase['id']]={'guidance':copy.deepcopy(row),
                        'source_hashes':{i:hi.digest(d['sources'][i]) for i in sorted(ids)}}
            versions[key]={'initial_definition_hash':hi.digest(d),'phases':phases}
    # Draft pins and source packs can be authored independently. The read-only
    # --check gate requires both before certifying a release.
    check_registry(value, verify_source_seals=False)
    if missing:
        _publish_json(path, value, indent=2)
    print(f'Pinned {len(missing)} new versions; existing pins preserved')


if __name__=='__main__':main()
