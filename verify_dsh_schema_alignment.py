"""DSH scenario-schema alignment against current backend configuration contracts.

Covers H18 (campaign-oob-window-1) and checks actual globals/actor patch shapes
from the native scenario assembler. Template placeholders remain model inputs;
this is not a live model call.
"""
import copy
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent

try:
    import jsonschema
    from backend import scenario_assembly, scenario_builder
    from gentactix import (campaign_scope, campaign_windows, campaign_lifecycle,
                           combat_effects, crossings, ferries, formation_parts,
                           historical_initial as hi, historical_operations as ho,
                           initial_command, mission_termination, movement_feedback,
                           operation_boundary, split_supply, support_dynamics)
    HAS_ENV = True
except ImportError:  # pragma: no cover - optional desktop SDK environment
    HAS_ENV = False

BATTLE_WJL = '抗日战争-万家岭战役-1938.09下旬至1938.10'
BATTLE_JIZHONG = '抗日战争-冀中五一反扫荡-1942.05.01至1942.06.20'
WINDOW_WJL = 'WJL-oct6-10'
WINDOW_WJL_PM = 'WJL-oct6pm-10'


def load_schema():
    script = ("import { configurationPatchSchema as s } from './plugins/dsh-afsim/scenario-schema.mjs';"
              "process.stdout.write(JSON.stringify(s));")
    raw = subprocess.run(['node', '--input-type=module', '-e', script], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return json.loads(raw)


def latest_window_version(battle, window_id):
    rows = [row for row in campaign_windows.catalog(battle) if row['id'] == window_id]
    return max(rows, key=lambda row: hi.version_sort_key(row['version']))['version']


def build_window_template(battle, window_id, *, termination_mode='objectives'):
    pin = campaign_windows.pin(window_id, latest_window_version(battle, window_id))
    definition = pin['definition']
    snapshot = hi.initial(battle, definition['start_phase_id'],
                          version=definition['historical_initial']['version'])['historical_initial']
    for mode in (termination_mode, None, 'deadline'):
        try:
            return pin, ho.configuration_template(snapshot, 'campaign', window=pin,
                                                  termination_mode=mode)
        except ValueError:
            continue
    raise AssertionError(f'window template unavailable: {battle}/{window_id}')


def build_phase_template(battle, phase_id, *, scope='phase'):
    versions = hi.versions(battle)
    newest = max(versions, key=lambda row: hi.version_sort_key(row['version']))['version']
    snapshot = hi.initial(battle, phase_id, version=newest)['historical_initial']
    for mode in ((None,) if scope == 'phase' else ('objectives', None, 'deadline')):
        try:
            return ho.configuration_template(snapshot, scope, termination_mode=mode)
        except ValueError:
            continue
    raise AssertionError(f'phase template unavailable: {battle}/{phase_id}')


def build_campaign_template(battle):
    versions = hi.versions(battle)
    newest = max(versions, key=lambda row: hi.version_sort_key(row['version']))['version']
    snapshot = hi.initial(battle, version=newest)['historical_initial']
    for phase in snapshot['definition']['phases']:
        candidate = {**snapshot, 'phase_id': phase['id']}
        for mode in ('objectives', None, 'deadline'):
            try:
                return ho.configuration_template(candidate, 'campaign', termination_mode=mode)
            except ValueError:
                continue
    raise AssertionError(f'campaign template unavailable: {battle}')


def walk_template(value, schema, path, issues, *, read_only=('format', 'phase_id')):
    """Structural/enum alignment for current templates using real backend keys."""
    if not isinstance(schema, dict):
        return
    if 'anyOf' in schema:
        if isinstance(value, dict) and 'version' in value:
            for branch in schema['anyOf']:
                allowed = branch.get('properties', {}).get('version', {}).get('enum', [])
                if value['version'] in allowed:
                    walk_template(value, branch, path, issues, read_only=read_only)
                    return
        issues.append((path, 'anyOf branch not matched', value.get('version') if isinstance(value, dict) else None))
        return
    if isinstance(value, dict):
        properties = schema.get('properties')
        if properties is not None:
            for key, item in value.items():
                if not path and key in read_only:
                    continue
                if key in properties:
                    walk_template(item, properties[key], f'{path}.{key}' if path else key, issues, read_only=read_only)
                elif schema.get('additionalProperties') is False:
                    issues.append((f'{path}.{key}' if path else key, 'undeclared field', repr(item)[:80]))
                elif isinstance(schema.get('additionalProperties'), dict):
                    walk_template(item, schema['additionalProperties'], f'{path}.{key}', issues, read_only=read_only)
            for required in schema.get('required', []):
                if required not in value:
                    issues.append((f'{path}.{required}' if path else required, 'required field absent in template', None))
        elif schema.get('additionalProperties') is True:
            return
    elif isinstance(value, list):
        items = schema.get('items')
        if isinstance(items, dict):
            for index, item in enumerate(value):
                walk_template(item, items, f'{path}[{index}]', issues, read_only=read_only)
    else:
        allowed = schema.get('enum')
        if allowed is not None and value is not None and value not in allowed:
            issues.append((path, 'enum drift', value))


@unittest.skipUnless(HAS_ENV, 'Requires backend SDK/validation environment')
class DshSchemaAlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load_schema()
        cls.validator = jsonschema.Draft202012Validator(cls.schema)

    def errors(self, value):
        return sorted(self.validator.iter_errors(value), key=lambda error: list(error.absolute_path))

    def test_h18_campaign_window_version_matches_backend_constants(self):
        enum = self.schema['properties']['campaign_scope']['properties']['version']['enum']
        for version in (campaign_scope.LEGACY_VERSION, campaign_scope.VERSION,
                        campaign_scope.WINDOW_VERSION):
            self.assertIn(version, enum)
        self.assertIn('campaign-oob-window-1', enum)
        self.assertEqual(set(enum), {campaign_scope.LEGACY_VERSION, campaign_scope.VERSION,
                                     campaign_scope.WINDOW_VERSION})

    def test_schema_version_enums_cover_current_backend_versions(self):
        props = self.schema['properties']
        expected = {
            'initial_command.version': {initial_command.VERSION},
            'oob_coverage.version': {campaign_scope.LOCAL_VERSION},
            'movement_feedback.version': {movement_feedback.VERSION, movement_feedback.CONTINUOUS_VERSION},
            'fire_accounting.version': {combat_effects.ACCOUNTING_VERSION},
            'supply_distribution.version': {split_supply.VERSION},
            'campaign.version': {'combined-operation-1'},
            'campaign_lifecycle.version': {campaign_lifecycle.VERSION},
            'operation_boundary.version': {operation_boundary.VERSION},
        }
        for path, versions in expected.items():
            field, key = path.split('.', 1)
            enum = props[field]['properties'][key]['enum']
            for version in versions:
                self.assertIn(version, enum, path)
        support_versions = {branch['properties']['version']['enum'][0]
                            for branch in props['support_dynamics']['anyOf']}
        self.assertEqual(support_versions, set(support_dynamics.VERSIONS))
        self.assertEqual(set(props['partitions']['properties']['version']['enum']),
                         set(formation_parts.LIMITS))
        self.assertEqual(set(props['facility']['properties']['crossing_model']['properties']['version']['enum']),
                         {crossings.VERSION})
        self.assertEqual(set(props['facility']['properties']['crossing_model']['properties']['ferry']['properties']['version']['enum']),
                         {ferries.VERSION})
        allowed_profiles = {'assault', 'delay', 'breakout', 'crossing', 'rail', 'underground', 'reception'}
        self.assertEqual(set(props['goal']['properties']['profile']['enum']), allowed_profiles)
        self.assertEqual(set(props['goal']['properties']['termination_mode']['enum']),
                         {'objectives', 'deadline'})

    def test_current_templates_only_use_declared_fields_and_enum_values(self):
        cases = []
        for battle, window in ((BATTLE_WJL, WINDOW_WJL), (BATTLE_WJL, WINDOW_WJL_PM),
                               ('抗日战争-武汉会战-1938.06至1938.10', 'WH-northern-sep17-18')):
            pin, template = build_window_template(battle, window)
            cases.append((f'{window}@{pin["version"]}', template))
        cases.append(('WJL phase oct7_attack', build_phase_template(BATTLE_WJL, 'oct7_attack')))
        cases.append(('WJL campaign', build_campaign_template(BATTLE_WJL)))
        cases.append(('Jizhong campaign', build_campaign_template(BATTLE_JIZHONG)))
        for name, template in cases:
            with self.subTest(name=name):
                issues = []
                walk_template(template, self.schema, '', issues)
                self.assertEqual(issues, [], issues[:5])
                window = template.get('campaign_scope', {}).get('window')
                if window:
                    self.assertEqual(template['campaign_scope']['version'], campaign_scope.WINDOW_VERSION)

    def test_real_window_globals_and_actor_views_are_valid_patches(self):
        pin = campaign_windows.pin(WINDOW_WJL, latest_window_version(BATTLE_WJL, WINDOW_WJL))
        basis = scenario_builder.historical_basis(
            BATTLE_WJL, force_scope='campaign', campaign_window_id=pin['id'],
            campaign_window_version=pin['version'], time_step='1小时', termination_mode='objectives')
        self.assertTrue(basis['ready'], basis.get('error'))
        assembly = scenario_assembly.create(basis)
        self.addCleanup(scenario_assembly.close, assembly.id)
        view = assembly.tool('globals', 'get_scenario_basis', {})
        patch = copy.deepcopy(view['configuration'])
        self.assertNotIn('window', patch['campaign_scope'])
        self.assertEqual(patch['campaign_scope']['version'], campaign_scope.WINDOW_VERSION)
        self.assertEqual(self.errors(patch), [])
        updated = assembly.tool('globals', 'update_scenario_configuration',
                                {'revision': 0, 'patch': patch})
        self.assertTrue(updated['updated'], updated)
        parts = (len(assembly.ids) + scenario_assembly.PAGE_SIZE - 1) // scenario_assembly.PAGE_SIZE
        for index in range(parts):
            actor_view = assembly.tool(f'actors:{index}', 'get_scenario_basis', {})
            actor_patch = copy.deepcopy(actor_view['configuration'])
            self.assertEqual(self.errors(actor_patch), [], f'actors:{index}')
            receipt = assembly.tool(f'actors:{index}', 'update_scenario_configuration',
                                    {'revision': assembly.revision, 'patch': actor_patch})
            self.assertTrue(receipt['updated'], receipt)

    def test_legal_minimal_globals_and_actor_patches_are_host_accepted(self):
        pin = campaign_windows.pin(WINDOW_WJL, latest_window_version(BATTLE_WJL, WINDOW_WJL))
        basis = scenario_builder.historical_basis(
            BATTLE_WJL, force_scope='campaign', campaign_window_id=pin['id'],
            campaign_window_version=pin['version'], time_step='1小时', termination_mode='objectives')
        assembly = scenario_assembly.create(basis)
        self.addCleanup(scenario_assembly.close, assembly.id)
        # Prior-backed globals: only the review assumption changes.
        minimal_globals = {'assumptions': '复核说明：公开先验满足本轮要求，未改数值。'}
        self.assertEqual(self.errors(minimal_globals), [])
        globals_receipt = assembly.tool('globals', 'update_scenario_configuration',
                                        {'revision': 0, 'patch': minimal_globals})
        self.assertTrue(globals_receipt['updated'], globals_receipt)
        # Prior-backed actor shard: prompt permits assumption-only review patches.
        ids = assembly.assigned('actors:0')
        partial = {'actors': {identity: {'assumption': '复核说明：沿用本片明确估计基线。'}
                              for identity in ids}}
        receipt = assembly.tool('actors:0', 'update_scenario_configuration',
                                {'revision': assembly.revision, 'patch': partial})
        self.assertTrue(receipt['updated'], receipt)
        # Known guidance difference: the JSON schema describes the full actor shape;
        # DSH raw tool parameters are not schema-validated and the host merges the
        # partial patch. Recorded as residual, not relaxed here (unknown fields stay blocked).

    def test_readonly_identity_unknown_fields_and_bad_enums_remain_blocked(self):
        base_window_scope = {'version': campaign_scope.WINDOW_VERSION,
                             'planning_end': '1938-10-11T00:00:00', 'assumption': '估计窗口',
                             'remainders': {}}
        self.assertEqual(self.errors({'campaign_scope': base_window_scope}), [])
        self.assertEqual(self.errors({'campaign_scope': {**base_window_scope,
                                                        'window': {'id': 'WJL-oct6-10'}}}), [])
        bad_payloads = [
            {'format': 'historical-operation-1'},
            {'phase_id': 'oct6_orders'},
            {'invented': 1},
            {'campaign_scope': {**base_window_scope, 'version': 'campaign-oob-invented'}},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                self.assertTrue(self.errors(payload), payload)
        # Unknown actor fields and wrong primitive types are still rejected.
        from tools.qa import jizhong_assembly_fixture
        actor = copy.deepcopy(next(iter(jizhong_assembly_fixture.inputs()[1]['actors'].values())))
        self.assertEqual(self.errors({'actors': {'unit.example': actor}}), [])
        bad_actor = copy.deepcopy(actor); bad_actor['invented'] = True
        self.assertTrue(self.errors({'actors': {'unit.example': bad_actor}}))
        bad_actor = copy.deepcopy(actor); bad_actor['personnel'] = 'many'
        self.assertTrue(self.errors({'actors': {'unit.example': bad_actor}}))
        bad_actor = copy.deepcopy(actor); bad_actor['formation'].pop('motorized')
        self.assertTrue(self.errors({'actors': {'unit.example': bad_actor}}))

    def test_filled_prior_configs_and_explicit_null_availability_end_are_accepted(self):
        from tools.qa import jizhong_assembly_fixture, wanjialing_estimate_fixture
        for name, module in (('jizhong', jizhong_assembly_fixture),
                             ('wanjialing', wanjialing_estimate_fixture)):
            snapshot, params = module.inputs()
            with self.subTest(fixture=name):
                globals_patch = {key: copy.deepcopy(value) for key, value in params.items()
                                 if key not in ('actors', 'format', 'phase_id')}
                if isinstance(globals_patch.get('campaign_scope'), dict):
                    globals_patch['campaign_scope'].pop('window', None)
                self.assertEqual(self.errors(globals_patch), [])
                if name == 'jizhong':
                    self.assertIsNone(globals_patch['aviation']['ww2.jp.flight29']['availability']['end'])
                ids = list(params['actors'])[:8]
                actor_patch = {'actors': {identity: copy.deepcopy(params['actors'][identity])
                                          for identity in ids}}
                self.assertEqual(self.errors(actor_patch), [])


if __name__ == '__main__':
    unittest.main()
