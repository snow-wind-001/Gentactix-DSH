"""Xiangjiang event place references remain modern, sourced, and non-deploying."""
import unittest

from gentactix import historical_initial as hi, historical_links as links, historical_operations as ho

BATTLE = '红军长征-湘江战役-1934.11.25至1934.12.01'


class XiangjiangPlaceLinkTests(unittest.TestCase):
    def test_previous_version_keeps_unknown_event_positions(self):
        old = hi.definition(BATTLE, '1.2.0')
        self.assertTrue(all(place['position'] is None
                            for phase in old['phases']
                            for operation in phase.get('operations', [])
                            for place in operation.get('places', [])))

    def test_new_version_links_only_sourced_modern_place_references(self):
        new = hi.definition(BATTLE, '1.3.0')
        self.assertEqual(new['units'], hi.definition(BATTLE, '1.2.0')['units'])
        rows = [place for phase in new['phases'] for operation in phase.get('operations', [])
                for place in operation.get('places', []) if place['position'] is not None]
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(place['position']['kind'] == 'place_reference' for place in rows))
        self.assertTrue(all(place['position']['uncertainty_km'] == 5 for place in rows))
        self.assertTrue(all(any(e['source_id'] in {'XJ_GEO_X', 'XJ_GEO_J'} for e in place['evidence'])
                            for place in rows))
        self.assertTrue(all(unit['facts']['position']['value'] is None for unit in new['units']))

    def test_observation_and_objective_binding_preserve_the_new_version_hash(self):
        snapshot = hi.initial(BATTLE, 'day_19341128', version='1.3.0')['historical_initial']
        result = links.observation({'war_state': {'historical_initial': snapshot}}, {'limit': 8})
        row = next(op for op in result['operations'] if op['id'] == 'LM01-Nov28-two-fronts')
        place = next(place for place in row['places'] if place['name'] == '新圩')
        self.assertEqual(place['position']['kind'], 'place_reference')
        self.assertIn('XJ_GEO_X', result['sources'])
        objective_snapshot = hi.initial(BATTLE, 'xinxu_nov28', version='1.3.0')['historical_initial']
        guidance = ho.objective_guidance(objective_snapshot)
        self.assertEqual(guidance['binding']['initial_version'], '1.3.0')
        self.assertEqual(guidance['binding']['initial_definition_hash'], objective_snapshot['definition_hash'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
