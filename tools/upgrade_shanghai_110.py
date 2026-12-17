"""Bind the sourced Shanghai opening contact window."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-淞沪会战-1937.08.13至1937.11.12"
PROFILE = "AJ01-shanghai"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "city_aug13")
    evidence = [{"source_id": "SH_ARCHIVE", "locator": "专题开端：第9集团军87、88师与驻沪海军陆战队交战"}]
    ids = ["ww2.cn.division87", "ww2.cn.division88", "ww2.jp.shanghai_marines"]
    phase["operations"] = [{
        "id": "AJ01-SHANGHAI-city-opening-Aug13-1600",
        "kind": "combat",
        "date": {"label": "1937-08-13 16时至22时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.division87": {
                "extent": "elements",
                "scope": "来源确认第87师参加8月13日上海市区开局接战；未核现员、装备和精确街区部署。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.cn.division88": {
                "extent": "elements",
                "scope": "来源确认第88师参加8月13日上海市区开局接战；不把后续增援和撤退提前加入。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.shanghai_marines": {
                "extent": "elements",
                "scope": "来源确认驻沪海军陆战队为当面日方单位；后续第3、第11师团登陆保持后续状态。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "上海市区及闸北方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "1937年8月13日下午，第87师、第88师与驻沪海军陆战队在上海市区及闸北方向发生开局接战；"
            "本窗口只绑定首日地面接触，不提前生成金山卫登陆、淞沪增援或全会战撤退。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定淞沪会战开局局部窗口；未纳入海空军、租界约束、后续登陆、"
            "城市街区精确部署、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将淞沪1937年8月13日16—22时开局地面接战绑定到来源操作；后续登陆和全会战阶段保持独立。"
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
        raise SystemExit("拒绝覆盖已有的淞沪会战1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
