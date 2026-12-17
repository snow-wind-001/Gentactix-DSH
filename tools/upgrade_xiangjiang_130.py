"""Add conservative modern place references to Xiangjiang event links."""
import copy
import json
from pathlib import Path

from gentactix import historical_initial as hi

BATTLE = '红军长征-湘江战役-1934.11.25至1934.12.01'
VERSION = '1.3.0'
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'historical_initial' / 'LM01-xiangjiang' / f'{VERSION}.json'

REFERENCES = {
    '新圩': {
        'source_id': 'XJ_GEO_X',
        'position': {
            'kind': 'place_reference', 'lat': 25.61667, 'lng': 111.1,
            'uncertainty_km': 5,
            'note': '现代新圩聚落地域参考，非1934年阻击阵地或部队部署；5公里为工作误差圈。',
        },
        'locator': 'GeoNames 1788540；现代新圩聚落坐标',
    },
    '界首': {
        'source_id': 'XJ_GEO_J',
        'position': {
            'kind': 'place_reference', 'lat': 25.72417, 'lng': 110.75778,
            'uncertainty_km': 5,
            'note': '现代界首地域参考，非1934年渡口、军标或部队部署；5公里为工作误差圈。',
        },
        'locator': 'GeoNames 1805849；现代界首地名坐标',
    },
    '界首渡口': {
        'source_id': 'XJ_GEO_J',
        'position': {
            'kind': 'place_reference', 'lat': 25.72417, 'lng': 110.75778,
            'uncertainty_km': 5,
            'note': '以现代界首地域作渡口名称的地图参考，非历史渡口测量点或部队部署；5公里为工作误差圈。',
        },
        'locator': 'GeoNames 1805849；现代界首地名坐标，仅作渡口地域参考',
    },
}


def build():
    value = copy.deepcopy(hi.definition(BATTLE, '1.2.0'))
    value['version'] = VERSION
    linked = 0
    for phase in value['phases']:
        for operation in phase.get('operations', []):
            for place in operation.get('places', []):
                ref = REFERENCES.get(place['name'])
                if ref is None:
                    continue
                place['position'] = copy.deepcopy(ref['position'])
                if not any(row.get('source_id') == ref['source_id'] for row in place['evidence']):
                    place['evidence'].append({'source_id': ref['source_id'], 'locator': ref['locator']})
                linked += 1
    if linked == 0:
        raise RuntimeError('未找到湘江地名，拒绝生成空修订')
    hi.validate_definition(value)
    return value


def main():
    value = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    path = ROOT / 'data' / 'historical_objective_bindings.json'
    bindings = json.loads(path.read_text(encoding='utf-8'))
    profile = bindings['profiles']['LM01-xiangjiang']
    profile[VERSION] = copy.deepcopy(profile['1.2.0'])
    profile[VERSION]['initial_definition_hash'] = hi.digest(value)
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'path': str(OUT), 'version': VERSION,
                      'definition_hash': hi.digest(value),
                      'linked_places': sum(1 for phase in value['phases'] for op in phase.get('operations', [])
                                           for place in op.get('places', []) if place['position'] is not None)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
