"""Bind the sourced Cheqiao opening assault in the campaign profile."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-车桥战役-1944.03.05至1944.03.06"
PROFILE = "AJ17-cheqiao"
SOURCE_VERSION = "1.3.0"
VERSION = "1.4.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "cheqiao_mar5")
    evidence = [{"source_id": "CQ_HISTORY", "locator": "主攻7团与师炮兵大队；西北打援和南侧警戒分工另列"}]
    phase["operations"] = [{
        "id": "AJ17-CHEQIAO-opening-assault-0305",
        "kind": "combat",
        "date": {"label": "1944-03-05 01时50分至06时", "precision": "period"},
        "unit_ids": [
            "ww2.cn.new4_regiment7",
            "ww2.cn.new4_artillery_battalion",
            "ww2.jp.cheqiao_garrison",
            "ww2.puppet.cheqiao_garrison",
        ],
        "unit_scopes": {
            "ww2.cn.new4_regiment7": {
                "extent": "elements",
                "scope": "来源确认第7团承担车桥据点主攻；未核本窗口现员、装备和街区阵位。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.cn.new4_artillery_battalion": {
                "extent": "elements",
                "scope": "来源确认第1师炮兵大队提供支援；不推定炮种、炮数、弹药或逐时射击量。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.cheqiao_garrison": {
                "extent": "elements",
                "scope": "仅登记车桥日军守备部；番号未核，保持未知事实。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.puppet.cheqiao_garrison": {
                "extent": "elements",
                "scope": "仅登记车桥伪军守备部；与日军守备分开记账。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "江苏淮安车桥据点", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "新四军第7团在炮兵支援下于3月5日凌晨对车桥据点实施主攻，"
            "日军与伪军守备分别记录；西北打援、南侧警戒和后续援军保持独立。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定3月5日车桥据点初攻窗口；未纳入芦家滩打援、地方警戒、淮安方向援军、"
            "3月6日晨撤逃、3月13日扩展战果、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.4.0将1944年3月5日车桥据点初攻绑定到来源操作；打援、援军和3月13日扩展战果保持独立。"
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
        raise SystemExit("拒绝覆盖已有的车桥战役1.4.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
