"""Publish source-scoped operation bindings for Wanjialing 1.9.0."""
import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗日战争-万家岭战役-1938.09下旬至1938.10"
PROFILE = "AJ07-wanjialing"
SOURCE_VERSION = "1.9.0"
VERSION = "2.0.0"


def build():
    definition = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    definition["version"] = VERSION
    units = {unit["id"]: unit for unit in definition["units"]}
    for phase in definition["phases"]:
        for operation in phase.get("operations", []):
            scopes = copy.deepcopy(operation.get("unit_scopes") or {})
            for unit_id in operation.get("unit_ids", []):
                if unit_id in scopes:
                    continue
                unit = units[unit_id]
                if unit.get("role") == "command" or unit.get("echelon") in {"军", "军团", "兵团"}:
                    extent = "reference"
                    text = "来源记录指挥、上级编组或作战对象关系；不作为独立步兵实体、整建制人数、装备或库存计算。"
                elif unit.get("team") == "blue" and unit.get("echelon") in {"师团", "支队", "联队"}:
                    extent = "reference"
                    text = "来源记录当面敌方对象或支队关系；不声明完整同日展开、现员或下属覆盖。"
                else:
                    extent = "elements"
                    text = "来源明确提及该单位或其投入部；未声明完整现员、分类装备、精确阵位或同一时刻的全部下属。"
                scopes[unit_id] = {
                    "extent": extent,
                    "scope": text,
                    "evidence": copy.deepcopy(operation.get("evidence", [])),
                }
            operation["unit_scopes"] = scopes
    note = (
        "2.0.0为万家岭既有来源操作补充完整范围声明；reference仅表示指挥/对象/编组关联，"
        "elements仅表示来源所述单位或投入部；不填充人员、装备、坐标、战损或整建制到场。"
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
    print(f"PASS Wanjialing source scopes {('checked' if args.check else 'published')}; no facts promoted")


if __name__ == "__main__":
    main()
