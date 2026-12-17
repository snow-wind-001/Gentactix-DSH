"""Bind the last four source-defined local windows."""
import copy,json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from gentactix import historical_initial as hi
SPECS=[
 dict(battle="抗日战争-冀中五一反扫荡-1942.05.01至1942.06.20",profile="AJ15-jizhong",phase="sweep_opening",units=["ww2.cn.jizhong.area6.reg1","ww2.cn.jizhong.area6.reg2","ww2.jp.ikegami_force","ww2.jp.shirataki_force"],kind="combat",date=("1942-05-01至1942-05-10","range"),source=("JZ_OOB","战役前态势、战斗序列及第一阶段5月1日至10日"),place="冀中第6军分区方向",desc="冀中第6军分区警备团与日军参战部在五一反扫荡第一阶段接触；其余军分区、航空和后续扫荡保持独立。",limit="仅绑定第一阶段局部方向；未纳入全冀中扫荡、民众损失、后续阶段、现员装备或战损。"),
 dict(battle="抗日战争-敌后局部反攻总览-1944",profile="AJ16-counter1944",phase="gaogou_apr19",units=["ww2.cn.huaihai_regiment11","ww2.puppet.regiment144","ww2.puppet.regiment143"],kind="combat",date=("1944-04-19 18时至24时","period"),source=("GY_MEMOIR","11团1、2连等19日晚初攻及张庄行动；不据20日晚突破改写19日结局"),place="高沟—张庄方向",desc="淮海军分区第11团部分连队对高沟伪第144团方向实施初攻，杨口伪第143团保持相邻方向记录。",limit="仅绑定4月19日晚初攻；不提前加入20日晚突破、后续局部反攻或战果。"),
 dict(battle="抗日战争-缅北滇西反攻总览-1943.10至1945.03",profile="AJ19-burma",phase="songshan_june4",units=["ww2.cn.new_division28","ww2.jp.songshan_garrison"],kind="combat",date=("1944-06-04 08时至14时","period"),source=("SS_REVIEW","1944年6月开始，第71军新28师与后续第8军先后投入"),place="松山方向",desc="远征军新编第28师对松山日军守备方向实施初攻；第71军和第8军后续投入保持独立。",limit="仅绑定松山初攻窗口；未纳入后续攻坚、空中支援、后续第8军、现员装备或战损。"),
 dict(battle="长平之战",profile="CP01-changping",phase="encirclement",units=["cp.zhao_attack","cp.zhao_wall","cp.qin_wall","cp.qin_flank","cp.qin_cavalry"],kind="combat",date=("战国长平：赵括出击后至断粮阶段","range"),source=("SHIJI","赵军追至秦壁、奇兵绝后、五千骑分割、粮道断绝"),place="长平战场",desc="赵军出击后，秦军守壁、奇兵绝后和断路骑兵形成分割断粮过程；古代兵制与人数保持史料边界。",limit="仅绑定分割断粮结构；未把长平全战役累计人数、坑杀数字或后续结果转为回合损失配额。"),
]
def build(s):
    value=copy.deepcopy(hi.definition(s['battle'],'1.0.0')); value['version']='1.1.0'; phase=next(p for p in value['phases'] if p['id']==s['phase']); ev=[{'source_id':s['source'][0],'locator':s['source'][1]}]
    phase['operations']=[{'id':s['profile'].upper()+"-local-window-110",'kind':s['kind'],'date':{'label':s['date'][0],'precision':s['date'][1]},'unit_ids':s['units'],'unit_scopes':{i:{'extent':'elements','scope':'来源确认该单位参与本局部窗口；未核本窗口人员、装备、阵位或战损。','evidence':copy.deepcopy(ev)} for i in s['units']},'places':[{'name':s['place'],'position':None,'evidence':copy.deepcopy(ev)}],'description':s['desc'],'evidence':ev,'limitations':s['limit']}]
    value['coverage']['notes'].append('1.1.0绑定来源局部操作，不补造缺载事实或历史战果。'); hi.validate_definition(value); return value
def main():
    path=ROOT/'data/historical_objective_bindings.json'; bindings=json.loads(path.read_text(encoding='utf-8'))
    for s in SPECS:
        value=build(s); out=ROOT/'data/historical_initial'/s['profile']/'1.1.0.json'; ser=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
        if out.exists() and out.read_text(encoding='utf-8')!=ser: raise SystemExit(f"已发布版本内容不一致：{out.relative_to(ROOT)}")
        if not out.exists(): out.write_text(ser,encoding='utf-8')
        profile=bindings['profiles'][s['profile']]; b=copy.deepcopy(profile['1.0.0']); b['initial_definition_hash']=hi.digest(value)
        if profile.get('1.1.0') not in (None,b): raise SystemExit(f"拒绝覆盖已有绑定：{s['profile']}")
        profile['1.1.0']=b; print(json.dumps({'profile':s['profile'],'hash':hi.digest(value)},ensure_ascii=False))
    path.write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__': main()
