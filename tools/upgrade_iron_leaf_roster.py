"""Publish the Iron blockade roster correction without rewriting 1.1.0."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial

BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
PROFILE = "KW05-fifth"
SOURCE_VERSION = "1.1.0"
VERSION = "1.2.0"


def build():
    value = copy.deepcopy(historical_initial.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    unit = next(row for row in value["units"] if row["id"] == "kw.cn.division189")
    # The 189th Division is a frontline formation in the Iron blockade.  It
    # has no separately registered children in this archive, so marking it as
    # a command node silently removed it from the executable leaf roster.
    unit["role"] = "formation"
    value["coverage"]["notes"].append(
        "1.2.0修正第189师角色：该师在铁原阶段承担左翼阻击且未登记下级计算节点，"
        "改为可执行编制叶子；不改变1.1.0事实快照，不填充兵额、装备或阵位。"
    )
    historical_initial.validate_definition(value)
    return value


def main():
    path = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"
    serialized = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        if path.read_text(encoding="utf-8") != serialized:
            raise SystemExit(f"已发布初态不可覆盖且内容不一致：{path.relative_to(ROOT)}")
        print(f"PASS Iron leaf roster {VERSION} checked")
        return
    path.write_text(serialized, encoding="utf-8")
    print(f"PASS Iron leaf roster {VERSION} published")


if __name__ == "__main__":
    main()
