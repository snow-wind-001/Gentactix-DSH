"""Bind the sourced Kunlun Pass opening counterattack window."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-桂南会战与昆仑关攻坚-1939.11至1940.01"
PROFILE = "AJ11-kunlun"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "kunlun_dec18")
    evidence = [{"source_id": "KL_ARCHIVE", "locator": "18日第5军反攻；目录中荣誉1师17至26日经过要图"}]
    ids = ["ww2.cn.honor_division1", "ww2.jp.kunlun_garrison"]
    phase["operations"] = [{
        "id": "AJ11-KUNLUN-counterattack-Dec18-0600",
        "kind": "combat",
        "date": {"label": "1939-12-18 06时至14时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.honor_division1": {
                "extent": "elements",
                "scope": "来源确认荣誉第1师参加12月18日昆仑关方向反攻；不把第5军全军和后续第159师提前加入。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.kunlun_garrison": {
                "extent": "elements",
                "scope": "来源确认昆仑关当面日军守备部队参加防御；下级番号未核，不把第5师团指挥系统重复计入。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "昆仑关方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "1939年12月18日早间第5军荣誉第1师向昆仑关方向反攻，日军守备部队防御；"
            "本窗口只绑定局部地面攻坚，不提前生成后续多日攻坚、第159师或全昆仑关战役结果。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定昆仑关12月18日局部窗口；未纳入炮兵、装甲、航空、"
            "第5军其他部队、后续攻坚、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将昆仑关1939年12月18日06—14时局部攻防绑定到来源操作；第5师团指挥系统和后续攻坚保持参考。"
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
        raise SystemExit("拒绝覆盖已有的昆仑关战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
