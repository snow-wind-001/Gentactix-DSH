"""Bind the sourced White Tiger direction opening for the Summer 1953 campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗美援朝-夏季反击战役含金城战役-1953.05.13至1953.07.27"
PROFILE = "KW09-summer1953"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "white_tiger_july13")
    evidence = [{"source_id": "KW9_CN", "locator": "609团2营与607团侦察班配合白虎团方向穿插"}]
    ids = [
        "kw.cn.regiment609.battalion2",
        "kw.cn.regiment607.recon_squad",
        "kw.rok.capital.regiment1",
    ]
    phase["operations"] = [{
        "id": "KW09-WHITE-TIGER-penetration-Jul13-2100",
        "kind": "combat",
        "date": {"label": "1953-07-13 21时至1953-07-14 01时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "kw.cn.regiment609.battalion2": {
                "extent": "elements",
                "scope": "来源确认第609团第2营参加白虎团方向穿插；不把第609团或第68军全建制计入。",
                "evidence": copy.deepcopy(evidence),
            },
            "kw.cn.regiment607.recon_squad": {
                "extent": "elements",
                "scope": "来源确认第607团侦察班参加穿插；不把第607团主力或潜入识别效果预设为必然结果。",
                "evidence": copy.deepcopy(evidence),
            },
            "kw.rok.capital.regiment1": {
                "extent": "elements",
                "scope": "仅登记白虎团方向当面韩国第1团；不把首都师全师或指挥中断固定为开局事实。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "金城以西白虎团方向突出部", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "7月13日21时后，第609团第2营与第607团侦察班向白虎团方向实施穿插，"
            "韩国首都师第1团作为当面部队登记；本事件只提供可计算接触窗口，不预设潜入、识别或指挥瘫痪结果。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定金城战役白虎团方向局部窗口；未纳入完整炮火准备、身份识别、"
            "指挥所失能传播、全线突破、停战期限、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将白虎团方向7月13日21—14日01时穿插窗口绑定到来源操作；潜入识别、指挥中断和全线突破仍未纳入。"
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
        raise SystemExit("拒绝覆盖已有的夏季反击战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
