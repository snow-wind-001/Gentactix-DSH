"""Publish source-scoped operations for the reunion timeline."""
import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-甘孜会师至三大主力会师-1936.07.01至1936.10.22"
PROFILE = "LM15-reunion"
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
                if unit.get("role") == "command" or unit.get("echelon") in {"军团", "方面军"}:
                    extent = "reference"
                    text = "来源记录会师指挥或上级编组关系；不作为独立步兵实体、整建制人数、装备或库存计算。"
                else:
                    extent = "elements"
                    text = "来源明确提及该单位或其到场部；未声明完整现员、下级、精确阵位、装备或同刻到达。"
                scopes[unit_id] = {
                    "extent": extent,
                    "scope": text,
                    "evidence": copy.deepcopy(operation.get("evidence", [])),
                }
            operation["unit_scopes"] = scopes
    note = (
        "1.2.0为甘孜、会宁、将台堡和兴隆镇会合节点补充来源范围声明；"
        "仅表示本地会合、接应或指挥关联，不填充人员、装备、坐标、战损或完整路线。"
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
    print(f"PASS Reunion source scopes {('checked' if args.check else 'published')}; no facts promoted")


if __name__ == "__main__":
    main()
