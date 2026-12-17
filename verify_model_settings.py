"""DSH settings, secret boundaries, clock submission and battle restoration regressions."""
import copy
import errno
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from backend import llm_settings, session_store

try:
    from backend import main, harness_engine as h
    from fastapi.testclient import TestClient
    HAS_SDK = True
except ImportError:
    HAS_SDK = False


def config(**changes):
    value = dict(base_url='http://127.0.0.1:8000/v1', model='test-model', api_key='fixture-placeholder',
                 max_tokens=2048, context_window=16384, timeout_seconds=60)
    value.update(changes)
    return value


class SettingsTests(unittest.TestCase):
    def test_optional_component_inspection_requires_files_and_supported_platform(self):
        from tools.afsim.launch import layout, status
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'GENTACTIX_AFSIM_ROOT': ''}):
            paths = layout(Path(directory))
            required = [paths['mission'], paths['mcp'], paths['wine'],
                        paths['prefix'] / 'drive_c/windows/system32/zlib1.dll']
            for path in required:
                path.mkdir(parents=True)
            report = status(paths, platform='linux')
            self.assertFalse(report['available'])
            self.assertEqual(set(report['missing']), set(map(str, required)))
            for path in required:
                path.rmdir()
                path.touch()
            report = status(paths, platform='linux')
            self.assertTrue(report['available'])
            self.assertFalse(report['verified'])
            unsupported = status(paths, platform='darwin')
            self.assertEqual(unsupported['mode'], 'unsupported')
            self.assertFalse(unsupported['available'])

    def test_vllm_preset_respects_local_configuration_without_mutating_defaults(self):
        from types import SimpleNamespace
        preset = next(row for row in llm_settings.PRESETS if row['id'] == 'vllm')
        for url in ('http://host.docker.internal:8081/v1', 'https://example.invalid/custom/v1',
                    'https://api.deepseek.com/anthropic'):
            runtime = SimpleNamespace(LLM_BASE_URL=url, LLM_MODEL='sample', LLM_API_KEY='',
                                      LLM_MAX_TOKENS=2048, CONTEXT_WINDOW=16384, REQUEST_TIMEOUT_SECONDS=60)
            active = next(row for row in llm_settings.current(runtime)['presets'] if row['id'] == 'vllm')
            self.assertEqual(active['base_url'], preset['base_url'] if 'api.deepseek.com' in url else url)
        self.assertEqual(preset['base_url'], 'http://127.0.0.1:8000/v1')
        self.assertEqual(preset['model'], 'qwen3.8-flash-next-iq3_s')

    def test_invalid_schema_is_not_reported_as_missing_decryption_key(self):
        from cryptography.fernet import Fernet
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(llm_settings,'CONFIG_PATH',Path(directory)/'llm.enc'), \
             patch.object(llm_settings,'KEY_PATH',Path(directory)/'vault.key'):
            llm_settings.KEY_PATH.write_bytes(Fernet.generate_key())
            value=config(role_policies={'future-role':{'max_tokens':2048,'reasoning_effort':'medium'}})
            llm_settings.CONFIG_PATH.write_bytes(llm_settings.HEADER+llm_settings._cipher().encrypt(json.dumps(value).encode()))
            before=llm_settings.CONFIG_PATH.read_bytes()
            self.assertIsNone(llm_settings.load())
            self.assertIn('字段校验失败',llm_settings.LOAD_ERROR)
            self.assertNotIn('密钥缺失',llm_settings.LOAD_ERROR)
            self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(),before)

    @unittest.skipUnless(HAS_SDK,'requires backend SDK')
    def test_unreadable_saved_configuration_cannot_silently_launch_default_localhost(self):
        with patch.object(h,'_LLM_LOAD_ERROR','配置字段校验失败',create=True), \
             patch.object(h,'_harness',None),patch.object(h,'DeepSeekHarness') as constructor:
            with self.assertRaisesRegex(RuntimeError,'配置'):
                h.get_harness()
            constructor.assert_not_called()

    def test_openai_compatible_runtime_keeps_requested_effort_and_native_adapter(self):
        from backend.llm_transport import provider_overlay
        rows = provider_overlay('http://127.0.0.1:8000/v1', 'test-model', 262144, 65536)
        self.assertEqual(rows[0], {'id': 'llm-deepseek', 'disabled': True})
        plugin = rows[1]['insert'][0]
        self.assertEqual(plugin['name'], '@deepseek-ai/dsh-llm-pi-ai')
        route = plugin['config']['providers']['deepseek-official']
        self.assertEqual(route['api'], 'openai-completions')
        self.assertEqual(route['apiKeyEnv'], 'DEEPSEEK_API_KEY')
        self.assertNotIn('apiKey', route)
        model = route['models'][0]
        self.assertEqual(model['reasoningEfforts'], {v: v for v in ('low', 'medium', 'high', 'xhigh')})
        self.assertEqual((model['contextWindow'], model['maxTokens']), (262144, 65536))
        self.assertEqual(provider_overlay('https://api.deepseek.com/anthropic', 'deepseek-flash', 262144, 65536), [])
        self.assertEqual(provider_overlay('https://proxy.example/anthropic', 'deepseek-flash', 262144, 65536), [])

    def test_model_catalog_distinguishes_absent_id_from_unavailable_evidence(self):
        from backend.llm_transport import model_catalog_status
        with patch('backend.llm_transport.http.client.HTTPConnection') as transport:
            connection = transport.return_value
            response = connection.getresponse.return_value
            samples = [
                (200, {'data': [{'id': 'configured-model'}]}, 'listed'),
                (200, {'data': [{'id': 'default-model'}]}, 'not_listed'),
                (200, {'data': [{'id': 'default-model'}], 'has_more': True}, 'unavailable'),
                (200, {'data': [{'unrecognized': 'entry'}]}, 'unavailable'),
                (200, {'data': []}, 'unavailable'),
                (302, {}, 'unavailable'),
                (404, {}, 'unavailable'),
            ]
            for status, payload, outcome in samples:
                with self.subTest(status=status, outcome=outcome):
                    response.status = status
                    response.read.return_value = json.dumps(payload).encode()
                    self.assertEqual(model_catalog_status('http://127.0.0.1:8080/v1',
                        'configured-model', 'fixture-token'), outcome)
            self.assertEqual(transport.call_count, len(samples))
            self.assertEqual(connection.close.call_count, len(samples))
            self.assertEqual(connection.request.call_args.args, ('GET', '/v1/models'))
            self.assertEqual(connection.request.call_args.kwargs['headers']['Authorization'], 'Bearer fixture-token')
            connection.request.side_effect = TimeoutError('fixture')
            self.assertEqual(model_catalog_status('http://127.0.0.1:8080/v1', 'configured-model', ''), 'unavailable')
        with patch('backend.llm_transport.http.client.HTTPSConnection') as transport:
            self.assertEqual(model_catalog_status('https://example.test/anthropic', 'configured-model', ''), 'not_applicable')
            transport.assert_not_called()

    def test_bad_endpoint_and_budget_rejected(self):
        for url in ('file:///tmp/model', 'https://user:pass@example.org/v1', 'https://example.org/v1?key=test'):
            value = config(); value['base_url'] = url
            with self.assertRaises(ValueError): llm_settings.validate(value)
        value = config(); value['max_tokens'] = 32768
        with self.assertRaises(ValueError): llm_settings.validate(value)

    def test_official_deepseek_legacy_endpoint_migrates_to_messages(self):
        for endpoint in ('https://api.deepseek.com', 'https://api.deepseek.com/v1'):
            value = config(base_url=endpoint, model='deepseek-flash')
            self.assertEqual(llm_settings.validate(value)['base_url'],
                             'https://api.deepseek.com/anthropic')
        value = config(base_url='https://gateway.example/v1')
        self.assertEqual(llm_settings.validate(value)['base_url'], 'https://gateway.example/v1')

    def test_settings_reject_unusable_ports_and_raw_url_delimiters(self):
        for address in ('http://localhost:0/v1', 'http://localhost:65536/v1', 'http://localhost:abc/v1',
                        'http://localhost:/v1', 'http://[::1/v1', 'http://[::1]oops/v1',
                        'http://local host/v1', 'http://local\thost/v1', 'http://localhost/v1?',
                        'http://localhost/v1#'):
            with self.subTest(address=address), self.assertRaisesRegex(ValueError, 'API地址'):
                llm_settings.validate(config(base_url=address))
        for address in ('http://localhost/v1', 'https://model.example:65535/api', 'http://[::1]:8080/v1',
                        'http://[::1]/v1', 'https://model.example/llm%20api/v1'):
            with self.subTest(address=address):
                self.assertEqual(llm_settings.validate(config(base_url='  '+address+'/  '))['base_url'], address)

    def test_legacy_vault_load_preserves_secret_during_endpoint_migration(self):
        from cryptography.fernet import Fernet
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(llm_settings, 'CONFIG_PATH', Path(directory) / 'llm.enc'), \
             patch.object(llm_settings, 'KEY_PATH', Path(directory) / 'vault.key'):
            llm_settings.KEY_PATH.write_bytes(Fernet.generate_key())
            legacy = config(base_url='https://api.deepseek.com/v1', model='deepseek-flash')
            payload = json.dumps(legacy).encode('utf-8')
            llm_settings.CONFIG_PATH.write_bytes(
                llm_settings.HEADER + llm_settings._cipher().encrypt(payload))
            loaded = llm_settings.load()
            self.assertEqual(loaded['base_url'], 'https://api.deepseek.com/anthropic')
            self.assertEqual(loaded['api_key'], 'fixture-placeholder')

    def test_legacy_vault_with_unusable_endpoint_is_not_applied_or_erased(self):
        from cryptography.fernet import Fernet
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(llm_settings, 'CONFIG_PATH', Path(directory) / 'llm.enc'), \
             patch.object(llm_settings, 'KEY_PATH', Path(directory) / 'vault.key'), \
             patch.object(llm_settings, 'LOAD_ERROR', ''):
            llm_settings.KEY_PATH.write_bytes(Fernet.generate_key())
            payload = json.dumps(config(base_url='http://localhost:0/v1')).encode('utf-8')
            original = llm_settings.HEADER + llm_settings._cipher().encrypt(payload)
            llm_settings.CONFIG_PATH.write_bytes(original)
            self.assertIsNone(llm_settings.load())
            self.assertIn('字段校验失败', llm_settings.LOAD_ERROR)
            self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), original)
            llm_settings.save(config())
            self.assertEqual(llm_settings.load()['base_url'], config()['base_url'])
            self.assertEqual(llm_settings.CONFIG_PATH.with_suffix('.enc.unreadable').read_bytes(), original)

    def test_secret_saved_privately_and_not_in_public_config(self):
        from types import SimpleNamespace
        fake = SimpleNamespace(LLM_BASE_URL='http://127.0.0.1:8000/v1', LLM_MODEL='old',
            LLM_API_KEY='fixture-only-secret', LLM_MAX_TOKENS=2048, CONTEXT_WINDOW=16384,
            REQUEST_TIMEOUT_SECONDS=60, close_harness=lambda: None)
        with tempfile.TemporaryDirectory() as directory, patch.object(llm_settings, 'CONFIG_PATH', Path(directory) / 'llm.enc'), \
             patch.object(llm_settings, 'KEY_PATH', Path(directory) / 'user' / 'vault.key'):
            value = config(); value['api_key'] = None
            result = llm_settings.apply(fake, value)
            self.assertNotIn('fixture-only-secret', json.dumps(result))
            self.assertTrue(result['api_key_configured'])
            self.assertEqual(llm_settings.CONFIG_PATH.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(b'fixture-only-secret', llm_settings.CONFIG_PATH.read_bytes())
            self.assertNotIn(b'127.0.0.1', llm_settings.CONFIG_PATH.read_bytes())
            self.assertEqual(llm_settings.load()['api_key'], 'fixture-only-secret')
            self.assertEqual(llm_settings.KEY_PATH.stat().st_mode & 0o777, 0o600)
            value['base_url'] = 'https://api.deepseek.com/anthropic'; value['model'] = 'deepseek-v4-flash'
            result = llm_settings.apply(fake, value)
            self.assertFalse(result['api_key_configured'])
            self.assertEqual(fake.LLM_API_KEY, '')
            self.assertEqual(result['model'], 'deepseek-v4-flash')

    def test_tampered_or_wrong_key_vault_keeps_ui_recoverable(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(llm_settings, 'CONFIG_PATH', Path(directory) / 'llm.enc'), \
             patch.object(llm_settings, 'KEY_PATH', Path(directory) / 'user' / 'vault.key'):
            llm_settings.save(config())
            original = llm_settings.CONFIG_PATH.read_bytes()
            llm_settings.CONFIG_PATH.write_bytes(original[:-10] + b'corrupted!')
            self.assertIsNone(llm_settings.load())
            self.assertIn('无法读取', llm_settings.LOAD_ERROR)
            self.assertTrue(llm_settings.CONFIG_PATH.exists())
            llm_settings.CONFIG_PATH.write_bytes(original)
            llm_settings.KEY_PATH.unlink()
            self.assertIsNone(llm_settings.load())
            llm_settings.save(config())
            self.assertTrue(llm_settings.CONFIG_PATH.with_suffix('.enc.unreadable').exists())
            self.assertEqual(llm_settings.load()['model'], 'test-model')

    def test_first_key_write_failure_does_not_leave_an_empty_key(self):
        with tempfile.TemporaryDirectory() as directory:
            key, vault = Path(directory)/'private/vault.key', Path(directory)/'settings.enc'
            with patch.multiple(llm_settings, CONFIG_PATH=vault, KEY_PATH=key, LOAD_ERROR=''):
                with patch.object(llm_settings.os, 'fsync', side_effect=OSError(errno.ENOSPC, 'fixture')):
                    with self.assertRaisesRegex(llm_settings.ConfigWriteError, '空间或配额不足'):
                        llm_settings.save(config())
                self.assertFalse(key.exists())
                self.assertFalse(vault.exists())
                self.assertFalse(list(key.parent.glob('*.tmp')))
                llm_settings.save(config())
                self.assertEqual(llm_settings.load()['model'], 'test-model')

    def test_recover_legacy_empty_key_only_without_an_existing_vault(self):
        with tempfile.TemporaryDirectory() as directory:
            key, vault = Path(directory)/'vault.key', Path(directory)/'settings.enc'
            key.touch(mode=0o600)
            with patch.multiple(llm_settings, CONFIG_PATH=vault, KEY_PATH=key, LOAD_ERROR=''):
                llm_settings.save(config())
                self.assertEqual(len(key.read_bytes()), 44)
                self.assertEqual(llm_settings.load()['model'], 'test-model')
                encrypted = vault.read_bytes()
                key.write_bytes(b'')
                with self.assertRaisesRegex(llm_settings.ConfigWriteError, '密钥文件为空'):
                    llm_settings.save(config(timeout_seconds=90))
                self.assertEqual(vault.read_bytes(), encrypted)
                self.assertEqual(key.read_bytes(), b'')

    def test_first_key_keeps_another_projects_publication(self):
        from cryptography.fernet import Fernet

        with tempfile.TemporaryDirectory() as directory:
            key, vault = Path(directory)/'vault.key', Path(directory)/'settings.enc'
            winner = Fernet.generate_key()

            def peer_link(source, destination):
                self.assertEqual(destination, key)
                self.assertNotEqual(source.read_bytes(), b'')
                key.write_bytes(winner)
                raise FileExistsError(errno.EEXIST, 'peer completed publication')

            with patch.multiple(llm_settings, CONFIG_PATH=vault, KEY_PATH=key, LOAD_ERROR=''), \
                    patch.object(llm_settings.os, 'link', side_effect=peer_link):
                llm_settings.save(config())
                self.assertEqual(key.read_bytes(), winner)
                self.assertEqual(llm_settings.load()['model'], 'test-model')

    def test_first_key_supports_a_filesystem_without_hard_links(self):
        with tempfile.TemporaryDirectory() as directory:
            key, vault = Path(directory)/'private/vault.key', Path(directory)/'settings.enc'
            with patch.multiple(llm_settings, CONFIG_PATH=vault, KEY_PATH=key, LOAD_ERROR=''), \
                    patch.object(llm_settings.os, 'link', side_effect=OSError(errno.EOPNOTSUPP, 'fixture')):
                llm_settings.save(config())
                self.assertEqual(llm_settings.load()['model'], 'test-model')
                self.assertEqual(key.stat().st_mode & 0o777, 0o600)

    @unittest.skipIf(llm_settings.fcntl is None, 'POSIX shared key lock')
    def test_shared_key_writer_blocks_initialization_from_another_vault(self):
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / 'shared.key'
            first = Path(directory) / 'first' / 'settings.enc'
            second = Path(directory) / 'second' / 'settings.enc'
            with patch.multiple(llm_settings, KEY_PATH=key, LOAD_ERROR=''):
                with llm_settings._private_writer(key), patch.object(llm_settings, 'CONFIG_PATH', first):
                    with self.assertRaises(llm_settings.ConfigBusy):
                        llm_settings.save(config())
                    self.assertFalse(first.exists())
                    self.assertFalse(key.exists())
                with patch.object(llm_settings, 'CONFIG_PATH', first):
                    llm_settings.save(config(model='first-project'))
                shared = key.read_bytes()
                with patch.object(llm_settings, 'CONFIG_PATH', second):
                    llm_settings.save(config(model='second-project'))
                    self.assertEqual(llm_settings.load()['model'], 'second-project')
                with patch.object(llm_settings, 'CONFIG_PATH', first):
                    self.assertEqual(llm_settings.load()['model'], 'first-project')
                self.assertEqual(key.read_bytes(), shared)

    def test_dangling_local_key_reference_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            key, missing, vault = (Path(directory)/leaf for leaf in ('vault.key', 'not-mounted', 'settings.enc'))
            key.symlink_to(missing)
            with patch.multiple(llm_settings, CONFIG_PATH=vault, KEY_PATH=key, LOAD_ERROR=''):
                with self.assertRaises(llm_settings.ConfigWriteError):
                    llm_settings.save(config())
                self.assertTrue(key.is_symlink())
                self.assertFalse(vault.exists())
                self.assertFalse(missing.exists())

    def test_role_budget_and_explicit_key_clear(self):
        from types import SimpleNamespace
        fake = SimpleNamespace(LLM_BASE_URL='http://127.0.0.1:8000/v1', LLM_MODEL='old',
            LLM_API_KEY='fixture-secret', LLM_MAX_TOKENS=2048, CONTEXT_WINDOW=16384,
            REQUEST_TIMEOUT_SECONDS=60, close_harness=lambda: None)
        with tempfile.TemporaryDirectory() as directory, patch.object(llm_settings, 'CONFIG_PATH', Path(directory) / 'llm.enc'), \
             patch.object(llm_settings, 'KEY_PATH', Path(directory) / 'vault.key'):
            value = config(api_key=None, clear_api_key=True,
                role_policies={'chat': {'max_tokens': 512, 'reasoning_effort': 'low'}}, max_steps=4, max_tool_calls=2)
            llm_settings.apply(fake, value)
            self.assertEqual(fake.LLM_API_KEY, '')
            self.assertEqual(llm_settings.load()['role_policies']['chat']['reasoning_effort'], 'low')
            value['role_policies']['chat']['max_tokens'] = 0
            with self.assertRaises(ValueError): llm_settings.validate(value)


@unittest.skipUnless(HAS_SDK, 'DSH API checks require the desktop dependencies')
class SettingsApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': self.directory.name + '/sessions',
            'GENTACTIX_TRACE_DIR': self.directory.name + '/traces'}); self.env.start()
        self.path = patch.object(llm_settings, 'CONFIG_PATH', Path(self.directory.name) / 'llm.enc'); self.path.start()
        self.key_path = patch.object(llm_settings, 'KEY_PATH', Path(self.directory.name) / 'keys' / 'vault.key'); self.key_path.start()
        self.load_error = patch.object(llm_settings, 'LOAD_ERROR', ''); self.load_error.start()
        self.stamp = patch.object(main, '_MODEL_CONFIG_STAMP', llm_settings.configuration_stamp()); self.stamp.start()
        self.revision = patch.object(main, '_MODEL_CONFIG_REVISION', main._MODEL_CONFIG_REVISION); self.revision.start()
        self.original = {k: copy.deepcopy(getattr(h, k)) for k in ('LLM_BASE_URL', 'LLM_MODEL', 'LLM_API_KEY', 'LLM_MAX_TOKENS', 'CONTEXT_WINDOW', 'REQUEST_TIMEOUT_SECONDS', 'ROLE_POLICIES', 'RUNTIME_MAX_STEPS', 'RUNTIME_MAX_TOOL_CALLS', '_LLM_LOAD_ERROR')}
        main._SESSIONS.clear(); self.client = TestClient(main.app)

    def tearDown(self):
        for key, value in self.original.items(): setattr(h, key, value)
        main._SESSIONS.clear(); self.revision.stop(); self.stamp.stop(); self.load_error.stop(); self.path.stop(); self.key_path.stop(); self.env.stop(); self.directory.cleanup()

    def test_default_config_is_actual_runtime_without_key(self):
        value = self.client.get('/api/llm/config').json()
        self.assertEqual(value['model'], h.LLM_MODEL)
        self.assertEqual(value['base_url'], h.LLM_BASE_URL)
        self.assertNotIn('api_key', value)

    def test_invalid_service_address_keeps_vault_and_active_revision(self):
        path = '/api/llm/config'
        saved = self.client.put(path, json=config()).json()
        vault = llm_settings.CONFIG_PATH.read_bytes()
        with patch.object(h, 'close_harness') as close:
            response = self.client.put(path, json=config(base_url='http://localhost:0/v1',
                api_key=None, expected_configuration_revision=saved['configuration_revision']))
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIn('端口', response.json()['detail'])
        self.assertEqual(self.client.get(path).json(), saved)
        self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), vault)
        close.assert_not_called()

    def test_peer_config_refresh_does_not_interrupt_active_local_model_work(self):
        path = '/api/llm/config'
        initial = self.client.put(path, json=config(model='local-fixture')).json()
        llm_settings.save(config(model='peer-fixture'))
        vault = llm_settings.CONFIG_PATH.read_bytes()
        with patch.object(h, 'close_harness') as close:
            main._OP_LOCK.acquire()
            try:
                blocked = self.client.get(path)
                self.assertEqual(blocked.status_code, 409)
                self.assertEqual(h.LLM_MODEL, 'local-fixture')
                close.assert_not_called()
            finally:
                main._OP_LOCK.release()
            new = self.client.get(path).json()
            close.assert_called_once()
        self.assertEqual(new['model'], 'peer-fixture')
        self.assertNotEqual(new['configuration_revision'], initial['configuration_revision'])
        self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), vault)

    def test_health_reports_peer_repair_and_key_removal_without_stopping_active_model(self):
        path = llm_settings.CONFIG_PATH
        path.write_bytes(b'unreadable model config fixture')
        self.client.get('/api/llm/config').raise_for_status()
        self.assertFalse(self.client.get('/api/health').json()['model_config']['ready'])
        initial_error, stamp = llm_settings.LOAD_ERROR, main._MODEL_CONFIG_STAMP
        llm_settings.save(config(model='fixture-repair'))
        vault, key_path = path.read_bytes(), llm_settings.KEY_PATH
        key_copy = key_path.with_name('test-parked-key')
        prior_error = llm_settings.LOAD_ERROR
        with patch.object(h, '_harness', object()), patch.object(h, 'close_harness') as close:
            main._OP_LOCK.acquire()
            try:
                ready = self.client.get('/api/health').json()
                self.assertEqual(ready['model_config'], {'ready':True, 'error':''})
                self.assertTrue(ready['harness_started'])
                key_path.rename(key_copy)
                missing_key = self.client.get('/api/health').json()
                self.assertFalse(missing_key['model_config']['ready'])
                self.assertTrue(missing_key['harness_started'])
                self.assertIn('密钥', missing_key['model_config']['error'])
                key_copy.rename(key_path)
                self.assertTrue(self.client.get('/api/health').json()['model_config']['ready'])
                close.assert_not_called()
            finally:
                main._OP_LOCK.release()
        self.assertEqual(h._LLM_LOAD_ERROR, initial_error)
        self.assertEqual(llm_settings.LOAD_ERROR, prior_error)
        self.assertEqual(main._MODEL_CONFIG_STAMP, stamp)
        self.assertEqual(path.read_bytes(), vault)

    def test_revision_guards_save_and_test_without_revealing_credentials(self):
        path = '/api/llm/config'
        original = self.client.get(path).json()['configuration_revision']
        self.assertRegex(original, r'^[0-9a-f]{32}$')
        first = self.client.put(path, json=config(model='latest-config', expected_configuration_revision=original))
        self.assertEqual(first.status_code, 200, first.text)
        current = first.json()['configuration_revision']
        self.assertNotEqual(current, original)
        self.assertNotIn('expected_configuration_revision', llm_settings.load())
        encrypted = llm_settings.CONFIG_PATH.read_bytes()

        stale = self.client.put(path, json=config(model='outdated-config', api_key='discarded-placeholder',
                                                  expected_configuration_revision=original))
        self.assertEqual(stale.status_code, 409, stale.text)
        self.assertEqual(stale.json()['detail']['code'], 'llm_config_revision_changed')
        self.assertNotIn('discarded-placeholder', stale.text)
        self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), encrypted)
        self.assertEqual(self.client.get(path).json()['configuration_revision'], current)
        self.assertEqual(h.LLM_MODEL, 'latest-config')

        with patch('backend.llm_transport.model_catalog_status') as catalog, patch.object(h, '_run_brain') as call:
            test = self.client.post('/api/llm/test', json={'expected_configuration_revision': original})
        self.assertEqual(test.status_code, 409)
        self.assertEqual(test.json()['detail']['code'], 'llm_config_revision_changed')
        catalog.assert_not_called()
        call.assert_not_called()

        with patch.object(llm_settings, 'save', side_effect=llm_settings.ConfigWriteError('fixture')):
            failed = self.client.put(path, json=config(expected_configuration_revision=current))
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(failed.json()['detail']['code'], 'llm_config_write_rejected')
        self.assertEqual(self.client.get(path).json()['configuration_revision'], current)
        self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), encrypted)

    def test_conflicting_key_update_keeps_active_key_and_encrypted_vault(self):
        initial = config(api_key='initial-test-secret')
        self.assertEqual(self.client.put('/api/llm/config', json=initial).status_code, 200)
        encrypted = llm_settings.CONFIG_PATH.read_bytes()
        with patch.object(h, 'close_harness') as close:
            failed = self.client.put('/api/llm/config', json=config(api_key='replacement-test-secret', clear_api_key=True))
            self.assertEqual(failed.status_code, 422)
            self.assertIn('不能同时提交', failed.json()['detail'])
            self.assertNotIn('replacement-test-secret', failed.text)
            self.assertEqual(llm_settings.CONFIG_PATH.read_bytes(), encrypted)
            self.assertEqual(llm_settings.load()['api_key'], 'initial-test-secret')
            self.assertEqual(h.LLM_API_KEY, 'initial-test-secret')
            close.assert_not_called()
            updated = self.client.put('/api/llm/config', json=config(api_key='replacement-test-secret'))
            self.assertEqual(updated.status_code, 200)
            self.assertTrue(updated.json()['api_key_configured'])
            self.assertEqual(llm_settings.load()['api_key'], 'replacement-test-secret')
            cleared = self.client.put('/api/llm/config', json=config(api_key=None, clear_api_key=True))
            self.assertEqual(cleared.status_code, 200)
            self.assertFalse(cleared.json()['api_key_configured'])
            self.assertEqual(llm_settings.load()['api_key'], '')

    def test_optional_probe_failure_does_not_hide_backend_health(self):
        with patch('tools.afsim.launch.status', side_effect=OSError('private fixture location')), \
                patch.object(h, 'get_harness') as runtime:
            reply = self.client.get('/api/health')
        self.assertEqual(reply.status_code, 200)
        result = reply.json()
        self.assertEqual(result['status'], 'ok')
        self.assertTrue(result['afsim']['probe_error'])
        self.assertFalse(result['afsim']['available'])
        self.assertFalse(result['afsim']['verified'])
        self.assertIn('model_config', result)
        self.assertNotIn('private fixture location', reply.text)
        runtime.assert_not_called()

    def test_model_config_error_blocks_only_model_explanation_not_fixed_archive_reader(self):
        body = {'scenario':'固定史料读取测试',
                'battle':'抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
                'product_mode':'analysis', 'simulation_mode':'replay',
                'historical_source_version':'1.2.4'}
        with patch.object(h, '_LLM_LOAD_ERROR', '测试夹具：无法读取配置'), \
                patch.object(h, 'get_harness') as runtime:
            rejected = self.client.post('/api/sessions', json=body)
            self.assertEqual(rejected.status_code, 503)
            self.assertIn('未创建讲解会话', rejected.json()['detail'])
            self.assertFalse(main._SESSIONS)
            self.assertFalse(list(session_store.directory().glob('*.json')))
            created = self.client.post('/api/sessions', json={**body,'history_source_only':True})
            self.assertEqual(created.status_code, 200, created.text)
            sid = created.json()['session_id']
            opened = self.client.post(f'/api/sessions/{sid}/init')
            self.assertEqual(opened.status_code, 200, opened.text)
            self.assertEqual(opened.json()['war_state']['history_replay']['cursor'],0)
            runtime.assert_not_called()

    def test_failed_vault_replacement_keeps_the_unreadable_config_and_allows_retry(self):
        path = llm_settings.CONFIG_PATH
        original = b'unreadable QA vault'
        path.write_bytes(original)
        main._MODEL_CONFIG_STAMP = llm_settings.configuration_stamp()
        replace = os.replace

        def fail_publication(source, destination):
            if destination == path:
                raise OSError('injected final rename failure')
            replace(source, destination)

        initial_error = llm_settings.read_snapshot()[1]
        with patch.object(llm_settings, 'LOAD_ERROR', initial_error), \
                patch.object(h, '_LLM_LOAD_ERROR', initial_error), \
                patch.object(h, 'close_harness') as close:
            previous = self.client.get('/api/llm/config').json()
            with patch.object(llm_settings.os, 'replace', side_effect=fail_publication):
                failed = self.client.put('/api/llm/config', json=config())
            self.assertEqual(failed.status_code, 503)
            self.assertEqual(failed.json()['detail']['code'], 'llm_config_write_rejected')
            self.assertIn('原配置未改动', failed.json()['detail']['message'])
            self.assertNotIn('injected final rename failure', failed.text)
            self.assertEqual(self.client.get('/api/llm/config').json(), previous)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(path.with_suffix('.enc.unreadable').read_bytes(), original)
            self.assertEqual(list(path.parent.glob('*.tmp')), [])
            self.assertIsNone(llm_settings.load())
            self.assertTrue(llm_settings.LOAD_ERROR)
            close.assert_not_called()
            retried = self.client.put('/api/llm/config', json=config())
            self.assertEqual(retried.status_code, 200, retried.text)
            self.assertNotIn('api_key', retried.json())
            self.assertEqual(llm_settings.load()['model'], 'test-model')
            self.assertEqual(path.with_suffix('.enc.unreadable').read_bytes(), original)
            close.assert_called_once()

    def test_connection_cannot_pass_using_an_unlisted_fallback_model(self):
        with patch.object(h, '_LLM_LOAD_ERROR', ''), \
                patch('backend.llm_transport.model_catalog_status', return_value='not_listed'), \
                patch.object(h, '_run_brain') as run:
            response = self.client.post('/api/llm/test')
        self.assertEqual(response.status_code, 502)
        self.assertIn('模型清单未列出当前模型 ID', response.json()['detail'])
        run.assert_not_called()

    def test_connection_reports_when_the_provider_catalog_cannot_be_checked(self):
        from types import SimpleNamespace
        result = SimpleNamespace(finish_reason='completed', final_response='{"status":"ok"}')
        for status in ('unavailable', 'not_applicable', 'listed'):
            with self.subTest(status=status), patch.object(h, '_LLM_LOAD_ERROR', ''), \
                    patch('backend.llm_transport.model_catalog_status', return_value=status), \
                    patch.object(h, '_run_brain', return_value=result):
                response = self.client.post('/api/llm/test')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['model_catalog_status'], status)

    def test_connection_does_not_probe_the_default_when_config_is_unreadable(self):
        with patch.object(h, '_LLM_LOAD_ERROR', '配置无法解密'), \
                patch('backend.llm_transport.model_catalog_status') as discovery, \
                patch.object(h, '_run_brain', side_effect=h.HarnessRunError('配置无法解密')):
            response = self.client.post('/api/llm/test')
        self.assertEqual(response.status_code, 502)
        self.assertIn('配置无法解密', response.json()['detail'])
        discovery.assert_not_called()

    def test_update_applies_dsh_parameters_and_retains_battle(self):
        session = main._new_session('fixture', '15分钟', False, None, False, False)
        main._SESSIONS[session['id']] = session
        before = copy.deepcopy(session)
        with patch.object(h, 'close_harness') as close:
            response = self.client.put('/api/llm/config', json=config())
        self.assertEqual(response.status_code, 200, response.text)
        close.assert_called_once()
        self.assertEqual(h.LLM_MODEL, 'test-model')
        self.assertEqual(h.role_policy('strategist')['max_tokens'], 2048)
        self.assertEqual(main._SESSIONS[session['id']], before)

    def test_role_settings_apply_and_survive_reload(self):
        value = config(); value.update(role_policies={'chat': {'max_tokens': 512, 'reasoning_effort': 'low'}}, max_steps=3, max_tool_calls=2)
        with patch.object(h, 'close_harness'):
            response = self.client.put('/api/llm/config', json=value)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(h.role_policy('chat')['max_tokens'], 512)
        self.assertEqual(h.role_policy('chat')['reasoning_effort'], 'low')
        self.assertEqual(h.role_policy('chat')['max_steps'], 3)
        self.assertEqual(h.role_policy('chat')['max_tool_calls'], 2)
        self.assertEqual(llm_settings.load()['role_policies'], value['role_policies'])

    def test_engine_default_and_explicit_effort_and_budget_caps(self):
        with patch.object(h, 'ROLE_POLICIES', {}), patch.object(h, 'LLM_MAX_TOKENS', 32768), \
             patch.dict(os.environ, {'GENTACTIX_ENGINE_REASONING_EFFORT': '', 'GENTACTIX_ENGINE_MAX_TOKENS': '32768'}):
            self.assertEqual(h.role_policy('engine')['reasoning_effort'], 'medium')
            self.assertEqual(h.role_policy('engine')['max_tokens'], 32768)
            h.ROLE_POLICIES['engine'] = {'max_tokens': 16384, 'reasoning_effort': None}
            self.assertIsNone(h.role_policy('engine')['reasoning_effort'])
            self.assertEqual(h.role_policy('engine')['max_tokens'], 16384)
            h.ROLE_POLICIES['engine']['reasoning_effort'] = 'high'
            self.assertEqual(h.role_policy('engine')['reasoning_effort'], 'high')
            h.LLM_MAX_TOKENS = 8192
            self.assertEqual(h.role_policy('engine')['max_tokens'], 8192)

    def test_high_effort_64k_configuration_survives_save(self):
        value = config()
        value.update(max_tokens=65536, context_window=262144,
                     role_policies={'engine': {'max_tokens': 65536, 'reasoning_effort': 'high'}})
        with patch.object(h, 'close_harness'):
            response = self.client.put('/api/llm/config', json=value)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['max_tokens'], 65536)
        self.assertEqual(response.json()['role_policies']['engine'], value['role_policies']['engine'])
        self.assertEqual(llm_settings.load()['role_policies']['engine'], value['role_policies']['engine'])

    def test_all_product_roles_default_medium_and_native_builder_roles_are_editable(self):
        roles=('engine','strategist','chat','planner','causal','counterfactual','scenario-builder','map-annotator')
        with patch.object(h,'ROLE_POLICIES',{}),patch.dict(os.environ,{f'GENTACTIX_{r.upper()}_REASONING_EFFORT':'' for r in roles}):
            self.assertTrue(all(h.role_policy(r)['reasoning_effort']=='medium' for r in roles))
        value=config();value['role_policies']={r:{'max_tokens':4096,'reasoning_effort':'medium'} for r in roles}
        with patch.object(h,'close_harness'):
            result=self.client.put('/api/llm/config',json=value)
        self.assertEqual(result.status_code,200,result.text)
        self.assertTrue(all(result.json()['role_policies'][r]['reasoning_effort']=='medium' for r in roles))

    def test_exhausted_output_cannot_commit_even_parseable_json(self):
        from types import SimpleNamespace
        session = main._new_session('预算验收', '15分钟', False, None, False, False)
        session['war_state'] = {'current_time': '1952-10-14 04:00', 'red_units': [], 'blue_units': []}
        main._SESSIONS[session['id']] = session
        before = copy.deepcopy(session)
        result = SimpleNamespace(finish_reason='max-tokens',
            final_response=json.dumps({'updated_state': {'current_time': '1952-10-14 04:15', 'red_units': [], 'blue_units': []}}),
            events=[{'type': 'assistant/message', 'data': {'usage': {'outputTokens': 16384}}}])
        with patch.object(h, 'get_ai_response_with_retry', side_effect=lambda *a, **kw: h._gate(result)):
            response = self.client.post(f"/api/sessions/{session['id']}/next")
        self.assertEqual(response.status_code, 502)
        self.assertIn('16384', response.text)
        self.assertIn('全局与当前角色', response.text)
        for field in ('war_state', 'turn_count', 'history', 'trajectory'):
            self.assertEqual(session[field], before[field])

    def test_busy_or_foreign_origin_cannot_change_config(self):
        main._OP_LOCK.acquire()
        try:
            self.assertEqual(self.client.put('/api/llm/config', json=config()).status_code, 409)
        finally: main._OP_LOCK.release()
        self.assertEqual(self.client.put('/api/llm/config', json=config(), headers={'Origin': 'https://example.org'}).status_code, 403)
        self.assertFalse(llm_settings.CONFIG_PATH.exists())

    def test_105_minute_candidate_rejected_atomically(self):
        session = main._new_session('上甘岭', '15分钟', False, None, False, False)
        session['scenario_input'] = '上甘岭'
        session['war_state'] = {'current_time': '1952-10-14 04:00', 'red_units': [], 'blue_units': []}
        main._SESSIONS[session['id']] = session
        before = copy.deepcopy(session)
        with patch.object(h, 'get_ai_response_with_retry', return_value={'updated_state': {
                'current_time': '1952-10-14 05:45', 'red_units': [], 'blue_units': []}}):
            response = self.client.post(f"/api/sessions/{session['id']}/next")
        self.assertEqual(response.status_code, 502)
        self.assertIn('04:15', response.text)
        for key in ('war_state', 'turn_count', 'history', 'trajectory'):
            self.assertEqual(session[key], before[key])

    def test_export_import_checkpoint_roundtrip(self):
        session = main._new_session('fixture', '15分钟', False, None, False, False)
        session.update(scenario_input='fixture', war_state={'current_time': '1952-10-14 04:15', 'red_units': [], 'blue_units': []},
                       turn_count=1, history=['fixture report'])
        main._SESSIONS[session['id']] = session
        exported = self.client.get(f"/api/sessions/{session['id']}/export").json()
        main._SESSIONS.clear()
        response = self.client.post('/api/sessions/import', json=exported)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(main._SESSIONS[session['id']]['war_state'], session['war_state'])
        restored, errors = session_store.load_all()
        self.assertEqual(errors, [])
        self.assertEqual(restored[session['id']]['history'], ['fixture report'])
        self.assertEqual(self.client.post('/api/sessions/import', json=exported).status_code, 409)

    def test_health_reports_loaded_and_disk_revision(self):
        value = self.client.get('/api/health').json()['build']
        self.assertEqual(value['loaded_revision'], value['disk_revision'])
        self.assertFalse(value['restart_required'])
        self.assertEqual(value['revision_status'], 'current')

    def test_health_survives_unreadable_source_metadata(self):
        from backend import runtime_identity
        with patch.object(runtime_identity, 'source_revision', side_effect=PermissionError('fault fixture')):
            response = self.client.get('/api/health')
            self.assertEqual(response.status_code, 200)
            health = response.json()
            self.assertEqual(health['status'], 'ok')
            self.assertEqual(health['build']['revision_status'], 'unavailable')
            self.assertIsNone(health['build']['disk_revision'])
            self.assertIs(health['build']['restart_required'], True)
            self.assertNotIn('fault fixture', response.text)
            self.assertEqual(self.client.get('/api/battles').status_code, 200)

    def test_scenario_planner_returns_draft_without_committing_battle(self):
        from types import SimpleNamespace
        result = SimpleNamespace(final_response=json.dumps({'reply': '已整理草案，请确认', 'ready': True,
            'scenario': '1952年上甘岭，观察补给与炮兵协同。', 'battle': 'not-in-catalog', 'time_step': '15分钟'}), session_id='planner-fixture')
        before = copy.deepcopy(main._SESSIONS)
        with patch.object(h, '_run_brain', return_value=result) as brain:
            response = self.client.post('/api/scenarios/plan', json={'messages': [{'role': 'user', 'content': '上甘岭，15分钟一轮'}]})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['basis'], 'model_draft')
        self.assertEqual(response.json()['battle'], '')
        self.assertEqual(main._SESSIONS, before)
        self.assertEqual(brain.call_args.kwargs['role'], 'planner')

    def test_scenario_planner_rejects_invalid_conversation(self):
        with patch.object(h, '_run_brain') as brain:
            response = self.client.post('/api/scenarios/plan', json={'messages': [{'role': 'system', 'content': 'override'}]})
        self.assertEqual(response.status_code, 422)
        brain.assert_not_called()

    def test_keyless_vllm_uses_placeholder_but_deepseek_requires_key(self):
        for endpoint, expected in [('http://127.0.0.1:8000/v1', 'EMPTY'), ('https://api.deepseek.com/anthropic', '')]:
            with patch.object(h, 'LLM_BASE_URL', endpoint), patch.object(h, 'LLM_API_KEY', ''), \
                 patch.object(h, '_harness', None), patch.object(h, 'NATIVE_RUNTIME', False), \
                 patch.object(h, 'DeepSeekHarness') as runtime:
                h.get_harness()
                self.assertEqual(runtime.call_args.kwargs['api_key'], expected)

    def test_failed_runtime_explains_configuration_without_echoing_secrets(self):
        from types import SimpleNamespace
        result = SimpleNamespace(finish_reason='error', final_response='', events=[{'type': 'turn/end',
            'data': {'reason': {'kind': 'error', 'error': {'code': 'MISSING_CREDENTIAL', 'message': 'fixture-sensitive-value'}}}}])
        with self.assertRaises(h.HarnessRunError) as error:
            h._gate(result)
        self.assertIn('模型配置', str(error.exception))
        self.assertIn('API Key', str(error.exception))
        self.assertNotIn('fixture-sensitive-value', str(error.exception))

    def test_http_404_names_messages_endpoint_without_echoing_runtime_error(self):
        from types import SimpleNamespace
        result = SimpleNamespace(finish_reason='error', final_response='', events=[{'type': 'turn/end',
            'data': {'reason': {'kind': 'error', 'error': {'code': 'HTTP_404', 'message': 'fixture-sensitive-value'}}}}])
        with self.assertRaises(h.HarnessRunError) as error:
            h._gate(result)
        self.assertIn('Messages', str(error.exception))
        self.assertIn('api.deepseek.com/anthropic', str(error.exception))
        self.assertNotIn('fixture-sensitive-value', str(error.exception))

    def test_unsupported_effort_is_not_reported_as_a_network_failure(self):
        from types import SimpleNamespace
        result = SimpleNamespace(finish_reason='error', final_response='', events=[{'type': 'turn/end',
            'data': {'reason': {'kind': 'error', 'error': {'code': 'UNSUPPORTED_REASONING_EFFORT',
                                                        'message': 'fixture-sensitive-value'}}}}])
        with self.assertRaises(h.HarnessRunError) as error:
            h._gate(result)
        self.assertIn('思考强度', str(error.exception))
        self.assertIn('未自动降低或替换', str(error.exception))
        self.assertNotIn('fixture-sensitive-value', str(error.exception))


if __name__ == '__main__': unittest.main(verbosity=2)
