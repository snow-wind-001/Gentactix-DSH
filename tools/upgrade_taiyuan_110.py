"""Bind the sourced Xinkou local attack window for the Taiyuan campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-太原会战-1937.09至1937.11"
PROFILE = "AJ02-taiyuan"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "xinkou_oct13")
    evidence = [{"source_id": "TY_ARCHIVE", "locator": "第5师团向忻口进攻与10月17日朱彭电目录"}]
    ids = ["ww2.cn.division54", "ww2.cn.independent_brigade5", "ww2.jp.division5"]
    phase["operations"] = [{
        "id": "AJ02-XINKOU-local-attack-Oct13-0600",
        "kind": "combat",
        "date": {"label": "1937-10-13 06时至14时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.division54": {
                "extent": "elements",
                "scope": "来源确认第54师参加忻口方向局部防御；未核本阶段现员、装备和精确阵地。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.cn.independent_brigade5": {
                "extent": "elements",
                "scope": "来源确认独立第5旅参加忻口方向局部防御；不把第9军全军或769团外围行动混入。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.division5": {
                "extent": "elements",
                "scope": "来源确认日军第5师团在忻口方向进攻；未把其他师团或航空兵提前加入。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "忻口方向局部阵地", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "10月13日早间日军第5师团在忻口方向进攻，第54师与独立第5旅承担当面防御；"
            "本窗口只绑定局部地面接战，不把太原会战后续突破、雁门关袭扰或阳明堡航空行动提前生成。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定忻口方向局部窗口；未纳入第9军全部建制、八路军外围袭扰、航空、"
            "炮兵、后续撤退、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将忻口1937年10月13日06—14时局部地面攻防绑定到来源操作；外围袭扰和后续会战阶段保持独立。"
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
        raise SystemExit("拒绝覆盖已有的太原会战1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
