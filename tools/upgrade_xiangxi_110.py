"""Bind the sourced Dongkou late-April defensive and air-support window."""
import copy, json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from gentactix import historical_initial as hi
BATTLE="抗日战争-湘西会战-1945.04.09至1945.06.07"; PROFILE="AJ18-xiangxi"; SOURCE_VERSION="1.0.0"; VERSION="1.1.0"; OUT=ROOT/"data/historical_initial"/PROFILE/f"{VERSION}.json"
def build():
    value=copy.deepcopy(hi.definition(BATTLE,SOURCE_VERSION)); value["version"]=VERSION; phase=next(p for p in value["phases"] if p["id"]=="dongkou_late_april"); evidence=[{"source_id":"XX_GROUND","locator":"4月21日高沙市和山门镇，第57师抵抗；25日第116师团主力进攻"},{"source_id":"XX_AIR","locator":"第五大队配合第四方面军；4月下旬洞口至雪峰山区域地面攻击"}]
    ids=["ww2.cn.division57","ww2.cacw.group5","ww2.jp.division116"]
    phase["operations"]=[{"id":"AJ18-XIANGXI-dongkou-defense-0425","kind":"combat","date":{"label":"1945-04-25 06时至18时","precision":"period"},"unit_ids":ids,"unit_scopes":{
        "ww2.cn.division57":{"extent":"elements","scope":"来源确认第57师在洞口方向承担地面防御；未核本窗口现员、装备和阵地。","evidence":[evidence[0]]},
        "ww2.cacw.group5":{"extent":"reference","scope":"来源仅支持第五大队4月下旬区域航空支援身份，不主张25日具体架次、任务或库存。","evidence":[evidence[1]]},
        "ww2.jp.division116":{"extent":"elements","scope":"来源确认第116师团主力于洞口方向进攻；未核本窗口投入部和现员。","evidence":[evidence[0]]},
    },"places":[{"name":"洞口方向","position":None,"evidence":copy.deepcopy(evidence)}],"description":"第57师在洞口方向实施山地防御，中美空军混合联队第五大队保留为区域航空支援参考，第116师团当地投入部作为对手记录。","evidence":evidence,"limitations":"仅绑定4月25日洞口方向窗口；未纳入全部雪峰山战线、芷江机场、空中架次、现员装备或战损。"}]
    value["coverage"]["notes"].append("1.1.0将洞口方向1945年4月25日地面防御与航空支援窗口绑定到来源操作；航空第五大队保留参考范围。"); hi.validate_definition(value); return value
def main():
    value=build(); serialized=json.dumps(value,ensure_ascii=False,indent=2)+"\n"
    if OUT.exists() and OUT.read_text(encoding="utf-8")!=serialized: raise SystemExit(f"已发布版本内容不一致：{OUT.relative_to(ROOT)}")
    if not OUT.exists(): OUT.write_text(serialized,encoding="utf-8")
    path=ROOT/"data/historical_objective_bindings.json"; bindings=json.loads(path.read_text(encoding="utf-8")); profile=bindings["profiles"][PROFILE]; binding=copy.deepcopy(profile[SOURCE_VERSION]); binding["initial_definition_hash"]=hi.digest(value)
    if profile.get(VERSION) not in (None,binding): raise SystemExit("拒绝覆盖已有的湘西会战1.1.0目标绑定")
    profile[VERSION]=binding; path.write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"); print(json.dumps({"path":str(OUT),"version":VERSION,"definition_hash":hi.digest(value)},ensure_ascii=False))
if __name__=="__main__": main()
