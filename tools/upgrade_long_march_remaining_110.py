"""Bind four already-sourced Long March local windows without filling unknown facts."""
import copy, json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from gentactix import historical_initial as hi

SPECS=[
    dict(battle="红军长征-中央红军巧渡金沙江-1935.05.03至1935.05.09",profile="LM04-jinsha1935",phase="column_may3_night",version="1.1.0",ops=[dict(id="LM04-JINSHA1935-follow-on-crossing-0503",kind="movement",date=("1935-05-03 20时至1935-05-04 02时","period"),units=["lm.red.cmc_column.follow_on","lm.kmt.liu_yuantang"],scopes={"lm.red.cmc_column.follow_on":("elements","军委纵队本窗参渡部分；不含先遣干部团，人数和船只保持未知"),"lm.kmt.liu_yuantang":("reference","仅保留刘元塘部关联方向，不把阻截部队转成同时接触")},place="皎平渡",evidence=("JS35_DS","出其不意巧取皎平渡，第91—98段"),desc="军委纵队本窗参渡部分在皎平渡控制后续渡，刘元塘部保持关联方向参考。",limit="未纳入先遣干部团、其他渡口、船只数量、后续渡运和现员装备。")]),
    dict(battle="红军长征-乌蒙山回旋战-1936.02.27至1936.03.28",profile="LM12-wumeng",phase="western_blockade",version="1.1.0",ops=[dict(id="LM12-WUMENG-western-blockade-0302-0307",kind="interception",date=("1936-03-02至1936-03-07","range"),units=["wm.red.corps2","wm.red.corps6","wm.blue.li","wm.blue.guo"],scopes={i:("elements","来源确认该纵队参与毕威走廊南向阻截或机动；未核现员、装备和精确道路阵位") for i in ["wm.red.corps2","wm.red.corps6","wm.blue.li","wm.blue.guo"]},place="毕威走廊",evidence=("BLOCKADE","李觉、郭汝栋堵南向安顺道路；红军转入乌蒙"),desc="红2、红6军团在毕威走廊受李觉、郭汝栋纵队南向阻截后转入乌蒙机动。",limit="未纳入乌蒙回旋全程、后续追击、补给和战损。")]),
    dict(battle="红军长征-红二六军团抢渡金沙江-1936.04.25至1936.04.28",profile="LM13-jinsha1936",phase="regiment12_apr25_night",version="1.1.0",ops=[dict(id="LM13-JINSHA1936-regiment12-crossing-0425",kind="movement",date=("1936-04-25 18时至24时","period"),units=["lm.red.regiment12.corps2","lm.kmt.jinsha1936_pursuit"],scopes={"lm.red.regiment12.corps2":("elements","来源确认红4师第12团首夜起渡；未核船只、渡运容量和现员"),"lm.kmt.jinsha1936_pursuit":("elements","仅登记来源所指追击部队方向；当地番号未载，保持未知")},place="金沙江木瓜寨方向",evidence=("JS36_MCT","第30—35段；红4师12团起渡与守备撤离"),desc="红4师第12团于木瓜寨方向首夜起渡，追击部队保持方向性记录。",limit="未纳入后续主力渡江、五处渡口、船工与全程损失。")]),
    dict(battle="红军长征-红二十五军长征-1934.11.16至1935.09.16",profile="LM09-red25",phase="dushu_first_contact",version="1.1.0",ops=[dict(id="LM09-RED25-dushu-first-contact-1126",kind="combat",date=("1934-11-26 13时至14时","hour"),units=["r25.red.reg224","r25.red.reg225","r25.blue.brig115"],scopes={"r25.red.reg224":("elements","来源确认第224团13时接敌；未核现员装备"),"r25.red.reg225":("elements","来源确认第225团随后赶到；不提前加入第223团"),"r25.blue.brig115":("elements","来源确认第115旅当面方向；未核具体投入")},place="独树镇",evidence=("DUSHU","26日13时第224团接敌，第225团随后赶到，第223团更晚到达"),desc="红25军第224团于13时接敌，第225团随后赶到，第223团保持后续状态。",limit="仅绑定独树镇前梯队初遇，不纳入黄昏突围和永坪会师。"),dict(id="LM09-RED25-dushu-evening-breakout-1126",kind="withdrawal",date=("1934-11-26 18时至1934-11-27 06时","period"),units=["r25.red.reg223","r25.red.reg224","r25.red.reg225","r25.blue.brig115","r25.blue.cavalry"],scopes={i:("elements","来源确认该单位参与独树镇黄昏脱离或当面阻截；未核现员装备") for i in ["r25.red.reg223","r25.red.reg224","r25.red.reg225","r25.blue.brig115","r25.blue.cavalry"]},place="独树镇及突围通道",evidence=("DUSHU","223团到达后、黄昏三次冲击未成，改由间隙绕行"),desc="红25军各团在独树镇黄昏脱离与夜间突围中重新组织，敌方旅和骑兵团保持当面阻截范围。",limit="不把突围结果改写为确定损失，不纳入后续长征。"),dict(id="LM09-RED25-yongping-reunion-0916",kind="command",date=("1935-09-16至1935-09-17","range"),units=["r25.red.army25","r25.red.army26","r25.red.army27"],scopes={i:("elements","来源确认会师集结阶段的方面军单位；不把会师自动转成满编恢复") for i in ["r25.red.army25","r25.red.army26","r25.red.army27"]},place="永坪",evidence=("REUNION","红25、26、27军会师后编成15军团"),desc="红25、26、27军在永坪完成会师集结并编成15军团，单位库存和人员不自动恢复。",limit="仅绑定会师集结事件，不推算会师人数或后续战损。")]),
]
def build(spec):
    value=copy.deepcopy(hi.definition(spec['battle'],'1.0.0')); value['version']=spec['version']; phase=next(p for p in value['phases'] if p['id']==spec['phase']); phase['operations']=[]
    for item in spec['ops']:
        sid,loc=item['evidence']; ev=[{'source_id':sid,'locator':loc}]
        phase['operations'].append({'id':item['id'],'kind':item['kind'],'date':{'label':item['date'][0],'precision':item['date'][1]},'unit_ids':item['units'],'unit_scopes':{i:{'extent':x[0],'scope':x[1],'evidence':copy.deepcopy(ev)} for i,x in item['scopes'].items()},'places':[{'name':item['place'],'position':None,'evidence':copy.deepcopy(ev)}],'description':item['desc'],'evidence':ev,'limitations':item['limit']})
    value['coverage']['notes'].append(f"{spec['version']}绑定来源局部操作；未补造人员、装备、阵位或战果数字。"); hi.validate_definition(value); return value
def main():
    path=ROOT/'data/historical_objective_bindings.json'; bindings=json.loads(path.read_text(encoding='utf-8'))
    for spec in SPECS:
        value=build(spec); out=ROOT/'data/historical_initial'/spec['profile']/(spec['version']+'.json'); ser=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
        if out.exists() and out.read_text(encoding='utf-8')!=ser: raise SystemExit(f"已发布版本内容不一致：{out.relative_to(ROOT)}")
        if not out.exists(): out.write_text(ser,encoding='utf-8')
        profile=bindings['profiles'][spec['profile']]; binding=copy.deepcopy(profile['1.0.0']); binding['initial_definition_hash']=hi.digest(value)
        if profile.get(spec['version']) not in (None,binding): raise SystemExit(f"拒绝覆盖已有绑定：{spec['profile']}/{spec['version']}")
        profile[spec['version']]=binding
        print(json.dumps({'profile':spec['profile'],'version':spec['version'],'hash':hi.digest(value)},ensure_ascii=False))
    path.write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__': main()
