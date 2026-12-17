"""Bind the sourced Zhangjiakou opening/receiving window."""
import copy, json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from gentactix import historical_initial as hi
BATTLE="抗日战争-全面反攻与受降总览-1945.08至1945.09"; PROFILE="AJ20-reception"; SOURCE_VERSION="1.0.0"; VERSION="1.1.0"; OUT=ROOT/"data/historical_initial"/PROFILE/f"{VERSION}.json"
def build():
    value=copy.deepcopy(hi.definition(BATTLE,SOURCE_VERSION)); value["version"]=VERSION; phase=next(p for p in value["phases"] if p["id"]=="zhangjiakou_aug20"); evidence=[{"source_id":"ZJK_REVIEW","locator":"20至23日对拒降部队攻坚；平北10、40团进军"}]
    ids=["ww2.cn.pingbei_regiment10","ww2.cn.pingbei_regiment40","ww2.jp.zhangjiakou_garrison","ww2.puppet.zhangjiakou_garrison"]
    phase["operations"]=[{"id":"AJ20-RECEPTION-zhangjiakou-opening-0820","kind":"combat","date":{"label":"1945-08-20 08时至14时","precision":"period"},"unit_ids":ids,"unit_scopes":{i:{"extent":"elements","scope":"来源确认该单位参与张家口拒降部队攻坚或进军；未核本窗口现员、装备和精确阵位。","evidence":copy.deepcopy(evidence)} for i in ids},"places":[{"name":"张家口方向","position":None,"evidence":copy.deepcopy(evidence)}],"description":"平北第10、40团向张家口方向推进并对拒降部队实施攻坚，日军与伪军守备分开记录；后续23日收复、受降和秩序恢复保持独立。","evidence":evidence,"limitations":"仅绑定8月20日局部攻坚窗口；未纳入新编第6团、23日收复结果、全国受降、缴械登记、现员装备或战损。"}]
    value["coverage"]["notes"].append("1.1.0将张家口1945年8月20日局部攻坚窗口绑定到来源操作；23日收复和受降接收保持后续状态。"); hi.validate_definition(value); return value
def main():
    value=build(); serialized=json.dumps(value,ensure_ascii=False,indent=2)+"\n"
    if OUT.exists() and OUT.read_text(encoding="utf-8")!=serialized: raise SystemExit(f"已发布版本内容不一致：{OUT.relative_to(ROOT)}")
    if not OUT.exists(): OUT.write_text(serialized,encoding="utf-8")
    path=ROOT/"data/historical_objective_bindings.json"; bindings=json.loads(path.read_text(encoding="utf-8")); profile=bindings["profiles"][PROFILE]; binding=copy.deepcopy(profile[SOURCE_VERSION]); binding["initial_definition_hash"]=hi.digest(value)
    if profile.get(VERSION) not in (None,binding): raise SystemExit("拒绝覆盖已有的全面反攻受降1.1.0目标绑定")
    profile[VERSION]=binding; path.write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"); print(json.dumps({"path":str(OUT),"version":VERSION,"definition_hash":hi.digest(value)},ensure_ascii=False))
if __name__=="__main__": main()
