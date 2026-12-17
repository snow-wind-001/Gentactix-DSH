"""AFSIM wall-clock limits are configurable and distinguish cancel from timeout."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import afsim_world, harness_engine as h, main


class AfsimTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.paths = {'state': root / 'state', 'workspace': root / 'workspace'}
        self.paths['state'].mkdir()
        self.world = {
            'current_time': '1938-10-06 00:00',
            'red_units': [{'name': '甲', 'type': '步兵', 'lat': 29.3, 'lng': 115.5}],
            'blue_units': [],
        }
        self.scene = afsim_world.compile_scene(self.world, [], 900)
        self.addCleanup(patch.stopall)
        patch('tools.afsim.launch.layout', return_value=self.paths).start()

    def test_default_and_configured_limits_are_bounded(self):
        with patch.dict('os.environ', {}, clear=False):
            os.environ.pop(afsim_world.AFSIM_TIMEOUT_ENV, None)
            self.assertEqual(afsim_world.afsim_timeout_seconds(), 120.0)
        with patch.dict('os.environ', {afsim_world.AFSIM_TIMEOUT_ENV: '3600'}):
            self.assertEqual(afsim_world.afsim_timeout_seconds(), 3600.0)
            self.assertEqual(afsim_world.afsim_timeout_status(),
                             {'seconds': 3600.0, 'configured': True, 'error': ''})

    def test_invalid_limit_is_reported_and_does_not_silently_change_execution(self):
        with patch.dict('os.environ', {afsim_world.AFSIM_TIMEOUT_ENV: 'not-a-number'}):
            with self.assertRaisesRegex(ValueError, '必须是有限正数'):
                afsim_world.afsim_timeout_seconds()
            status = afsim_world.afsim_timeout_status()
            self.assertEqual(status['seconds'], 120.0)
            self.assertTrue(status['configured'])
            self.assertIn('必须是有限正数', status['error'])

    def test_health_exposes_the_effective_limit_without_starting_afsim(self):
        with patch.dict('os.environ', {afsim_world.AFSIM_TIMEOUT_ENV: '1800'}), \
                patch('tools.afsim.launch.status', return_value={'available': True}):
            payload = main.health()
        self.assertEqual(payload['afsim_execution']['timeout']['seconds'], 1800.0)
        self.assertTrue(payload['afsim_execution']['timeout']['configured'])

    def test_timeout_stops_background_process_and_reports_timeout(self):
        calls = []

        def afsim_call(tool, args):
            self.assertEqual(tool, 'run_mission')
            calls.append(dict(args))
            if args.get('action') == 'stop':
                return {'dispatch_id': 'stop-dispatch', 'payload': {'status': 'stopped'}}
            return {'dispatch_id': 'run-dispatch', 'payload': {'process_id': 'fixture-process'}}

        with patch.dict('os.environ', {afsim_world.AFSIM_TIMEOUT_ENV: '1'}), \
                patch.object(h, 'afsim_call', side_effect=afsim_call), \
                patch.object(afsim_world.time, 'monotonic', side_effect=[0.0, 2.0]):
            with self.assertRaisesRegex(RuntimeError, 'AFSIM运行超时（上限1秒）'):
                afsim_world.run_scene({}, self.scene)
        self.assertEqual(calls[-1], {'action': 'stop', 'process_id': 'fixture-process'})

    def test_cancel_is_reported_separately_from_timeout(self):
        calls = []

        def afsim_call(tool, args):
            calls.append(dict(args))
            if args.get('action') == 'stop':
                return {'dispatch_id': 'stop-dispatch', 'payload': {'status': 'stopped'}}
            return {'dispatch_id': 'run-dispatch', 'payload': {'process_id': 'fixture-process'}}

        with patch.object(h, 'afsim_call', side_effect=afsim_call), \
                patch.object(afsim_world.time, 'monotonic', side_effect=[0.0, 0.0]):
            with self.assertRaisesRegex(RuntimeError, 'AFSIM已取消'):
                afsim_world.run_scene({}, self.scene, cancel_check=lambda: bool(calls))
        self.assertEqual(calls[-1], {'action': 'stop', 'process_id': 'fixture-process'})

    def test_completed_evidence_records_the_limit_used(self):
        log = self.paths['state'] / 'public-stdout.txt'
        identity = next(iter(self.scene['entities']))
        row = self.scene['entities'][identity]
        lat, lng = row['origin']['lat'], row['origin']['lng']
        log.write_text(
            '\n'.join([
                'WSF Version: 2.9.0 fixture', 'GTXCLOCK|900',
                f'GTXPOS|{identity}|{int(lat)}|{round((lat-int(lat))*1e8)}|'
                f'{int(lng)}|{round((lng-int(lng))*1e8)}',
                'Simulation complete',
            ])
        )

        def afsim_call(tool, args):
            if args.get('action') == 'status':
                return {'dispatch_id': 'status-dispatch', 'payload': {
                    'status': 'completed', 'returncode': 0, 'stdout_path': str(log)}}
            return {'dispatch_id': 'run-dispatch', 'payload': {'process_id': 'fixture-process'}}

        with patch.dict('os.environ', {afsim_world.AFSIM_TIMEOUT_ENV: '3600'}), \
                patch.object(h, 'afsim_call', side_effect=afsim_call), \
                patch.object(afsim_world.time, 'monotonic', side_effect=[0.0, 0.0, 1.0]):
            _, evidence = afsim_world.run_scene({}, self.scene)
        self.assertEqual(evidence['timeout_seconds'], 3600.0)
        job = next((self.paths['workspace'] / 'jobs').iterdir())
        result = json.loads((job / 'result.json').read_text())
        self.assertEqual(result['evidence']['timeout_seconds'], 3600.0)


if __name__ == '__main__':
    unittest.main()

