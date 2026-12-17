"""Bind the sourced Triangle Hill first-day window for the Sangganling campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗美援朝-上甘岭战役-1952.10.14至1952.11.25"
PROFILE = "KW08-sangganling"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "triangle_oct14")
    evidence = [
        {"source_id": "KW8_US", "locator": "Operation SHOWDOWN，pp.311–314首日部署"},
        {"source_id": "KW8_CN", "locator": "597.9高地首日攻防与坑道防御"},
    ]
    ids = [
        "kw.cn.regiment135.triangle_elements",
        "kw.us.regiment31.battalion1",
        "kw.us.regiment31.battalion3",
    ]
    phase["operations"] = [{
        "id": "KW08-TRIANGLE-first-day-Oct14-0500",
        "kind": "combat",
        "date": {"label": "1952-10-14 05时至23时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "kw.cn.regiment135.triangle_elements": {
                "extent": "elements",
                "scope": "来源确认第135团597.9高地方向部队承担防御；不把537.7高地北山或后续换防混入。",
                "evidence": [{"source_id": "KW8_CN", "locator": "597.9高地首日防御"}],
            },
            "kw.us.regiment31.battalion1": {
                "extent": "elements",
                "scope": "来源确认第31团第1营参加10月14日Triangle Hill攻击；不预设攻占结果。",
                "evidence": [{"source_id": "KW8_US", "locator": "SHOWDOWN，31团第1营首日攻击"}],
            },
            "kw.us.regiment31.battalion3": {
                "extent": "elements",
                "scope": "来源确认第31团第3营参加10月14日Triangle Hill攻击；不把第2营或后续增援提前加入。",
                "evidence": [{"source_id": "KW8_US", "locator": "SHOWDOWN，31团第3营首日攻击"}],
            },
        },
        "places": [{"name": "597.9高地（Triangle Hill）", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "美第31团第1、3营于10月14日在Triangle Hill方向发起攻击，"
            "志愿军第135团相关部队进行防御反击；本窗口只描述地表首日过程，不把坑道摧毁或后续换防写成既定结果。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定597.9高地首日局部窗口；未纳入537.7高地北山、坑道双层控制、"
            "10月15日以后换防、完整炮火航空密度、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将597.9高地10月14日05—23时首日攻防绑定到来源操作；坑道、537.7高地和后续换防仍未纳入。"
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
        raise SystemExit("拒绝覆盖已有的上甘岭战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
