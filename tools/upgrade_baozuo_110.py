"""Bind the sourced Baozuo encirclement-and-relief window."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "红军长征-包座战役-1935.08.29至1935.09.01"
PROFILE = "LM07-baozuo"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "baozuo_core")
    evidence = [
        {"source_id": "BZ_PLA2025", "locator": "作战部署、攻点与援军过程"},
        {"source_id": "BZ_PEOPLE2016", "locator": "29日晚至9月1日的包座作战叙述"},
    ]
    phase["operations"] = [{
        "id": "LM07-BAOZUO-encircle-relief-0829-0901",
        "kind": "combat",
        "date": {"label": "1935-08-29 18时至1935-09-01 04时", "precision": "period"},
        "unit_ids": [
            "lm.red.regiment263",
            "lm.red.regiment264",
            "lm.blue.dajie_garrison",
            "lm.blue.qiuji_garrison",
            "lm.blue.regiment289",
        ],
        "unit_scopes": {
            "lm.red.regiment263": {
                "extent": "elements",
                "scope": "来源确认红30军第263团参加包座方向攻点与打援；未核本窗口现员和精确阵位。",
                "evidence": copy.deepcopy(evidence),
            },
            "lm.red.regiment264": {
                "extent": "elements",
                "scope": "来源确认红30军第264团攻击大戒寺外围据点；不把红30军其他团自动并入。",
                "evidence": copy.deepcopy(evidence),
            },
            "lm.blue.dajie_garrison": {
                "extent": "elements",
                "scope": "仅登记大戒寺守备部；番号与现员未核，保持未知事实。",
                "evidence": copy.deepcopy(evidence),
            },
            "lm.blue.qiuji_garrison": {
                "extent": "elements",
                "scope": "仅登记求吉寺守备部；与大戒寺守备分开记账。",
                "evidence": copy.deepcopy(evidence),
            },
            "lm.blue.regiment289": {
                "extent": "elements",
                "scope": "来源确认第49师第289团作为援军方向参战；不把第49师全师或其他援军预置到包座据点。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "包座—大戒寺—求吉寺方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "红军第263、264团对包座方向守备实施攻点并组织打援，"
            "第49师第289团作为援军方向记录；本窗口不强制攻克、投降或战果数字。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定包座攻点—打援局部窗口；未纳入红军其他团、李铁军旅后续增援、"
            "全部第49师序列、现员装备或异文战果。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将包座1935年8月29日至9月1日攻点—打援窗口绑定到来源操作；其他团、后续增援和异文战果保持独立。"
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
        raise SystemExit("拒绝覆盖已有的包座战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
