"""The UI exposes estimate readiness without promoting it to historical readiness."""
import unittest

from backend import scenario_builder as builder
from gentactix import historical_initial as hi
from tools.qa.wanjialing_estimate_fixture import inputs as wanjialing_inputs


class EstimatedProcessReadinessTests(unittest.TestCase):
    def test_bound_window_reports_estimate_readiness_and_frozen_facts(self):
        snapshot, parameters = wanjialing_inputs()
        window = parameters['campaign_scope']['window']
        basis = builder.historical_basis(
            snapshot['definition']['battle'], snapshot['phase_id'], version=snapshot['version'],
            termination_mode='objectives', force_scope='campaign',
            campaign_window_id=window['id'], campaign_window_version=window['version'])
        self.assertTrue(basis['estimated_process_readiness']['ready'])
        self.assertFalse(basis['estimated_process_readiness']['historically_calibrated'])
        self.assertTrue(basis['estimated_process_readiness']['source_facts_frozen'])
        self.assertFalse(basis['initial_readiness']['ready_for_process_simulation'])

    def test_unbound_profile_reports_missing_estimate_envelope(self):
        battle = next(row['battle'] for row in hi.catalog() if row['profile_id'] == 'AJ15-jizhong')
        basis = builder.historical_basis(battle, force_scope='campaign', termination_mode='objectives')
        self.assertFalse(basis['estimated_process_readiness']['ready'])
        self.assertEqual(basis['estimated_process_readiness']['actor_count'], 0)
        self.assertFalse(basis['initial_readiness']['ready_for_process_simulation'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
