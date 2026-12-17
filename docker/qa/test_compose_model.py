"""Check interpolated Compose settings without starting or pulling images."""
import json
import os
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]


def service(core, **overrides):
    cmd = ['docker', 'compose', '--env-file', os.devnull, '-f', 'docker-compose.yml']
    if core:
        cmd.extend(['-f', 'docker-compose.core.yml'])
    env = {k:v for k,v in os.environ.items() if not k.startswith(('GENTACTIX_', 'COMPOSE_'))}
    result = subprocess.run([*cmd, 'config', '--format', 'json'], cwd=ROOT, check=True,
                            env={**env, **overrides}, capture_output=True, timeout=20)
    return json.loads(result.stdout)['services']['gentactix']


class ComposeModelTests(unittest.TestCase):
    def test_default_model_url_uses_the_configured_host_gateway(self):
        for core in (True, False):
            with self.subTest(core=core):
                value = service(core)
                self.assertIn('host.docker.internal:host-gateway', [host.replace('=', ':', 1) for host in value['extra_hosts']])
                self.assertEqual(value['environment']['GENTACTIX_LLM_BASE_URL'], 'http://host.docker.internal:8081/v1')
                self.assertEqual(value['ports'][0]['host_ip'], '127.0.0.1')
                self.assertTrue(value['read_only'])

    def test_explicit_endpoint_and_model_take_precedence(self):
        for core in (True, False):
            with self.subTest(core=core):
                settings = dict(GENTACTIX_LLM_BASE_URL='https://example.invalid/local/v1', GENTACTIX_LLM_MODEL='local-test')
                env = service(core, **settings)['environment']
                self.assertEqual({name:env[name] for name in settings}, settings)


if __name__ == '__main__':
    unittest.main()
