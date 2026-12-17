"""Bind the sourced Koyangdae west-hill opening for the 1952 counterattack."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗美援朝-秋季战术反击作战-1952.09.18至1952.10.31"
PROFILE = "KW07-counter1952"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "koyangdae_sep18")
    evidence = [{"source_id": "KW7_CN", "locator": "18时20分接近、20时05分转强攻，20日开始反扑"}]
    ids = ["kw.cn.regiment348.battalion2", "kw.us.division3.koyangdae_garrison"]
    phase["operations"] = [{
        "id": "KW07-KOYANGDAE-assault-Sep18-2005",
        "kind": "combat",
        "date": {"label": "1952-09-18 20时05分至23时55分", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "kw.cn.regiment348.battalion2": {
                "extent": "elements",
                "scope": "来源确认第348团第2营于20时05分转入强攻；未核本阶段现员、装备、炮兵实际投入和后续接防。",
                "evidence": copy.deepcopy(evidence),
            },
            "kw.us.division3.koyangdae_garrison": {
                "extent": "elements",
                "scope": "仅登记高阳垈西山当面守备分队，下级番号未载；不把美第3师全师或20日反扑提前加入。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "高阳垈西山", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "志愿军第348团第2营于18时20分接近，20时05分转入强攻高阳垈西山；"
            "美第3师当面守备分队承担防御。窗口截止23时55分，不提前生成20日反扑或后续接防。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定9月18日首夜局部攻防；未把20—24日反扑、炮兵实际支援、下级番号、"
            "现员装备、战损或全战术反击作战写入运行账。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将高阳垈西山9月18日20:05—23:55首夜攻防绑定到来源操作；20日反扑和后续接防仍未纳入。"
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
        raise SystemExit("拒绝覆盖已有的秋季战术反击作战1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
