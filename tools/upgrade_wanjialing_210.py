"""Add a sourced modern place reference to Wanjialing event links.

This version changes event-place provenance only. It does not add unit facts,
deployments, strengths, or combat effects.
"""
import copy
import json
from pathlib import Path

from gentactix import historical_initial as hi

BATTLE = '抗日战争-万家岭战役-1938.09下旬至1938.10'
VERSION = '2.1.0'
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'historical_initial' / 'AJ07-wanjialing' / f'{VERSION}.json'

SOURCE_ID = 'WJL_GEO_HEDONG'
SOURCE = {
    'title': 'GeoNames：河东乡（万家岭现代行政地域参考）',
    'url': 'https://www.geonames.org/7643684/',
    'publisher': 'GeoNames，CN地名数据；与 anti_japanese_war_anchors.json 的 wanjialing 锚点一致',
    'evidence_kind': 'published_secondary',
    'original_archive_examined': False,
    'limitations': '现代行政地域参考点，非1938年高地、村落、工事或部队部署；8公里为工作误差圈，不表示战术坐标精度。',
}
POSITION = {
    'kind': 'place_reference',
    'lat': 29.338261,
    'lng': 115.766269,
    'uncertainty_km': 8,
    'note': '现代河东乡行政地域参考；万家岭事件的地图定位辅助，不代表1938年部队阵位、接触线或工事。',
}
EVIDENCE = {'source_id': SOURCE_ID, 'locator': 'GeoNames 7643684；对应现代河东乡地域参考点'}


def build():
    value = copy.deepcopy(hi.definition(BATTLE, '2.0.0'))
    value['version'] = VERSION
    value['sources'][SOURCE_ID] = copy.deepcopy(SOURCE)
    linked = 0
    for phase in value['phases']:
        for operation in phase.get('operations', []):
            for place in operation.get('places', []):
                if place['name'] != '万家岭':
                    continue
                place['position'] = copy.deepcopy(POSITION)
                if not any(row.get('source_id') == SOURCE_ID for row in place['evidence']):
                    place['evidence'].append(copy.deepcopy(EVIDENCE))
                linked += 1
    if linked == 0:
        raise RuntimeError('没有找到万家岭事件地名，拒绝生成空修订')
    hi.validate_definition(value)
    return value


def main():
    value = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    bindings_path = ROOT / 'data' / 'historical_objective_bindings.json'
    bindings = json.loads(bindings_path.read_text(encoding='utf-8'))
    profile = bindings['profiles']['AJ07-wanjialing']
    previous = profile['2.0.0']
    profile[VERSION] = copy.deepcopy(previous)
    profile[VERSION]['initial_definition_hash'] = hi.digest(value)
    bindings_path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'path': str(OUT), 'version': VERSION,
                      'definition_hash': hi.digest(value),
                      'linked_places': sum(1 for phase in value['phases'] for op in phase.get('operations', [])
                                           for place in op.get('places', []) if place['name'] == '万家岭')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
