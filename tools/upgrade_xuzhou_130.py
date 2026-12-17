"""Bind the sourced Taierzhuang opening window in the Xuzhou campaign profile."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-徐州会战总览-1938.01至1938.05"
PROFILE = "AJ04-xuzhou"
SOURCE_VERSION = "1.2.0"
VERSION = "1.3.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "taierzhuang_opening")
    evidence = [{"source_id": "TEZ_DAY", "locator": "3月24日至28日第31师与濑谷支队交战叙述"}]
    phase["operations"] = [{
        "id": "AJ04-XUZHOU-taierzhuang-opening-Mar24-28",
        "kind": "combat",
        "date": {"label": "1938-03-24至1938-03-28", "precision": "period"},
        "unit_ids": [
            "ww2.cn.division31",
            "ww2.jp.division10",
            "ww2.jp.seya_detachment",
        ],
        "unit_scopes": {
            "ww2.cn.division31": {
                "extent": "elements",
                "scope": "来源确认第31师承担台儿庄城内前期防御；未核本窗口现员、装备、街巷部署和后续反攻。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.division10": {
                "extent": "reference",
                "scope": "仅记录第10师团与濑谷支队的上级关系，不把师团全部兵力计入本窗口。",
                "evidence": [{"source_id": "TEZ_DAY", "locator": "濑谷支队所属第10师团方向"}],
            },
            "ww2.jp.seya_detachment": {
                "extent": "elements",
                "scope": "来源确认濑谷支队在3月24—28日台儿庄城内及近郊交战；不加入29日后坂本支队侧翼过程。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{
            "name": "台儿庄城内及近郊",
            "position": None,
            "evidence": copy.deepcopy(evidence),
        }],
        "description": (
            "第31师与日军濑谷支队于3月24—28日在台儿庄城内及近郊交战。"
            "本窗口用于徐州会战总览中的城内前期攻防，不提前生成坂本支队南下、外围合围或4月反攻结果。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定台儿庄城内前期局部窗口；未纳入第5师团、坂本支队、外围集团军、"
            "炮兵装甲航空、浮桥道路、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.3.0将台儿庄3月24—28日城内前期攻防绑定到来源操作；第10师团为参考范围，坂本支队与外围合围保持后续状态。"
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
        raise SystemExit("拒绝覆盖已有的徐州会战1.3.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
