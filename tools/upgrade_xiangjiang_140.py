"""Declare partial parent-child coverage for already sourced Xiangjiang units."""
import copy
import json
from pathlib import Path

from gentactix import historical_initial as hi

BATTLE = '红军长征-湘江战役-1934.11.25至1934.12.01'
VERSION = '1.4.0'
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'historical_initial' / 'LM01-xiangjiang' / f'{VERSION}.json'


def build():
    value = copy.deepcopy(hi.definition(BATTLE, '1.3.0'))
    value['version'] = VERSION
    ids = {u['id'] for u in value['units']}
    parents = {u['parent_id'] for u in value['units'] if u.get('parent_id') in ids}
    changed = 0
    for unit in value['units']:
        if unit['id'] not in parents or unit.get('children_coverage'):
            continue
        unit['children_coverage'] = {
            'status': 'partial',
            'scope': '仅声明本档已登记的直接下级身份；未核机关直属、缺载下级和全部余部，不宣称完整编制覆盖或按满编补数。',
            'evidence': copy.deepcopy(unit['evidence']),
        }
        changed += 1
    if changed == 0:
        raise RuntimeError('没有可补充的父级覆盖声明，拒绝生成空修订')
    hi.validate_definition(value)
    return value, changed


def main():
    value, changed = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    path = ROOT / 'data' / 'historical_objective_bindings.json'
    bindings = json.loads(path.read_text(encoding='utf-8'))
    profile = bindings['profiles']['LM01-xiangjiang']
    profile[VERSION] = copy.deepcopy(profile['1.3.0'])
    profile[VERSION]['initial_definition_hash'] = hi.digest(value)
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'path': str(OUT), 'version': VERSION,
                      'definition_hash': hi.digest(value), 'parents_updated': changed}, ensure_ascii=False))


if __name__ == '__main__':
    main()
