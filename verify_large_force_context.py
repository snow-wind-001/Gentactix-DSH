"""Large formations use a bounded prompt projection without changing authority state."""
import unittest

from backend import dsh_simulation
from gentactix import historical_operations as operations
from tools.qa.large_formation_fixture import inputs


class LargeForceContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        snapshot, parameters = inputs()
        cls.world = operations.initial(snapshot, parameters)

    @staticmethod
    def _expected_unit(unit):
        fields = ('committed', 'current', 'casualties', 'noncombat_losses',
                  'killed', 'wounded', 'missing', 'captured',
                  'unclassified_casualties')
        formation_fields = ('role', 'fatigue', 'suppression', 'entrenchment',
                            'dispersion_km2', 'protection', 'fuel_liters', 'spares',
                            'materials', 'shells', 'aa_rounds', 'reload_remaining',
                            'reload_remaining_s', 'intel_age_min', 'intel_confidence',
                            'signal', 'motorized')
        result = {key: unit[key] for key in (
            'historical_unit_id', 'name', 'type', 'echelon', 'parent_id', 'lat', 'lng',
            'hp', 'speed', 'attack_range', 'ground_control_radius_km', 'morale',
            'supply', 'supply_node_id', 'logistics', 'personnel_strength_pct') if key in unit}
        result['personnel'] = {key: unit['personnel'][key] for key in fields if key in unit['personnel']}
        result['equipment'] = [{key: item[key] for key in (
            'category', 'name', 'committed', 'operational', 'damaged', 'destroyed') if key in item}
                               for item in unit['equipment']]
        result['formation'] = {key: unit['formation'][key] for key in formation_fields
                               if key in unit['formation']}
        return result

    def test_compaction_preserves_actionable_state_and_omits_duplicate_prose(self):
        raw = dsh_simulation.observation_view(self.world)
        compact = dsh_simulation._compact_large_force_view(raw)
        for team in ('red_units', 'blue_units'):
            self.assertEqual(len(compact[team]), len(raw[team]))
            for before, after in zip(raw[team], compact[team]):
                self.assertEqual(after, self._expected_unit(before))
                self.assertNotIn('historical_evidence', after)
                self.assertNotIn('parameter_sources', after)
        self.assertEqual(compact['_large_force_context']['unit_count'], 79)
        self.assertEqual(set(compact['campaign']['actors']), set(raw['campaign']['actors']))

    def test_prompt_marks_large_context_and_keeps_all_unit_names(self):
        prompt = dsh_simulation.prompt(self.world, time_step='30分钟', turn=1)
        self.assertIn('大兵团上下文采用精简观测', prompt)
        for team in ('red_units', 'blue_units'):
            for unit in self.world[team]:
                self.assertIn(unit['name'], prompt)
        self.assertLess(len(prompt), 180000)


if __name__ == '__main__':
    unittest.main()
