"""Publish the sourced Guanghuapu relief relation for Xiangjiang 1.5.0."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-湘江战役-1934.11.25至1934.12.01"
VERSION = "1.5.0"
OUT = ROOT / "data" / "historical_initial" / "LM01-xiangjiang" / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, "1.4.0"))
    value["version"] = VERSION
    operation = next(row for phase in value["phases"] for row in phase.get("operations", [])
                     if row["id"] == "LM01-Nov30-guanghuapu-relief")
    operation["transitions"] = [{
        "id": "LM01-Nov30-guanghuapu-handoff-4-to-5",
        "kind": "relief",
        "from_unit_ids": ["lm.red.division4"],
        "to_unit_ids": ["lm.red.division5"],
        "scope": "公开回顾记光华铺红5师接替红4师。资料存在午后与当晚的时段异文，本关系只表达接替方向，不补造统一钟点、整师到场或人员转移。",
        "evidence": [{
            "source_id": "XJ_GX",
            "locator": "光华铺红5师接替红4师",
        }],
    }]
    value["coverage"]["notes"].append(
        "1.5.0将光华铺红4师向红5师的阶段性接替登记为事件级relief关系；午后/当晚日期异文仍保留，未填充人员、装备、阵位或战损。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"]["LM01-xiangjiang"]
    profile[VERSION] = copy.deepcopy(profile["1.4.0"])
    profile[VERSION]["initial_definition_hash"] = hi.digest(value)
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
