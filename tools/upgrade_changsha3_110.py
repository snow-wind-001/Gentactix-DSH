"""Bind the sourced Third Changsha Campaign city-opening window."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-第三次长沙会战-1941.12.24至1942.01.16"
PROFILE = "AJ10-changsha3"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "city_jan1")
    evidence = [{"source_id": "CS_STUDY", "locator": "第三次会战段：1月1日3师团抵长沙南郊与10军守城"}]
    ids = ["ww2.cn.corps10", "ww2.jp.division3"]
    phase["operations"] = [{
        "id": "AJ10-CHANGSHA3-city-opening-Jan01-0600",
        "kind": "combat",
        "date": {"label": "1942-01-01 06时至14时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.corps10": {
                "extent": "elements",
                "scope": "来源确认第10军在长沙南郊承担城市防御；不把第20军、第58军或全战区后续反击并入。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.division3": {
                "extent": "elements",
                "scope": "来源确认日军第3师团于1月1日抵长沙南郊方向进攻；未核现员、装备和精确阵地。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "长沙南郊", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "1942年1月1日早间日军第3师团向长沙南郊推进，第10军承担城市防御；"
            "本窗口只绑定局部地面接战，不提前生成第20军、第58军和外围反击。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定第三次长沙会战城市开局局部窗口；未纳入空军、炮兵、"
            "外围军、后续反攻、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将第三次长沙会战1942年1月1日06—14时城市开局地面攻防绑定到来源操作；外围军和后续反攻保持独立。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    serialized = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if OUT.exists():
        if OUT.read_text(encoding="utf-8") != serialized:
            raise SystemExit(f"已发布版本内容不一致：{OUT.relative_to(ROOT)}")
    else:
        OUT.write_text(serialized, encoding="utf-8")
    path = ROOT / "data/historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"][PROFILE]
    binding = copy.deepcopy(profile[SOURCE_VERSION])
    binding["initial_definition_hash"] = hi.digest(value)
    if profile.get(VERSION) not in (None, binding):
        raise SystemExit("拒绝覆盖已有的第三次长沙会战1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
