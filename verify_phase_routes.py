"""A continuation is a new checkpoint; a failed native load never mutates its parent."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from backend import main, scenario_builder
from gentactix import missions, historical_operations
from verify_phase_continuity import checkpoint


class PhaseRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.env=patch.dict('os.environ',{'GENTACTIX_SESSION_DIR':str(self.root/'sessions')});self.env.start()
        world,target=checkpoint()
        self.session=main._new_session('QA连续阶段','30分钟',False,world['mission']['definition']['battle'],False,False)
        self.session.update(war_state=world,turn_count=2,execution_backend='narrative',product_mode='historical',
            simulation_mode='open',mission_id=world['mission']['id'],historical_definition=world['mission']['definition'])
        self.registry=patch.dict(main._SESSIONS,{self.session['id']:self.session},clear=True);self.registry.start()
        folder=scenario_builder.directory();folder.mkdir(parents=True)
        record={'kind':'historical_operation','execution_backend':'narrative','initial':target['initial'],
            'parameters':target['parameters'],'construction':{'source':'dsh_native_skill'},
            'definition_hash':missions.digest(historical_operations.from_binding(target))}
        (folder/('a'*32+'.json')).write_text(json.dumps(record))
        self.body={'draft_id':'a'*32,'world_version':missions.digest(world)}
        self.url='/api/sessions/'+self.session['id']+'/phase-continuation'
        self.client=TestClient(main.app)

    def tearDown(self):
        self.registry.stop();self.env.stop();self.temp.cleanup()

    def test_preview_is_read_only_and_commit_creates_restorable_branch(self):
        before=copy.deepcopy(self.session)
        listing=self.client.get(self.url)
        self.assertEqual(listing.status_code,200,listing.text)
        self.assertEqual(listing.json()['world_version'],self.body['world_version'])
        declaration=listing.json()['continuation']
        self.assertIs(declaration['supported'],True)
        self.assertIs(declaration['regroup_present'],False)
        self.assertEqual(declaration['regroup_transaction_count'],0)
        self.assertEqual(declaration['reason'],'')
        self.assertIn('formation_registry',declaration['future_contract'])
        self.assertEqual(self.session,before)
        r=self.client.post(self.url+'/preview',json=self.body)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.session,before)
        r=self.client.post(self.url,json=self.body)
        self.assertEqual(r.status_code,200,r.text)
        identity=r.json()['session_id'];self.assertNotEqual(identity,self.session['id'])
        self.assertEqual(main._SESSIONS[identity]['war_state']['red_units'][0]['logistics']['ammo'],3)
        restored,errors=main.session_store.load_all()
        self.assertEqual(errors,[])
        self.assertEqual(restored[identity]['war_state'],main._SESSIONS[identity]['war_state'])
        main.session_store.validate(restored[identity])
        self.assertEqual(self.session['war_state'],before['war_state'])

    def test_native_failure_and_stale_version_cannot_commit(self):
        before=copy.deepcopy(self.session)
        with patch.object(scenario_builder,'_load_world',side_effect=RuntimeError('QA load failed')):
            r=self.client.post(self.url,json=self.body)
        self.assertEqual(r.status_code,502)
        self.assertEqual(self.session,before)
        self.assertEqual(len(main._SESSIONS),1)
        self.body['world_version']='stale'
        self.assertEqual(self.client.post(self.url,json=self.body).status_code,422)

    def test_rule_upgrade_is_rejected_before_native_loading_or_durable_branch(self):
        path=scenario_builder.directory()/('a'*32+'.json')
        draft=json.loads(path.read_text())
        draft['parameters']['rules']['transport_tons_per_truck']=9
        target={'format':historical_operations.FORMAT,'initial':draft['initial'],'parameters':draft['parameters']}
        draft['definition_hash']=missions.digest(historical_operations.from_binding(target))
        path.write_text(json.dumps(draft))
        before=copy.deepcopy(self.session)
        with patch.object(scenario_builder,'_load_world',side_effect=AssertionError('Invalid rules must not load a new engine')) as load:
            for suffix in ('/preview',''):
                response=self.client.post(self.url+suffix,json={**self.body,'version':'historical-phase-continuity-1'})
                self.assertEqual(response.status_code,422,response.text)
                self.assertIn('物理',response.text)
            load.assert_not_called()
        self.assertEqual(self.session,before)
        self.assertEqual(len(main._SESSIONS),1)

    def test_old_draft_claim_cannot_create_new_branch_but_existing_checkpoint_restores(self):
        from gentactix import campaign_scope, historical_initial, phase_continuity

        draft_path = scenario_builder.directory() / ('a' * 32 + '.json')
        draft = json.loads(draft_path.read_text())
        initial = draft['initial']
        definition = initial['definition']
        parent_id = campaign_scope.coverage(initial, historical_operations.partition(initial))[0]['parent_id']
        parent = next(unit for unit in definition['units'] if unit['id'] == parent_id)
        children = [unit for unit in definition['units'] if unit['parent_id'] == parent_id]
        unselected = copy.deepcopy(children[0])
        unselected.update(id='qa.archived-only-branch', name='QA 未选直属条目')
        for row in unselected['presence']:
            row['status'] = 'outside_scope'
        definition['units'].append(unselected)
        parent['children_coverage'] = {
            'status': 'complete', 'covered_child_ids': [unit['id'] for unit in (*children, unselected)],
            'scope': '仅用于冻结合同兼容测试', 'evidence': parent['evidence'],
        }
        initial['definition_hash'] = historical_initial.digest(definition)
        draft['parameters']['oob_coverage'] = {'version': campaign_scope.LOCAL_VERSION, 'remainders': {
            parent_id: {'policy': 'covered_by_children', 'assumption': 'QA 过去接受的缺项声明'}}}
        target = {'format': historical_operations.FORMAT, 'initial': initial, 'parameters': draft['parameters']}
        draft['definition_hash'] = missions.digest(historical_operations.from_binding(target))
        draft_path.write_text(json.dumps(draft))
        source_binding = copy.deepcopy(target)
        source_binding['parameters']['clock']['start'] = '1938-03-31 00:00'
        world = missions.from_definition(historical_operations.from_binding(source_binding))
        world['mission'].update(turn=2, status='completed')
        world['current_time'] = '1938-03-31 01:00'
        self.session.update(war_state=world, mission_id=world['mission']['id'],
                            historical_definition=world['mission']['definition'])
        self.body['world_version'] = missions.digest(world)
        main.session_store.save(self.session)

        frozen_world = missions.from_definition(phase_continuity.definition(phase_continuity.bind(world, target)))
        old = main._new_session('旧冻结分支 QA', '30分钟', False, self.session['battle_choice'], False, False)
        old.update(war_state=frozen_world, mission_id=frozen_world['mission']['id'],
                   historical_definition=frozen_world['mission']['definition'],
                   execution_backend='narrative', product_mode='historical', simulation_mode='open')
        main.session_store.save(old)
        before = {path: path.read_bytes() for path in (self.root / 'sessions').glob('*.json')}
        old_draft = draft_path.read_bytes()
        with (patch.object(scenario_builder, '_load_world', side_effect=AssertionError('必须先拒收')) as load,
              patch.object(main.session_store, 'save', side_effect=AssertionError('不得写入新分支')) as save):
            for suffix in ('/preview', ''):
                rejected = self.client.post(self.url + suffix, json=self.body)
                self.assertEqual(rejected.status_code, 422, rejected.text)
                self.assertIn('qa.archived-only-branch', rejected.json()['detail'])
            load.assert_not_called()
            save.assert_not_called()
        self.assertEqual(len(main._SESSIONS), 1)
        loaded, errors = main.session_store.load_all()
        self.assertEqual(errors, [])
        self.assertEqual(loaded[old['id']]['war_state'], frozen_world)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertEqual(draft_path.read_bytes(), old_draft)

        draft['parameters']['oob_coverage']['remainders'][parent_id]['policy'] = 'excluded_unquantified'
        draft['definition_hash'] = missions.digest(historical_operations.from_binding(target))
        draft_path.write_text(json.dumps(draft))
        accepted = self.client.post(self.url + '/preview', json=self.body)
        self.assertEqual(accepted.status_code, 200, accepted.text)

    def test_continuation_preserves_groups_control_and_remaining_task_time(self):
        from gentactix import commands, force_organization as forces
        ids = [i for i,(e,_) in commands.resolve_units(self.session).items() if e['team']=='blue']
        self.session['war_state']['mission']['status']='active'
        self.session['force_organization'] = forces.detach(self.session,ids,'阻援群','QA阶段间维持配属')
        self.session['command_state'] = commands.replace_queue(self.session,
            [dict(unit_id=ids[0],action='hold',duration='until_turn',end_turn=5)],
            control_team='blue',director=False,no_fire=True,intent='继续阻援')
        self.session['war_state']['mission']['status']='completed'
        before=copy.deepcopy(self.session)
        preview=self.client.post(self.url+'/preview',json=self.body)
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertEqual(self.session,before)

        self.assertEqual(len(preview.json()['command_handoff']['carried']),1)
        r=self.client.post(self.url,json=self.body)
        self.assertEqual(r.status_code,200,r.text)
        child=main._SESSIONS[r.json()['session_id']]
        self.assertEqual(child['force_organization']['groups'],before['force_organization']['groups'])
        self.assertEqual(child['command_state']['control_team'],'blue')
        self.assertTrue(child['command_state']['no_fire'])
        order=child['command_state']['orders'][0]
        self.assertEqual(order['end_turn'],3)
        self.assertIn(order['unit_id'],forces.member_ids(child,child['force_organization']['groups'][0]['id']))
        self.assertNotEqual(order['unit_id'],ids[0])
        restored,errors=main.session_store.load_all()
        self.assertEqual(errors,[])
        for field in ('war_state','force_organization','command_state'):
            self.assertEqual(restored[child['id']][field],child[field])
        main.session_store.validate(restored[child['id']])
        self.assertEqual(self.session,before)

    def test_continuation_carries_active_task_execution_and_rebases_its_window(self):
        from gentactix import commands, force_organization as forces, force_tasks
        unit_id = next(i for i,(entry,_) in commands.resolve_units(self.session).items()
                       if entry['team']=='blue')
        self.session['war_state']['mission']['status']='active'
        self.session['force_organization'] = forces.detach(self.session,[unit_id],
            '跨阶段阻援群','QA验证持续任务阶段接续')
        group_id=self.session['force_organization']['groups'][-1]['id']
        self.session['command_state']=commands.replace_queue(self.session,[],control_team='blue',
            director=False,no_fire=True,intent='维持跨阶段阻援')
        unit=commands.resolve_units(self.session)[unit_id][1]
        execution={'version':'force-task-execution-1','label':'跨阶段持续阻援',
            'not_before_turn':3,'after':{'mode':'all','task_ids':[],'goal_ids':[]},
            'finish':{'kind':'turn','end_turn':5,'minimum_executions':2},
            'assumption':'QA持续任务接续，不是历史命令'}
        task={'kind':'defend','roles':{unit_id:'reserve'}}
        preview=force_tasks.preview(self.session,group_id,task,execution=execution)
        self.session['command_state']=force_tasks.commit(self.session,group_id,task,
            preview['preview_hash'],execution=execution)
        task_id=next(iter(self.session['command_state']['task_plans']))
        self.session['war_state']['mission']['status']='completed'
        main.session_store.validate(self.session)
        response=self.client.post(self.url,json=self.body)
        self.assertEqual(response.status_code,200,response.text)
        child=main._SESSIONS[response.json()['session_id']]
        runtime=child['command_state']['task_plans'][task_id]['execution']
        self.assertEqual(runtime['status'],'queued')
        self.assertEqual(runtime['last_turn'],0)
        self.assertEqual(len(runtime['members']),1)
        self.assertIn(runtime['members'][0],{row['id'] for row in child['command_state']['registry']})
        self.assertNotEqual(runtime['members'][0],unit_id)
        self.assertEqual(runtime['definition']['not_before_turn'],1)
        self.assertEqual(runtime['definition']['finish']['end_turn'],3)
        self.assertEqual(len(runtime['handoff_events']),1)
        self.assertEqual(runtime['handoff_events'][0]['source_turn'],2)
        self.assertEqual(child['command_handoff']['carried_tasks'][0]['task_id'],task_id)
        main.session_store.validate(child)

    def test_distinct_fixture_phases_store_the_same_in_progress_task_and_ledgers(self):
        from gentactix import commands, force_organization as forces, force_task_execution, force_tasks, historical_initial
        from tools.qa.archived_handoff_audit import compare_handoff

        draft_path = scenario_builder.directory() / ('a'*32 + '.json')
        draft = json.loads(draft_path.read_text())
        before_initial = copy.deepcopy(draft['initial'])
        origin, successor = before_initial['phase_id'], 'qa-handoff-successor'
        definition = before_initial['definition']
        baseline = next(p for p in definition['phases'] if p['id'] == origin)
        definition['phases'].append({**copy.deepcopy(baseline), 'id': successor, 'label': '合成交接验收阶段'})
        for unit in definition['units']:
            presence = next((row for row in unit['presence'] if row['phase_id'] == origin), None)
            if presence:
                unit['presence'].append({**copy.deepcopy(presence), 'phase_id': successor})
        before_initial['definition_hash'] = historical_initial.digest(definition)
        target_initial = {**copy.deepcopy(before_initial), 'phase_id': successor}
        before_world = self.session['war_state']
        source_calculation = copy.deepcopy(before_world['mission']['definition']['historical_calculation'])
        source_calculation['initial'] = before_initial
        source_world = historical_operations.initial(before_initial, source_calculation['parameters'])
        source_world['mission'].update(turn=2, status='completed')
        source_world['current_time'] = before_world['current_time']
        for key in ('red_units', 'blue_units', 'supply_nodes', 'combined_arms'):
            source_world[key] = copy.deepcopy(before_world[key])
        self.session.update(war_state=source_world, mission_id=source_world['mission']['id'],
                            historical_definition=source_world['mission']['definition'])
        self.body['world_version'] = missions.digest(source_world)
        draft.update(initial=target_initial)
        draft['parameters']['phase_id'] = successor
        target = {'format': historical_operations.FORMAT, 'initial': target_initial, 'parameters': draft['parameters']}
        draft['definition_hash'] = missions.digest(historical_operations.from_binding(target))
        draft_path.write_text(json.dumps(draft))

        self.session['war_state']['mission'].update(turn=1, status='active')
        self.session['turn_count'] = 1
        unit_id = next(i for i, (record, _) in commands.resolve_units(self.session).items() if record['team'] == 'blue')
        self.session['force_organization'] = forces.detach(self.session, [unit_id], '合成等待组', '测试跨阶段保留')
        group = self.session['force_organization']['groups'][0]
        self.session['command_state'] = commands.replace_queue(self.session, [], control_team='blue', director=False,
                                                               no_fire=True, intent='仅验收保存与恢复')
        execution = {'version': 'force-task-execution-1', 'label': '合成等待任务', 'not_before_turn': 2,
            'after': {'mode': 'all', 'task_ids': [], 'goal_ids': []},
            'finish': {'kind': 'turn', 'end_turn': 5, 'minimum_executions': 2}, 'assumption': '合成交接，不是历史命令'}
        task = {'kind': 'defend', 'roles': {unit_id: 'reserve'}}
        proposal = force_tasks.preview(self.session, group['id'], task, execution=execution)
        self.session['command_state'] = force_tasks.commit(self.session, group['id'], task,
                                                           proposal['preview_hash'], execution=execution)
        task_id, = self.session['command_state']['task_plans']
        # A synthetic archived record, not a command delivery or a real round.
        source_runtime = self.session['command_state']['task_plans'][task_id]['execution']
        source_event = {'turn': 2, 'status': 'executing', 'reason': '测试夹具：已有一次等待记录'}
        source_runtime.update(status='executing', last_turn=2, events=[source_event])
        source_runtime['member_states'][unit_id].update(executions=1, status='executing')
        force_task_execution._stamp(source_runtime)
        self.session['turn_count'] = 2
        self.session['war_state']['mission'].update(turn=2, status='completed')
        main.session_store.save(self.session)
        source_file = self.root / 'sessions' / (self.session['id'] + '.json')
        before = source_file.read_bytes()
        with (patch.object(scenario_builder, '_load_world', return_value=None) as loader,
              patch.object(main.harness_engine, 'ask_xuanji', side_effect=AssertionError('不得调用模型')) as model):
            proposed = self.client.post(self.url + '/preview', json=self.body)
            self.assertEqual(proposed.status_code, 200, proposed.text)
            self.assertEqual(proposed.json()['handoff']['to_phase'], successor)
            self.assertEqual(len(proposed.json()['command_handoff']['carried_tasks']), 1)
            loader.assert_not_called()
            created = self.client.post(self.url, json=self.body)
            self.assertEqual(created.status_code, 200, created.text)
            model.assert_not_called()

        child_id = created.json()['session_id']
        main._SESSIONS.pop(child_id)
        restored, errors = main.session_store.load_all()
        self.assertEqual(errors, [])
        parent, child = restored[self.session['id']], restored[child_id]
        checked = compare_handoff(parent, child)
        self.assertTrue(checked['distinct_archive_phase_ids'])
        self.assertEqual(checked['status'], 'records_match')
        self.assertEqual(checked['carried_accounts'], dict.fromkeys(('personnel', 'equipment', 'logistics'), 3))
        child_group, = child['force_organization']['groups']
        self.assertEqual(child_group['members'], group['members'])
        runtime = child['command_state']['task_plans'][task_id]['execution']
        remapped, = runtime['members']
        self.assertNotEqual(remapped, unit_id)
        self.assertEqual(forces.member_ids(child, group['id']), [remapped])
        self.assertEqual((runtime['status'], runtime['last_turn'], runtime['member_states'][remapped]['executions']),
                         ('executing', 0, 1))
        self.assertEqual((runtime['definition']['not_before_turn'], runtime['definition']['finish']['end_turn']), (1, 3))
        handoff, = runtime['handoff_events']
        self.assertEqual((handoff['source_members'], handoff['target_members']), ([unit_id], [remapped]))
        self.assertEqual(handoff['events'], [source_event])
        self.assertEqual(runtime['events'], [])
        self.assertEqual(source_file.read_bytes(), before)

    def test_continuation_keeps_completed_task_as_terminal_handoff_history(self):
        from gentactix import commands, force_organization as forces, force_task_execution, force_tasks
        unit_id = next(i for i,(entry,_) in commands.resolve_units(self.session).items()
                       if entry['team']=='blue')
        self.session['war_state']['mission']['status']='active'
        self.session['force_organization'] = forces.detach(self.session,[unit_id],
            '已完成任务组','QA终止任务交接')
        group_id=self.session['force_organization']['groups'][-1]['id']
        self.session['command_state']=commands.replace_queue(self.session,[],control_team='blue',
            director=False,no_fire=True,intent='保留终止记录')
        unit=commands.resolve_units(self.session)[unit_id][1]
        execution={'version':'force-task-execution-1','label':'已完成跨阶段任务',
            'not_before_turn':3,'after':{'mode':'all','task_ids':[],'goal_ids':[]},
            'finish':{'kind':'turn','end_turn':4,'minimum_executions':1},
            'assumption':'QA终止任务交接，不是历史命令'}
        task={'kind':'defend','roles':{unit_id:'reserve'}}
        preview=force_tasks.preview(self.session,group_id,task,execution=execution)
        self.session['command_state']=force_tasks.commit(self.session,group_id,task,
            preview['preview_hash'],execution=execution)
        task_id=next(iter(self.session['command_state']['task_plans']))
        self.session['command_state']=force_task_execution.prepare(self.session,self.session['command_state'])
        source_order,=self.session['command_state']['orders']
        self.assertEqual(source_order['task_context']['task_id'],task_id)
        self.assertEqual(source_order['action'],'hold')
        runtime=self.session['command_state']['task_plans'][task_id]['execution']
        runtime['status']='completed';runtime['reason']='源阶段已完成';runtime['events']=[{'turn':2,'status':'completed','reason':'达到目标'}]
        force_task_execution._stamp(runtime)
        self.session['war_state']['mission']['status']='completed'
        main.session_store.validate(self.session)
        main.session_store.save(self.session)
        source_path=self.root/'sessions'/(self.session['id']+'.json')
        source_bytes=source_path.read_bytes()
        with patch.object(scenario_builder,'_load_world',return_value=None) as native_load:
            proposed=self.client.post(self.url+'/preview',json=self.body)
            self.assertEqual(proposed.status_code,200,proposed.text)
            native_load.assert_not_called()
            response=self.client.post(self.url,json=self.body)
        self.assertEqual(response.status_code,200,response.text)
        child=main._SESSIONS[response.json()['session_id']]
        child_runtime=child['command_state']['task_plans'][task_id]['execution']
        self.assertEqual(child_runtime['status'],'completed')
        self.assertTrue(child_runtime['handoff_only'])
        self.assertEqual(child_runtime['members'],[next(iter(child_runtime['member_states']))])
        self.assertEqual(child_runtime['events'],[])
        self.assertEqual(child_runtime['handoff_events'][0]['events'][0]['turn'],2)
        self.assertEqual(child['command_state']['orders'],[])
        for record in (proposed.json()['command_handoff'],child['command_handoff']):
            self.assertEqual(record['carried'],[])
            self.assertEqual(record['blocked'],[])
            self.assertEqual([row['command_id'] for row in record['terminated']],[source_order['id']])
        restored,errors=main.session_store.load_all()
        self.assertEqual(errors,[])
        self.assertEqual(restored[child['id']]['command_handoff'],child['command_handoff'])
        self.assertEqual(restored[child['id']]['command_state']['orders'],[])
        origin=self.session['war_state'];start=restored[child['id']]['war_state']
        self.assertEqual(start['current_time'],origin['current_time'])
        for team in ('red_units','blue_units'):
            def ledgers(world):
                return {u.get('calculation_unit_id') or u['historical_unit_id']:
                        (u['personnel'],u['equipment'],u['logistics']) for u in world[team]}
            self.assertEqual(ledgers(start),ledgers(origin))
        self.assertEqual(start['supply_nodes'],origin['supply_nodes'])
        self.assertEqual(start['combined_arms']['depots'],origin['combined_arms']['depots'])
        self.assertEqual(source_path.read_bytes(),source_bytes)
        main.session_store.validate(child)

    def test_closed_task_stays_closed_when_handoff_scope_or_window_changes(self):
        from backend import afsim_world
        from gentactix import commands, force_organization as forces, force_task_execution, force_tasks, historical_initial
        from tools.qa.historical_operational_fixture import inputs

        for case, terminal in (('one_member_exited', 'completed'), ('group_exited', 'failed'),
                               ('window_elapsed', 'cancelled')):
            with self.subTest(case=case):
                original, params = inputs()
                if case != 'window_elapsed':
                    definition = original['definition']
                    phase = next(p for p in definition['phases'] if p['id'] == original['phase_id'])
                    definition['phases'].append({**copy.deepcopy(phase), 'id': 'qa_archive_scope'})
                    for unit in definition['units']:
                        presence = next((row for row in unit['presence'] if row['phase_id'] == phase['id']), None)
                        if presence:
                            entry = {**presence, 'phase_id': 'qa_archive_scope'}
                            if unit['id'] in ('ww2.jp.sakamoto_detachment', 'ww2.jp.division5'):
                                entry['status'] = 'outside_scope'
                            unit['presence'].append(entry)
                    original['definition_hash'] = historical_initial.digest(definition)
                world = historical_operations.initial(original, params)
                session = main._new_session('QA终态档案', '30分钟', False, world['mission']['definition']['battle'], False, False)
                session.update(war_state=world, turn_count=0, execution_backend='narrative',
                               product_mode='historical', simulation_mode='open', mission_id=world['mission']['id'],
                               historical_definition=world['mission']['definition'])
                blue = [key for key, (entry, _) in commands.resolve_units(session).items() if entry['team'] == 'blue']
                removed = next(key for key, (_, unit) in commands.resolve_units(session).items()
                               if unit['historical_unit_id'] == 'ww2.jp.sakamoto_detachment')
                group_members = [removed] if case == 'group_exited' else blue
                session['force_organization'] = forces.detach(session, group_members, 'QA已关闭分组', '只验收档案状态')
                group = session['force_organization']['groups'][-1]['id']
                session['command_state'] = commands.replace_queue(
                    session, [], control_team='blue', director=False, no_fire=True, intent='仅保留关闭记录')
                execution = {'version': 'force-task-execution-1', 'label': 'QA归档记录',
                             'not_before_turn': 1, 'after': {'mode': 'all', 'task_ids': [], 'goal_ids': []},
                             'finish': {'kind': 'turn', 'end_turn': 2 if case == 'window_elapsed' else 5,
                                        'minimum_executions': 1}, 'assumption': '只核对终态，不执行动作'}
                task = {'kind': 'defend', 'roles': {key: 'reserve' for key in group_members}}
                preview = force_tasks.preview(session, group, task, execution=execution)
                cs = force_tasks.commit(session, group, task, preview['preview_hash'], execution=execution)
                session['command_state'] = cs
                task_id, record = next(iter(cs['task_plans'].items()))
                runtime = record['execution']
                runtime.update(status=terminal, reason='源阶段已有结论', last_turn=2,
                               events=[{'turn': 1, 'status': 'queued', 'reason': '原始登记'},
                                       {'turn': 2, 'status': terminal, 'reason': '原始结论'}])
                force_task_execution._stamp(runtime)
                world['mission'].update(turn=2, status='completed')
                world['current_time'] = '1938-03-31 01:00'
                session['turn_count'] = 2
                main.session_store.validate(session)
                new_initial, new_params = copy.deepcopy(original), copy.deepcopy(params)
                new_params['clock']['start'] = world['current_time']
                if case != 'window_elapsed':
                    new_initial['phase_id'] = new_params['phase_id'] = 'qa_archive_scope'
                    new_params['actors'].pop('ww2.jp.sakamoto_detachment')
                binding = {'format': historical_operations.FORMAT, 'initial': new_initial, 'parameters': new_params}
                draft_id = missions.digest(case)[:32]
                draft = {'kind': 'historical_operation', 'execution_backend': 'narrative',
                         'initial': new_initial, 'parameters': new_params,
                         'construction': {'source': 'dsh_native_skill'},
                         'definition_hash': missions.digest(historical_operations.from_binding(binding))}
                (scenario_builder.directory() / (draft_id + '.json')).write_text(json.dumps(draft))
                main._SESSIONS[session['id']] = session
                before = copy.deepcopy(session)
                with (patch.object(scenario_builder, '_load_world', return_value=None),
                      patch.object(afsim_world, 'compile_scene', return_value=None)):
                    response = self.client.post('/api/sessions/' + session['id'] + '/phase-continuation',
                                                json={'draft_id': draft_id, 'world_version': missions.digest(world)})
                self.assertEqual(response.status_code, 200, response.text)
                child = main._SESSIONS[response.json()['session_id']]
                archived = child['command_state']['task_plans'][task_id]['execution']
                self.assertEqual(archived['status'], terminal)
                self.assertEqual(archived['reason'], runtime['reason'])
                self.assertTrue(archived['handoff_only'])
                self.assertEqual(archived['handoff_events'][-1]['events'], runtime['events'])
                self.assertEqual(archived['handoff_events'][-1]['source_members'], group_members)
                self.assertEqual(archived['definition'], runtime['definition'])
                mapped = child['command_handoff']['identity_map']
                self.assertEqual(archived['members'], [mapped[key] for key in group_members if key in mapped])
                self.assertEqual(child['war_state']['current_time'], world['current_time'])
                observed, = force_task_execution.observation(child)['rows']
                self.assertEqual(observed['status'], terminal)
                self.assertFalse(observed['can_cancel'])
                self.assertFalse(any(o.get('task_context', {}).get('task_id') == task_id
                                     for o in child['command_state']['orders']))
                restored, errors = main.session_store.load_all()
                self.assertEqual(errors, [])
                self.assertEqual(restored[child['id']]['command_state']['task_plans'][task_id]['execution'], archived)
                # Exercise the real read route on a disk-restored child, not just
                # the stored fields. The current turn zero is not source turn two.
                child = main._SESSIONS[child['id']] = restored[child['id']]
                child_before = copy.deepcopy(child)
                endpoint = f"/api/sessions/{child['id']}/force-organization/tasks"
                source_endpoint = f"/api/sessions/{session['id']}/force-organization/tasks"
                source_row, = self.client.get(source_endpoint).json()['rows']
                self.assertNotIn('handoff_args', source_row)
                child_row, = self.client.get(endpoint).json()['rows']
                self.assertTrue(child_row['handoff_only'])
                self.assertEqual(child_row['handoff_history_count'], 3)
                self.assertEqual(self.client.get(endpoint, params=child_row['event_args']).json()['rows'], [])
                params = {**child_row['handoff_args'], 'limit': 2}
                first = self.client.get(endpoint, params=params).json()
                self.assertTrue(first['readonly'])
                self.assertEqual(first['turn'], 0)
                self.assertEqual(first['total'], 3)
                self.assertEqual(first['rows'][0], {'kind': 'handoff', 'handoff_index': 1,
                                                    'source_turn': 2, 'target_turn': 0,
                                                    'reason': archived['handoff_events'][0]['reason']})
                self.assertEqual(first['rows'][1]['event_turn'], 1)
                following = self.client.get(endpoint, params=first['next_args']).json()
                self.assertEqual(following['rows'], [{'kind': 'event', 'handoff_index': 1,
                                                     'event_turn': 2, 'status': terminal, 'reason': '原始结论'}])
                self.assertIsNone(following['next_args'])
                stale = self.client.get(endpoint, params={**first['next_args'], 'view_version': 'stale'})
                self.assertEqual(stale.status_code, 409)
                with self.assertRaises(ValueError):
                    force_task_execution.observation(child, params)
                self.assertEqual(child, child_before)
                self.assertEqual(session, before)

    def test_stale_organization_or_commands_and_disk_failure_keep_parent(self):
        from gentactix import commands, force_organization as forces
        body={**self.body,'organization_revision':forces.state(self.session)['revision'],
            'command_revision':commands.state(self.session)['revision']}
        for field in ('organization_revision','command_revision'):
            r=self.client.post(self.url,json={**body,field:body[field]+1})
            self.assertEqual(r.status_code,422,r.text)
        before=copy.deepcopy(self.session)
        with patch.object(main.session_store,'save',side_effect=OSError('QA disk full')):
            r=self.client.post(self.url,json=body)
        self.assertEqual(r.status_code,503,r.text)
        self.assertEqual(self.session,before)
        self.assertEqual(len(main._SESSIONS),1)

    def expired_local_battle(self):
        from tools.qa.historical_operational_fixture import inputs
        from gentactix import sim_clock
        snapshot,params=inputs();params['goal'].update(profile='assault',radius_km=2)
        params['rules']['goal_profile']='assault'
        world=historical_operations.initial(snapshot,params)
        world['mission']['turn']=2;missions.evaluate(world)
        world['current_time'],world['simulation_clock']=sim_clock.target(world,'1小时')
        self.session.update(war_state=world,turn_count=2,historical_definition=world['mission']['definition'],mission_id=world['mission']['id'])
        self.assertEqual(world['mission']['reason'],'截止回合目标未达成')
        return world

    def test_objective_branch_preserves_expired_battle_and_current_ledgers(self):
        world=self.expired_local_battle();before=copy.deepcopy(self.session)
        r=self.client.post('/api/sessions/'+self.session['id']+'/objective-branch',
            json={'world_version':missions.digest(world)})
        self.assertEqual(r.status_code,200,r.text);value=r.json()
        self.assertNotEqual(value['session_id'],self.session['id']);self.assertEqual(value['turn_count'],2)
        child=main._SESSIONS[value['session_id']];after=child['war_state']
        self.assertEqual(after['mission']['status'],'active')
        self.assertEqual(after['mission']['definition']['termination_mode'],'objectives')
        self.assertEqual(after['current_time'],world['current_time'])
        self.assertIn('尚未执行新的推演回合',child['history'][0])
        for key in ('red_units','blue_units','supply_nodes','combined_arms'):
            self.assertEqual(after[key],world[key])
        self.assertEqual(self.session,before);self.assertTrue(missions.validate(after))
        main.session_store.validate(child)

    def test_objective_branch_rejects_stale_or_strict_history_without_creating_session(self):
        world=self.expired_local_battle();path='/api/sessions/'+self.session['id']+'/objective-branch'
        self.assertEqual(self.client.post(path,json={'world_version':'stale'}).status_code,422)
        self.session['product_mode']='analysis'
        r=self.client.post(path,json={'world_version':missions.digest(world)})
        self.assertEqual(r.status_code,422);self.assertEqual(len(main._SESSIONS),1)


if __name__ == '__main__': unittest.main()
