"""Bind the sourced Corps 40 breakthrough window for the Third Campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗美援朝-第三次战役-1950.12.31至1951.01.08"
PROFILE = "KW03-third"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "corps40_breakthrough")
    evidence = [{"source_id": "KW3_CN", "locator": "17时发起攻势，第118、119师突破韩第6师"}]
    ids = ["kw.cn.division118", "kw.cn.division119", "kw.rok.division6"]
    phase["operations"] = [{
        "id": "KW03-corps40-breakthrough-Dec31-1700",
        "kind": "combat",
        "date": {"label": "1950-12-31 17时至24时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            uid: {
                "extent": "elements",
                "scope": "来源只确认第118、119师和韩军第6师在除夕晚间突破窗口承担局部接战任务；未核同日现员、装备、精确阵位或后续追击梯队。",
                "evidence": copy.deepcopy(evidence),
            }
            for uid in ids
        },
        "places": [{"name": "议政府以北临津江东段", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": "第40军第118、119师于17时发起攻势，突破韩军第6师方向阵地；此操作不提前生成汉城占领或三七线停止追击。",
        "evidence": copy.deepcopy(evidence),
        "limitations": "仅绑定公开战史中的除夕晚间突破窗口；追击、英军Happy Valley战斗、汉城占领、补给极限和战损仍未标定。",
    }]
    value["coverage"]["notes"].append(
        "1.1.0将第40军除夕17时突破窗口绑定到来源操作；汉城占领、英军局部战斗和后续追击保持独立未执行状态。"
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
        raise SystemExit("拒绝覆盖已有不同的第三次战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
