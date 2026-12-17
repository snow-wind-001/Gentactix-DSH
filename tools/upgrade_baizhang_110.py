"""Bind the sourced Baizhang contest window."""
import copy, json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from gentactix import historical_initial as hi
BATTLE="红军长征-百丈关战役-1935.11"; PROFILE="LM11-baizhang"; SOURCE_VERSION="1.0.0"; VERSION="1.1.0"; OUT=ROOT/"data/historical_initial"/PROFILE/f"{VERSION}.json"
def build():
    value=copy.deepcopy(hi.definition(BATTLE,SOURCE_VERSION)); value["version"]=VERSION; phase=next(p for p in value["phases"] if p["id"]=="baizhang_contest"); evidence=[{"source_id":"LOCAL","locator":"11月中下旬参战师与川军部队"}]
    ids=["bz.red.div25","bz.red.div10","bz.red.div88","bz.red.div89","bz.red.div90","bz.red.div93","bz.blue.li","bz.blue.guo","bz.blue.fan"]
    phase["operations"]=[{"id":"LM11-BAIZHANG-contest-1119-1121","kind":"combat","date":{"label":"1935-11-19至1935-11-21","precision":"range"},"unit_ids":ids,"unit_scopes":{i:{"extent":"elements","scope":"来源确认该建制参加百丈地区争夺；未核本窗口现员、装备、阵地和具体日期异文。","evidence":copy.deepcopy(evidence)} for i in ids},"places":[{"name":"百丈关及外围","position":None,"evidence":copy.deepcopy(evidence)}],"description":"红四方面军参战师与川军参战部在百丈地区进行争夺并转入防御；日期采用来源分期窗口，不强制某一方达成历史结局。","evidence":evidence,"limitations":"仅绑定百丈地区局部争夺窗口；未纳入全南下阶段、后续撤退、现员装备或战损。"}]
    value["coverage"]["notes"].append("1.1.0将百丈地区1935年11月19—21日争夺窗口绑定到来源操作；日期异文与全南下阶段保持独立。"); hi.validate_definition(value); return value
def main():
    value=build(); serialized=json.dumps(value,ensure_ascii=False,indent=2)+"\n"
    if OUT.exists() and OUT.read_text(encoding="utf-8")!=serialized: raise SystemExit(f"已发布版本内容不一致：{OUT.relative_to(ROOT)}")
    if not OUT.exists(): OUT.write_text(serialized,encoding="utf-8")
    path=ROOT/"data/historical_objective_bindings.json"; bindings=json.loads(path.read_text(encoding="utf-8")); profile=bindings["profiles"][PROFILE]; binding=copy.deepcopy(profile[SOURCE_VERSION]); binding["initial_definition_hash"]=hi.digest(value)
    if profile.get(VERSION) not in (None,binding): raise SystemExit("拒绝覆盖已有的百丈关战役1.1.0目标绑定")
    profile[VERSION]=binding; path.write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"); print(json.dumps({"path":str(OUT),"version":VERSION,"definition_hash":hi.digest(value)},ensure_ascii=False))
if __name__=="__main__": main()
