"""Distinguish objective citation validity from historical edition coverage."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gentactix import historical_initial as hi, historical_operations
from tools.pin_historical_objectives import check_registry


def compare_objective_editions(editions):
    """Inventory missing pins without treating an earlier row as current guidance."""
    seen, rows = {}, []
    for index, (version, definition, records) in enumerate(editions):
        phase_hashes = {phase['id']: hi.digest(phase) for phase in definition['phases']}
        source_hashes = {identity: hi.digest(source) for identity, source in definition['sources'].items()}
        for identity, phase_hash in phase_hashes.items():
            row = {'version': version, 'phase_id': identity, 'is_latest': index == len(editions) - 1}
            history = seen.get(identity, [])
            if identity in records:
                record = records[identity]
                if 'unavailable_reason' in record:
                    row.update(status='explicit_unavailable', unavailable_reason=record['unavailable_reason'])
                else:
                    row['status'] = 'registered'
                    seen.setdefault(identity, []).append((version, phase_hash, record['source_hashes']))
            else:
                equivalent = next(((previous, refs) for previous, fingerprint, refs in reversed(history)
                                   if phase_hash == fingerprint and all(source_hashes.get(key) == value
                                                                        for key, value in refs.items())), None)
                if equivalent is None:
                    row['status'] = 'changed_scope_not_registered' if history else 'not_registered'
                else:
                    prior, refs = equivalent
                    row.update(status='unchanged_scope_missing', prior_review_version=prior,
                               same_scope_source_ids=sorted(refs))
            rows.append(row)
    return rows


def audit_catalog(registry):
    validated_versions = check_registry(registry)
    records = historical_operations.objective_profiles(registry)
    rows = []
    for profile in hi.catalog():
        if profile['status'] != 'profiled':
            continue
        identity, battle = profile['profile_id'], profile['battle']
        versions = records[identity]
        editions = [(version, hi.definition(battle, version), versions[version]['phases'])
                    for version in sorted(versions, key=hi.version_sort_key)]
        rows.extend({**row, 'profile_id': identity, 'battle': battle} for row in compare_objective_editions(editions))
    return {
        'scope': '仅报告已有版本目标登记范围。阶段及引文未变仍无登记是复核线索，不证明应复用旧登记。',
        'summary': {'validated_versions': validated_versions, 'profiles': len(records), 'phase_rows': len(rows),
                    'coverage_by_status': dict(Counter(row['status'] for row in rows)),
                    'latest_by_status': dict(Counter(row['status'] for row in rows if row['is_latest']))},
        'rows': rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--check-latest', action='store_true',
                       help='Fail on unchanged-scope omissions in the newest edition of each archive')
    scope.add_argument('--check-edition', action='append', metavar='PROFILE/VERSION',
                       help='Fail on unchanged-scope omissions in these candidate editions (repeatable)')
    args = parser.parse_args(argv)
    registry = json.loads(historical_operations.OBJECTIVE_BINDINGS_PATH.read_bytes())
    result = audit_catalog(registry)
    rows = result['rows']
    editions = set(args.check_edition or [])
    if unknown := editions - {f"{row['profile_id']}/{row['version']}" for row in rows}:
        parser.error('目标覆盖未检查，找不到指定封存版：' + ', '.join(sorted(unknown)))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result['summary'], ensure_ascii=False))
    gaps = [row for row in rows if row['status'] == 'unchanged_scope_missing'
            and ((args.check_latest and row['is_latest']) or f"{row['profile_id']}/{row['version']}" in editions)]
    for row in gaps:
        print(f"{row['profile_id']}/{row['version']}/{row['phase_id']} "
              f"阶段与既有引文未变但未登记，核对 {row['prior_review_version']} 的范围，不自动沿用。",
              file=sys.stderr)
    return int(bool(gaps))


if __name__ == '__main__':
    raise SystemExit(main())
