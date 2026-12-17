"""Publish source-scoped operation bindings for Wuhan 1.4.0.

The new version only declares whether an operation refers to a command/object
or to the source-described elements. It does not add personnel, equipment,
coordinates, losses, or full same-day deployment facts.
"""
import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

PROFILE = "AJ06-wuhan"
SOURCE_VERSION = "1.4.0"
VERSION = "1.5.0"


def _scope_for(unit_id, units):
    unit = units[unit_id]
    role = unit.get("role")
    if role == "command" or unit.get("echelon") in {"军", "军团", "集团军"}:
        return "reference", "来源记录该指挥或上级编组关系；不作为独立步兵实体、整建制人数、装备或库存计算。"
    if unit.get("team") == "blue" and unit.get("echelon") in {"师团", "支队"}:
        return "reference", "来源记录该当面敌方对象或支队关系；不声明完整同日展开、现员或下属覆盖。"
    return "elements", "来源明确提及该单位或其投入部；未声明完整现员、分类装备、精确阵位或同一时刻的全部下属。"


def build():
    definition = copy.deepcopy(hi.definition("抗日战争-武汉会战-1938.06至1938.10", SOURCE_VERSION))
    definition["version"] = VERSION
    units = {unit["id"]: unit for unit in definition["units"]}
    for phase in definition["phases"]:
        for operation in phase.get("operations", []):
            scopes = copy.deepcopy(operation.get("unit_scopes") or {})
            for unit_id in operation.get("unit_ids", []):
                if unit_id in scopes:
                    continue
                extent, text = _scope_for(unit_id, units)
                scopes[unit_id] = {
                    "extent": extent,
                    "scope": text,
                    "evidence": copy.deepcopy(operation.get("evidence", [])),
                }
            operation["unit_scopes"] = scopes
    note = (
        "1.5.0为富金山、潢川、沙窝—小界岭及17—18日并行过程的全部操作补充来源范围声明；"
        "reference仅表示指挥/对象/编组关联，elements仅表示来源所述单位或投入部；"
        "不填充人员、装备、坐标、战损或整建制到场。"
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
    value = build()
    serialized = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not path.is_file() or path.read_text(encoding="utf-8") != serialized:
            raise SystemExit(f"Out of date: {path.relative_to(ROOT)}")
    else:
        if path.exists():
            raise SystemExit(f"已发布初态不可覆盖，须另建版本：{path.relative_to(ROOT)}")
        path.write_text(serialized, encoding="utf-8")
    print(f"PASS Wuhan source scopes {('checked' if args.check else 'published')}; no facts promoted")


if __name__ == "__main__":
    main()
