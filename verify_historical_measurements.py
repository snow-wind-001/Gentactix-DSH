"""Scoped historical quantities must remain references, never live resources."""
import copy
import json
from pathlib import Path
import unittest

from gentactix import historical_initial as hi, historical_links as links, history_replay

BATTLE='抗日战争-万家岭战役-1938.09下旬至1938.10'


def fixture():
    d=hi.definition(BATTLE,'1.3.0');phase=next(p for p in d['phases'] if p['id']=='oct6_orders')
    row=dict(id='WJL-test-replacement',date=dict(label='10月上旬，确日未载',precision='range'),
        unit_ids=['ww2.jp.uga_detachment'],metric='personnel',
        quantity=dict(relation='eq',lower=2700,upper=2700,unit='persons'),statistic='replacement_basis',
        population='宇贺支队编成基干的补充人员，不是全支队实到或被围师团现员。',
        evidence=[dict(source_id='WJL_GUO',locator='印刷119页上段')],limitations='研究论文转述；未核编成、实到与后续伤亡原表。')
    phase['measurements']=[row]
    return d,phase,row


def session(d):
    return dict(war_state=hi._materialize(d,'oct6_orders'),use_rag=False,product_mode='analysis',simulation_mode='replay')


class HistoricalMeasurementTests(unittest.TestCase):
    def test_three_scoped_numbers_point_to_their_own_publication(self):
        battles = {row['profile_id']: row['battle'] for row in hi.catalog()}
        cases = (
            ('KW05-fifth', '2.3.4', '2.3.5', 'kw05-561-reported-casualties',
             'KW05-Iron-M-561-enemy-casualties', 'kw.cn.regiment561', '2021-10-31', 'gt', 1300, '余人'),
            ('LM15-reunion', '1.5.4', '1.5.5', 'lm15-tongxin-reported-strength',
             'LM15-M-tongxin-strength', 're.red.front1', '2016-08-22', 'gt', 30000, '余人'),
            ('LM13-jinsha1936', '1.5.1', '1.5.2', 'lm13-shigu-crossing-total',
             'LM13-M-crossing-total', 'lm.red.command26', '2021-07-02', 'approx', 18000, '人左右'),
        )
        for profile, before, after, document_id, identity, unit_id, date, relation, count, qualifier in cases:
            with self.subTest(profile=profile):
                old, current = (history_replay.pin(battles[profile], version=v) for v in (before, after))
                self.assertEqual(current['initial']['definition']['units'], old['initial']['definition']['units'])
                prior_documents = old['pack']['events']
                current_documents = current['pack']['events']
                self.assertEqual([e for e in current_documents if e.get('archive_entry_id') != document_id],
                                 prior_documents)
                document, = [e for e in current_documents if e.get('archive_entry_id') == document_id]
                self.assertEqual(document['date'], date)
                figure, = [f for f in current['pack']['figures'] if f.get('id') == identity]
                self.assertEqual((figure['archive_entry_id'], figure['value'], figure['qualifier']),
                                 (document_id, count, qualifier))
                world = history_replay.frame_pinned(current, 0)
                observation = links.observation({'war_state': world}, {
                    'kind': 'measurements', 'query': identity, 'unit_id': unit_id, 'across_phases': True,
                })
                measurement, = observation['measurements']
                self.assertEqual(measurement['archive_document_id'], document_id)
                self.assertEqual(measurement['quantity']['relation'], relation)
                self.assertNotEqual(measurement['date']['label'], date)
                self.assertEqual(measurement['quantity']['lower'], count)
                rows = history_replay.figure_observation(world, {'query': document_id})['figures']
                self.assertEqual([row['id'] for row in rows], [identity])
                self.assertEqual(rows[0]['measurement_period']['period'], measurement['date'])

    def test_xiangjiang_unit_table_rows_resolve_to_same_edition_document(self):
        battle = '红军长征-湘江战役-1934.11.25至1934.12.01'
        old, current = (history_replay.pin(battle, version=v) for v in ('1.7.2', '1.7.3'))
        self.assertEqual(current['pack']['events'], old['pack']['events'])
        for name in ('units', 'phases'):
            self.assertEqual(current['initial']['definition'][name], old['initial']['definition'][name])
        document_id = 'xj-oct8-reported-strength-table'
        cursor, = [i for i, row in enumerate(current['pack']['events'])
                   if row.get('archive_entry_id') == document_id]
        world = history_replay.frame_pinned(current, cursor)
        rows = {}
        args = {'query': document_id, 'limit': 8}
        while args:
            figures = history_replay.figure_observation(world, args)
            self.assertEqual(figures['total'], 22)
            for row in figures['figures']:
                self.assertNotIn(row['id'], rows)
                rows[row['id']] = row
            args = figures['next_args']
        self.assertEqual(len(rows), 22)
        for suffix, expected in (('cmc_column1', 4693), ('cmc_column2', 9853)):
            with self.subTest(unit=suffix):
                unit, = [u for u in current['initial']['definition']['units']
                         if u['id'].endswith('.' + suffix)]
                self.assertIsNone(unit['facts']['personnel']['value'])
                view = links.observation({'war_state': world}, {
                    'kind': 'measurements', 'unit_id': unit['id'], 'across_phases': True,
                })
                for kind in ('existing', 'including-plan'):
                    identity = f'XJ-M-oct8-{suffix}-{kind}'
                    row = next(r for r in view['measurements'] if r['id'] == identity)
                    self.assertEqual(row['quantity']['lower'], expected)
                    self.assertEqual(row['archive_document_id'], document_id)
                    self.assertEqual(row['archive_phase']['id'], 'oct8_strength_reference')
                    self.assertEqual(rows[identity]['value'], expected)
                    self.assertEqual(row['date']['label'], '1934-10-08')
                self.assertNotIn(f'XJ-M-oct8-{suffix}-planned', rows)

    def test_edition_local_measurement_figure_rejects_wrong_quantity_and_double_binding(self):
        battle = '红军长征-湘江战役-1934.11.25至1934.12.01'
        archive = history_replay.pin(battle, version='1.7.3')
        initial = archive['initial']
        d = initial['definition']
        identity = 'XJ-M-oct8-cmc_column1-existing'
        row = next(row for phase in d['phases'] for row in phase.get('measurements', [])
                   if row['id'] == identity)
        row['quantity'].update(lower=4694, upper=4694)
        with self.assertRaisesRegex(ValueError, '阶段数值的数量或限定词不一致'):
            history_replay._author_pack(battle, initial)
        d['archive_figure_links'] = {identity: 'xj-oct8-reported-strength-table'}
        with self.assertRaisesRegex(ValueError, '阶段数值须关联本版文书与唯一原数字条目'):
            hi.validate_definition(d)

    def test_unlisted_population_remains_readable_only_in_an_archival_phase(self):
        definition, phase, record = fixture()
        record['unit_ids'] = []
        with self.assertRaisesRegex(ValueError, '关联'):
            hi.validate_definition(definition)
        phase.pop('measurements')
        definition['phases'].append({
            'id': 'archive-counts', 'label': '口述统计附录', 'date': phase['date'],
            'scope': '只读资料', 'evidence': phase['evidence'], 'archive_only': True,
            'measurements': [record],
        })
        self.assertTrue(hi.validate_definition(definition))
        snapshot = session(definition)
        base = {'kind': 'measurements'}
        result = links.observation(snapshot, {**base, 'phase_id': 'archive-counts'})
        self.assertEqual(result['measurements'], [record])
        self.assertEqual(result['units'], [])
        filtered = links.observation(snapshot, {**base, 'unit_id': 'ww2.jp.uga_detachment', 'across_phases': True})
        self.assertEqual(filtered['total'], 0)
        record['unit_ids'] = ['unknown']
        with self.assertRaisesRegex(ValueError, '关联'):
            hi.validate_definition(definition)

    def test_wujiang_scoped_zero_and_loss_keep_distinct_documentary_populations(self):
        battle = '红军长征-强渡乌江-1935.01.01至1935.01.06'
        old, new = (history_replay.pin(battle, version=version) for version in ('1.1.4', '1.1.5'))
        before, after = (entry['initial']['definition'] for entry in (old, new))
        self.assertEqual(after['units'], before['units'])
        phase_id = 'wujiang_population_archive'
        self.assertEqual([p for p in after['phases'] if p['id'] != phase_id], before['phases'])
        world = history_replay.frame_pinned(new, 0)
        result = links.observation({'war_state': world}, {'kind': 'measurements', 'phase_id': phase_id})
        loss, zero = result['measurements']
        self.assertEqual(result['units'], [])
        self.assertEqual([row['quantity']['lower'] for row in (loss, zero)], [8, 0])
        self.assertEqual([row['date']['label'] for row in (loss, zero)], ['1935-01-01', '1935-01-03'])
        self.assertIn('回龙场', loss['population'])
        self.assertIn('中流前', zero['population'])
        for row in (loss, zero):
            figure, = [f for f in new['pack']['figures'] if f.get('id') == row['id']]
            self.assertEqual(figure['value'], row['quantity']['lower'])
            self.assertTrue(figure['archive_entry_id'])
        self.assertEqual(sum(f['value'] is None for f in old['pack']['figures']),
                         sum(f['value'] is None for f in new['pack']['figures']))

    def test_pingxingguan_casualty_accounts_have_separate_sources_and_keep_roster_unknown(self):
        battle = '抗日战争-平型关伏击战-1937.09.25'
        old, new = (history_replay.pin(battle, version=version) for version in ('1.1.2', '1.1.3'))
        before, after = (entry['initial']['definition'] for entry in (old, new))
        phase_id = 'pingxingguan_casualty_archive'
        self.assertEqual(after['units'], before['units'])
        self.assertEqual([p for p in after['phases'] if p['id'] != phase_id], before['phases'])
        world = history_replay.frame_pinned(new, 0)
        result = links.observation({'war_state': world}, {'kind': 'measurements', 'across_phases': True,
                                                        'unit_id': 'ww2.cn.division115'})
        rows = result['measurements']
        self.assertEqual([r['quantity']['lower'] for r in rows], [600, 400])
        self.assertTrue(all(r['quantity']['relation'] == 'gt' and r['quantity']['upper'] is None for r in rows))
        self.assertEqual({r['archive_phase']['id'] for r in rows}, {phase_id})
        self.assertEqual(len({r['archive_document_id'] for r in rows}), 2)
        self.assertEqual(len(result['sources']), 2)
        self.assertTrue(all(u['personnel']['current'] is None for u in world['red_units']))

    def test_fixed_figure_rejects_a_shifted_or_unverified_measurement_period(self):
        original = history_replay.pin(BATTLE, version='2.3.2')
        for changed_period in ('1938-09-30至1938-10-15', '1938年10月，具体期间未载'):
            with self.subTest(period=changed_period):
                archive = copy.deepcopy(original)
                initial = archive['initial']
                measure = next(row for phase in initial['definition']['phases']
                               for row in phase.get('measurements', [])
                               if row['id'] == 'WJL-M-66-participants')
                measure['date']['label'] = changed_period
                initial['definition_hash'] = hi.digest(initial['definition'])
                with self.assertRaisesRegex(ValueError, '原数字条目与阶段数值的统计期间不一致'):
                    history_replay.preview_pinned(archive, 0)
                with self.assertRaisesRegex(ValueError, '原数字条目与阶段数值的统计期间不一致'):
                    history_replay._author_pack(BATTLE, initial)

    def test_fixed_figure_matches_the_measurement_source_url_not_only_its_id(self):
        archive = history_replay.pin(BATTLE, version='2.3.2')
        pack, initial = archive['pack'], archive['initial']
        definition = initial['definition']
        identity = 'WJL-M-66-participants'
        reference = definition['archive_measurement_figures'][identity]
        doc_id = reference['document_id']
        document = next(row for row in definition['archive_entries'] if row['id'] == doc_id)
        document['evidence'].append({'source_id': 'WJL_GUO', 'locator': '印本第124至125页'})
        cursor = next(i for i, row in enumerate(pack['events']) if row.get('archive_entry_id') == doc_id)
        pack['events'][cursor] = history_replay._archive_event(document, definition['sources'])
        figure = next(row for row in pack['figures'] if row.get('id') == identity)
        figure['sources'][0]['url'] = 'https://example.invalid/another-publication'
        figure['sources'].append(pack['events'][cursor]['sources'][-1])
        original = {key: value for key, value in figure.items() if key not in ('id', 'archive_entry_id')}
        reference['figure_digest'] = history_replay._digest(original)
        initial['definition_hash'] = hi.digest(definition)
        pack['dataset_hash'] = history_replay._digest({k: v for k, v in pack.items() if k != 'dataset_hash'})
        with self.assertRaisesRegex(ValueError, '缺少共有的可定位出处'):
            history_replay.preview_pinned(archive, cursor)

    def test_wanjialing_period_statistics_keep_denominators_and_source_paths(self):
        previous = history_replay.pin(BATTLE, version='2.3.1')
        archive = history_replay.pin(BATTLE, version='2.3.2')
        definition = archive['initial']['definition']
        self.assertEqual(previous['initial']['definition']['units'], definition['units'])
        doc_id = 'wjl-guo-period-statistics'
        cursor, = [i for i, row in enumerate(archive['pack']['events'])
                   if row.get('archive_entry_id') == doc_id]
        world = history_replay.frame_pinned(archive, cursor)
        saved = copy.deepcopy(world)
        view = history_replay.figure_observation(world, {'query': doc_id})
        figures = {row['id']: row for row in view['figures']}
        self.assertEqual(view['total'], 4)
        self.assertEqual(world, saved)
        plans = (
            ('oct12_redeployment', 'ww2.cn.army66', '1938-10-07至1938-10-12',
             [('WJL-M-66-participants', 8815, 'reported_participants'),
              ('WJL-M-66-casualties', 3613, 'reported_casualties')]),
            ('oct17_withdrawal', 'ww2.cn.army74', '1938-09-30至1938-10-15',
             [('WJL-M-74-participants', 18998, 'reported_participants'),
              ('WJL-M-74-losses', 9504, 'reported_reduction')]),
        )
        for phase, identity, period, expected in plans:
            with self.subTest(phase=phase):
                observed = links.observation({'war_state': world},
                                             {'kind': 'measurements', 'phase_id': phase, 'unit_id': identity})
                rows = observed['measurements']
                self.assertTrue(observed['readonly'])
                self.assertEqual([(r['id'], r['quantity']['lower'], r['statistic']) for r in rows], expected)
                for row in rows:
                    figure = figures[row['id']]
                    self.assertEqual(row['date']['label'], period)
                    self.assertTrue(figure['scope'].startswith(period))
                    self.assertEqual(figure['value'], row['quantity']['lower'])
                    self.assertEqual(figure['sources'][0]['id'], row['evidence'][0]['source_id'])
                    self.assertFalse(figure['sources'][0]['original_archive_examined'])
                for unit in definition['units']:
                    if unit['id'] == identity:
                        self.assertIsNone(unit['facts']['personnel']['value'])
        self.assertIn('生死不明', figures['WJL-M-74-losses']['scope'])
        self.assertFalse(any(row.get('archive_entry_id') == doc_id for row in previous['pack']['figures']))

    def test_replacement_basis_does_not_become_current_personnel_or_mutate_state(self):
        d,_,_=fixture();self.assertTrue(hi.validate_definition(d));s=session(d);saved=copy.deepcopy(s)
        response=links.observation(s,dict(kind='measurements',limit=1))
        self.assertEqual(response['measurements'][0]['statistic'],'replacement_basis')
        self.assertEqual(response['measurements'][0]['quantity']['lower'],2700)
        self.assertEqual(s,saved)
        self.assertTrue(all(u['facts']['personnel']['value'] is None for u in d['units']))
        self.assertIn('不是',response['scope']);self.assertTrue(response['readonly'])

    def test_ordered_interval_and_retreating_horses_keep_population_and_units(self):
        d,p,row=fixture()
        party={**copy.deepcopy(row),'id':'WJL-test-party','statistic':'ordered_detachment',
            'quantity':dict(relation='range',lower=200,upper=500,unit='persons'),
            'population':'每个参加攻击的师挑选的奋勇队，不是全师人数。'}
        horses={**copy.deepcopy(row),'id':'WJL-test-horses','metric':'horses','statistic':'reported_retreat_group',
            'quantity':dict(relation='gt',lower=300,upper=None,unit='horses'),
            'population':'一批北退残部的马匹，不是全师团运输车辆。'}
        p['measurements']+=[party,horses];self.assertTrue(hi.validate_definition(d))
        r=links.observation(session(d),dict(kind='measurements',limit=8))
        self.assertEqual(r['total'],3);self.assertEqual(r['measurements'][1]['quantity']['upper'],500)
        self.assertIsNone(r['measurements'][2]['quantity']['upper'])
        self.assertEqual(r['measurements'][2]['quantity']['unit'],'horses')

    def test_invalid_quantity_units_sources_identity_and_unbounded_rows_rejected(self):
        for defect in ('source','unit','metric','statistic','range','exact','gt','bool','nan','fractional','stock_metric','equipment_metric','metric_unit','date','population','rows','duplicate'):
            d,p,row=fixture()
            if defect=='source':row['evidence'][0]['source_id']='missing'
            elif defect=='unit':row['unit_ids']=['invented']
            elif defect=='metric':row['metric']='tanks_assumed_from_horses'
            elif defect=='statistic':row['statistic']='current_live_state'
            elif defect=='range':row['quantity'].update(relation='range',lower=500,upper=200)
            elif defect=='exact':row['quantity']['upper']=2701
            elif defect=='gt':row['quantity'].update(relation='gt',upper=2701)
            elif defect=='bool':row['quantity']['lower']=True
            elif defect=='nan':row['quantity']['lower']=float('nan')
            elif defect=='fractional':row['quantity'].update(lower=2700.5,upper=2700.5)
            elif defect=='stock_metric':row['statistic']='reported_stock'
            elif defect=='equipment_metric':row['statistic']='reported_equipment'
            elif defect=='metric_unit':row['quantity']['unit']='horses'
            elif defect=='date':row['date']['precision']='second_guessed'
            elif defect=='population':row['population']=''
            elif defect=='rows':p['measurements']=[row]*129
            elif defect=='duplicate':next(q for q in d['phases'] if q['id']=='oct7_attack')['measurements']=[copy.deepcopy(row)]
            with self.subTest(defect=defect),self.assertRaises(ValueError):hi.validate_definition(d)

    def test_tank_measurements_use_vehicle_units_and_integer_counts(self):
        d, phase, row = fixture()
        row['id'] = 'WJL-test-tanks'
        row['metric'] = 'tanks'
        row['statistic'] = 'reported_equipment'
        row['quantity'] = {'relation': 'gt', 'lower': 400, 'upper': None, 'unit': 'vehicles'}
        row['population'] = '一批来源明确的坦克统计，不是本局可用装甲车辆库存。'
        self.assertTrue(hi.validate_definition(d))
        row['quantity']['lower'] = 400.5
        with self.assertRaises(ValueError):
            hi.validate_definition(d)

    def test_phase_paging_and_definition_are_bound_even_after_current_phase_changes(self):
        d,p,row=fixture();p['measurements'].append({**copy.deepcopy(row),'id':'WJL-test-second'})
        s=session(d);first=links.observation(s,dict(kind='measurements',limit=1))
        self.assertEqual(first['total'],2);args=first['next_args'];self.assertEqual(args['phase_id'],'oct6_orders')
        s['war_state']=hi._materialize(d,'oct7_attack')
        second=links.observation(s,args);self.assertEqual(second['phase_id'],'oct6_orders')
        self.assertEqual(second['measurements'][0]['id'],'WJL-test-second');self.assertIsNone(second['next_args'])
        with self.assertRaisesRegex(ValueError,'版本'):links.observation(s,{**args,'definition_hash':'wrong'})

    def test_literal_empty_filter_does_not_imply_absent_sources(self):
        d,_,_=fixture();s=session(d);r=links.observation(s,dict(kind='measurements',query='*',limit=1))
        self.assertEqual(r['total'],0);self.assertEqual(r['unfiltered_total'],1)
        recovered=links.observation(s,r['unfiltered_args']);self.assertEqual(recovered['total'],1)
        filtered=links.observation(s,dict(kind='measurements',unit_id='ww2.cn.army74'));self.assertEqual(filtered['total'],0)

    def test_existing_plugin_tool_routes_numeric_references_with_rag_disabled(self):
        from backend import agent_tools
        d,_,_=fixture();s=session(d);old=copy.deepcopy(s)
        r=agent_tools.exec_retrieve_history(s,dict(kind='measurements',limit=1))
        self.assertTrue(r['ok']);self.assertEqual(r['total'],1);self.assertEqual(s,old)

    def test_old_versions_keep_hash_and_missing_measurements_mean_unknown_not_zero(self):
        for version in ('1.0.0','1.3.0'):
            path=hi.DATA_ROOT/'AJ07-wanjialing'/(version+'.json');raw=json.loads(path.read_text())
            before=hi.digest(raw);self.assertTrue(hi.validate_definition(raw));self.assertEqual(hi.digest(raw),before)
            phase=raw['phases'][1]['id'];s={'war_state':hi._materialize(raw,phase)}
            response=links.observation(s,dict(kind='measurements'));self.assertEqual(response['total'],0)
            self.assertIn('缺载',response['scope'])
        self.assertEqual(hi.definition(BATTLE)['version'],'1.0.0')

    def test_latest_catalog_measurement_phases_preserve_unit_facts(self):
        from gentactix import history_replay

        profiles_with_measurements = 0
        for row in hi.catalog():
            battle = row['battle']
            version = hi.versions(battle)[-1]['version']
            pinned = history_replay.pin(battle, version=version)
            definition = pinned['initial']['definition']
            phases = [phase for phase in definition['phases'] if phase.get('measurements')]
            if not phases:
                continue
            profiles_with_measurements += 1
            replay = history_replay.frame_pinned(pinned, 0)
            self.assertEqual(replay['historical_initial']['definition']['units'], definition['units'])
            units = replay['red_units'] + replay['blue_units']
            self.assertEqual({unit['historical_unit_id'] for unit in units},
                             {unit['id'] for unit in definition['units']})
            for unit in units:
                self.assertIsNone(unit['lat'])
                self.assertIsNone(unit['lng'])
                for field in ('current', 'committed', 'casualties', 'noncombat_losses'):
                    self.assertIsNone(unit['personnel'][field])
            saved = copy.deepcopy(replay)
            for phase in phases:
                result = links.observation({'war_state': replay}, {'kind': 'measurements', 'phase_id': phase['id']})
                self.assertEqual(result['total'], len(phase['measurements']))
                self.assertTrue(result['readonly'])
                self.assertEqual(replay, saved)
                initial = hi.initial(battle, phase['id'], version=version)
                for unit in initial['red_units'] + initial['blue_units']:
                    self.assertEqual(unit['personnel']['current'], unit['historical_facts']['personnel']['value'])
        self.assertGreaterEqual(profiles_with_measurements, 3)

    def test_red25_strength_distinguishes_departure_sources_from_arrival(self):
        battle = '红军长征-红二十五军长征-1934.11.16至1935.09.16'
        previous = hi.definition(battle, '1.3.0')
        current = hi.definition(battle, '1.4.0')
        self.assertEqual(current['units'], previous['units'])
        self.assertEqual(current['phases'][1:], previous['phases'][1:])
        self.assertNotIn('measurements', previous['phases'][0])

        rows = current['phases'][0]['measurements']
        self.assertEqual([(row['date']['precision'], row['quantity']['lower']) for row in rows],
                         [('day', 2980), ('day', 2900), ('period', 3400)])
        self.assertTrue(all(row['quantity']['relation'] == 'gt' and row['quantity']['upper'] is None
                            for row in rows))
        self.assertNotEqual(rows[0]['evidence'][0]['source_id'], rows[1]['evidence'][0]['source_id'])
        self.assertIn('不得相加', rows[1]['limitations'])
        self.assertIn('永坪', rows[2]['limitations'])

    def test_jinsha_total_is_aggregate_participation_not_first_night_strength(self):
        battle = '红军长征-红二六军团抢渡金沙江-1936.04.25至1936.04.28'
        previous = hi.definition(battle, '1.2.0')
        current = hi.definition(battle, '1.3.0')
        self.assertEqual(current['units'], previous['units'])
        self.assertEqual(current['phases'][1:], previous['phases'][1:])
        self.assertNotIn('measurements', previous['phases'][0])
        state = hi.initial(battle, 'regiment12_apr25_night', version='1.3.0')
        s = {'war_state': state}
        local = links.observation(s, {'kind': 'measurements'})
        reference = links.observation(s, {'kind': 'measurements', 'phase_id': 'campaign_reference'})
        self.assertEqual(local['total'], 0)
        self.assertEqual(reference['total'], 1)
        row = reference['measurements'][0]
        self.assertEqual(row['statistic'], 'reported_participants')
        self.assertEqual(row['date']['precision'], 'range')
        self.assertEqual(row['quantity'], {'relation': 'approx', 'lower': 18000, 'upper': 18000, 'unit': 'persons'})
        self.assertIn('各渡口', row['population'])
        self.assertIn('reported_participants', reference['statistic_notes'])
        row = current['phases'][0]['measurements'][0]
        row.update(metric='small_arms', quantity={**row['quantity'], 'unit': 'weapons'})
        with self.assertRaisesRegex(ValueError, '人员统计口径'):
            hi.validate_definition(current)

    def test_reunion_figures_stay_outside_local_assembly_and_transfer_windows(self):
        from gentactix import campaign_windows as cw

        cases = (
            ('LM06-maogong', '1.3.0', '1.4.0', 100000, '会师后',
             ['LM06-right-column-aug21-27']),
            ('LM15-reunion', '1.4.0', '1.5.0', 30000, '同心城',
             ['LM15-ganzi-jul1-2', 'LM15-huining-oct9-10', 'LM15-jiangtaibao-oct22']),
        )
        for profile, old, new, minimum, period, windows in cases:
            with self.subTest(profile=profile):
                battle = next(info['battle'] for info in hi.catalog() if info['profile_id'] == profile)
                previous = hi.definition(battle, old)
                current = hi.definition(battle, new)
                self.assertEqual(previous['units'], current['units'])
                self.assertEqual(previous['phases'][1:], current['phases'][1:])
                row, = current['phases'][0]['measurements']
                self.assertEqual(row['date']['precision'], 'period')
                self.assertIn(period, row['date']['label'])
                self.assertEqual(row['quantity'], {'relation': 'gt', 'lower': minimum, 'upper': None, 'unit': 'persons'})
                for identity in windows:
                    original = cw.pin(identity, '1.2.0')['definition']
                    revised = cw.pin(identity, '1.3.0')
                    self.assertEqual(revised['definition']['units'], original['units'])
                    self.assertEqual(revised['definition']['milestones'], original['milestones'])
                    phase = original['start_phase_id']
                    state = hi.initial(battle, phase, version=new)
                    self.assertTrue(cw.validate(state['historical_initial'], revised, frozen=True))
                    self.assertEqual(links.observation({'war_state': state}, {'kind': 'measurements'})['total'], 0)

    def test_new_public_version_window_and_guidance_bind_same_sources_without_promoting_default(self):
        from gentactix import campaign_windows as cw,historical_operations as ho,history_replay
        source=hi.initial(BATTLE,'oct7_attack',version='1.4.0')['historical_initial']
        guidance=ho.objective_guidance(source)
        self.assertEqual(guidance['binding']['initial_version'],'1.4.0')
        self.assertEqual(guidance['binding']['initial_definition_hash'],source['definition_hash'])
        start=hi.initial(BATTLE,'oct6_orders',version='1.4.0')['historical_initial'];window=cw.pin('WJL-oct6-10','1.4.0')
        self.assertEqual(len(cw.validate(start,window,frozen=True)),22)
        pinned=history_replay.pin(BATTLE,version='1.4.0')
        self.assertEqual(pinned['initial']['version'],'1.4.0')
        self.assertEqual(hi.definition(BATTLE)['version'],'1.0.0')

    def test_six_reviewed_quantities_do_not_replace_unknown_initial_counts_or_estimates(self):
        from gentactix import campaign_windows as cw,historical_operations as ho
        d=hi.definition(BATTLE,'1.4.0');measurements=[m for p in d['phases'] for m in p.get('measurements',[])]
        self.assertEqual(len(measurements),6)
        self.assertEqual({m['statistic'] for m in measurements},{'replacement_basis','ordered_detachment','reported_enemy_group','reported_retreat_group'})
        self.assertTrue(all(u['facts']['personnel']['value'] is None and u['facts']['equipment']['value'] is None for u in d['units']))
        self.assertEqual(next(m for m in measurements if m['metric']=='horses')['quantity']['relation'],'gt')
        s=hi.initial(BATTLE,'oct6_orders',version='1.4.0')['historical_initial']
        parameters=ho.configuration_template(s,'campaign',window=cw.pin('WJL-oct6-10','1.4.0'),termination_mode='objectives')
        self.assertEqual(parameters['actors']['ww2.jp.uga_detachment']['personnel'],2900)
        self.assertIn('不是史实',parameters['actors']['ww2.jp.uga_detachment']['assumption'])


if __name__=='__main__':unittest.main(verbosity=2)
