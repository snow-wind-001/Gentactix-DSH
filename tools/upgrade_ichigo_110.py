"""Bind the sourced Hengyang campaign opening window."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-豫湘桂战役总览-1944.04至1944.12"
PROFILE = "AJ12-ichigo"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "hengyang_june28")
    evidence = [{"source_id": "HY_ARCHIVE", "locator": "衡阳阶段第10军与68、116师团；非全一号作战编制"}]
    ids = ["ww2.cn.corps10", "ww2.jp.division68", "ww2.jp.division116"]
    phase["operations"] = [{
        "id": "AJ12-HENGYANG-opening-Jun28-0600",
        "kind": "combat",
        "date": {"label": "1944-06-28 06时至14时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.corps10": {
                "extent": "elements",
                "scope": "来源确认第10军在衡阳阶段承担防御；不把全豫湘桂战役中其他部队和城市守备平均分配。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.division68": {
                "extent": "elements",
                "scope": "来源确认日军第68师团参加衡阳方向作战；未核现员、装备和精确攻击部署。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.division116": {
                "extent": "elements",
                "scope": "来源确认日军第116师团参加衡阳方向作战；不把其他一号作战部队提前加入。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "衡阳方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "1944年6月28日衡阳方向第10军与日军第68、116师团发生局部地面接战；"
            "本窗口表达战役级方向关系，不替代张家山阵地窗口或衡阳长期守城过程。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定豫湘桂战役总览中的衡阳方向局部窗口；未纳入张家山具体阵地、"
            "炮兵航空、援军、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将衡阳方向1944年6月28日06—14时参战关系绑定到来源操作；张家山阵地和长期守城保持独立档案。"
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
        raise SystemExit("拒绝覆盖已有的豫湘桂战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
