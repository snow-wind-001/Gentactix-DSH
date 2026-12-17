"""Pinned historical identity must survive source revisions and runtime reloads."""
from concurrent.futures import ThreadPoolExecutor
import copy
import json
import os
import tempfile
from threading import Barrier, Event
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from gentactix import adjudication_lib, historical_initial as initial, history_replay as replay

WUHAN = '抗日战争-武汉会战-1938.06至1938.10'
WANJIALING = '抗日战争-万家岭战役-1938.09下旬至1938.10'
XIANGJIANG = '红军长征-湘江战役-1934.11.25至1934.12.01'
TAIERZHUANG = '抗日战争-台儿庄战役-1938.03.23至1938.04.07'
LAZIKOU = '红军长征-腊子口战斗-1935.09.16至1935.09.17'


class PinnedReplayTests(unittest.TestCase):
    def test_pilot_presence_reviews_distinguish_command_scope_and_publication_sources(self):
        from gentactix import campaign_windows

        wanjialing = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        wuhan = '抗日战争-武汉会战-1938.06至1938.10'
        old = replay.pin(wanjialing, version='2.3.2')
        current = replay.pin(wanjialing, version='2.3.3')

        def presence(snapshot, phase_id, unit_id):
            unit = next(row for row in snapshot['initial']['definition']['units'] if row['id'] == unit_id)
            return next(row for row in unit['presence'] if row['phase_id'] == phase_id)

        for unit in ('ww2.cn.warzone9', 'ww2.cn.corps1', 'ww2.jp.army11'):
            before = presence(old, 'oct7_attack', unit)
            after = presence(current, 'oct7_attack', unit)
            self.assertEqual((before['status'], after['status']), ('reported_present', 'campaign_participant'))
        document_id = 'wjl-xue-telegram-oct6-catalog'
        document, = [event for event in current['pack']['events'] if event.get('archive_entry_id') == document_id]
        self.assertEqual(document['date_label'], '1938-10-06 · 未载钟点')
        self.assertNotIn('historical_binding', document)
        self.assertEqual([row for row in current['pack']['events'] if row != document], old['pack']['events'])

        before = replay.pin(wuhan, version='1.6.2')
        after = replay.pin(wuhan, version='1.6.3')
        for archive, expected in ((before, 'WH_ZX_DABIE7'), (after, 'WH_ZX_DABIE8')):
            record = presence(archive, 'northern_sep17_18', 'ww2.jp.okada_detachment')
            self.assertEqual(record['evidence'][0]['source_id'], expected)
        self.assertEqual(after['pack'], before['pack'])

        for identity, old_version, new_version, archive_version in (
            ('WJL-oct6-10', '1.10.0', '1.11.0', '2.3.3'),
            ('WJL-oct6pm-10', '1.3.0', '1.4.0', '2.3.3'),
            ('WH-northern-sep17-18', '1.7.0', '1.8.0', '1.6.3'),
        ):
            old_window = campaign_windows.load(identity, old_version)
            new_window = campaign_windows.load(identity, new_version)
            self.assertEqual(new_window['historical_initial']['version'], archive_version)
            self.assertEqual(new_window, {**old_window, 'version': new_version,
                                         'historical_initial': new_window['historical_initial']})

    def test_later_stage_operation_must_have_exactly_one_binding_before_first_frame(self):
        battle = '抗日战争-第二次长沙会战-1941.09.07至1941.10.09'
        snapshot = replay.pin(battle, version='1.2.0')
        original = replay.frame_pinned(snapshot, 0)
        self.assertNotIn('historical_binding', original['history_replay']['event'])
        cursor = next(i for i, event in enumerate(snapshot['pack']['events']) if 'historical_binding' in event)
        errors = {
            'missing': '固定档案缺少阶段史料事件',
            'unbound': '阶段史料事件缺少正确的回放关联',
            'duplicate': '阶段史料事件不能绑定多个回放帧',
            'wrong_phase': '阶段史料事件缺少正确的回放关联',
        }
        for change, error in errors.items():
            altered = copy.deepcopy(snapshot)
            pack = altered['pack']
            events = pack['events']
            if change == 'missing':
                events.pop(cursor)
            elif change == 'unbound':
                events[cursor].pop('historical_binding')
            elif change == 'duplicate':
                events.append(copy.deepcopy(events[cursor]))
            else:
                events[cursor]['historical_binding']['phase_id'] = 'wrong-phase'
            pack['dataset_hash'] = replay._digest({key: value for key, value in pack.items()
                                                   if key != 'dataset_hash'})
            world = copy.deepcopy(original)
            world['history_replay'].update(source_snapshot=pack,
                                           dataset_hash=replay._pinned_dataset_hash(pack, altered['initial']))
            reads = {
                'preview': lambda: replay.preview_pinned(altered, 0),
                'frame': lambda: replay.frame_pinned(altered, 0),
                'events': lambda: replay.event_observation(world, {}),
                'documents': lambda: replay.document_observation(world, {}),
                'figures': lambda: replay.figure_observation(world, {}),
            }
            for path, read in reads.items():
                with self.subTest(change=change, path=path), self.assertRaisesRegex(ValueError, error):
                    read()

    def test_unlinked_document_inventory_is_checked_before_opening_first_frame(self):
        battle = '抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31'
        snapshot = replay.pin(battle, version='1.2.2')
        pack = snapshot['pack']
        documents = [event for event in pack['events'] if event.get('archive_entry_id')]
        self.assertTrue(documents)
        self.assertFalse(snapshot['initial']['definition'].get('archive_document_links'))
        self.assertFalse(snapshot['initial']['definition'].get('archive_context_links'))
        for change in ('missing', 'duplicate'):
            altered = copy.deepcopy(snapshot)
            if change == 'missing':
                altered['pack']['events'] = [event for event in pack['events']
                                             if not event.get('archive_entry_id')]
            else:
                altered['pack']['events'] = replay._sort_dated_events([*pack['events'], documents[0]])
            content = altered['pack']
            content['dataset_hash'] = replay._digest({key: value for key, value in content.items()
                                                       if key != 'dataset_hash'})
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '文书.*固定档案|固定档案.*文书'):
                replay.preview_pinned(altered, 0)

    def test_day_bounds_exclude_uncertain_or_abbreviated_date_labels(self):
        cases = {
            '1935-09-17': ['1935-09-17', '1935-09-17'],
            '1935-09-17 18时至1935-09-18 04时': ['1935-09-17', '1935-09-18'],
            '1935-09-17 07时至09时': ['1935-09-17', '1935-09-17'],
            '1935-09-17 22时至02时': None,
            '1935-09-17 09时60分': None,
            '1935-09-17 25时': None,
            '1935-09-17 24:00': ['1935-09-17', '1935-09-17'],
            '1935-09-17 24:01': None,
            '1935-09-17 99:00至1935-09-18 02时': None,
            '1935-09-17 09时至1935-09-17 02时': None,
            '1935-09-17 · 午夜至次日拂晓前': None,
            '1935-09-17起': None,
            '1935-09-17前后；确切日时未载': None,
            '1935-09-17夜至18日': None,
            '1935-09-17至1935-09-16': None,
            '1935-02-30': None,
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(replay.event_day_bounds(label), expected)

    def test_timeline_context_identifies_an_earlier_entry_without_reordering(self):
        pinned = replay.pin(TAIERZHUANG, version='1.1.0')
        index = next(i for i, e in enumerate(pinned['pack']['events'])
                     if e['date_label'] == '1938-03-24至1938-03-28')
        world = replay.frame_pinned(pinned, index)
        saved = json.dumps(world, ensure_ascii=False)
        timeline = replay.timeline_context(world)
        self.assertEqual(timeline['relation'], 'earlier')
        self.assertTrue(timeline['previous']['label'].startswith('1938-04-07'))
        self.assertEqual(timeline['current']['bounds'], ['1938-03-24', '1938-03-28'])
        self.assertEqual(replay.observation(world)['timeline'], timeline)
        self.assertEqual(json.dumps(world, ensure_ascii=False), saved)
        self.assertTrue(replay.validate(world))

    def test_timeline_context_retains_frame_and_linked_date_scopes(self):
        pinned = replay.pin(LAZIKOU, version='1.1.0')
        index = next(i for i, e in enumerate(pinned['pack']['events'])
                     if e.get('event_key') == 'LM08-LZ-follow-through-after-breakthrough')
        world = replay.frame_pinned(pinned, index)
        timeline = replay.timeline_context(world)
        self.assertEqual(timeline['current']['bounds'], ['1935-09-16', '1935-09-17'])
        self.assertEqual(timeline['linked_date_scope']['bounds'], ['1935-09-17', '1935-09-17'])
    def test_all_catalog_battles_expose_consistent_binding_status_on_boundary_frames(self):
        battles = adjudication_lib.list_battles()
        self.assertEqual(len(battles), 45)
        for battle in battles:
            with self.subTest(battle=battle):
                pinned = replay.pin(battle)
                cursors = {0, len(pinned['pack']['events']) - 1}
                for cursor in cursors:
                    world = replay.frame_pinned(pinned, cursor)
                    status = replay.observation(world)['event_binding_status']
                    self.assertEqual(world['history_replay']['event_binding_status'], status)
                    self.assertFalse(status['live_deployment'])
                    self.assertFalse(status['live_losses'])

    def test_new_frame_contains_sourced_unit_identity_and_unknown_live_state(self):
        pinned = replay.pin(WUHAN)
        world = replay.frame_pinned(pinned, 0)
        self.assertEqual(world['history_replay']['version'], 'strict-history-2')
        self.assertEqual(len(world['red_units']) + len(world['blue_units']), 118)
        self.assertIn('第九战区司令部', [u['name'] for u in world['red_units']])
        self.assertTrue(replay.validate(world))
        for unit in world['red_units'] + world['blue_units']:
            self.assertIsNone(unit['lat'])
            self.assertIsNone(unit['personnel']['current'])
            self.assertIn('参战参考', unit['frame_evidence_status'])
            self.assertNotIn('hp', unit)

    def test_frozen_replay_and_advance_do_not_read_latest_sources(self):
        pinned = replay.pin(WUHAN)
        before = replay.frame_pinned(pinned, 0)
        session = {'battle_choice': WUHAN, 'source_replay_snapshot': pinned, 'war_state': before}
        with patch.object(replay, 'dataset', side_effect=AssertionError('No latest data')), \
             patch.object(initial, 'DATA_ROOT', initial.DATA_ROOT / 'unavailable'):
            self.assertTrue(replay.validate(before))
            after = replay.frame_for_session(session, 1)
            self.assertEqual(after['history_replay']['cursor'], 1)
            self.assertEqual(before['historical_initial'], after['historical_initial'])
            self.assertTrue(replay.validate(after))

    def test_saved_replay_and_observation_use_frozen_geographic_references(self):
        pinned = replay.pin(XIANGJIANG, version='1.2.0')
        frames = [replay.frame_pinned(pinned, index) for index in range(len(pinned['pack']['events']))]
        anchored = next(world for world in frames
                        if world['history_replay']['event_binding_status']['catalog_anchor_references'])
        session = {'battle_choice': XIANGJIANG, 'source_replay_snapshot': pinned, 'war_state': anchored}
        encoded = json.dumps(anchored, ensure_ascii=False)
        with patch.object(replay.anchors, 'STRATEGIC_NODES', {}), patch.object(replay.anchors, 'NODE_METADATA', {}):
            self.assertTrue(replay.validate(anchored))
            read = replay.observation(anchored)
            self.assertEqual(read['event_binding_status'], anchored['history_replay']['event_binding_status'])
            for cursor, baseline in enumerate(frames):
                self.assertEqual(replay.frame_for_session(session, cursor), baseline)
        self.assertEqual(json.dumps(anchored, ensure_ascii=False), encoded)

    def test_saved_replay_rejects_ambiguous_frozen_geographic_reference_names(self):
        pinned = replay.pin(XIANGJIANG, version='1.2.0')
        pack = pinned['pack']
        duplicate = copy.deepcopy(pack['geo_references'][0])
        duplicate['lat'] += 0.01
        pack['geo_references'].append(duplicate)
        pack['dataset_hash'] = replay._digest({k: v for k, v in pack.items() if k != 'dataset_hash'})
        with self.assertRaisesRegex(ValueError, '固定地名参考'):
            replay.frame_pinned(pinned, 0)

    def test_frame_identity_binds_both_sources_and_historical_units(self):
        pinned = replay.pin(WUHAN)
        world = replay.frame_pinned(pinned, 0)
        for kind in ('name', 'parent', 'position', 'frame_event', 'source_snapshot'):
            value = copy.deepcopy(world)
            if kind == 'name': value['red_units'][0]['name'] = '教学替身'
            if kind == 'parent': value['red_units'][0]['parent_id'] = 'missing'
            if kind == 'position': value['red_units'][0]['lat'] = 30
            if kind == 'frame_event': value['history_replay']['event']['event'] = '不同的历史'
            if kind == 'source_snapshot': value['history_replay']['source_snapshot']['events'][0]['event'] = '不同的来源'
            with self.subTest(kind=kind), self.assertRaises(ValueError): replay.validate(value)

    def test_units_never_gain_live_counts_from_a_campaign_aggregate(self):
        pinned = replay.pin(WUHAN)
        fact = pinned['initial']['definition']['units'][0]['facts']['personnel']
        fact.update(value=3000, evidence=copy.deepcopy(pinned['initial']['definition']['units'][0]['evidence']))
        pinned['initial']['definition_hash'] = initial.digest(pinned['initial']['definition'])
        world = replay.frame_pinned(pinned, 1)
        self.assertIsNone(world['red_units'][0]['personnel']['current'])
        self.assertEqual(world['red_units'][0]['historical_facts']['personnel']['value'], 3000)

    def test_bounded_commentary_excludes_full_definition_and_source_history(self):
        world = replay.frame_pinned(replay.pin(WUHAN), 0)
        observation = replay.observation(world, limit=8)
        text = json.dumps(observation, ensure_ascii=False)
        self.assertEqual(observation['roster_total'], 118)
        self.assertLessEqual(len(observation['units']), 8)
        self.assertNotIn('definition', text)
        self.assertNotIn('source_snapshot', text)
        self.assertLess(len(text), 12000)
        self.assertTrue(observation['readonly'])

    def test_event_binding_status_distinguishes_scoped_identity_from_deployment(self):
        pinned = replay.pin(WANJIALING, version='1.6.0')
        keys = [event.get('event_key') for event in pinned['pack']['events']]
        cursor = keys.index('WJL-WU1940-Oct6-support')
        world = replay.frame_pinned(pinned, cursor)
        status = replay.observation(world)['event_binding_status']
        self.assertEqual(world['history_replay']['event_binding_status'], status)
        self.assertEqual(status['binding'], 'operation_bound')
        self.assertEqual(status['unit_binding'], 'scoped')
        self.assertEqual(status['geography_reference'], 'named_reference')
        self.assertFalse(status['live_deployment'])
        self.assertFalse(status['live_losses'])

    def test_unit_evidence_distinguishes_reference_and_partial_participation(self):
        pinned = replay.pin(WANJIALING, version='1.6.0')
        cursor = next(i for i, event in enumerate(pinned['pack']['events'])
                      if event.get('event_key') == 'WJL-WU1940-Oct6-support')
        world = replay.frame_pinned(pinned, cursor)
        units = {u['historical_unit_id']: u for u in world['red_units']}
        reference = units['ww2.cn.division58']
        elements = units['ww2.cn.division90']
        self.assertIn('仅关联参考', reference['frame_evidence_status'])
        self.assertIn('部分部队', elements['frame_evidence_status'])
        for unit in (reference, elements):
            self.assertIsNone(unit['lat'])
            self.assertIsNone(unit['personnel']['current'])
        self.assertTrue(replay.validate(world))

    def test_old_pinned_unit_status_remains_valid_but_readers_use_scope(self):
        from backend import afsim_state
        pinned = replay.pin(WANJIALING, version='1.6.0')
        pack = pinned['pack']
        pack.pop('unit_evidence_version', None)
        pack['dataset_hash'] = replay._digest({k: v for k, v in pack.items() if k != 'dataset_hash'})
        cursor = next(i for i, event in enumerate(pack['events'])
                      if event.get('event_key') == 'WJL-WU1940-Oct6-support')
        world = replay.frame_pinned(pinned, cursor)
        offset = next(i for i, u in enumerate(world['red_units'])
                      if u['historical_unit_id'] == 'ww2.cn.division58')
        self.assertEqual(world['red_units'][offset]['frame_evidence_status'],
                         '本事件记载任务/行动；精确阵位与兵额未核')
        encoded = json.dumps(world, ensure_ascii=False)
        self.assertTrue(replay.validate(world))
        observed = replay.observation(world, offset=offset, limit=1)['units'][0]
        self.assertIn('仅关联参考', observed['frame_evidence_status'])
        session = {'id': 'abcdef123456', 'war_state': world, 'turn_count': cursor, 'time_step': '1天',
                   'simulation_mode': 'replay', 'execution_backend': 'afsim'}
        unit_ids = ['ww2.cn.division58', 'ww2.cn.division90']
        result = afsim_state.observation(session, {'ids': unit_ids, 'limit': 2})
        units = {u['historical_unit_id']: u for u in result['units']}
        self.assertEqual(units[unit_ids[0]]['frame_evidence_status'], observed['frame_evidence_status'])
        self.assertIn('部分部队', units[unit_ids[1]]['frame_evidence_status'])
        self.assertTrue(all(u['actions'] == [] and u['position'] is None for u in units.values()))
        self.assertEqual(json.dumps(world, ensure_ascii=False), encoded)

    def test_event_binding_status_exposes_missing_unit_scope(self):
        pinned = replay.pin(WANJIALING, version='1.6.0')
        cursor = next(i for i, event in enumerate(pinned['pack']['events'])
                      if event.get('event_key') == 'WJL-Oct6-redeployment')
        world = replay.frame_pinned(pinned, cursor)
        status = world['history_replay']['event_binding_status']
        self.assertTrue(status['unit_scope_gaps'])
        self.assertTrue(all(item['status'] == 'undeclared' for item in status['unit_scope_gaps']))
        units = {u['historical_unit_id']: u for u in world['red_units'] + world['blue_units']}
        for item in status['unit_scope_gaps']:
            self.assertIn('未声明投入范围', units[item['unit_id']]['frame_evidence_status'])

    def test_event_binding_status_exposes_catalog_anchor_without_unit_position(self):
        pinned = replay.pin(XIANGJIANG, version='1.2.0')
        for cursor, event in enumerate(pinned['pack']['events']):
            world = replay.frame_pinned(pinned, cursor)
            references = world['history_replay']['event_binding_status']['catalog_anchor_references']
            if not references:
                continue
            status = replay.observation(world)['event_binding_status']
            self.assertEqual(status, world['history_replay']['event_binding_status'])
            self.assertTrue(all(ref['deployment_claim'] is False for ref in references))
            self.assertTrue(all(ref['anchor'].startswith('红军长征-') for ref in references))
            self.assertTrue(all(unit['lat'] is None and unit['lng'] is None
                                for unit in world['red_units'] + world['blue_units']))
            break
        else:
            self.fail('湘江1.2.0应有至少一个可复用的目录锚点引用')

    def test_unbound_event_is_explicit_and_not_empty_force_claim(self):
        world = replay.frame_pinned(replay.pin(WUHAN), 0)
        status = replay.observation(world)['event_binding_status']
        self.assertEqual(world['history_replay']['event_binding_status'], status)
        self.assertIn(status['binding'], {'event_unbound', 'event_key_unresolved'})
        self.assertEqual(status['unit_binding'], 'none')
        self.assertFalse(status['live_deployment'])

    def test_legacy_frames_keep_the_original_contract(self):
        world = replay.frame(WUHAN, 0)
        self.assertEqual(world['red_units'], [])
        self.assertEqual(world['history_replay']['version'], 'strict-history-1')
        self.assertEqual(world['history_replay']['event_binding_status']['binding'], 'event_unbound')
        self.assertTrue(replay.validate(world))

    def test_dsh_chat_and_review_do_not_send_frozen_archives_or_trust_warm_memory(self):
        from backend import harness_engine as h
        world = replay.frame_pinned(replay.pin(WUHAN), 1)
        result = SimpleNamespace(events=[], final_response='来源分析')
        with patch.object(h, '_run_brain', return_value=result) as run, \
             patch.object(h, '_role_is_warm', return_value=True):
            h.ask_xuanji(['UNBOUNDED_HISTORY' * 5000], world, [], '当前节点是什么？', role_id='warm-role')
            prompt = run.call_args.args[0]
            self.assertIn(world['history_replay']['event']['event'], prompt)
            self.assertNotIn('UNBOUNDED_HISTORY', prompt)
            self.assertNotIn('source_snapshot', prompt)
            self.assertNotIn('definition', prompt)
            self.assertLess(len(prompt), 13000)
            h.get_strategic_review(['UNBOUNDED_HISTORY' * 5000], world)
            prompt = run.call_args.args[0]
            self.assertNotIn('UNBOUNDED_HISTORY', prompt)
            self.assertNotIn('source_snapshot', prompt)
            self.assertLess(len(prompt), 13000)


class HistoricalInitialApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from backend import main, harness_engine
        self.main, self.h = main, harness_engine
        self.folder = tempfile.TemporaryDirectory()
        self.patches = [patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': self.folder.name + '/sessions',
            'GENTACTIX_TRACE_DIR': self.folder.name + '/traces'}),
            patch.object(self.h, 'ask_xuanji', return_value=('', '依据给定来源讲解，不补写未知。'))]
        for handle in self.patches: handle.start()
        self.client = TestClient(main.app)
        self.created = []

    def tearDown(self):
        for sid in self.created: self.main._SESSIONS.pop(sid, None)
        for handle in reversed(self.patches): handle.stop()
        self.folder.cleanup()

    def create(self, engine='narrative'):
        response = self.client.post('/api/sessions', json={'scenario': '真实番号回溯', 'battle': WUHAN,
            'product_mode': 'analysis', 'simulation_mode': 'replay', 'execution_backend': engine, 'persist_roles': False})
        self.assertEqual(response.status_code, 200, response.text)
        sid = response.json()['session_id']; self.created.append(sid)
        return sid

    def _fixed_launch_request(self, ticket):
        self.created.append(ticket[:12])
        return {'launch_id': ticket, 'battle': '抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
                'source_version': '1.2.4'}

    def test_fixed_launch_keeps_first_checkpoint_and_registration_atomic(self):
        from backend import session_store
        ticket = 'af0000000001' + 'a' * 20
        body = self._fixed_launch_request(ticket)
        path = '/api/sessions/fixed-launch'
        status = path + '/' + ticket
        sid = ticket[:12]
        checkpoint = session_store.directory() / (sid + '.json')
        reached, release = Event(), Event()
        commit = session_store.commit_source_reading

        def hold_first(candidate, **kwargs):
            reached.set()
            self.assertTrue(release.wait(8))
            return commit(candidate, **kwargs)

        with (
            patch.object(session_store, 'commit_source_reading', side_effect=hold_first) as writes,
            ThreadPoolExecutor(max_workers=1) as pool, self.main._OP_LOCK,
        ):
            opening = pool.submit(self.client.post, path, json=body)
            try:
                self.assertTrue(reached.wait(8))
                self.assertFalse(checkpoint.exists())
                self.assertNotIn(sid, [row['session_id'] for row in self.client.get('/api/sessions').json()['sessions']])
                self.assertEqual(self.client.get(status).json(), {'launch_id': ticket, 'state':'pending'})
                repeat = self.client.post(path, json=body)
                self.assertEqual(repeat.status_code, 409)
                self.assertEqual(repeat.json()['detail']['code'], 'fixed_launch_pending')
                self.assertEqual(self.client.get(path + '/' + sid + 'b' * 20).json()['detail']['code'], 'fixed_launch_conflict')
            finally:
                release.set()
            result = opening.result(8)
            self.assertEqual(result.status_code, 200, result.text)
            snapshot = result.json()
            self.assertEqual(snapshot['turn_count'], 0)
            self.assertTrue(snapshot['settings']['history_source_only'])
            self.assertEqual(self.client.get(status).json()['snapshot']['archive_identity'], snapshot['archive_identity'])
            self.assertEqual(self.client.post(path, json=body).json()['archive_identity'], snapshot['archive_identity'])
            self.assertEqual(writes.call_count, 1)
        self.assertTrue(checkpoint.is_file())
        self.assertNotIn(sid, self.main._FIXED_LAUNCH_CLAIMS)

    def test_fixed_launch_lookup_does_not_claim_missing_during_a_peer_write(self):
        from backend import session_store
        if session_store.fcntl is None:
            self.skipTest('Cross-process archive locks require flock')
        ticket = 'af0000000088' + '2' * 20
        sid = ticket[:12]
        url = '/api/sessions/fixed-launch/'+ticket
        lock = session_store.directory()/'.archive-locks'/(sid+'.lock')
        self.assertEqual(self.client.get(url).json(),{'launch_id':ticket,'state':'missing'})
        self.assertFalse(lock.exists())
        with session_store.archive_writer(sid,create=True):
            status = self.client.get(url)
            self.assertEqual(status.status_code,409,status.text)
            self.assertEqual(status.json()['detail']['code'],'archive_writer_busy')
        self.assertEqual(self.client.get(url).json(),{'launch_id':ticket,'state':'missing'})
        self.assertNotIn(sid,self.main._SESSIONS)
        self.assertFalse((session_store.directory()/(sid+'.json')).exists())

    def test_fixed_launch_never_overwrites_advanced_or_reimported_archive(self):
        import errno
        from backend import session_store
        ticket = 'af0000000002' + 'b' * 20
        body = self._fixed_launch_request(ticket)
        path = '/api/sessions/fixed-launch'
        status = path + '/' + ticket
        sid = ticket[:12]
        with patch.object(self.main, '_require_missing_checkpoint', side_effect=self.main._storage_unavailable()):
            unverified = self.client.post(path, json=body)
        self.assertEqual(unverified.status_code, 503)
        self.assertEqual(unverified.json()['detail']['code'], 'saved_session_storage_unavailable')

        def read_only_lock(*_args, **_kwargs):
            try:
                raise OSError(errno.EROFS, 'test lock failure', '/private/lock')
            except OSError as fault:
                raise session_store.ArchiveLockUnavailable() from fault

        with patch.object(session_store,'archive_writer',side_effect=read_only_lock):
            locked = self.client.post(path, json=body)
        self.assertEqual(locked.status_code,503,locked.text)
        locked_detail = locked.json()['detail']
        self.assertEqual((locked_detail['code'],locked_detail['launch_id'],locked_detail['storage_reason']),
                         ('fixed_launch_not_saved',ticket,'not_writable'))
        self.assertNotIn('/private',locked.text)
        with patch.object(session_store, 'commit_source_reading',
                          side_effect=OSError(errno.EIO, 'test checkpoint failure', '/private/first.tmp')):
            rejected = self.client.post(path, json=body)
        self.assertEqual(rejected.status_code, 502)
        detail = rejected.json()['detail']
        self.assertEqual((detail['code'],detail['launch_id'],detail['storage_reason']),
                         ('fixed_launch_not_saved',ticket,'write_failed'))
        self.assertNotIn('/private',rejected.text)
        self.assertEqual(self.client.get(status).json()['state'], 'missing')
        self.assertFalse((session_store.directory() / (sid + '.json')).exists())
        self.assertNotIn(sid, self.main._SESSIONS)
        original = self.client.post(path, json=body)
        self.assertEqual(original.status_code, 200, original.text)
        reader = '/api/sessions/' + sid
        self.assertEqual(self.client.post(reader + '/next', json={'expected_turn':0}).status_code, 200)
        checkpoint = session_store.directory() / (sid + '.json')
        before = checkpoint.read_bytes()
        duplicate = self.client.post(path, json=body)
        self.assertEqual(duplicate.json()['turn_count'], 1)
        self.assertEqual(self.client.post(path, json={**body,'source_version':'1.2.0'}).status_code, 409)
        self.assertEqual(checkpoint.read_bytes(), before)
        portable = self.client.get(reader + '/export').json()
        self.assertNotIn(self.main._LOCAL_FIXED_LAUNCH, portable['session'])
        portable['session'][self.main._LOCAL_FIXED_LAUNCH] = ticket
        self.assertEqual(self.client.delete(reader).status_code, 200)
        imported = self.client.post('/api/sessions/import', json={'export':portable})
        self.assertEqual(imported.status_code, 200, imported.text)
        replacement = self.client.get(status)
        self.assertEqual(replacement.json()['detail']['code'], 'fixed_launch_conflict')
        self.assertEqual(self.client.post(path,json=body).status_code, 409)
        self.assertNotEqual(imported.json()['archive_identity'], original.json()['archive_identity'])

    def test_fixed_reader_create_disk_failure_does_not_register_a_session(self):
        from backend import session_store
        body = {
            'scenario': '固定史料创建故障回归', 'battle': LAZIKOU, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.1.0',
        }
        count = len(self.client.get('/api/sessions').json()['sessions'])
        with patch.object(session_store.os, 'replace', side_effect=OSError('fixture disk full')):
            failure = self.client.post('/api/sessions', json=body)
        self.assertEqual(failure.status_code, 500)
        self.assertIn('未登记新会话', failure.json()['detail'])
        self.assertEqual(len(self.client.get('/api/sessions').json()['sessions']), count)
        self.assertEqual(list(session_store.directory().glob('*.json')), [])
        self.assertEqual(list(session_store.directory().glob('*.tmp')), [])
        retry = self.client.post('/api/sessions', json=body)
        self.assertEqual(retry.status_code, 200, retry.text)
        sid = retry.json()['session_id']
        self.created.append(sid)
        self.assertEqual(self.client.post(f'/api/sessions/{sid}/init').status_code, 200)
        self.assertIsNotNone(session_store.load_all()[0][sid]['war_state'])

    def test_imported_fixed_reader_with_null_legacy_command_state_can_be_deleted(self):
        from backend import checkpoint_codec, session_store
        sid, _ = self._create_fixed_cancel_reader()
        original = session_store.directory() / (sid + '.json')
        before = original.read_bytes()
        data = session_store.serializable(self.main._SESSIONS[sid])
        data.update(id='adf000000abc', command_state=None)
        imported = self.client.post('/api/sessions/import', json={'export':checkpoint_codec.encode(data)})
        self.assertEqual(imported.status_code, 200, imported.text)
        identity = imported.json()['session_id']
        self.created.append(identity)
        path = '/api/sessions/' + identity
        with patch.object(self.h, 'dispose_unit_sessions') as release:
            removed = self.client.delete(path)
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertTrue(removed.json()['audit_retained'])
        self.assertTrue(removed.json()['runtime_cleanup_complete'])
        release.assert_not_called()
        repeated = self.client.delete(path)
        self.assertEqual(repeated.status_code, 404)
        self.assertEqual(repeated.json()['detail']['code'], 'saved_session_missing')
        self.assertEqual(repeated.json()['detail']['session_id'], identity)
        for suffix in ('', '/progress'):
            missing = self.client.get(path + suffix)
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.json()['detail']['code'], 'saved_session_missing')
            self.assertEqual(missing.json()['detail']['session_id'], identity)
        self.assertNotIn(identity, session_store.load_all()[0])
        self.assertEqual(original.read_bytes(), before)

    def test_post_delete_cleanup_failure_does_not_report_checkpoint_failure(self):
        from backend import session_store
        sid = 'adf000000ace'
        path = '/api/sessions/' + sid
        self.created.append(sid)
        self.main._SESSIONS[sid] = {'id': sid, 'command_state':None}
        checkpoint = session_store.directory() / (sid + '.json')
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        checkpoint.write_bytes(b'test-only stored checkpoint')
        with patch.object(self.h, 'dispose_unit_sessions', side_effect=RuntimeError('fixture')), \
                patch.object(self.h, 'ENGINE_NOTICES', []) as notices, \
                patch.object(self.h, 'forget_role_sessions') as forget:
            removed = self.client.delete(path)
            self.assertTrue(any('已删除' in note['message'] for note in removed.json()['notices']))
            self.assertEqual(notices, [])
        self.assertEqual(removed.status_code, 200)
        self.assertFalse(removed.json()['runtime_cleanup_complete'])
        self.assertTrue(removed.json()['audit_retained'])
        forget.assert_called_once_with(sid)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertFalse((session_store.directory() / (sid + '.json')).exists())

    def test_fixed_reader_can_delete_and_recheck_missing_during_model_work(self):
        from backend import session_store
        sid, path = self._create_fixed_cancel_reader()
        checkpoint = session_store.directory() / (sid + '.json')
        with self.main._OP_LOCK, patch.object(self.h, 'dispose_unit_sessions') as dispose, \
                patch.object(self.h, 'forget_role_sessions') as forget:
            removed = self.client.delete(path)
            repeated = self.client.delete(path)
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertTrue(removed.json()['runtime_cleanup_complete'])
        self.assertEqual(repeated.status_code, 404, repeated.text)
        self.assertEqual(repeated.json()['detail']['code'], 'saved_session_missing')
        self.assertFalse(checkpoint.exists())
        dispose.assert_not_called()
        forget.assert_not_called()

    def test_global_checkpoint_preserves_editable_save_and_skips_fixed_copies(self):
        from backend import session_store
        fixed, _ = self._create_fixed_cancel_reader()
        create = self.client.post('/api/sessions',json={'scenario':'isolated editable checkpoint fixture'})
        self.assertEqual(create.status_code, 200, create.text)
        editable = create.json()['session_id']
        self.created.append(editable)
        with patch.object(session_store, 'save', wraps=session_store.save) as save:
            checked = self.client.post('/api/sessions/checkpoint')
        self.assertEqual(checked.status_code, 200, checked.text)
        self.assertNotEqual(fixed, editable)
        self.assertEqual([call.args[0]['id'] for call in save.call_args_list], [editable])

    def test_serialized_fixed_read_does_not_flush_a_cached_copy(self):
        from backend import session_store
        fixed, _ = self._create_fixed_cancel_reader()

        @self.main._serialized(archive_local=True)
        def read(session_id):
            return self.main._get(session_id)['war_state']['history_replay']['cursor']

        with patch.object(session_store, 'save', wraps=session_store.save) as save:
            self.assertEqual(read(fixed), 0)
        save.assert_not_called()

    def test_busy_model_still_blocks_deleting_a_nonreader_record(self):
        sid = 'adf000000acf'
        self.created.append(sid)
        self.main._SESSIONS[sid] = {'id':sid, 'history_source_only':False}
        with self.main._OP_LOCK:
            rejected = self.client.delete('/api/sessions/' + sid)
        self.assertEqual(rejected.status_code, 409)
        self.assertIn('模型正在工作', rejected.json()['detail'])
        self.assertIn(sid, self.main._SESSIONS)

    def test_failed_fixed_reader_delete_releases_claim_and_preserves_file(self):
        from backend import session_store
        sid, path = self._create_fixed_cancel_reader()
        checkpoint = session_store.directory() / (sid + '.json')
        before = checkpoint.read_bytes()
        request_id = '7' * 32
        with self.main._OP_LOCK, patch.object(session_store, 'remove', side_effect=OSError('fixture disk failure')):
            rejected = self.client.delete(path, params={'delete_request_id':request_id})
        self.assertEqual(rejected.status_code, 500, rejected.text)
        detail = rejected.json()['detail']
        self.assertEqual(detail['code'], 'saved_session_delete_failed')
        self.assertEqual(detail['session_id'], sid)
        self.assertEqual(detail['delete_request_id'], request_id)
        self.assertEqual(rejected.headers['Cache-Control'], 'no-store')
        status_path = path + '/progress?check=deletion'
        status = self.client.get(status_path)
        self.assertEqual(status.status_code, 200, status.text)
        self.assertEqual(status.json()['archive_identity'], self.client.get(path).json()['archive_identity'])
        self.assertEqual(checkpoint.read_bytes(), before)
        self.assertIn(sid, self.main._SESSIONS)
        self.assertNotIn(sid, self.main._ARCHIVE_ACTIVITY)
        self.assertEqual(self.client.delete(path).status_code, 200)
        status = self.client.get(status_path)
        self.assertEqual(status.status_code, 404, status.text)
        self.assertEqual(status.json()['detail']['code'], 'saved_session_missing')

    def test_held_fixed_delete_does_not_block_library_or_another_archive(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store
        sid, path = self._create_fixed_cancel_reader()
        other, other_path = self._create_fixed_cancel_reader()
        held, release = Event(), Event()
        remove = session_store.remove
        checkpoint = session_store.directory()/(sid+'.json')
        before = checkpoint.read_bytes()

        def suspend(identity):
            if identity==sid:
                held.set()
                if not release.wait(12):
                    raise AssertionError('test did not release deletion')
                raise OSError('isolated deletion fault')
            return remove(identity)

        with patch.object(session_store,'remove',side_effect=suspend), ThreadPoolExecutor(3) as workers:
            pending = workers.submit(self.client.delete,path)
            try:
                self.assertTrue(held.wait(7))
                listed = workers.submit(self.client.get,'/api/sessions').result(7)
                self.assertEqual(listed.status_code,200,listed.text)
                self.assertTrue({sid,other}<={row['session_id'] for row in listed.json()['sessions']})
                status = workers.submit(self.client.get,path+'/progress?check=deletion').result(7)
                self.assertEqual(status.status_code,200,status.text)
                self.assertTrue(status.json()['archive_delete_pending'])
                self.assertEqual(status.json()['session_id'],sid)
                conflict = workers.submit(self.client.delete,path).result(7)
                self.assertEqual(conflict.status_code,409,conflict.text)
                advanced = workers.submit(self.client.post,other_path+'/next',json={'expected_turn':0}).result(7)
                self.assertEqual(advanced.status_code,200,advanced.text)
                self.assertEqual(advanced.json()['turn_count'],1)
                self.assertFalse(pending.done())
            finally:
                release.set()
            self.assertEqual(pending.result(7).status_code,500)
        self.assertEqual(checkpoint.read_bytes(),before)
        self.assertEqual(self.client.get(path).json()['turn_count'],0)
        ready = self.client.get(path+'/progress?check=deletion').json()
        self.assertEqual(ready['session_id'],sid)
        self.assertNotIn('archive_delete_pending',ready)
        self.assertEqual(self.client.delete(path).status_code,200)
        self.assertEqual(self.client.get(path).status_code,404)

    def test_deletion_lookup_defers_on_both_sides_of_a_peer_unlink(self):
        from backend import session_store
        if session_store.fcntl is None:
            self.skipTest('Cross-process archive locks require flock')
        sid, path = self._create_fixed_cancel_reader()
        status = path+'/progress?check=deletion'
        checkpoint = session_store.directory()/(sid+'.json')
        saved = checkpoint.read_bytes()
        with session_store.archive_writer(sid):
            before = self.client.get(status)
            self.assertEqual(before.status_code,409,before.text)
            self.assertEqual(before.json()['detail']['code'],'archive_writer_busy')
            self.assertEqual(before.headers['cache-control'],'no-store')
            self.assertEqual(self.client.get(path).status_code,200)
            self.assertEqual(checkpoint.read_bytes(),saved)
            session_store.remove(sid)
            after = self.client.get(status)
            self.assertEqual(after.status_code,409,after.text)
            self.assertEqual(after.json()['detail']['code'],'archive_writer_busy')
        final = self.client.get(status)
        self.assertEqual(final.status_code,404,final.text)
        self.assertEqual(final.json()['detail']['code'],'saved_session_missing')

    def test_disk_only_checkpoint_is_not_reported_as_missing(self):
        from backend import session_store
        sid = 'adf000000def'
        path = session_store.directory() / (sid + '.json')
        path.parent.mkdir(parents=True, exist_ok=True)
        original = b'test-only unreadable archive'
        path.write_bytes(original)
        for method in (self.client.get, self.client.delete):
            response = method('/api/sessions/' + sid)
            self.assertEqual(response.status_code, 409)
            detail = response.json()['detail']
            self.assertIn('原文件仍在', detail if isinstance(detail, str) else detail['message'])
        progress = self.client.get('/api/sessions/' + sid + '/progress')
        self.assertEqual(progress.status_code, 409)
        self.assertEqual(progress.json()['detail']['code'], 'saved_session_checkpoint_unreadable')
        self.assertIn('原文件仍在', progress.json()['detail']['message'])
        export = self.client.get('/api/sessions/' + sid + '/export', params={'expected_archive_instance': 'a' * 32})
        self.assertEqual(export.status_code, 409)
        self.assertEqual(export.json()['detail']['code'], 'saved_session_checkpoint_unreadable')
        self.assertIn('原文件仍在', export.json()['detail']['message'])
        self.assertNotIn('content-disposition', export.headers)
        self.assertEqual(path.read_bytes(), original)
        path.unlink()
        self.assertEqual(self.client.get('/api/sessions/' + sid).status_code, 404)
        self.assertEqual(self.client.delete('/api/sessions/' + sid).json()['detail']['code'], 'saved_session_missing')

    def test_import_receipt_reopens_exact_source_after_cold_restore_without_overwriting(self):
        from backend import checkpoint_codec, session_store
        sid, _ = self._create_fixed_cancel_reader()
        portable = session_store.serializable(self.main._SESSIONS[sid])
        target = 'adf000000abe'
        portable.update(id=target, _local_import_receipt={'id':'c'*32,'fingerprints':['d'*64,None]})
        raw = checkpoint_codec._wire(checkpoint_codec.encode(portable)).decode('utf-8')
        request = {'document_json':raw, 'import_request_id':'e'*32}
        # A slow read-only preview cannot occupy the model/commit lock.
        self.assertTrue(self.main._OP_LOCK.acquire(blocking=False))
        try:
            preview = self.client.post('/api/sessions/import/preview', json=request)
            self.assertEqual(preview.status_code, 200, preview.text)
        finally:
            self.main._OP_LOCK.release()
        self.assertNotIn(target, self.main._SESSIONS)
        with patch.object(session_store, '_stamp', side_effect=OSError('fixture metadata read failed after publication')):
            imported = self.client.post('/api/sessions/import', json=request)
        self.assertEqual(imported.status_code, 200, imported.text)
        self.assertEqual(imported.json()['import_request_id'], request['import_request_id'])
        self.created.append(target)
        file = session_store.directory() / (target + '.json')
        before = file.read_bytes()
        self.main._SESSIONS[target] = session_store.load_all()[0][target]
        with self.main._OP_LOCK, \
                patch.object(self.main, '_prepare_import', side_effect=AssertionError('the receipt should avoid a second decode')):
            replayed = self.client.post('/api/sessions/import', json=request)
            other_bytes = self.client.post('/api/sessions/import', json={**request,'document_json':raw+' '})
        self.assertEqual(replayed.json(), imported.json())
        self.assertEqual(replayed.json()['archive_identity'],
                         self.client.get('/api/sessions/' + target).json()['archive_identity'])
        self.assertEqual(other_bytes.status_code, 409)
        self.assertEqual(self.client.post('/api/sessions/import',json={**request,'import_request_id':'f'*32}).status_code,409)
        self.assertEqual(file.read_bytes(),before)
        for suffix in ('', '?compact=true'):
            downloaded = self.client.get('/api/sessions/' + target + '/export' + suffix)
            self.assertEqual(downloaded.status_code,200)
            portable_checkpoint = checkpoint_codec.decode(downloaded.json())
            self.assertNotIn('_local_import_receipt', portable_checkpoint)
            self.assertNotIn(session_store.CHECKPOINT_STAMP, portable_checkpoint)
        self.assertNotIn('_local_import_receipt', self.client.get('/api/sessions/' + target).json())

    def test_imported_file_cannot_install_a_local_receipt(self):
        from backend import checkpoint_codec, session_store
        sid, _ = self._create_fixed_cancel_reader()
        portable = session_store.serializable(self.main._SESSIONS[sid])
        target = 'adf000000abf'
        portable.update(id=target, _local_import_receipt={'id':'a'*32,'fingerprints':['b'*64,None]})
        imported = self.client.post('/api/sessions/import', json={'export':checkpoint_codec.encode(portable)})
        self.assertEqual(imported.status_code,200,imported.text)
        self.created.append(target)
        self.assertNotIn('_local_import_receipt',session_store.load_all()[0][target])

    def test_import_receipt_does_not_claim_missing_during_a_peer_write(self):
        from backend import session_store
        if session_store.fcntl is None:
            self.skipTest('Cross-process archive locks require flock')
        sid, nonce = 'ad0000000089', 'e' * 32
        url = f'/api/sessions/import/receipts/{sid}/{nonce}'
        lock = session_store.directory()/'.archive-locks'/(sid+'.lock')
        expected = {'session_id':sid,'request_id':nonce,'state':'missing'}
        self.assertEqual(self.client.get(url).json(),expected)
        self.assertFalse(lock.exists())
        with session_store.archive_writer(sid,create=True):
            status = self.client.get(url)
            self.assertEqual(status.status_code,409,status.text)
            self.assertEqual(status.json()['detail']['code'],'archive_writer_busy')
            self.assertEqual(status.headers['cache-control'],'no-store')
        self.assertEqual(self.client.get(url).json(),expected)
        self.assertFalse((session_store.directory()/(sid+'.json')).exists())

    def test_import_receipt_lookup_is_read_only_and_rejects_a_reregistered_archive(self):
        from backend import session_store
        source, _ = self._create_fixed_cancel_reader()
        target, token = 'adf000000c0a', 'b' * 32
        body = self._fixed_import_request(source, target, token)
        url = '/api/sessions/import/receipts/' + target + '/'
        path = '/api/sessions/' + target
        missing = self.client.get(url + token)
        self.assertEqual(missing.json(), {'session_id':target,'request_id':token,'state':'missing'})
        imported = self.client.post('/api/sessions/import', json=body)
        self.assertEqual(imported.status_code, 200, imported.text)
        self.created.append(target)
        checkpoint = session_store.directory() / (target + '.json')
        original = checkpoint.read_bytes()
        self.main._SESSIONS[target] = session_store.load_all()[0][target]
        with (
            self.main._OP_LOCK,
            patch.object(self.main, '_prepare_import', side_effect=AssertionError('unexpected file decode')),
            patch.object(session_store, 'save', side_effect=AssertionError('unexpected checkpoint write')),
        ):
            ready = self.client.get(url + token)
            wrong_token = self.client.get(url + 'f' * 32)
            wrong_archive = self.client.get('/api/sessions/import/receipts/' + source + '/' + token)
        self.assertEqual(ready.status_code,200,ready.text)
        self.assertEqual(ready.headers['cache-control'],'no-store')
        self.assertEqual(ready.json()['receipt'],imported.json())
        self.assertEqual(ready.json()['state'],'ready')
        for reply in (wrong_token,wrong_archive):
            self.assertEqual(reply.status_code,409,reply.text)
            self.assertEqual(reply.json()['detail']['code'],'import_receipt_conflict')
        self.assertEqual(checkpoint.read_bytes(),original)
        self.assertEqual(self.client.delete(path).status_code,200)
        self.assertEqual(self.client.get(url + token).json()['state'],'missing')
        replacement = self.client.post('/api/sessions/import',json={**body,'import_request_id':'e'*32})
        self.assertEqual(replacement.status_code,200,replacement.text)
        self.assertNotEqual(replacement.json()['archive_identity'],imported.json()['archive_identity'])
        self.assertEqual(self.client.get(url+token).json()['detail']['code'],'import_receipt_conflict')

    def _fixed_import_request(self, source, target, receipt):
        from backend import checkpoint_codec, session_store
        portable = session_store.serializable(self.main._SESSIONS[source])
        portable['id'] = target
        return {'document_json': checkpoint_codec._wire(checkpoint_codec.encode(portable)).decode('utf-8'),
                'import_request_id': receipt}

    def _simultaneous_imports(self, requests):
        # Make each confirmation finish real file validation before either
        # can enter the commit section. A receipt miss cannot be assumed safe.
        gate = Barrier(len(requests), timeout=12)
        prepare = self.main._prepare_import

        def prepare_together(payload):
            result = prepare(payload)
            gate.wait()
            return result

        with patch.object(self.main, '_prepare_import', side_effect=prepare_together), \
                ThreadPoolExecutor(max_workers=len(requests)) as clients:
            return list(clients.map(lambda body: self.client.post('/api/sessions/import', json=body), requests))

    def test_distinct_fixed_imports_commit_even_while_model_lane_is_busy(self):
        from backend import session_store
        source, _ = self._create_fixed_cancel_reader()
        targets = ['adf000000ac0', 'adf000000ac1']
        self.created.extend(targets)
        requests = [self._fixed_import_request(source, sid, key * 32) for sid, key in zip(targets, 'ab')]
        with self.main._OP_LOCK, patch.object(self.h, '_run_brain', side_effect=AssertionError('reader import is archival')):
            replies = self._simultaneous_imports(requests)
        self.assertEqual([r.status_code for r in replies], [200, 200])
        self.assertEqual([r.json()['session_id'] for r in replies], targets)
        persisted, errors = session_store.load_all()
        self.assertEqual(errors, [])
        self.assertTrue(all(persisted[sid]['history_source_only'] for sid in targets))
        self.assertTrue(all(persisted[sid]['turn_count'] == 0 for sid in targets))

    def test_same_fixed_import_receipt_is_published_only_once(self):
        from backend import session_store
        source, _ = self._create_fixed_cancel_reader()
        target = 'adf000000ac2'
        self.created.append(target)
        request = self._fixed_import_request(source, target, 'c' * 32)
        with patch.object(session_store, 'save', wraps=session_store.save) as save:
            first, second = self._simultaneous_imports([request, request])
            self.assertEqual([first.status_code, second.status_code], [200, 200])
            self.assertEqual(first.json(), second.json())
            save.assert_called_once()
        disk = session_store.load_all()[0][target]
        self.assertEqual(disk['_local_import_receipt']['id'], request['import_request_id'])

    def test_open_fixed_archive_pins_the_import_receipt_not_just_its_id(self):
        from backend import session_store
        source, _ = self._create_fixed_cancel_reader()
        target = 'adf000000ad3'
        path = '/api/sessions/' + target
        request = self._fixed_import_request(source, target, '1' * 32)
        self.created.append(target)
        created = self.client.post('/api/sessions/import', json=request)
        self.assertEqual(created.status_code, 200, created.text)
        original = created.json()['archive_identity']
        params = {'expected_archive_instance': original['instance'], 'expected_dataset_hash': original['dataset_hash']}
        self.assertEqual(self.client.get(path, params=params).json()['archive_identity'], original)
        self.assertEqual(self.client.delete(path).status_code, 200)
        missing = self.client.get(path, params=params)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()['detail']['code'], 'saved_session_missing')

        replaced = self.client.post('/api/sessions/import', json={**request, 'import_request_id': '2' * 32})
        self.assertEqual(replaced.status_code, 200, replaced.text)
        current = replaced.json()['archive_identity']
        self.assertEqual(current['dataset_hash'], original['dataset_hash'])
        self.assertNotEqual(current['instance'], original['instance'])
        checkpoint = session_store.directory() / (target + '.json')
        before = checkpoint.read_bytes()
        old_read = self.client.get(path, params=params)
        self.assertEqual(old_read.status_code, 409)
        self.assertEqual(old_read.json()['detail']['code'], 'archive_identity_changed')
        self.assertNotIn('war_state', old_read.json())
        fresh = self.client.get(path, params={**params, 'expected_archive_instance': current['instance']})
        self.assertEqual(fresh.json()['archive_identity'], current)
        self.assertEqual(checkpoint.read_bytes(), before)
        disk = session_store.load_all()[0][target]
        self.assertEqual(disk['_local_import_receipt']['id'], '2' * 32)

    def test_old_fixed_reader_cannot_advance_a_replacement_at_same_position(self):
        from backend import checkpoint_codec, session_store
        target, path = self._create_fixed_cancel_reader()
        first = self.client.get(path).json()['archive_identity']
        created = self.client.post('/api/sessions', json={
            'scenario': '另一份固定史料', 'battle': '抗日战争-第二次长沙会战-1941.09.07至1941.10.09',
            'product_mode': 'analysis', 'simulation_mode': 'replay', 'history_source_only': True,
            'historical_source_version': '1.2.4',
        })
        self.assertEqual(created.status_code, 200, created.text)
        source = created.json()['session_id']
        self.created.append(source)
        self.assertEqual(self.client.post(f'/api/sessions/{source}/init').status_code, 200)
        portable = checkpoint_codec.decode(self.client.get(f'/api/sessions/{source}/export?compact=true').json())
        self.assertNotIn('_local_archive_instance', portable)
        portable.update(id=target, _local_archive_instance=first['instance'])
        request = {'export': checkpoint_codec.encode(portable)}
        checkpoint = session_store.directory() / (target + '.json')

        def replace():
            self.assertEqual(self.client.delete(path).status_code, 200)
            imported = self.client.post('/api/sessions/import', json=request)
            self.assertEqual(imported.status_code, 200, imported.text)
            return self.client.get(path + '/progress').json()['archive_identity']

        second = replace()
        self.assertNotEqual(second['dataset_hash'], first['dataset_hash'])
        self.assertNotEqual(second['instance'], first['instance'])
        before = checkpoint.read_bytes()
        rejected = self.client.post(path + '/next', json={'expected_turn': 0, 'expected_dataset_hash': first['dataset_hash']})
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.json()['detail']['code'], 'archive_identity_changed')
        self.assertEqual(checkpoint.read_bytes(), before)

        # Even an identical portable copy is a distinct local registration.
        third = replace()
        self.assertEqual(third['dataset_hash'], second['dataset_hash'])
        self.assertNotEqual(third['instance'], second['instance'])
        before = checkpoint.read_bytes()
        stale = {'expected_turn': 0, 'expected_dataset_hash': second['dataset_hash'],
                 'expected_archive_instance': second['instance']}
        rejected = self.client.post(path + '/next', json=stale)
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.json()['detail']['code'], 'archive_identity_changed')
        position = self.client.get(path + '/history-position', params={
            'dataset_hash': second['dataset_hash'], 'expected_archive_instance': second['instance']})
        self.assertEqual(position.status_code, 409)
        self.assertEqual(checkpoint.read_bytes(), before)
        self.assertEqual(self.client.get(path).json()['turn_count'], 0)
        self.main._SESSIONS[target] = session_store.load_all()[0][target]
        self.assertEqual(self.client.get(path).json()['archive_identity'], third)
        advanced = self.client.post(path + '/next', json={**stale, 'expected_archive_instance': third['instance']})
        self.assertEqual(advanced.status_code, 200, advanced.text)
        self.assertEqual(advanced.json()['turn_count'], 1)
        self.assertEqual(advanced.json()['archive_identity'], third)
        regular = self.client.get(path + '/export').json()
        self.assertNotIn('_local_archive_instance', regular['session'])
        compact = self.client.get(path + '/export?compact=true').json()
        self.assertNotIn('_local_archive_instance', checkpoint_codec.decode(compact))

    def test_fixed_export_checks_identity_and_never_returns_a_replacement(self):
        from backend import checkpoint_codec, session_store
        target, path = self._create_fixed_cancel_reader()
        first = self.client.get(path).json()['archive_identity']
        portable = self.client.get(path + '/export').json()
        checkpoint = session_store.directory() / (target + '.json')
        self.assertEqual(self.client.delete(path).status_code, 200)
        missing = self.client.get(path + '/export', params={'expected_archive_instance': first['instance']})
        self.assertEqual(missing.status_code, 404)

        imported = self.client.post('/api/sessions/import', json={'export': portable})
        self.assertEqual(imported.status_code, 200, imported.text)
        current = self.client.get(path).json()['archive_identity']
        self.assertNotEqual(current['instance'], first['instance'])
        self.assertEqual(current['dataset_hash'], first['dataset_hash'])
        before = checkpoint.read_bytes()
        for compact in (False, True):
            common = {'compact': str(compact).lower(), 'expected_dataset_hash': first['dataset_hash']}
            stale = self.client.get(path + '/export', params={**common, 'expected_archive_instance': first['instance']})
            self.assertEqual(stale.status_code, 409)
            self.assertEqual(stale.json()['detail']['code'], 'archive_identity_changed')
            self.assertNotIn('content-disposition', stale.headers)
            self.assertNotIn('x-gentactix-archive-identity', stale.headers)
            wrong_edition = self.client.get(path + '/export', params={**common, 'expected_dataset_hash': '0' * 64})
            self.assertEqual(wrong_edition.status_code, 409)
            self.assertNotIn('content-disposition', wrong_edition.headers)
            accepted = self.client.get(path + '/export', params={**common, 'expected_archive_instance': current['instance']})
            self.assertEqual(accepted.status_code, 200)
            self.assertIn('attachment;', accepted.headers['content-disposition'])
            self.assertEqual(accepted.headers['cache-control'], 'no-store')
            saved = checkpoint_codec.decode(accepted.json()) if compact else accepted.json()['session']
            self.assertEqual(saved['id'], target)
            self.assertNotIn('_local_archive_instance', saved)
            self.assertEqual(checkpoint.read_bytes(), before)
        self.assertEqual(missing.json()['detail']['code'], 'saved_session_missing')

    def test_import_confirmation_binds_to_exact_preview_file_texts(self):
        import hashlib
        from backend import session_store

        sid, path = self._create_fixed_cancel_reader()
        document = self.client.get(path + '/export').text
        self.assertEqual(self.client.delete(path).status_code, 200)
        checkpoint = session_store.directory() / (sid + '.json')
        texts = {'document_json': document, 'snapshot_json': '{"note":"isolated snapshot"}'}
        preview = self.client.post('/api/sessions/import/preview', json={**texts, 'preview_request_id': '1' * 32})
        self.assertEqual(preview.status_code, 200, preview.text)
        binding = preview.json()['preview_binding']
        self.assertEqual(binding['request_id'], '1' * 32)
        self.assertEqual(binding['file_fingerprints'], [hashlib.sha256(text.encode()).hexdigest() for text in texts.values()])
        self.assertFalse(checkpoint.exists())
        confirmed = {**texts, 'import_request_id': '2' * 32, 'expected_preview_fingerprints': binding['file_fingerprints']}
        for field in texts:
            with self.subTest(field=field):
                wrong = self.client.post('/api/sessions/import', json={**confirmed, field: texts[field] + ' '})
                self.assertEqual(wrong.status_code, 409, wrong.text)
                self.assertEqual(wrong.json()['detail']['code'], 'import_preview_changed')
                self.assertFalse(checkpoint.exists())
        restored = self.client.post('/api/sessions/import', json=confirmed)
        self.assertEqual(restored.status_code, 200, restored.text)
        before_retry = checkpoint.read_bytes()
        repeated = self.client.post('/api/sessions/import', json=confirmed)
        self.assertEqual(repeated.json(), restored.json())
        self.assertEqual(checkpoint.read_bytes(), before_retry)

    def test_archive_export_digest_matches_exact_wire_bytes_in_both_formats(self):
        import hashlib
        from backend import session_store

        sid, path = self._create_fixed_cancel_reader()
        identity = self.client.get(path).json()['archive_identity']
        checkpoint = session_store.directory() / (sid + '.json')
        before = checkpoint.read_bytes()
        for compact in ('true', 'false'):
            with self.subTest(compact=compact):
                response = self.client.get(path + '/export', params={
                    'compact': compact, 'expected_archive_instance': identity['instance'],
                    'expected_dataset_hash': identity['dataset_hash'],
                }, headers={'Origin': 'http://127.0.0.1:15174'})
                self.assertEqual(response.status_code, 200, response.text[:500])
                digest_header = 'x-gentactix-archive-sha256'
                identity_header = 'x-gentactix-archive-identity'
                self.assertEqual(response.headers[identity_header], f"{sid}:{identity['instance']}:{identity['dataset_hash']}")
                self.assertEqual(response.headers[digest_header], hashlib.sha256(response.content).hexdigest())
                self.assertNotEqual(response.headers[digest_header], hashlib.sha256(response.content + b' ').hexdigest())
                self.assertIn(digest_header, response.headers['access-control-expose-headers'].lower())
                self.assertIn(identity_header, response.headers['access-control-expose-headers'].lower())
                self.assertEqual(int(response.headers['content-length']), len(response.content))
        self.assertEqual(checkpoint.read_bytes(), before)

    def test_guarded_delete_cannot_remove_a_replacement_with_the_same_id(self):
        from backend import session_store
        target, path = self._create_fixed_cancel_reader()
        original = self.client.get(path).json()['archive_identity']
        portable = self.client.get(path + '/export').json()
        self.assertEqual(self.client.delete(path).status_code, 200)
        self.assertEqual(self.client.post('/api/sessions/import', json={'export': portable}).status_code, 200)
        replacement = self.client.get(path).json()['archive_identity']
        checkpoint = session_store.directory() / (target + '.json')
        before = checkpoint.read_bytes()
        conflict = self.client.delete(path, params={
            'expected_archive_instance': original['instance'], 'expected_dataset_hash': original['dataset_hash'],
            'delete_request_id': '1' * 32,
        })
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()['detail']['code'], 'archive_identity_changed')
        self.assertNotIn('delete_request_id', conflict.json())
        self.assertEqual(checkpoint.read_bytes(), before)
        self.assertEqual(self.client.get(path).json()['archive_identity'], replacement)
        row = next(row for row in self.client.get('/api/sessions').json()['sessions'] if row['session_id'] == target)
        self.assertEqual(row['archive_identity'], replacement)
        allowed = self.client.delete(path, params={
            'expected_archive_instance': replacement['instance'], 'expected_dataset_hash': replacement['dataset_hash'],
            'delete_request_id': '2' * 32,
        })
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()['delete_request_id'], '2' * 32)
        self.assertEqual(allowed.json()['deleted_archive_identity'], replacement)
        self.assertFalse(checkpoint.exists())

    def test_old_checkpoint_identity_is_stable_without_migrating_file(self):
        from backend import session_store
        target, path = self._create_fixed_cancel_reader()
        session = self.main._SESSIONS[target]
        session.pop('_local_archive_instance')
        session_store.save(session)
        checkpoint = session_store.directory() / (target + '.json')
        original = checkpoint.read_bytes()
        prior = self.client.get(path).json()['archive_identity']
        self.main._SESSIONS[target] = session_store.load_all()[0][target]
        self.assertEqual(self.client.get(path + '/progress').json()['archive_identity'], prior)
        self.assertEqual(checkpoint.read_bytes(), original)

    def test_concurrent_fixed_imports_cannot_overwrite_identity_or_reuse_receipt(self):
        from backend import session_store
        source, _ = self._create_fixed_cancel_reader()
        cases = [('adf000000ac3', 'adf000000ac3', 'd', 'e', '不会覆盖'),
                 ('adf000000ac4', 'adf000000ac5', 'f', 'f', '已关联另一份文件')]
        for first, second, key_a, key_b, detail in cases:
            with self.subTest(detail=detail):
                self.created.extend({first, second})
                requests = [self._fixed_import_request(source, sid, key * 32)
                            for sid, key in ((first, key_a), (second, key_b))]
                with patch.object(session_store, 'save', wraps=session_store.save) as save:
                    replies = self._simultaneous_imports(requests)
                    self.assertEqual(sorted(r.status_code for r in replies), [200, 409])
                    save.assert_called_once()
                rejected = next(r for r in replies if r.status_code == 409)
                reason = rejected.json()['detail']
                if first == second:
                    self.assertEqual(reason['code'], 'import_target_exists')
                    reason = reason['message']
                self.assertIn(detail, reason)
                winner = next(r.json()['session_id'] for r in replies if r.status_code == 200)
                self.assertEqual({sid for sid in {first, second} if (session_store.directory() / (sid + '.json')).exists()},
                                 {winner})

    def test_fixed_import_write_failure_is_not_published_and_can_retry(self):
        import errno
        from backend import session_store
        source, _ = self._create_fixed_cancel_reader()
        target = 'adf000000ac6'
        self.created.append(target)
        request = self._fixed_import_request(source, target, '6' * 32)
        receipt = f'/api/sessions/import/receipts/{target}/' + '6' * 32
        for number, status, code, hint in (
            (errno.ENOSPC, 507, 'import_storage_full', '释放空间'),
            (getattr(errno, 'EDQUOT', errno.ENOSPC), 507, 'import_storage_full', '释放空间'),
            (errno.EROFS, 503, 'import_storage_not_writable', '恢复目录的写入权限'),
            (errno.EACCES, 503, 'import_storage_not_writable', '恢复目录的写入权限'),
            (errno.EIO, 502, 'import_storage_write_failed', '检查存档目录'),
        ):
            with self.subTest(error_number=number):
                with patch.object(session_store.os, 'replace', side_effect=OSError(number, 'private failure', '/secret/checkpoint')):
                    rejected = self.client.post('/api/sessions/import', json=request)
                self.assertEqual(rejected.status_code, status, rejected.text)
                detail = rejected.json()['detail']
                self.assertEqual((detail['code'],detail['session_id']), (code,target))
                self.assertEqual(detail['import_request_id'],request['import_request_id'])
                self.assertEqual(rejected.headers['Cache-Control'],'no-store')
                self.assertIn(hint, detail['message'])
                self.assertNotIn('/secret', rejected.text)
                self.assertNotIn(target, self.main._SESSIONS)
                self.assertNotIn(target, self.main._IMPORT_CLAIMS)
                self.assertFalse((session_store.directory() / (target + '.json')).exists())
                self.assertEqual(list(session_store.directory().glob('*.tmp')), [])
                self.assertEqual(self.client.get(receipt).json()['state'], 'missing')

        def deny_writer(*_args, **_kwargs):
            try:
                raise OSError(errno.EROFS, 'private lock failure', '/secret/lock')
            except OSError as fault:
                raise session_store.ArchiveLockUnavailable() from fault

        with patch.object(session_store,'archive_writer',side_effect=deny_writer):
            blocked = self.client.post('/api/sessions/import', json=request)
        self.assertEqual(blocked.status_code,503)
        self.assertEqual(blocked.json()['detail']['code'],'import_storage_not_writable')
        self.assertEqual(blocked.json()['detail']['import_request_id'],request['import_request_id'])
        self.assertEqual(self.client.get(receipt).json()['state'],'missing')
        # Directory sync follows publication. It must keep the successful
        # receipt and the original file rather than authorize a new import.
        with patch.object(session_store,'_sync_archive_directory',side_effect=OSError(errno.EIO,'fixture sync failure')):
            published = self.client.post('/api/sessions/import', json=request)
        self.assertEqual(published.status_code, 200, published.text)
        self.assertEqual(self.client.get(receipt).json()['receipt'],published.json())
        snapshot = self.client.get('/api/sessions/'+target).json()
        self.assertTrue(snapshot['archive_progress']['directory_sync_unconfirmed'])

    def test_fixed_import_keeps_library_receipts_and_unrelated_imports_available_while_saving(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store

        source, _ = self._create_fixed_cancel_reader()
        target, other = 'adf000000ac9', 'adf000000ad0'
        self.created.extend([target, other])
        token = '9' * 32
        pending = self._fixed_import_request(source, target, token)
        distinct = self._fixed_import_request(source, other, '0' * 32)
        entered, resume = Event(), Event()
        save = session_store.save

        def held_save(session, **kwargs):
            if session['id'] == target:
                entered.set()
                if not resume.wait(12):
                    raise AssertionError('test did not release the import')
            return save(session, **kwargs)

        def get(path):
            return self.client.get(path)

        def confirm(data):
            return self.client.post('/api/sessions/import', json=data)

        status = f'/api/sessions/import/receipts/{target}/{token}'
        with patch.object(session_store, 'save', side_effect=held_save) as saves, ThreadPoolExecutor(3) as clients:
            first = clients.submit(confirm,pending)
            try:
                self.assertTrue(entered.wait(7))
                listed = clients.submit(get,'/api/sessions').result(7)
                self.assertEqual(listed.status_code, 200, listed.text)
                self.assertNotIn(target, {item['session_id'] for item in listed.json()['sessions']})
                self.assertEqual(clients.submit(get,status).result(7).json()['state'], 'pending')
                conflict = clients.submit(get,f'/api/sessions/import/receipts/{other}/{token}').result(7)
                self.assertEqual(conflict.json()['detail']['code'], 'import_receipt_conflict')
                opening = clients.submit(get,f'/api/sessions/{target}').result(7)
                self.assertEqual(opening.json()['detail']['code'], 'saved_session_import_pending')
                other_result = clients.submit(confirm,distinct).result(7)
                self.assertEqual(other_result.status_code, 200, other_result.text)
                self.assertEqual(other_result.json()['session_id'], other)
                self.assertFalse((session_store.directory()/(target+'.json')).exists())
                self.assertFalse(first.done())
                repeated = clients.submit(confirm,pending)
            finally:
                resume.set()
            self.assertEqual(first.result(8).status_code, 200)
            self.assertEqual(repeated.result(8).json(), first.result().json())
            self.assertEqual(saves.call_count, 2)
        self.assertNotIn(target, self.main._IMPORT_CLAIMS)
        self.assertEqual(self.client.get(status).json()['state'], 'ready')

    def test_new_reader_cannot_replace_an_import_that_reserved_its_id(self):
        from backend import session_store
        source, _ = self._create_fixed_cancel_reader()
        target = 'adf000000ac8'
        self.created.append(target)
        imported = self.client.post('/api/sessions/import', json=self._fixed_import_request(source, target, '8' * 32))
        self.assertEqual(imported.status_code, 200)
        checkpoint = session_store.directory() / (target + '.json')
        saved = checkpoint.read_bytes()
        create = self.main._new_session

        def collided(*args, **kwargs):
            return {**create(*args, **kwargs), 'id': target}

        with patch.object(self.main, '_new_session', side_effect=collided):
            rejected = self.client.post('/api/sessions', json={
                'scenario': '另一份课堂史料', 'battle': LAZIKOU, 'product_mode': 'analysis',
                'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.1.0',
            })
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(checkpoint.read_bytes(), saved)
        self.assertIn('_local_import_receipt', self.main._SESSIONS[target])

    def test_nonreader_import_keeps_the_existing_model_lane_rule(self):
        with self.main._OP_LOCK, \
                patch.object(self.main, '_prepare_import', return_value={'history_source_only': False}), \
                patch.object(self.main, '_commit_import', side_effect=AssertionError('model lane admission required')):
            response = self.client.post('/api/sessions/import', json={})
        self.assertEqual(response.status_code, 409)
        self.assertIn('模型正在工作', response.json()['detail'])

    def test_existing_nonreader_receipt_still_avoids_decoding_twice(self):
        target = 'adf000000ac7'
        self.created.append(target)
        request = {'document_json': '{}', 'import_request_id': '7' * 32}
        self.main._SESSIONS[target] = {'id': target, 'turn_count': 0, 'history_source_only': False,
                                      '_local_import_receipt': self.main._import_receipt(request)}
        with patch.object(self.main, '_prepare_import', side_effect=AssertionError('acknowledgement is already saved')):
            reply = self.client.post('/api/sessions/import', json=request)
            self.assertEqual(reply.json(), {'session_id': target, 'turn_count': 0})
            with self.main._OP_LOCK:
                busy = self.client.post('/api/sessions/import', json=request)
            self.assertEqual(busy.status_code, 409)

    def test_preview_is_readonly_and_reports_unprofiled_battles(self):
        before = len(self.main._SESSIONS)
        response = self.client.get('/api/historical-initial', params={'battle': WUHAN})
        self.assertEqual(response.status_code, 200, response.text)
        value = response.json()
        self.assertEqual(value['status'], 'partial')
        self.assertEqual(value['readiness']['roster_count'], 118)
        self.assertFalse(value['readiness']['ready_for_process_simulation'])
        self.assertEqual(len(self.main._SESSIONS), before)
        response = self.client.get('/api/historical-initial', params={'battle': '长平之战'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['status'], 'partial')
        self.assertIsNotNone(response.json()['initial'])
        self.assertFalse(response.json()['readiness']['ready_for_process_simulation'])
        self.assertEqual(self.client.get('/api/historical-initial', params={'battle': 'unknown'}).status_code, 404)

    def test_create_pins_profile_then_init_advance_and_restore_are_self_contained(self):
        from backend import session_store
        sid = self.create(); url = '/api/sessions/' + sid
        with patch.object(replay, 'dataset', side_effect=AssertionError('Do not reload source')), \
             patch.object(initial, 'DATA_ROOT', initial.DATA_ROOT / 'unavailable'):
            response = self.client.post(url + '/init')
            self.assertEqual(response.status_code, 200, response.text)
            world = response.json()['war_state']
            self.assertEqual(len(world['red_units']) + len(world['blue_units']), 118)
            response = self.client.post(url + '/next', json={'expected_turn': 0})
            self.assertEqual(response.status_code, 200, response.text)
            loaded, errors = session_store.load_all()
            self.assertFalse(errors)
            self.assertEqual(loaded[sid]['war_state'], response.json()['war_state'])
            self.assertEqual(loaded[sid]['source_replay_snapshot'], self.main._SESSIONS[sid]['source_replay_snapshot'])

    def test_afsim_receipt_distinguishes_geographic_entities_and_roster_records(self):
        from backend import afsim_history
        pinned = replay.pin(WUHAN)
        def run(_session, scene, *_args):
            return {}, {'history_token': scene['history_token'], 'entity_count': len(scene['entities'])}
        with patch('backend.afsim_world.run_scene', side_effect=run):
            world = afsim_history.execute({'battle_choice': WUHAN, 'source_replay_snapshot': pinned}, 0)
        receipt = world['afsim']
        self.assertEqual(receipt['historical_roster_count'], 118)
        self.assertEqual(receipt['combat_entity_count'], 0)
        self.assertEqual(receipt['geographic_reference_count'], receipt['entity_count'])
        self.assertFalse(receipt['battlefield_initialized'])

    def test_native_observation_has_no_command_capabilities_for_roster_reference(self):
        from backend import afsim_state
        world = replay.frame_pinned(replay.pin(WUHAN), 0)
        session = {'id': 'abcdef123456', 'war_state': world, 'turn_count': 0, 'time_step': '1天',
                   'simulation_mode': 'replay', 'execution_backend': 'afsim'}
        observation = afsim_state.observation(session, {'limit': 8})
        self.assertEqual(observation['history_replay']['roster_total'], 118)
        for unit in observation['units']:
            self.assertEqual(unit['actions'], [])
            self.assertFalse(unit['available'])
        self.assertNotIn('source_snapshot', json.dumps(observation, ensure_ascii=False))
        self.assertNotIn('historical_facts', json.dumps(observation, ensure_ascii=False))

    def test_import_and_source_bindings_cannot_be_swapped_between_sessions(self):
        from backend import session_store
        sid = self.create(); path = '/api/sessions/' + sid
        self.assertEqual(self.client.post(path + '/init').status_code, 200)
        session = session_store.serializable(self.main._SESSIONS[sid])
        other = replay.pin('抗日战争-徐州会战总览-1938.01至1938.05')
        session['source_replay_snapshot'] = other
        with self.assertRaises(ValueError): session_store.validate(session)
        session = session_store.serializable(self.main._SESSIONS[sid])
        session.pop('source_replay_snapshot')
        with self.assertRaises(ValueError): session_store.validate(session)

    def test_archival_import_preview_and_restore_keep_frozen_version_and_cursor(self):
        from backend import afsim_history, session_store
        battle = '抗日战争-第二次长沙会战-1941.09.07至1941.10.09'
        created = self.client.post('/api/sessions', json={
            'scenario': '固定史料导入复核', 'battle': battle, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.2.0',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.created.append(sid)
        path = '/api/sessions/' + sid
        self.assertEqual(self.client.post(path + '/init').status_code, 200)
        response = self.client.post(path + '/next', json={'expected_turn': 0})
        self.assertEqual(response.status_code, 200, response.text)
        source = self.main._SESSIONS[sid]
        frozen = source['war_state']
        next_frame = replay.frame_for_session(source, 2)
        source_file = session_store.directory() / (sid + '.json')
        original = source_file.read_bytes()
        exports = [self.client.get(path + '/export', params={'compact': compact}) for compact in ('false', 'true')]
        for export, export_format in zip(exports, ('gentactix-session-v1', 'gentactix-session-v2')):
            with self.subTest(export_format=export_format), \
                    patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': self.folder.name + '/' + export_format,
                                            'GENTACTIX_TRACE_DIR': self.folder.name + '/traces-' + export_format}), \
                    patch.object(replay, 'dataset', side_effect=AssertionError('Import must not read live corpus')), \
                    patch.object(initial, 'DATA_ROOT', initial.DATA_ROOT / 'unavailable'), \
                    patch.object(self.h, 'ask_xuanji', side_effect=AssertionError('Import must not call DSH')) as dsh, \
                    patch.object(afsim_history, 'execute', side_effect=AssertionError('Import must not call AFSIM')) as afsim:
                self.assertEqual(export.status_code, 200, export.text)
                self.assertEqual(export.json()['format'], export_format)
                self.main._SESSIONS.pop(sid, None)
                payload = {'document_json': export.text}
                preview = self.client.post('/api/sessions/import/preview', json=payload)
                self.assertEqual(preview.status_code, 200, preview.text)
                self.assertFalse(preview.json()['conflict'])
                cursor = preview.json()['historical_replay']
                self.assertEqual(cursor['profile_version'], '1.2.0')
                self.assertEqual(cursor['cursor'], 1)
                self.assertEqual(cursor['total'], frozen['history_replay']['total'])
                self.assertEqual(cursor['date_label'], frozen['current_time'])
                self.assertEqual(cursor['dataset_hash'], frozen['history_replay']['dataset_hash'])
                self.assertEqual(cursor['reader'], 'source_only')
                self.assertFalse(session_store.directory().exists())
                self.assertEqual(self.client.post('/api/sessions/import', json=payload).status_code, 200)
                self.assertEqual(self.client.get(path).json()['war_state'], frozen)
                self.assertTrue(self.client.get(path).json()['settings']['history_source_only'])
                advance = self.client.post(path + '/next', json={'expected_turn': 1})
                self.assertEqual(advance.status_code, 200, advance.text)
                self.assertEqual(advance.json()['war_state'], next_frame)
                self.assertEqual(self.client.post('/api/sessions/import', json=payload).status_code, 409)
                dsh.assert_not_called()
                afsim.assert_not_called()
        self.assertEqual(source_file.read_bytes(), original)

    def test_import_rejects_a_missing_later_stage_event_before_reading_it(self):
        from backend import checkpoint_codec, session_store

        battle = '抗日战争-第二次长沙会战-1941.09.07至1941.10.09'
        created = self.client.post('/api/sessions', json={
            'scenario': '阶段事件缺失回归', 'battle': battle, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.2.0',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.created.append(sid)
        self.assertEqual(self.client.post('/api/sessions/' + sid + '/init').status_code, 200)
        document = session_store.serializable(self.main._SESSIONS.pop(sid))
        snapshot = document['source_replay_snapshot']
        pack = snapshot['pack']
        end = pack['events'].pop()
        self.assertIn('historical_binding', end)
        pack['dataset_hash'] = replay._digest({key: value for key, value in pack.items()
                                               if key != 'dataset_hash'})
        document['war_state']['history_replay'].update(
            source_snapshot=pack, total=len(pack['events']),
            dataset_hash=replay._pinned_dataset_hash(pack, snapshot['initial']))
        source = session_store.directory() / (sid + '.json')
        original = source.read_bytes()

        with (patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': self.folder.name + '/stage-import'}),
              patch.object(replay, 'dataset', side_effect=AssertionError('Import must not read live archives')),
              patch.object(initial, 'DATA_ROOT', initial.DATA_ROOT / 'unavailable')):
            for export in ({'format': checkpoint_codec.V1, 'session': document},
                           checkpoint_codec.encode(document)):
                for route in ('/api/sessions/import/preview', '/api/sessions/import'):
                    with self.subTest(format=export['format'], route=route):
                        response = self.client.post(route, json={'export': export})
                        self.assertEqual(response.status_code, 422, response.text)
                        self.assertIn('固定档案缺少阶段史料事件', response.json()['detail'])
            self.assertNotIn(sid, self.main._SESSIONS)
            self.assertFalse(session_store.directory().exists())
        self.assertEqual(source.read_bytes(), original)

    def test_import_rejects_a_changed_period_in_a_sealed_statistical_link(self):
        from backend import checkpoint_codec, session_store

        battle = '抗日战争-万家岭战役-1938.09下旬至1938.10'
        created = self.client.post('/api/sessions', json={
            'scenario': '军级统计期间导入回归', 'battle': battle, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '2.3.2',
        })
        self.assertEqual(created.status_code, 200, created.text)
        identity = created.json()['session_id']
        self.created.append(identity)
        address = '/api/sessions/' + identity
        self.assertEqual(self.client.post(address + '/init').status_code, 200)
        session = session_store.serializable(self.main._SESSIONS.pop(identity))
        stored = session_store.directory() / (identity + '.json')
        original_bytes = stored.read_bytes()
        snapshot = session['source_replay_snapshot']
        initial_record = snapshot['initial']
        definition = initial_record['definition']
        measure = next(row for phase in definition['phases'] for row in phase.get('measurements', [])
                       if row['id'] == 'WJL-M-66-participants')
        measure['date']['label'] = '1938-09-30至1938-10-15'
        initial_record['definition_hash'] = initial.digest(definition)
        session['war_state']['historical_initial'] = initial_record
        session['war_state']['history_replay']['dataset_hash'] = replay._pinned_dataset_hash(
            snapshot['pack'], initial_record)

        with (patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': self.folder.name + '/period-import'}),
              patch.object(replay, 'dataset', side_effect=AssertionError('Import must not read live archives')),
              patch.object(initial, 'DATA_ROOT', initial.DATA_ROOT / 'unavailable')):
            for exported in ({'format': checkpoint_codec.V1, 'session': session},
                             checkpoint_codec.encode(session)):
                for route in ('/api/sessions/import/preview', '/api/sessions/import'):
                    with self.subTest(format=exported['format'], route=route):
                        response = self.client.post(route, json={'export': exported})
                        self.assertEqual(response.status_code, 422, response.text)
                        self.assertIn('统计期间不一致', response.json()['detail'])
            self.assertNotIn(identity, self.main._SESSIONS)
            self.assertFalse(session_store.directory().exists())
        self.assertEqual(stored.read_bytes(), original_bytes)

    def test_import_rejects_a_document_pack_from_another_edition_before_reading_it(self):
        from pathlib import Path
        from backend import checkpoint_codec, session_store

        battle = '抗日战争-湘西会战-1945.04.09至1945.06.07'
        created = self.client.post('/api/sessions', json={
            'scenario': '文书版本错配回归', 'battle': battle, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.1.5',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.created.append(sid)
        self.assertEqual(self.client.post('/api/sessions/' + sid + '/init').status_code, 200)
        document = session_store.serializable(self.main._SESSIONS[sid])
        pack = replay.pin(battle, version='1.1.6')['pack']
        document['source_replay_snapshot']['pack'] = pack
        frame = document['war_state']['history_replay']
        self.assertNotIn('archive_entry_id', frame['event'])
        frame['source_snapshot'] = pack
        frame['dataset_hash'] = replay._pinned_dataset_hash(pack, document['source_replay_snapshot']['initial'])
        source = session_store.directory() / (sid + '.json')
        original = source.read_bytes()
        self.main._SESSIONS.pop(sid)

        with (patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': self.folder.name + '/mixed'}),
              patch.object(replay, 'dataset', side_effect=AssertionError('Import must not read live archives')),
              patch.object(initial, 'DATA_ROOT', initial.DATA_ROOT / 'unavailable')):
            for export in ({'format': checkpoint_codec.V1, 'session': document},
                           checkpoint_codec.encode(document)):
                for route in ('/api/sessions/import/preview', '/api/sessions/import'):
                    with self.subTest(format=export['format'], route=route):
                        response = self.client.post(route, json={'export': export})
                        self.assertEqual(response.status_code, 422, response.text)
                        self.assertIn('文书史料条目与固定档案不一致', response.json()['detail'])
                target = Path(self.folder.name) / 'mixed'
                target.mkdir(exist_ok=True)
                checkpoint = target / (sid + '.json')
                payload = json.dumps(export, ensure_ascii=False).encode('utf-8')
                checkpoint.write_bytes(payload)
                try:
                    restored, errors = session_store.load_all()
                    self.assertEqual(restored, {})
                    self.assertEqual(errors, [checkpoint.name])
                    self.assertEqual(checkpoint.read_bytes(), payload)
                finally:
                    checkpoint.unlink()
                target.rmdir()
            self.assertNotIn(sid, self.main._SESSIONS)
            self.assertFalse(session_store.directory().exists())
        self.assertEqual(source.read_bytes(), original)

    def test_incomplete_archival_import_is_rejected_in_both_checkpoint_formats(self):
        from pathlib import Path
        from backend import checkpoint_codec, session_store
        from fastapi.testclient import TestClient

        battle = '抗日战争-第二次长沙会战-1941.09.07至1941.10.09'
        response = self.client.post('/api/sessions', json={
            'scenario': '旧版史料存档恢复', 'battle': battle, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.1.0',
        })
        self.assertEqual(response.status_code, 200, response.text)
        sid = response.json()['session_id']
        self.created.append(sid)
        address = '/api/sessions/' + sid
        self.assertEqual(self.client.post(address + '/init').status_code, 200)
        self.assertEqual(self.client.post(address + '/next', json={'expected_turn': 0}).status_code, 200)
        self.assertEqual(self.client.post(address + '/next', json={'expected_turn': 1}).status_code, 200)
        session = session_store.serializable(self.main._SESSIONS.pop(sid))
        original = session_store.directory() / (sid + '.json')
        original_bytes = original.read_bytes()

        target = Path(self.folder.name) / 'import'
        with (patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': str(target)}),
              TestClient(self.main.app, raise_server_exceptions=False) as client):
            for defect in ('missing_current_frame', 'missing_previous_frame', 'incomplete_initial', 'missing_current_state',
                           'missing_previous_state', 'stale_previous_state', 'missing_record',
                           'nonadjacent_record', 'wrong_record_clock', 'divergent_report'):
                altered = copy.deepcopy(session)
                if defect == 'incomplete_initial':
                    altered['source_replay_snapshot']['initial']['definition'] = None
                elif defect == 'missing_current_state':
                    altered['war_state'] = None
                elif defect in ('missing_current_frame', 'missing_previous_frame'):
                    field = 'war_state' if defect == 'missing_current_frame' else 'last_war_state'
                    altered[field].pop('history_replay')
                elif defect == 'missing_previous_state':
                    altered['last_war_state'] = None
                elif defect == 'stale_previous_state':
                    altered['last_war_state'] = copy.deepcopy(altered['trajectory'][0]['after'])
                elif defect == 'missing_record':
                    altered['trajectory'].pop(1)
                elif defect == 'nonadjacent_record':
                    altered['trajectory'][2]['before'] = copy.deepcopy(altered['trajectory'][0]['after'])
                elif defect == 'wrong_record_clock':
                    wrong_time = '1937-09-21 · 未载钟点'
                    altered['trajectory'][0]['after']['current_time'] = wrong_time
                    altered['trajectory'][1]['before']['current_time'] = wrong_time
                elif defect == 'divergent_report':
                    wrong_report = '与来源不一致的旧记录'
                    altered['history'][-1] = altered['trajectory'][0]['report'] = wrong_report
                    altered['trajectory'][0]['after']['situation_report'] = wrong_report
                    altered['trajectory'][1]['before']['situation_report'] = wrong_report
                # This test is about restoration, not whether the current
                # encoder can save space with a particular malformed frame.
                # Build a valid V2 envelope so both formats reach validation.
                plain = checkpoint_codec._wire(altered)
                definition = altered['source_replay_snapshot']
                digest = checkpoint_codec._sha(checkpoint_codec._wire(definition))
                compact = {'format':checkpoint_codec.V2, 'session':{**altered, 'source_replay_snapshot':None},
                           'definitions':{digest:definition},
                           'definition_refs':[{'path':['source_replay_snapshot'],'digest':digest}],
                           'session_digest':checkpoint_codec._sha(plain), 'expanded_bytes':len(plain)}
                self.assertEqual(checkpoint_codec.decode(compact), altered)
                for document in ({'format': checkpoint_codec.V1, 'session': altered}, compact):
                    with self.subTest(defect=defect, format=document['format']):
                        for route in ('/api/sessions/import/preview', '/api/sessions/import'):
                            reply = client.post(route, json={'export': document})
                            self.assertEqual(reply.status_code, 422, reply.text[:400])
                        self.assertNotIn(sid, self.main._SESSIONS)
                        checkpoint = target / (sid + '.json')
                        self.assertFalse(checkpoint.exists())
                        target.mkdir(exist_ok=True)
                        encoded = json.dumps(document, ensure_ascii=False).encode('utf-8')
                        checkpoint.write_bytes(encoded)
                        try:
                            recovered, errors = session_store.load_all()
                            self.assertEqual(recovered, {})
                            self.assertEqual(errors, [checkpoint.name])
                            self.assertEqual(checkpoint.read_bytes(), encoded)
                        finally:
                            checkpoint.unlink()
        self.assertEqual(original.read_bytes(), original_bytes)

    def test_failed_source_step_preserves_roster_and_source_snapshot(self):
        sid = self.create(); path = '/api/sessions/' + sid
        self.assertEqual(self.client.post(path + '/init').status_code, 200)
        session = self.main._SESSIONS[sid]
        before = copy.deepcopy(session['war_state'])
        snapshot = copy.deepcopy(session['source_replay_snapshot'])
        with patch.object(self.h, 'ask_xuanji', side_effect=RuntimeError('model unavailable')):
            response = self.client.post(path + '/next', json={'expected_turn': 0})
        self.assertEqual(response.status_code, 502, response.text)
        self.assertEqual(session['war_state'], before)
        self.assertEqual(session['source_replay_snapshot'], snapshot)
        self.assertEqual(session['turn_count'], 0)

    def test_fixed_reader_retries_a_disk_write_failure_without_skipping_a_frame(self):
        from backend import session_store

        created = self.client.post('/api/sessions', json={
            'scenario': '固定史料保存回归', 'battle': XIANGJIANG, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.7.3',
        })
        self.assertEqual(created.status_code, 200, created.text)
        sid = created.json()['session_id']
        self.created.append(sid)
        path = '/api/sessions/' + sid
        with patch.object(self.h, 'ask_xuanji', side_effect=AssertionError('fixed reader called a model')):
            first = self.client.post(path + '/init')
            self.assertEqual(first.status_code, 200, first.text)
            checkpoint = session_store.directory() / (sid + '.json')
            saved = checkpoint.read_bytes()
            broken = checkpoint.with_name('000000000001.json')
            broken.write_bytes(b'not a JSON checkpoint')
            healthy, errors = session_store.load_all()
            self.assertIn(sid, healthy)
            self.assertEqual(errors, [broken.name])
            temporary = session_store.fixed_checkpoint_staging(checkpoint)
            temporary.mkdir()
            try:
                response = self.client.post(path + '/next', json={'expected_turn': 0})
                self.assertEqual(response.status_code, 502)
                self.assertEqual(checkpoint.read_bytes(), saved)
                self.assertEqual(self.client.get(path).json()['turn_count'], 0)
            finally:
                temporary.rmdir()
            retry = self.client.post(path + '/next', json={'expected_turn': 0})
            self.assertEqual(retry.status_code, 200, retry.text)
            self.assertEqual(retry.json()['turn_count'], 1)
            self.assertEqual(retry.json()['war_state']['history_replay']['dataset_hash'],
                             first.json()['war_state']['history_replay']['dataset_hash'])
            stale = self.client.post(path + '/next', json={'expected_turn': 0})
            self.assertEqual(stale.status_code, 409)
            self.assertEqual(stale.json()['detail']['code'], 'archive_cursor_changed')
            self.assertEqual(session_store.load_all()[0][sid]['turn_count'], 1)
            self.assertEqual(broken.read_bytes(), b'not a JSON checkpoint')

    def test_fixed_advance_explains_storage_failure_without_exposing_the_local_path(self):
        import errno
        from uuid import uuid4
        from backend import session_store

        launched = self.client.post('/api/sessions/fixed-launch', json={
            'launch_id': uuid4().hex, 'battle': XIANGJIANG, 'source_version': '1.7.3',
        })
        self.assertEqual(launched.status_code, 200, launched.text)
        saved = launched.json()
        sid = saved['session_id']
        self.created.append(sid)
        url = '/api/sessions/' + sid
        checkpoint = session_store.directory() / (sid + '.json')
        original = checkpoint.read_bytes()
        for error_number, status, code, hint in (
            (errno.ENOSPC, 507, 'archive_storage_full', '释放空间后重试'),
            (getattr(errno, 'EDQUOT', errno.ENOSPC), 507, 'archive_storage_full', '释放空间后重试'),
            (errno.EROFS, 503, 'archive_storage_not_writable', '恢复目录的写入权限'),
            (errno.EACCES, 503, 'archive_storage_not_writable', '恢复目录的写入权限'),
            (errno.EIO, 502, 'archive_storage_write_failed', '检查存档目录'),
        ):
            with self.subTest(error_number=error_number):
                fault = OSError(error_number, 'private storage fault', '/private/checkpoint')
                with patch.object(session_store, '_save', side_effect=fault):
                    response = self.client.post(url + '/next', json={'expected_turn': 0})
                self.assertEqual(response.status_code, status)
                detail = response.json()['detail']
                self.assertEqual(detail['code'], code)
                self.assertIn(hint, detail['message'])
                self.assertNotIn('private', detail['message'])
                self.assertEqual(self.client.get(url).json()['turn_count'], 0)
                self.assertEqual(checkpoint.read_bytes(), original)

        def read_only_lock(*_args, **_kwargs):
            try:
                raise OSError(errno.EROFS, 'private storage fault', '/private/archive-lock')
            except OSError as fault:
                raise session_store.ArchiveLockUnavailable('cannot open archive lock') from fault

        with patch.object(session_store, 'archive_writer', side_effect=read_only_lock):
            response = self.client.post(url + '/next', json={'expected_turn': 0})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['detail']['code'], 'archive_storage_not_writable')
        self.assertNotIn('private', response.text)
        self.assertEqual(checkpoint.read_bytes(), original)
        retried = self.client.post(url + '/next', json={'expected_turn': 0})
        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertEqual(retried.json()['turn_count'], 1)

    def test_fixed_advance_receipt_read_is_deferred_during_peer_commit(self):
        from backend import session_store
        if session_store.fcntl is None:
            self.skipTest('Cross-process archive locks require flock')
        sid, path = self._create_fixed_cancel_reader()
        status = self.client.get(path).json()['archive_identity']
        query = {'check':'advance','expected_archive_instance':status['instance'],
                 'expected_dataset_hash':status['dataset_hash']}
        checkpoint = session_store.directory()/(sid+'.json')
        saved = checkpoint.read_bytes()
        with session_store.archive_writer(sid):
            checked = self.client.get(path,params=query)
            self.assertEqual(checked.status_code,409,checked.text)
            self.assertEqual(checked.json()['detail']['code'],'archive_writer_busy')
            self.assertEqual(self.client.get(path).json()['turn_count'],0)
        checked = self.client.get(path,params=query)
        self.assertEqual(checked.status_code,200,checked.text)
        self.assertEqual(checked.json()['turn_count'],0)
        self.assertEqual(checkpoint.read_bytes(),saved)
        self.assertEqual(self.client.post(path+'/next',json={'expected_turn':0}).status_code,200)
        checked = self.client.get(path,params=query)
        self.assertEqual(checked.json()['turn_count'],1)
        self.assertEqual(checked.json()['archive_identity'],status)

    def test_fixed_advance_echoes_request_only_after_commit(self):
        from backend import session_store

        sid, path = self._create_fixed_cancel_reader()
        checkpoint = session_store.directory() / (sid + '.json')
        before = checkpoint.read_bytes()
        malformed = self.client.post(path + '/next', json={'expected_turn': 0, 'archive_advance_request_id': 'invalid'})
        self.assertEqual(malformed.status_code, 422)
        self.assertEqual(checkpoint.read_bytes(), before)
        token = 'a' * 32
        advanced = self.client.post(path + '/next', json={'expected_turn': 0, 'archive_advance_request_id': token})
        self.assertEqual(advanced.status_code, 200, advanced.text)
        self.assertEqual(advanced.json()['archive_advance_request_id'], token)
        self.assertEqual(advanced.json()['turn_count'], 1)
        after = checkpoint.read_bytes()
        self.assertNotEqual(after, before)
        self.assertNotIn('archive_advance_request_id', self.client.get(path).json())
        self.assertNotIn('archive_advance_request_id', session_store.load_all()[0][sid])
        stale = self.client.post(path + '/next', json={'expected_turn': 0, 'archive_advance_request_id': token})
        self.assertEqual(stale.status_code, 409)
        self.assertNotIn('archive_advance_request_id', stale.json())
        self.assertEqual(checkpoint.read_bytes(), after)

    def test_directory_sync_warning_preserves_position_and_clears_after_a_later_save(self):
        from backend import checkpoint_codec, session_store
        sid, path = self._create_fixed_cancel_reader()
        with patch.object(session_store,'_sync_archive_directory',side_effect=OSError('fixture directory sync failure')):
            advanced = self.client.post(path+'/next',json={'expected_turn':0})
        self.assertEqual(advanced.status_code,200,advanced.text)
        self.assertEqual(advanced.json()['turn_count'],1)
        self.assertTrue(advanced.json()['archive_progress']['directory_sync_unconfirmed'])
        snapshot = self.client.get(path).json()
        self.assertEqual(snapshot['turn_count'],1)
        self.assertTrue(snapshot['archive_progress']['directory_sync_unconfirmed'])
        filename = session_store.directory()/(sid+'.json')
        committed = filename.read_bytes()
        record = checkpoint_codec.decode_checkpoint_text(committed)
        self.assertEqual(record['turn_count'],1)
        self.assertNotIn(session_store.ARCHIVE_DIRECTORY_UNCONFIRMED,record)
        stale = self.client.post(path+'/next',json={'expected_turn':0})
        self.assertEqual(stale.status_code,409,stale.text)
        self.assertEqual(filename.read_bytes(),committed)
        later = self.client.post(path+'/next',json={'expected_turn':1})
        self.assertEqual(later.status_code,200,later.text)
        self.assertEqual(later.json()['turn_count'],2)
        self.assertNotIn('directory_sync_unconfirmed',later.json()['archive_progress'])

    def test_independent_fixed_readers_do_not_share_the_model_operation_lock(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        def reader():
            created = self.client.post('/api/sessions', json={
                'scenario': '固定史料并发回归', 'battle': LAZIKOU, 'product_mode': 'analysis',
                'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.1.0',
            })
            self.assertEqual(created.status_code, 200, created.text)
            sid = created.json()['session_id']
            self.created.append(sid)
            address = '/api/sessions/' + sid
            self.assertEqual(self.client.post(address + '/init').status_code, 200)
            return sid, address

        first, first_path = reader()
        second, second_path = reader()
        in_frame, release = Event(), Event()
        ordinary_frame = replay.frame_for_session

        def hold_first(session, cursor):
            if session['id'] == first:
                in_frame.set()
                if not release.wait(8):
                    raise RuntimeError('timed out waiting for the concurrency probe')
            return ordinary_frame(session, cursor)

        def advance(path):
            return self.client.post(path + '/next', json={'expected_turn': 0})

        with patch.object(replay, 'frame_for_session', side_effect=hold_first), \
                patch.object(self.h, 'ask_xuanji', side_effect=AssertionError('fixed reader called a model')), \
                ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(advance, first_path)
            try:
                self.assertTrue(in_frame.wait(5))
                same = advance(first_path)
                self.assertEqual(same.status_code, 409)
                self.assertIn('此史料存档正在处理', same.json()['detail'])
                self.assertEqual(self.client.delete(first_path).status_code, 409)
                self.assertEqual(self.client.post('/api/sessions/checkpoint').status_code, 409)
                self.assertEqual(self.client.get(first_path).json()['turn_count'], 0)
                acquired = self.main._OP_LOCK.acquire(blocking=False)
                self.assertTrue(acquired)
                try:
                    result = advance(second_path)
                    self.assertEqual(result.status_code, 200, result.text)
                    self.assertEqual(result.json()['turn_count'], 1)
                    removed = self.client.delete(second_path)
                    self.assertEqual(removed.status_code, 200, removed.text)
                    self.assertEqual(self.client.get(second_path).status_code, 404)
                    self.assertEqual(self.client.delete(first_path).status_code, 409)
                finally:
                    self.main._OP_LOCK.release()
            finally:
                release.set()
            original = pending.result(timeout=8)
            self.assertEqual(original.status_code, 200, original.text)
        self.assertEqual(self.client.post('/api/sessions/checkpoint').status_code, 200)
        self.assertFalse({first, second} & self.main._ARCHIVE_ACTIVITY)

    def _create_fixed_cancel_reader(self):
        response = self.client.post('/api/sessions', json={
            'scenario': '固定史料取消回归', 'battle': LAZIKOU, 'product_mode': 'analysis',
            'simulation_mode': 'replay', 'history_source_only': True, 'historical_source_version': '1.1.0',
        })
        self.assertEqual(response.status_code, 200, response.text)
        sid = response.json()['session_id']
        self.created.append(sid)
        path = '/api/sessions/' + sid
        self.assertEqual(self.client.post(path + '/init').status_code, 200)
        return sid, path

    def test_reading_position_is_lightweight_readonly_and_pinned(self):
        from backend import session_store
        sid, path = self._create_fixed_cancel_reader()
        checkpoint = session_store.directory() / (sid + '.json')
        identity = self.client.get(path).json()['archive_identity']
        digest = identity['dataset_hash']

        def position(turn):
            before = checkpoint.read_bytes()
            with patch.object(self.main, '_snapshot', side_effect=AssertionError('Must not serialize a full snapshot')):
                result = self.client.get(path + '/history-position', params={'dataset_hash': digest})
                wrong = self.client.get(path + '/history-position', params={'dataset_hash': '0' * 64})
                invalid = self.client.get(path + '/history-position', params={'dataset_hash': 'bad'})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.headers['cache-control'], 'no-store')
            self.assertEqual(result.json(), {'readonly': True, 'session_id': sid, 'dataset_hash': digest,
                                             'committed_cursor': turn, 'archive_identity': identity})
            self.assertEqual((wrong.status_code, invalid.status_code), (409, 422))
            self.assertEqual(checkpoint.read_bytes(), before)

        position(0)
        self.assertEqual(self.client.post(path + '/next', json={'expected_turn': 0}).status_code, 200)
        position(1)

    def test_archival_citation_reads_reject_an_obsolete_local_registration(self):
        from backend import session_store
        sid, path = self._create_fixed_cancel_reader()
        original = self.client.get(path).json()['archive_identity']
        portable = self.client.get(path + '/export').json()
        reads = ('/history-events/0', '/history-review-sources', '/history-parent-reviews', '/history-position')
        query = {'dataset_hash': original['dataset_hash'], 'expected_archive_instance': original['instance']}
        self.assertEqual(self.client.delete(path).status_code, 200)
        for route in reads:
            with self.subTest(missing=route):
                missing = self.client.get(path + route, params=query)
                self.assertEqual(missing.status_code, 404)
                self.assertEqual(missing.json()['detail']['code'], 'saved_session_missing')
        imported = self.client.post('/api/sessions/import', json={'export': portable})
        self.assertEqual(imported.status_code, 200, imported.text)
        latest = imported.json()['archive_identity']
        self.assertNotEqual(latest['instance'], original['instance'])
        self.assertEqual(latest['dataset_hash'], original['dataset_hash'])
        checkpoint = session_store.directory() / (sid + '.json')
        before = checkpoint.read_bytes()
        for route in reads:
            with self.subTest(replaced=route):
                denied = self.client.get(path + route, params=query)
                self.assertEqual(denied.status_code, 409)
                self.assertEqual(denied.json()['detail']['code'], 'archive_identity_changed')
                allowed = self.client.get(path + route, params={**query, 'expected_archive_instance': latest['instance']})
                self.assertEqual(allowed.status_code, 200, allowed.text)
                self.assertTrue(allowed.json()['readonly'])
                self.assertEqual(allowed.json()['archive_identity'], latest)
                legacy = self.client.get(path + route, params={'dataset_hash': latest['dataset_hash']})
                self.assertEqual(legacy.json(), allowed.json())
        self.assertEqual(checkpoint.read_bytes(), before)

    def test_idle_and_stale_cancel_cannot_affect_a_fixed_reader(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store

        sid, path = self._create_fixed_cancel_reader()
        previous = self.client.get(path + '/progress').json()['completed_operation']['operation_id']
        idle = self.client.post(path + '/cancel')
        self.assertEqual(idle.status_code, 200)
        self.assertFalse(idle.json()['accepted'])
        published, release = Event(), Event()
        original = session_store.commit_source_reading

        def hold_after_publish(*args, **kwargs):
            original(*args, **kwargs)
            published.set()
            if not release.wait(8):
                raise RuntimeError('checkpoint publish probe timed out')

        with patch.object(session_store, 'commit_source_reading', side_effect=hold_after_publish), \
                ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.client.post, path + '/next', json={'expected_turn': 0})
            try:
                self.assertTrue(published.wait(5))
                active = self.client.get(path + '/progress').json()['operation_id']
                self.assertNotEqual(previous, active)
                for operation_id in (previous, active):
                    refused = self.client.post(path + '/cancel', json={'operation_id': operation_id})
                    self.assertEqual(refused.status_code, 200)
                    self.assertFalse(refused.json()['accepted'])
            finally:
                release.set()
            completed = pending.result(timeout=8)
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertEqual(completed.json()['turn_count'], 1)
        self.assertEqual(session_store.load_all()[0][sid]['turn_count'], 1)

    def test_fixed_reader_cancel_while_writing_checkpoint_preserves_disk_and_retries(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from backend import session_store

        sid, path = self._create_fixed_cancel_reader()
        checkpoint = session_store.directory() / (sid + '.json')
        before = checkpoint.read_bytes()
        previous = self.client.get(path + '/progress').json()['completed_operation']['operation_id']
        flushing, release = Event(), Event()
        original = os.fsync

        def hold_flush(fd):
            original(fd)
            flushing.set()
            if not release.wait(8):
                raise RuntimeError('checkpoint fsync probe timed out')

        with patch.object(session_store.os, 'fsync', side_effect=hold_flush), \
                ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.client.post, path + '/next', json={'expected_turn': 0})
            try:
                self.assertTrue(flushing.wait(5))
                active = self.client.get(path + '/progress').json()['operation_id']
                self.assertNotEqual(active, previous)
                stale = self.client.post(path + '/cancel', json={'operation_id': previous})
                self.assertFalse(stale.json()['accepted'])
                for _ in range(2):
                    accepted = self.client.post(path + '/cancel', json={'operation_id': active})
                    self.assertEqual(accepted.status_code, 200)
                    self.assertTrue(accepted.json()['accepted'])
            finally:
                release.set()
            cancelled = pending.result(timeout=8)
        self.assertEqual(cancelled.status_code, 409, cancelled.text)
        self.assertIn('已取消', cancelled.json()['detail'])
        self.assertEqual(checkpoint.read_bytes(), before)
        self.assertFalse(session_store.fixed_checkpoint_staging(checkpoint).exists())
        self.assertEqual(self.client.get(path).json()['turn_count'], 0)
        terminal = self.client.get(path + '/progress').json()['last_operation']
        self.assertEqual((terminal['operation_id'], terminal['outcome']), (active, 'cancelled'))
        retried = self.client.post(path + '/next', json={'expected_turn': 0})
        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertEqual(retried.json()['turn_count'], 1)
        self.assertEqual(session_store.load_all()[0][sid]['turn_count'], 1)

    def test_user_cancel_during_explanation_is_a_conflict_and_never_commits(self):
        sid = self.create(); path = '/api/sessions/' + sid
        self.assertEqual(self.client.post(path + '/init').status_code, 200)
        session = self.main._SESSIONS[sid]
        before = copy.deepcopy(session['war_state'])
        def cancel(*_args, **_kwargs):
            session['cancel_requested'] = True
            return '', '取消后的结果不应提交'
        with patch.object(self.h, 'ask_xuanji', side_effect=cancel):
            response = self.client.post(path + '/next', json={'expected_turn': 0})
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(session['war_state'], before)
        self.assertEqual(session['turn_count'], 0)

    def _document_reader_with_explanation(self):
        payload = {'scenario':'固定文书讲解回归',
                   'battle':'抗日战争-全面反攻与受降总览-1945.08至1945.09',
                   'product_mode':'analysis','simulation_mode':'replay','historical_source_version':'1.4.0'}
        created = self.client.post('/api/sessions',json=payload)
        self.assertEqual(created.status_code,200,created.text)
        sid = created.json()['session_id']
        self.created.append(sid)
        path = '/api/sessions/' + sid
        opened = self.client.post(path + '/init')
        self.assertEqual(opened.status_code,200,opened.text)
        return sid,path,opened.json()

    def test_document_commentary_failure_has_a_durable_receipt_but_no_partial_frame(self):
        from types import SimpleNamespace
        from backend import session_store, operation_status
        sid, path, opened = self._document_reader_with_explanation()
        start = opened['history_commentary']
        self.assertEqual(start['cursor'],0)
        self.assertEqual(start['dataset_hash'],opened['war_state']['history_replay']['dataset_hash'])
        self.assertNotIn(start['explanation'],opened['war_state']['history_replay']['event']['event'])
        self.assertNotIn('history_commentary',self.client.get(path+'/history-events/1',
            params={'dataset_hash':start['dataset_hash']}).json())

        def incomplete(*args, **kwargs):
            return self.h._gate(SimpleNamespace(finish_reason='max-tokens',
                final_response='不得保存的半句夹具', events=[]))

        with patch.object(self.h, 'ask_xuanji', side_effect=incomplete):
            failed = self.client.post(path + '/next',json={'expected_turn':0})
        self.assertEqual(failed.status_code,502,failed.text)
        after = self.client.get(path).json()
        for key in ('war_state','history','history_commentary','turn_count'):
            self.assertEqual(opened[key],after[key])
        self.assertNotIn('不得保存的半句夹具',json.dumps(after,ensure_ascii=False))
        live = self.client.get(path + '/progress').json()
        self.assertEqual(live['last_operation']['outcome'],'failed')
        self.assertEqual(live['failed_operation']['phase'],'history_commentary')
        self.assertIn('finish_reason=max-tokens',live['failed_operation']['error'])
        cold = session_store.load_all()[0][sid]
        self.assertEqual(cold['turn_count'],0)
        self.assertEqual(operation_status.view(cold)['failed_operation'],live['failed_operation'])
        self.assertEqual(len(cold['trajectory']),1)
        self.assertEqual(self.client.post(path+'/next',json={'expected_turn':0}).status_code,200)
        self.assertEqual(self.client.get(path).json()['history_commentary']['cursor'],1)

    def test_commentary_is_not_exposed_if_its_source_frame_identity_does_not_match(self):
        sid,path,opened = self._document_reader_with_explanation()
        self.assertIn('history_commentary',opened)
        note = self.main._SESSIONS[sid]['history_commentary']
        for mismatch in ({'cursor':1},{'dataset_hash':'0'*64},{'scope':'unattributed'}):
            with patch.dict(note,mismatch):
                self.assertNotIn('history_commentary',self.client.get(path).json())

    def test_commentary_cancel_at_checkpoint_keeps_the_previous_document(self):
        from backend import session_store
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        sid,path,opened = self._document_reader_with_explanation()
        flushing, release = Event(), Event()
        fsync = os.fsync

        def hold(fd):
            fsync(fd)
            flushing.set()
            if not release.wait(8):
                raise RuntimeError('document checkpoint probe timeout')

        with patch.object(session_store.os,'fsync',side_effect=hold), ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.client.post,path + '/next',json={'expected_turn':0})
            try:
                self.assertTrue(flushing.wait(5))
                active = self.client.get(path + '/progress').json()['operation_id']
                response = self.client.post(path + '/cancel',json={'operation_id':active})
                self.assertTrue(response.json()['accepted'])
            finally:
                release.set()
            cancelled = pending.result(timeout=8)
        self.assertEqual(cancelled.status_code,409,cancelled.text)
        current = self.client.get(path).json()
        for key in ('turn_count','history','history_commentary','war_state'):
            self.assertEqual(current[key],opened[key])
        latest = self.client.get(path+'/progress').json()['last_operation']
        self.assertEqual((latest['operation_id'],latest['outcome']),(active,'cancelled'))
        self.assertEqual(session_store.load_all()[0][sid]['turn_count'],0)


if __name__ == '__main__': unittest.main()
