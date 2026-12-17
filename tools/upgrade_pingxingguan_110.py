"""Bind the sourced Qiaogou ground ambush window for Pingxingguan."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-平型关伏击战-1937.09.25"
PROFILE = "AJ03-pingxingguan"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "qiaogou")
    evidence = [
        {"source_id": "PXG_DEPLOY", "locator": "685截头、686分割、687断尾、688预备"},
        {"source_id": "PXG_JAPAN", "locator": "两支日军辎重队进入乔沟伏击区"},
    ]
    ids = [
        "ww2.cn.regiment685",
        "ww2.cn.regiment686",
        "ww2.cn.regiment687",
        "ww2.cn.regiment688",
        "ww2.jp.motor_transport6",
        "ww2.jp.regiment21.train",
    ]
    phase["operations"] = [{
        "id": "AJ03-PINGXINGGUAN-QIAOGOU-ground-0925",
        "kind": "combat",
        "date": {"label": "1937-09-25 00时至13时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.regiment685": {
                "extent": "elements",
                "scope": "来源确认685团承担截头任务；未核本阶段现员、装备和精确阵位。",
                "evidence": [{"source_id": "PXG_DEPLOY", "locator": "685团截头"}],
            },
            "ww2.cn.regiment686": {
                "extent": "elements",
                "scope": "来源确认686团承担分割任务；现代遗址坐标只作粗区域参考。",
                "evidence": [{"source_id": "PXG_DEPLOY", "locator": "686团分割与乔沟指挥所"}],
            },
            "ww2.cn.regiment687": {
                "extent": "elements",
                "scope": "来源确认687团承担断尾任务；不把外围阻援部队并入乔沟。",
                "evidence": [{"source_id": "PXG_DEPLOY", "locator": "687团断尾"}],
            },
            "ww2.cn.regiment688": {
                "extent": "elements",
                "scope": "来源确认688团作为预备队；不把预备队用途改写为全程接敌。",
                "evidence": [{"source_id": "PXG_DEPLOY", "locator": "688团预备"}],
            },
            "ww2.jp.motor_transport6": {
                "extent": "elements",
                "scope": "仅登记来源所指日军辎重/自动车队之一；番号和搭载人数存在考证限制。",
                "evidence": [{"source_id": "PXG_JAPAN", "locator": "两支日军辎重队之一"}],
            },
            "ww2.jp.regiment21.train": {
                "extent": "elements",
                "scope": "仅登记步兵第21联队辎重队参考，不把第21联队主力或航空援战提前物化。",
                "evidence": [{"source_id": "PXG_JAPAN", "locator": "步兵第21联队辎重队"}],
            },
        },
        "places": [{"name": "乔沟伏击地域", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "八路军第685、686、687、688团按截头、分割、断尾和预备任务组织乔沟地面伏击，"
            "两支日军辎重队进入伏击地域；计算窗口截止约13时航空介入前，不把日机过程静默越过。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定乔沟航空介入前地面窗口；未纳入外围阻援、日机、全部配属、"
            "现代坐标误差、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将乔沟1937年9月25日航空介入前地面伏击绑定到来源操作；外围阻援和日机保持后续参考。"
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
        raise SystemExit("拒绝覆盖已有的平型关伏击战1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
