"""Publish the sourced 149th Regiment task assignment for Wanjialing 2.2.0."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗日战争-万家岭战役-1938.09下旬至1938.10"
VERSION = "2.2.0"
OUT = ROOT / "data" / "historical_initial" / "AJ07-wanjialing" / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, "2.1.0"))
    value["version"] = VERSION
    operation = next(row for phase in value["phases"] for row in phase.get("operations", [])
                     if row["id"] == "WJL-Sep28-149-attachment")
    operation["transitions"] = [{
        "id": "WJL-Sep28-149-unified-command",
        "kind": "task_assignment",
        "from_unit_ids": ["ww2.jp.division106"],
        "to_unit_ids": ["ww2.jp.regiment149"],
        "scope": "第149联队与第106师团会合后接受其统一指挥；原属第101师团的行政隶属不因此改变，也不表示全联队同日完整展开或人员转移。",
        "evidence": [{
            "source_id": "WJL_GUO",
            "locator": "第116页：28日进抵及149联队会合段",
        }],
    }]
    value["coverage"]["notes"].append(
        "2.2.0将9月28日第149联队接受第106师团统一指挥登记为事件级task_assignment；行政隶属、人员、装备、坐标和战损保持原有未知状态。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"]["AJ07-wanjialing"]
    profile[VERSION] = copy.deepcopy(profile["2.1.0"])
    profile[VERSION]["initial_definition_hash"] = hi.digest(value)
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
