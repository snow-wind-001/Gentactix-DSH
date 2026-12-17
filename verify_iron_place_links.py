"""Iron Blockade place references remain modern and non-deploying."""
import unittest

from gentactix import historical_initial as hi, historical_links as links, historical_operations as ho

BATTLE = '抗美援朝-第五次战役-1951.04.22至1951.06.10'


class IronPlaceLinkTests(unittest.TestCase):
    def test_previous_version_keeps_event_positions_unknown(self):
        old = hi.definition(BATTLE, '1.6.0')
        self.assertTrue(all(place['position'] is None
                            for phase in old['phases']
                            for operation in phase.get('operations', [])
                            for place in operation.get('places', [])))

    def test_new_version_adds_only_sourced_modern_references(self):
        new = hi.definition(BATTLE, '1.7.0')
        self.assertEqual(new['units'], hi.definition(BATTLE, '1.6.0')['units'])
        rows = [place for phase in new['phases'] for operation in phase.get('operations', [])
                for place in operation.get('places', []) if place['position'] is not None]
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(place['position']['kind'] == 'place_reference' for place in rows))
        self.assertTrue(all(place['position']['uncertainty_km'] == 2 for place in rows))
        self.assertTrue(all(any(e['source_id'] in {'KW5_GEO_YEONCHEON', 'KW5_GEO_CHEORWON'}
                                for e in place['evidence']) for place in rows))
        self.assertTrue(all(unit['facts']['position']['value'] is None for unit in new['units']))

    def test_observation_and_objective_binding_preserve_version_hash(self):
        snapshot = hi.initial(BATTLE, 'iron_blockade', version='1.7.0')['historical_initial']
        result = links.observation({'war_state': {'historical_initial': snapshot}}, {'limit': 8})
        row = next(op for op in result['operations'] if op['id'] == 'KW05-Iron-assault-Jun1')
        place = next(place for place in row['places'] if place['name'] == '涟川山口')
        self.assertEqual(place['position']['kind'], 'place_reference')
        self.assertIn('KW5_GEO_YEONCHEON', result['sources'])
        guidance = ho.objective_guidance(snapshot)
        self.assertEqual(guidance['binding']['initial_version'], '1.7.0')
        self.assertEqual(guidance['binding']['initial_definition_hash'], snapshot['definition_hash'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
