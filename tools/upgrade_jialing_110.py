"""Bind the sourced Tazishan crossing window in the Jialing campaign."""
import copy, json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from gentactix import historical_initial as hi
BATTLE="红军长征-嘉陵江战役-1935.03.28至1935.04.21"; PROFILE="LM10-jialing"; SOURCE_VERSION="1.0.0"; VERSION="1.1.0"
OUT=ROOT/"data/historical_initial"/PROFILE/f"{VERSION}.json"
def build():
    value=copy.deepcopy(hi.definition(BATTLE,SOURCE_VERSION)); value["version"]=VERSION
    phase=next(p for p in value["phases"] if p["id"]=="tazishan_opening")
    evidence=[{"source_id":"JL_PEOPLE2025","locator":"第三、四节：三路突破、后续梯队与剑门关部队"}]
    ids=["jl.red.reg263","jl.red.artillery","jl.blue.bn40_2"]
    phase["operations"]=[{"id":"LM10-JIALING-tazishan-crossing-0328","kind":"combat","date":{"label":"1935-03-28 18时至1935-03-29 04时","precision":"period"},"unit_ids":ids,"unit_scopes":{
        "jl.red.reg263":{"extent":"elements","scope":"来源确认红30军第263团承担塔子山先遣渡江方向任务；未核现员、装备和精确渡点。","evidence":copy.deepcopy(evidence)},
        "jl.red.artillery":{"extent":"elements","scope":"来源确认塔子山炮兵支援部参与掩护；炮种、炮数和弹药保持未知。","evidence":copy.deepcopy(evidence)},
        "jl.blue.bn40_2":{"extent":"elements","scope":"来源确认川军第20旅第40团第2营承担江岸守备；未核现员和工事。","evidence":copy.deepcopy(evidence)},
    },"places":[{"name":"塔子山嘉陵江渡江方向","position":None,"evidence":copy.deepcopy(evidence)}],"description":"红30军第263团在炮兵支援下实施塔子山先遣渡江，川军第40团第2营作为江岸守备记录；后续梯队与其他渡口保持独立。","evidence":evidence,"limitations":"仅绑定塔子山先遣渡江窗口；未纳入鸳溪口、涧溪口、剑门关、后续梯队、现员装备或战损。"}]
    value["coverage"]["notes"].append("1.1.0将塔子山先遣渡江局部窗口绑定到来源操作；后续梯队与其他渡口保持独立。"); hi.validate_definition(value); return value
def main():
    value=build(); serialized=json.dumps(value,ensure_ascii=False,indent=2)+"\n"
    if OUT.exists() and OUT.read_text(encoding="utf-8")!=serialized: raise SystemExit(f"已发布版本内容不一致：{OUT.relative_to(ROOT)}")
    if not OUT.exists(): OUT.write_text(serialized,encoding="utf-8")
    path=ROOT/"data/historical_objective_bindings.json"; bindings=json.loads(path.read_text(encoding="utf-8")); profile=bindings["profiles"][PROFILE]; binding=copy.deepcopy(profile[SOURCE_VERSION]); binding["initial_definition_hash"]=hi.digest(value)
    if profile.get(VERSION) not in (None,binding): raise SystemExit("拒绝覆盖已有的嘉陵江战役1.1.0目标绑定")
    profile[VERSION]=binding; path.write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"); print(json.dumps({"path":str(OUT),"version":VERSION,"definition_hash":hi.digest(value)},ensure_ascii=False))
if __name__=="__main__": main()
