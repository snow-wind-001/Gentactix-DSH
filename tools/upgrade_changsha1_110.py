"""Bind the sourced Xinqiang River opening window for the First Changsha Campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-第一次长沙会战-1939.09.14至1939.10"
PROFILE = "AJ08-changsha1"
SOURCE_VERSION = "1.1.0"
VERSION = "1.2.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "xinqiang_sep18")
    evidence = [{"source_id": "CS_STUDY", "locator": "第一次会战段：18日6、13师团进攻52军2、195师"}]
    ids = ["ww2.cn.division2", "ww2.cn.division195", "ww2.jp.division6"]
    phase["operations"] = [{
        "id": "AJ08-CHANGSHA1-XINQIANG-Sep18-0600",
        "kind": "combat",
        "date": {"label": "1939-09-18 06时至14时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "ww2.cn.division2": {
                "extent": "elements",
                "scope": "来源确认第52军第2师在新墙河方向承担当面防御；未核现员、装备和河道阵地。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.cn.division195": {
                "extent": "elements",
                "scope": "来源确认第195师在新墙河方向承担当面防御；不把第52军全军或后续援军并入。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.division6": {
                "extent": "elements",
                "scope": "来源确认日军第6师团于18日向新墙河方向进攻；第13师团和后续师团保持场外或后续状态。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "新墙河方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "1939年9月18日早间日军第6师团向新墙河方向进攻，第52军第2师和第195师防御；"
            "本窗口只绑定局部地面接战，不提前生成第13师团、后续反攻或全会战撤退。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定第一次长沙会战新墙河局部窗口；未纳入空军、炮兵、其他师团、"
            "河道工事、现员装备或战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.2.0将新墙河1939年9月18日06—14时局部地面攻防绑定到来源操作；第13师团和后续会战阶段保持独立。"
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
        raise SystemExit("拒绝覆盖已有的第一次长沙会战1.2.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
