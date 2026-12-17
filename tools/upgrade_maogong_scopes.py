"""Publish source-scoped operations for the Maogong grassland transfer."""
import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12"
PROFILE = "LM06-maogong"
SOURCE_VERSION = "1.1.0"
VERSION = "1.2.0"


def build():
    definition = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    definition["version"] = VERSION
    units = {unit["id"]: unit for unit in definition["units"]}
    for phase in definition["phases"]:
        for operation in phase.get("operations", []):
            scopes = {}
            for unit_id in operation.get("unit_ids", []):
                unit = units[unit_id]
                if unit.get("role") == "command" or unit_id.endswith("right_column"):
                    extent = "reference"
                    text = "来源记录临时指挥或右路军编组关系；不作为独立步兵实体、整建制人数、装备或库存计算。"
                else:
                    extent = "elements"
                    text = "来源明确提及该军在计划或转移阶段的集体行动；未声明完整现员、下级、精确路线、装备或同刻到场。"
                scopes[unit_id] = {
                    "extent": extent,
                    "scope": text,
                    "evidence": copy.deepcopy(operation.get("evidence", [])),
                }
            operation["unit_scopes"] = scopes
    note = (
        "1.2.0为右路军计划、8月21日出发和8月27日巴西节点补充来源范围声明；"
        "仅表示集体行动或指挥关联，不填充人员、装备、坐标、损失或逐军路线。"
    )
    if note not in definition["coverage"]["notes"]:
        definition["coverage"]["notes"].append(note)
    hi.validate_definition(definition)
    return definition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"
    serialized = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not path.is_file() or path.read_text(encoding="utf-8") != serialized:
            raise SystemExit(f"Out of date: {path.relative_to(ROOT)}")
    else:
        if path.exists():
            raise SystemExit(f"已发布初态不可覆盖，须另建版本：{path.relative_to(ROOT)}")
        path.write_text(serialized, encoding="utf-8")
    print(f"PASS Maogong source scopes {('checked' if args.check else 'published')}; no facts promoted")


if __name__ == "__main__":
    main()
