"""Publish the sourced temporary command relation for Iron 1.3.0."""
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
SOURCE_VERSION = "1.2.0"
VERSION = "1.3.0"


def build():
    value = copy.deepcopy(historical_initial.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(row for row in value["phases"] if row["id"] == "iron_blockade")
    phase["relations"] = [{
        "id": "KW05-Iron-operational-command-194",
        "kind": "operational_command",
        "parent_id": "kw.cn.corps63",
        "child_id": "kw.cn.division194",
        "scope": "5月28日命令形成的临时作战指挥关系；第194师行政上属于第65军，不能改写为第63军行政编制。",
        "evidence": [{
            "source_id": "KW5_IRON_MOD",
            "locator": "5月28日17时命令、63军并指挥第65军第194师"
        }],
    }]
    value["coverage"]["notes"].append(
        "1.3.0增加第63军对第65军第194师的临时作战指挥关系；"
        "保留第194师行政隶属差异，不改变计算叶子或缺载数值。"
    )
    historical_initial.validate_definition(value)
    return value


def main():
    path = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"
    serialized = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        if path.read_text(encoding="utf-8") != serialized:
            raise SystemExit(f"已发布初态不可覆盖且内容不一致：{path.relative_to(ROOT)}")
        print(f"PASS Iron relations {VERSION} checked")
        return
    path.write_text(serialized, encoding="utf-8")
    print(f"PASS Iron relations {VERSION} published")


if __name__ == "__main__":
    main()
