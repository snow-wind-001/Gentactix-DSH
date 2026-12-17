"""Modern place references are versioned and never become deployments."""
import unittest

from gentactix import historical_initial as hi, historical_links as links, historical_operations as ho

BATTLE = '抗日战争-万家岭战役-1938.09下旬至1938.10'


class WanjialingPlaceLinkTests(unittest.TestCase):
    def test_place_reference_version_is_additive_and_source_bound(self):
        old = hi.definition(BATTLE, '2.0.0')
        new = hi.definition(BATTLE, '2.1.0')
        self.assertEqual(old['units'], new['units'])
        self.assertTrue(all(place['position'] is None
                            for phase in old['phases']
                            for operation in phase.get('operations', [])
                            for place in operation.get('places', [])
                            if place['name'] == '万家岭'))
        self.assertNotIn('WJL_GEO_HEDONG', old['sources'])
        self.assertIn('WJL_GEO_HEDONG', new['sources'])
        self.assertEqual(new['sources']['WJL_GEO_HEDONG']['original_archive_examined'], False)

    def test_five_named_places_have_modern_reference_coordinates(self):
        snapshot = hi.initial(BATTLE, 'campaign_reference', version='2.1.0')['historical_initial']
        rows = [place for phase in snapshot['definition']['phases']
                for operation in phase.get('operations', [])
                for place in operation.get('places', [])
                if place['name'] == '万家岭']
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(place['position']['kind'] == 'place_reference' for place in rows))
        self.assertTrue(all(place['position']['uncertainty_km'] == 8 for place in rows))
        self.assertTrue(all(any(e['source_id'] == 'WJL_GEO_HEDONG' for e in place['evidence']) for place in rows))
        self.assertTrue(all(unit['facts']['position']['value'] is None
                            for unit in snapshot['definition']['units']))

    def test_links_observation_preserves_coordinate_provenance_and_objective_binding(self):
        snapshot = hi.initial(BATTLE, 'sep28_isolation', version='2.1.0')['historical_initial']
        response = links.observation({'war_state': {'historical_initial': snapshot}}, {'limit': 8})
        row = next(op for op in response['operations'] if op['id'] == 'WJL-Sep28-149-attachment')
        place = next(place for place in row['places'] if place['name'] == '万家岭')
        self.assertEqual(place['position']['kind'], 'place_reference')
        self.assertIn('WJL_GEO_HEDONG', response['sources'])
        objective_snapshot = hi.initial(BATTLE, 'oct7_attack', version='2.1.0')['historical_initial']
        guidance = ho.objective_guidance(objective_snapshot)
        self.assertEqual(guidance['binding']['initial_version'], '2.1.0')
        self.assertEqual(guidance['binding']['initial_definition_hash'], objective_snapshot['definition_hash'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
