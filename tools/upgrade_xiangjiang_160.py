"""Declare unknown child coverage for Xiangjiang 1.6.0.

This records the boundary of the sourced roster without inventing the many
missing regiment, guard, transport, and column sub-units.
"""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-湘江战役-1934.11.25至1934.12.01"
SOURCE_VERSION = "1.5.0"
VERSION = "1.6.0"
PROFILE = "LM01-xiangjiang"
OUT = ROOT / "data" / "historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    for unit in value["units"]:
        if "children_coverage" in unit:
            continue
        evidence = unit["evidence"][0]
        unit["children_coverage"] = {
            "status": "unknown",
            "scope": "本阶段来源未提供可验证的完整下级序列、余部或同日下级到场，保持未知。",
            "evidence": [{
                "source_id": evidence["source_id"],
                "locator": evidence["locator"] + "；下级覆盖范围核对",
                "note": "覆盖状态只描述资料边界，不生成下级单位、人员、装备或部署。",
            }],
        }
    value["coverage"]["notes"].append(
        "1.6.0为此前未声明的湘江单位补充unknown下级覆盖状态；不填充下级事实、余部人数、装备或阵位。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    if OUT.exists():
        existing = json.loads(OUT.read_text(encoding="utf-8"))
        if existing != value:
            raise SystemExit("拒绝覆盖已有不同的湘江1.6.0版本")
    else:
        OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"][PROFILE]
    binding = copy.deepcopy(profile[SOURCE_VERSION])
    binding["initial_definition_hash"] = hi.digest(value)
    if profile.get(VERSION) not in (None, binding):
        raise SystemExit("拒绝覆盖已有不同的湘江1.6.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
