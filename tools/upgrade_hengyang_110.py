"""Bind the sourced Zhangjiashan opening defense window."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-衡阳保卫战-1944.06至1944.08.08"
PROFILE = "AJ13-hengyang"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "zhangjiashan_june28")
    evidence = [{"source_id": "HY_LOCAL", "locator": "张家山：6月28日至7月14日预备10师30团防御"}]
    ids = ["ww2.cn.regiment30", "ww2.jp.zhangjiashan_attack"]
    phase["operations"] = [{
        "id": "AJ13-HENGYANG-ZHANGJIASHAN-Jun28-0600",
        "kind": "combat",
        "date": {"label": "1944-06-28 06时至14时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.regiment30": {
                "extent": "elements",
                "scope": "来源确认预备第10师第30团在张家山方向防御；不把第10师指挥部或全衡阳守军并入。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.zhangjiashan_attack": {
                "extent": "elements",
                "scope": "来源确认日军张家山攻击部队参加局部攻防；下级番号未核，不把日军师团全建制物化。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "张家山方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "1944年6月28日早间预备第10师第30团在张家山方向防御，日军攻击部队发起局部进攻；"
            "本窗口只绑定局部地面接战，不提前生成衡阳长期守城、援军或8月撤退。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定衡阳保卫战张家山开局局部窗口；未纳入炮兵、航空、"
            "衡阳城防全体系、援军、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将张家山1944年6月28日06—14时局部攻防绑定到来源操作；衡阳长期守城和后续援军保持独立。"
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
        raise SystemExit("拒绝覆盖已有的衡阳保卫战1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
