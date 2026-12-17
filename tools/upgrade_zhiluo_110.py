"""Bind the sourced first-attack window of Zhiluo Town."""
import copy, json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from gentactix import historical_initial as hi
BATTLE="红军长征-直罗镇战役-1935.11.20至1935.11.24"; PROFILE="LM14-zhiluo"; SOURCE_VERSION="1.0.0"; VERSION="1.1.0"; OUT=ROOT/"data/historical_initial"/PROFILE/f"{VERSION}.json"
def build():
    value=copy.deepcopy(hi.definition(BATTLE,SOURCE_VERSION)); value["version"]=VERSION; phase=next(p for p in value["phases"] if p["id"]=="first_attack"); evidence=[{"source_id":"LM14_CAC","locator":"第109师进入直罗镇后，21日拂晓两军团分向进攻至14时的叙述"}]
    ids=["lm.red.corps1","lm.red.corps15","lm.ne.army57","lm.ne.division109"]
    phase["operations"]=[{"id":"LM14-ZHILUO-first-attack-1121","kind":"combat","date":{"label":"1935-11-21 06时至14时","precision":"period"},"unit_ids":ids,"unit_scopes":{
        "lm.red.corps1":{"extent":"elements","scope":"来源确认红1军团在首轮围攻中承担方向任务；未核本窗口现员、装备和精确阵位。","evidence":copy.deepcopy(evidence)},
        "lm.red.corps15":{"extent":"elements","scope":"来源确认红15军团在首轮围攻中承担方向任务；未核本窗口现员、装备和精确阵位。","evidence":copy.deepcopy(evidence)},
        "lm.ne.army57":{"extent":"reference","scope":"仅登记东北军第57军上级关系，不把其全部师级单位同时部署。","evidence":copy.deepcopy(evidence)},
        "lm.ne.division109":{"extent":"elements","scope":"来源确认第109师进入直罗镇并成为首轮围攻对象；未核现员和阵地。","evidence":copy.deepcopy(evidence)},
    },"places":[{"name":"陕西富县直罗镇","position":None,"evidence":copy.deepcopy(evidence)}],"description":"红1、红15军团在第109师进入直罗镇后于拂晓至14时实施首轮围攻，第57军作为上级关系记录；后续第106、111、117师阻援保持独立。","evidence":evidence,"limitations":"仅绑定21日首轮围攻窗口；未纳入后续援军、围残部、23—24日过程、现员装备或战损。"}]
    value["coverage"]["notes"].append("1.1.0将直罗镇1935年11月21日首轮围攻窗口绑定到来源操作；后续援军与阻援保持独立。"); hi.validate_definition(value); return value
def main():
    value=build(); serialized=json.dumps(value,ensure_ascii=False,indent=2)+"\n"
    if OUT.exists() and OUT.read_text(encoding="utf-8")!=serialized: raise SystemExit(f"已发布版本内容不一致：{OUT.relative_to(ROOT)}")
    if not OUT.exists(): OUT.write_text(serialized,encoding="utf-8")
    path=ROOT/"data/historical_objective_bindings.json"; bindings=json.loads(path.read_text(encoding="utf-8")); profile=bindings["profiles"][PROFILE]; binding=copy.deepcopy(profile[SOURCE_VERSION]); binding["initial_definition_hash"]=hi.digest(value)
    if profile.get(VERSION) not in (None,binding): raise SystemExit("拒绝覆盖已有的直罗镇战役1.1.0目标绑定")
    profile[VERSION]=binding; path.write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"); print(json.dumps({"path":str(OUT),"version":VERSION,"definition_hash":hi.digest(value)},ensure_ascii=False))
if __name__=="__main__": main()
