"""Add modern place references to Iron Blockade event links."""
import copy
import json
from pathlib import Path

from gentactix import historical_initial as hi

BATTLE = '抗美援朝-第五次战役-1951.04.22至1951.06.10'
VERSION = '1.7.0'
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'historical_initial' / 'KW05-fifth' / f'{VERSION}.json'

SOURCES = {
    'KW5_GEO_YEONCHEON': {
        'title': 'GeoNames 1832699：涟川现代地名参考',
        'url': 'https://www.geonames.org/1832699/',
        'publisher': 'GeoNames，KR地名数据',
        'evidence_kind': 'published_secondary',
        'original_archive_examined': False,
        'limitations': '现代涟川地名参考点，非1951年山口、交通线、阵地或部队部署；2公里为工作误差圈。',
    },
    'KW5_GEO_CHEORWON': {
        'title': '韩国气象资料：铁原现代观测点',
        'url': 'https://www.codil.or.kr/filebank/original/RK/OTKCRK181127/OTKCRK181127.pdf',
        'publisher': '韩国建设기술연구원公开资料',
        'evidence_kind': 'published_secondary',
        'original_archive_examined': False,
        'limitations': '现代铁原气象站位置，仅用于现代地名和地图工作范围；不代表1951年城区边界、交通线、工事或部队部署；2公里为工作误差圈。',
    },
}
REFERENCES = {
    '涟川': ('KW5_GEO_YEONCHEON', 38.10113, 127.07727, '现代涟川地名参考，非1951年部队部署。'),
    '涟川山口': ('KW5_GEO_YEONCHEON', 38.10113, 127.07727, '以现代涟川地域作山口地图参考，非1951年山口测量点或部队部署。'),
    '铁原': ('KW5_GEO_CHEORWON', 38.14788, 127.3042, '现代铁原地名参考，非1951年部队部署或交通线边界。'),
    '铁原交通线': ('KW5_GEO_CHEORWON', 38.14788, 127.3042, '以现代铁原地域作交通线地图参考，非1951年交通线测量点或部队部署。'),
    '铁原西侧': ('KW5_GEO_CHEORWON', 38.14788, 127.3042, '以现代铁原地域作西侧方向参考，非1951年部队部署。'),
    '铁原以南': ('KW5_GEO_CHEORWON', 38.14788, 127.3042, '以现代铁原地域作南侧方向参考，非1951年部队部署。'),
}


def build():
    value = copy.deepcopy(hi.definition(BATTLE, '1.6.0'))
    value['version'] = VERSION
    value['sources'].update(copy.deepcopy(SOURCES))
    linked = 0
    for phase in value['phases']:
        for operation in phase.get('operations', []):
            for place in operation.get('places', []):
                ref = REFERENCES.get(place['name'])
                if ref is None:
                    continue
                source_id, lat, lng, note = ref
                place['position'] = {'kind': 'place_reference', 'lat': lat, 'lng': lng,
                                     'uncertainty_km': 2, 'note': note}
                if not any(row.get('source_id') == source_id for row in place['evidence']):
                    place['evidence'].append({'source_id': source_id, 'locator': '现代地名坐标参考，仅用于地图地域定位'})
                linked += 1
    if linked == 0:
        raise RuntimeError('未找到铁原或涟川事件地名，拒绝生成空修订')
    hi.validate_definition(value)
    return value


def main():
    value = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    path = ROOT / 'data' / 'historical_objective_bindings.json'
    bindings = json.loads(path.read_text(encoding='utf-8'))
    profile = bindings['profiles']['KW05-fifth']
    profile[VERSION] = copy.deepcopy(profile['1.6.0'])
    profile[VERSION]['initial_definition_hash'] = hi.digest(value)
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'path': str(OUT), 'version': VERSION,
                      'definition_hash': hi.digest(value),
                      'linked_places': sum(1 for phase in value['phases'] for op in phase.get('operations', [])
                                           for place in op.get('places', []) if place['position'] is not None)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
