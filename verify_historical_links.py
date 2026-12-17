"""Sourced phase events bind actual identities without inventing live state."""
import copy
import os
import tempfile
import unittest
from unittest.mock import patch

from gentactix import historical_initial as hi,historical_operations as ho,history_replay

BATTLE='抗日战争-万家岭战役-1938.09下旬至1938.10'


def linked_definition():
    d=hi.definition(BATTLE,'1.0.0');p=d['phases'][1]
    p['operations']=[{'id':'WJL-test-attack','kind':'attack','date':{'label':'1938-10-07，当日','precision':'day'},
        'unit_ids':['ww2.cn.army66','ww2.jp.division106'],
        'places':[{'name':'石堡山','position':None,'evidence':copy.deepcopy(p['evidence'])}],
        'description':'仅核任务与地名，未核单位坐标和局部兵额。',
        'evidence':copy.deepcopy(p['evidence']),'limitations':'公开回顾；不表示原始命令已核。'}]
    p['relations']=[{'id':'WJL-test-command','kind':'operational_command','parent_id':'ww2.cn.corps1',
        'child_id':'ww2.cn.army66','scope':'仅本阶段的有出处作战配属参考。','evidence':copy.deepcopy(p['evidence'])}]
    return d


def snapshot(d):
    return hi._materialize(d,'oct7_attack')['historical_initial']


class HistoricalLinkTests(unittest.TestCase):
    def test_legacy_document_route_alternatives_round_trip(self):
        definition = linked_definition()
        event = definition['phases'][1]['operations'][0]
        event['kind'] = 'command'
        event['places'].append({**event['places'][0], 'name': '文书乙地'})
        names = [place['name'] for place in event['places']]
        option = {'id': 'variant-a', 'place_names': names, 'scope': '文书记载，执行待考',
                  'evidence': event['evidence']}
        event['ordered_route_options'] = [option]
        saved = snapshot(definition)
        self.assertEqual(hi.restore(saved)['historical_initial'], saved)
        for invalid in ([option, option], [{**option, 'place_names': ['缺载地点', names[0]]}],
                        [{**option, 'evidence': []}], [{**option, 'scope': ''}]):
            event['ordered_route_options'] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                hi.validate_definition(definition)

    def test_sourced_operations_validate_without_changing_unit_counts_or_facts(self):
        d=linked_definition();self.assertTrue(hi.validate_definition(d))
        s=snapshot(d);self.assertEqual(len(ho.partition(s)),4)
        self.assertIsNone(d['units'][2]['facts']['personnel']['value'])

    def test_missing_identity_source_duplicate_event_and_relation_cycles_reject(self):
        for defect in ('unit','source','duplicate','cycle','position'):
            d=linked_definition();p=d['phases'][1]
            if defect=='unit':p['operations'][0]['unit_ids'].append('invented')
            if defect=='source':p['operations'][0]['evidence'][0]['source_id']='invented'
            if defect=='duplicate':d['phases'][0]['operations']=copy.deepcopy(p['operations'])
            if defect=='cycle':p['relations'].append({**copy.deepcopy(p['relations'][0]),'id':'reverse',
                'parent_id':'ww2.cn.army66','child_id':'ww2.cn.corps1'})
            if defect=='position':p['operations'][0]['places'][0]['position']={'lat':0,'lng':0}
            with self.subTest(defect=defect),self.assertRaises(ValueError):hi.validate_definition(d)

    def test_malformed_transition_identity_is_a_source_validation_error(self):
        definition = linked_definition()
        operation = definition['phases'][1]['operations'][0]
        operation['unit_ids'].append('ww2.cn.corps1')
        transition = {'id': 'test-source-transition', 'kind': 'relief',
                      'from_unit_ids': ['ww2.cn.army66'], 'to_unit_ids': ['ww2.cn.corps1'],
                      'scope': '仅用于核对事件级史料关系', 'evidence': operation['evidence']}
        operation['transitions'] = [transition]
        self.assertTrue(hi.validate_definition(definition))
        for field, malformed in (('kind', []), ('from_unit_ids', [{}]), ('to_unit_ids', [[]])):
            valid = transition[field]
            transition[field] = malformed
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, '事件接替关系'):
                hi.validate_definition(definition)
            transition[field] = valid

    def test_native_history_reads_frozen_phase_links_when_rag_is_off(self):
        from backend import agent_tools
        s={'war_state':{'historical_initial':snapshot(linked_definition())},'use_rag':False}
        before=copy.deepcopy(s)
        r=agent_tools.exec_retrieve_history(s,{'kind':'operations','limit':1})
        self.assertTrue(r['ok'],r);self.assertEqual(r['total'],1)
        self.assertEqual(r['operations'][0]['unit_ids'],['ww2.cn.army66','ww2.jp.division106'])
        self.assertIsNone(r['operations'][0]['places'][0]['position']);self.assertEqual(s,before)
        self.assertEqual(r['definition_hash'],s['war_state']['historical_initial']['definition_hash'])
        with self.assertRaises(ValueError):
            agent_tools.exec_retrieve_history(s,{'kind':'operations','definition_hash':'stale'})

    def test_native_history_returns_citations_for_nested_operation_evidence(self):
        from backend import agent_tools

        cases = (
            ('KW06-autumn1951', '1.1.0', 'maryang_oct5',
             'KW06-MARYANG-317-Oct5-0400', 'KW6_DVA'),
            ('KW05-fifth', '2.2.0', 'iron_blockade',
             'KW05-Iron-order-May28-17', 'KW5_IRON_CN'),
        )
        catalog = {row['profile_id']: row['battle'] for row in hi.catalog()}
        for profile, version, phase, operation, source in cases:
            with self.subTest(operation=operation):
                pinned = hi.initial(catalog[profile], phase, version=version)['historical_initial']
                session = {'war_state': {'historical_initial': pinned}, 'use_rag': False}
                result = agent_tools.exec_retrieve_history(session, {
                    'kind': 'operations', 'query': operation, 'limit': 1,
                })
                self.assertEqual([row['id'] for row in result['operations']], [operation])
                self.assertEqual(result['sources'].get(source), pinned['definition']['sources'][source])

    def test_bound_replay_event_marks_only_reported_units_and_keeps_locations_unknown(self):
        pack=history_replay.dataset(BATTLE);d=linked_definition()
        # This explicit fixture joins one editorial event to one frozen source operation.
        event=pack['events'][2];event['event_key']='WJL-test-attack'
        initial = snapshot(d)
        with patch.object(history_replay, 'dataset', return_value=pack):
            pinned = {'initial': initial, 'pack': history_replay._author_pack(BATTLE, initial)}
        world=history_replay.frame_pinned(pinned,2)
        self.assertTrue(history_replay.validate(world))
        bound=world['history_replay']['source_operation']
        self.assertEqual(bound['id'],'WJL-test-attack')
        for unit in world['red_units']+world['blue_units']:
            self.assertIsNone(unit['lat']);self.assertIsNone(unit['personnel']['current'])
            self.assertEqual(unit['frame_operation_ids'],['WJL-test-attack'] if unit['historical_unit_id'] in bound['unit_ids'] else [])
        view=history_replay.observation(world)
        self.assertEqual(view['source_operation']['places'][0]['name'],'石堡山')

    def test_partial_parent_needs_explicit_local_remainder_declaration(self):
        from gentactix import campaign_scope
        d=hi.definition(BATTLE,'1.0.0');child=copy.deepcopy(d['units'][2]);child.update(id='ww2.cn.army4.known',name='第4军已核投入部',parent_id='ww2.cn.army4')
        d['units'][2]['children_coverage']={'status':'partial','scope':'只核一个投入部，余部未知。','evidence':copy.deepcopy(child['evidence'])}
        d['units'].append(child);s=snapshot(d)
        with self.assertRaisesRegex(ValueError,'完整历史初态'):
            ho.configuration_template(s)
        # QA-only coverage must not inherit an unchanged published guide.
        with patch.object(ho,'objective_guidance',return_value=None):
            p=ho.configuration_template(s)
        self.assertIn('oob_coverage',p)
        with self.assertRaises(ValueError):campaign_scope.validate_local(s,p)
        p['oob_coverage']['remainders']['ww2.cn.army4']={'policy':'excluded_unquantified','assumption':'仅计算所列投入部；未知余部明确不投入。'}
        campaign_scope.validate_local(s,p)
        p['oob_coverage']['remainders']['ww2.cn.army4']['policy']='covered_by_children'
        with self.assertRaises(ValueError):campaign_scope.validate_local(s,p)


class WanjialingSourceTests(unittest.TestCase):
    def test_additive_version_has_six_known_leaves_and_four_explicit_remainders(self):
        from gentactix import campaign_scope
        s=hi.initial(BATTLE,'oct7_attack',version='1.1.0')['historical_initial']
        ids=ho.partition(s);self.assertEqual(len(ids),6)
        self.assertNotIn('ww2.cn.army66',ids)
        self.assertIn('ww2.cn.division161.wjl_part',ids)
        self.assertEqual(len(campaign_scope.local_coverage(s)),4)
        self.assertEqual(hi.definition(BATTLE)['version'],'1.0.0')
        d=s['definition'];index={u['id']:u for u in d['units']}
        self.assertIsNone(index['ww2.cn.division161']['parent_id'])
        self.assertTrue(all(u['facts'][k]['value'] is None for u in d['units'] for k in ('personnel','equipment','position')))
        self.assertFalse(d['sources']['WJL_GUO']['original_archive_examined'])
        self.assertEqual(ho.objective_guidance(s)['binding']['initial_version'],'1.1.0')

    def test_document_only_days_do_not_become_executable_same_day_deployments(self):
        for phase in ('oct6_orders','oct8_counterattacks'):
            s=hi.initial(BATTLE,phase,version='1.1.0')['historical_initial']
            with self.subTest(phase=phase),self.assertRaises(ValueError):ho.partition(s)

    def test_seven_bound_events_survive_live_sources_becoming_unavailable(self):
        pinned=history_replay.pin(BATTLE,version='1.1.0');count=0
        with patch.object(history_replay,'dataset',side_effect=AssertionError('frozen')),patch.object(hi,'DATA_ROOT',hi.DATA_ROOT/'offline'):
            for cursor in range(len(pinned['pack']['events'])):
                w=history_replay.frame_pinned(pinned,cursor);self.assertTrue(history_replay.validate(w))
                if w['history_replay'].get('source_operation'):count+=1
                self.assertTrue(all(u['lat'] is None and u['personnel']['current'] is None for u in w['red_units']+w['blue_units']))
        self.assertEqual(count,7)

    def test_relations_and_operations_page_without_duplicates_or_state_changes(self):
        from gentactix import historical_links as links
        s={'war_state':{'historical_initial':hi.initial(BATTLE,'oct7_attack',version='1.1.0')['historical_initial']}}
        before=copy.deepcopy(s)
        for kind,total in [('operations',3),('relations',4)]:
            args={'kind':kind,'limit':2};ids=[]
            while args:
                r=links.observation(s,args);ids += [x['id'] for x in r[kind]];args=r['next_args']
            self.assertEqual(len(ids),total);self.assertEqual(len(set(ids)),total)
        self.assertEqual(s,before)

    def test_replay_query_defaults_to_bound_event_phase_instead_of_campaign_reference(self):
        from gentactix import historical_links
        world=history_replay.frame_pinned(history_replay.pin(BATTLE,version='1.1.0'),7)
        self.assertEqual(world['historical_initial']['phase_id'],'campaign_reference')
        r=historical_links.observation({'war_state':world},{'kind':'operations','limit':1})
        self.assertEqual(r['phase_id'],'oct8_counterattacks');self.assertEqual(r['total'],2)
        self.assertEqual(r['phase_origin'], 'frame_binding')
        self.assertEqual(r['frame_phase_id'], r['phase_id'])

    def test_native_history_continuation_keeps_the_original_stage_after_replay_moves(self):
        from backend.main import _native_tool_dispatch

        archive = history_replay.pin(BATTLE, version='1.1.0')
        first_world = history_replay.frame_pinned(archive, 4)
        later_world = history_replay.frame_pinned(archive, 7)
        context = {'session': {'war_state': first_world, 'use_rag': False}}

        def fetch(args):
            return _native_tool_dispatch(context, {'tool': 'retrieve_history', 'args': args})

        first = fetch({'kind': 'operations', 'limit': 1})
        self.assertEqual(first['phase_id'], 'oct7_attack')
        continued = first['next_args']
        context['session']['war_state'] = later_world
        before = copy.deepcopy(later_world)
        self.assertEqual(fetch({'kind': 'operations', 'limit': 1})['phase_id'], 'oct8_counterattacks')
        second = fetch(continued)
        self.assertEqual(second['phase_id'], first['phase_id'])
        self.assertEqual(second['definition_hash'], first['definition_hash'])
        self.assertEqual(second['phase_origin'], 'requested')
        self.assertEqual(second['frame_phase_id'], 'oct8_counterattacks')
        self.assertEqual(second['view_version'], first['view_version'])
        phases = first_world['historical_initial']['definition']['phases']
        original_phase = next(phase for phase in phases if phase['id'] == first['phase_id'])
        self.assertEqual(second['operations'], original_phase['operations'][1:2])
        for key in ('phase_id', 'definition_hash', 'view_version'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, '续页'):
                fetch({k: value for k, value in continued.items() if k != key})
        self.assertEqual(later_world, before)

    def test_stage_history_refuses_pagination_after_filters_change(self):
        from backend.main import _native_tool_dispatch

        archive = history_replay.pin(BATTLE, version='1.1.0')
        cursor = next(i for i, event in enumerate(archive['pack']['events'])
                      if 'historical_binding' not in event)
        world = history_replay.frame_pinned(archive, cursor)
        session = {'war_state': world, 'use_rag': False}

        def fetch(args):
            return _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})

        default = fetch({'kind': 'operations', 'limit': 1})
        self.assertEqual(default['phase_origin'], 'archive_default')
        self.assertIsNone(default['frame_phase_id'])
        self.assertEqual(default['phase_id'], archive['initial']['phase_id'])
        first = fetch({'kind': 'operations', 'phase_id': 'oct7_attack', 'limit': 1})
        continuation = first['next_args']
        self.assertIsNotNone(continuation)
        self.assertEqual(len(fetch(continuation)['operations']), 1)
        changes = ({'query': '不同的筛选'}, {'limit': 2}, {'unit_id': archive['initial']['definition']['units'][0]['id']},
                   {'kind': 'relations'}, {'phase_id': 'oct8_counterattacks'})
        for change in changes:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '检索条件已变化'):
                fetch({**continuation, **change})
        implicit_rag = {k: v for k, v in continuation.items() if k != 'kind'}
        self.assertFalse(fetch(implicit_rag)['ok'])

        filtered = fetch({'kind': 'operations', 'phase_id': 'oct7_attack', 'query': '不存在的词', 'limit': 1})
        self.assertEqual(filtered['total'], 0)
        reset = fetch(filtered['unfiltered_args'])
        self.assertEqual(reset['operations'], first['operations'])
        self.assertEqual(reset['view_version'], first['view_version'])

    def test_unit_measurement_lookup_spans_frozen_phases_and_preserves_statistical_scope(self):
        from backend.main import _native_tool_dispatch

        archive = history_replay.pin(BATTLE, version='2.3.5')
        world = history_replay.frame_pinned(archive, 0)
        session = {'war_state': world, 'use_rag': False}
        before = copy.deepcopy(session)

        def fetch(args):
            return _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})

        args = {'kind': 'measurements', 'across_phases': True, 'unit_id': 'ww2.cn.army74', 'limit': 1}
        first = fetch(args)
        self.assertTrue(first['readonly'])
        self.assertEqual(first['phase_origin'], 'archive_all')
        self.assertIsNone(first['phase_id'])
        self.assertEqual(first['total'], 2)
        participants, = first['measurements']
        losses, = fetch(first['next_args'])['measurements']
        self.assertEqual((participants['statistic'], losses['statistic']), ('reported_participants', 'reported_reduction'))
        self.assertEqual([row['quantity']['lower'] for row in (participants, losses)], [18998, 9504])
        self.assertEqual(participants['date']['label'], '1938-09-30至1938-10-15')
        self.assertEqual(participants['archive_phase']['id'], 'oct17_withdrawal')
        self.assertEqual(participants['archive_document_id'], 'wjl-guo-period-statistics')
        self.assertIn('生死不明', losses['population'])
        self.assertTrue(all(e['source_id'] in first['sources'] for e in participants['evidence']))

        cross_phase = fetch({**args, 'unit_id': 'ww2.jp.division106', 'limit': 8})
        self.assertEqual({row['archive_phase']['id'] for row in cross_phase['measurements']},
                         {'oct7_attack', 'oct8_counterattacks', 'oct10_attacks'})
        self.assertIn('关联单位', cross_phase['scope'])
        army66 = fetch({**args, 'unit_id': 'ww2.cn.army66', 'limit': 8})
        self.assertEqual([row['statistic'] for row in army66['measurements']],
                         ['reported_retreat_group', 'reported_retreat_group', 'reported_participants', 'reported_casualties'])
        self.assertEqual(army66['measurements'][0]['unit_ids'], ['ww2.cn.army66', 'ww2.jp.division106'])
        local = fetch({'kind': 'measurements', 'phase_id': 'oct17_withdrawal', 'unit_id': 'ww2.cn.army74'})
        self.assertNotIn('archive_phase', local['measurements'][0])
        self.assertEqual(session, before)

        self.assertFalse(fetch({'across_phases': True, 'unit_id': 'ww2.cn.army74'})['ok'])
        with self.assertRaisesRegex(ValueError, '检索条件已变化'):
            fetch({**first['next_args'], 'unit_id': 'ww2.cn.army66'})
        for bad in ({'phase_id': 'oct17_withdrawal'}, {'across_phases': 'true'},
                    {'kind': 'operations'}, {'unit_id': None}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fetch({**args, **bad})

    def test_unit_relation_lookup_pages_across_frozen_phases(self):
        from backend.main import _native_tool_dispatch

        archive = history_replay.pin(BATTLE, version='2.3.7')
        world = history_replay.frame_pinned(archive, 0)
        session = {'war_state': world, 'use_rag': False}
        saved = copy.deepcopy(session)

        def fetch(args):
            return _native_tool_dispatch({'session': session}, {'tool': 'retrieve_history', 'args': args})

        query = {'kind': 'relations', 'across_phases': True, 'unit_id': 'ww2.cn.army66', 'limit': 1}
        first = fetch(query)
        self.assertTrue(first['ok'] and first['readonly'], first)
        self.assertEqual(first['phase_origin'], 'archive_all')
        self.assertIsNone(first['phase_id'])
        second = fetch(first['next_args'])
        self.assertEqual(second['view_version'], first['view_version'])
        third = fetch(second['next_args'])
        self.assertIsNone(third['next_args'])
        subordinate, = third['relations']
        self.assertEqual(subordinate['queried_unit_role'], 'parent')
        self.assertEqual(subordinate['child_id'], 'ww2.cn.division161.wjl_part')
        rows = [page['relations'][0] for page in (first, second)]
        self.assertEqual([row['archive_phase']['id'] for row in rows], ['oct6_orders', 'oct7_attack'])
        for row in rows:
            self.assertEqual(row['queried_unit_role'], 'child')
            self.assertEqual(row['child_id'], query['unit_id'])
            self.assertEqual(row['kind'], 'operational_command')
            self.assertIsNone(row['roster_parent'])
            self.assertEqual(row['roster_parent_comparison'], 'unrecorded')
            self.assertTrue(row['archive_phase']['date_precision'])
        matches_date = fetch({**query, 'query': rows[0]['archive_phase']['date_label']})
        self.assertEqual(matches_date['total'], 1)
        self.assertTrue(all(ref['locator'] and ref['source_id'] in first['sources'] for ref in rows[0]['evidence']))

        attachment, = fetch({**query, 'unit_id': 'ww2.jp.regiment149'})['relations']
        self.assertEqual(attachment['parent_id'], 'ww2.jp.division106')
        self.assertEqual(attachment['roster_parent']['id'], 'ww2.jp.division101')
        self.assertEqual(attachment['roster_parent_comparison'], 'different_id')
        self.assertEqual(session, saved)
        with self.assertRaisesRegex(ValueError, '检索条件已变化'):
            fetch({**first['next_args'], 'unit_id': 'ww2.cn.army4'})
        with self.assertRaisesRegex(ValueError, '跨阶段'):
            fetch({**query, 'phase_id': 'oct7_attack'})
        session['war_state'] = history_replay.frame_pinned(archive, 1)
        self.assertEqual(fetch(first['next_args'])['relations'], second['relations'])
        previous = history_replay.pin(BATTLE, version='2.3.6')
        session['war_state'] = history_replay.frame_pinned(previous, 0)
        with self.assertRaisesRegex(ValueError, '版本已变化'):
            fetch(first['next_args'])

    def test_structured_history_rejects_unbound_or_invalid_continuations(self):
        from gentactix import historical_links

        initial = hi.initial(BATTLE, 'oct7_attack', version='1.1.0')['historical_initial']
        session = {'war_state': {'historical_initial': initial}}
        for kind in ('operations', 'relations', 'measurements'):
            with self.subTest(kind=kind):
                first = historical_links.observation(session, {'kind': kind, 'limit': 1})
                self.assertTrue(first['ok'])
                args = {'kind': kind, 'offset': 1, 'phase_id': first['phase_id']}
                with self.assertRaisesRegex(ValueError, '续页'):
                    historical_links.observation(session, args)
                for value in (None, '', ' ', False):
                    with self.subTest(value=value), self.assertRaisesRegex(ValueError, '版本摘要'):
                        historical_links.observation(session, {**args, 'definition_hash': value})
                with self.assertRaisesRegex(ValueError, '版本已变化'):
                    historical_links.observation(session, {**args, 'definition_hash': 'stale'})
                for value in (None, '', ' ', False):
                    with self.subTest(phase=value), self.assertRaisesRegex(ValueError, '续页'):
                        historical_links.observation(session, {
                            **args, 'phase_id': value, 'definition_hash': first['definition_hash'],
                        })

    def test_api_can_select_new_replay_version_and_reject_misapplied_version(self):
        from fastapi.testclient import TestClient
        from backend import main,harness_engine
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{
            'GENTACTIX_SESSION_DIR':folder+'/sessions','GENTACTIX_TRACE_DIR':folder+'/traces'}), \
                patch.object(harness_engine,'ask_xuanji',return_value=('', '固定离线讲解夹具；真实模型另行验收。')):
            client=TestClient(main.app)
            preview=client.get('/api/historical-initial',params={'battle':BATTLE,'version':'1.1.0'})
            self.assertEqual(preview.status_code,200,preview.text)
            self.assertEqual(preview.json()['initial']['version'],'1.1.0')
            req={'scenario':'有来源的万家岭事件关联','battle':BATTLE,'product_mode':'analysis','simulation_mode':'replay',
                'execution_backend':'narrative','historical_source_version':'1.1.0'}
            r=client.post('/api/sessions',json=req);self.assertEqual(r.status_code,200,r.text);sid=r.json()['session_id']
            try:
                self.assertEqual(main._SESSIONS[sid]['source_replay_snapshot']['initial']['version'],'1.1.0')
                result=client.post('/api/sessions/'+sid+'/init');self.assertEqual(result.status_code,200,result.text)
            finally:main._SESSIONS.pop(sid,None)
            r=client.post('/api/sessions',json={**req,'product_mode':'historical','simulation_mode':'open'})
            self.assertEqual(r.status_code,422,r.text)


if __name__=='__main__':unittest.main()
