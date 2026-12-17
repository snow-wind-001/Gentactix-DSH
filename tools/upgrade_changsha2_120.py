"""Bind the sourced Dayun opening window for the Second Changsha Campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-第二次长沙会战-1941.09.07至1941.10.09"
PROFILE = "AJ09-changsha2"
SOURCE_VERSION = "1.1.0"
VERSION = "1.2.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "dayun_sep7")
    evidence = [{"source_id": "DAYUN_PUBLISHER", "locator": "大云山序战段：9月7日第6师团进攻，欧震第4军防御；不是第40军"}]
    ids = ["ww2.cn.corps4.dayun", "ww2.jp.division6"]
    phase["operations"] = [{
        "id": "AJ09-CHANGSHA2-DAYUN-Sep07-0600",
        "kind": "combat",
        "date": {"label": "1941-09-07 06时至14时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.corps4.dayun": {
                "extent": "elements",
                "scope": "来源确认欧震第4军大云山方向部在9月7日防御；不把第40军或全第4军建制静默扩展到本地。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.division6": {
                "extent": "elements",
                "scope": "来源确认日军第6师团在大云山方向进攻；后续长沙会战部队保持独立。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "大云山方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "1941年9月7日早间日军第6师团向大云山方向进攻，欧震第4军方向部防御；"
            "本窗口只绑定序战局部地面接战，不提前生成长沙外围后续阶段。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定第二次长沙会战大云山序战局部窗口；未纳入航空、炮兵、"
            "第40军、全战区增援、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.2.0将大云山1941年9月7日06—14时局部地面攻防绑定到来源操作；第40军与后续长沙阶段保持独立。"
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
        raise SystemExit("拒绝覆盖已有的第二次长沙会战1.2.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
