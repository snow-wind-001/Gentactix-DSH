"""Declare sourced child-coverage status for Iron 2.0.0.

This upgrade adds only explicit partial/unknown coverage metadata. It never
turns aggregate battle totals into unit strengths or invents sub-unit facts.
"""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
SOURCE_VERSION = "1.9.0"
VERSION = "2.0.0"
PROFILE = "KW05-fifth"
OUT = ROOT / "data" / "historical_initial" / PROFILE / f"{VERSION}.json"


def _coverage(unit):
    identity = unit["id"]
    if identity == "kw.cn.corps63":
        status = "partial"
        scope = "公开资料列出第187、188、189师及第194师配属关系，但未核完整军属序列、余部和同日下级到场。"
    elif identity == "kw.cn.division188":
        status = "partial"
        scope = "公开资料明确列出第563、564团承担后续阻击，但未核第188师完整团营序列和余部。"
    else:
        status = "unknown"
        scope = "本阶段公开资料未提供可验证的完整下级序列、余部或同日下级到场，保持未知。"
    source_id = unit["evidence"][0]["source_id"]
    return {
        "status": status,
        "scope": scope,
        "evidence": [{
            "source_id": source_id,
            "locator": unit["evidence"][0]["locator"] + "；下级覆盖范围核对",
            "note": "覆盖状态只描述资料边界，不生成下级单位、人员、装备或部署。",
        }],
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    for unit in value["units"]:
        unit["children_coverage"] = _coverage(unit)
    value["coverage"]["notes"].append(
        "2.0.0为所有单位登记下级覆盖状态；partial/unknown只表达公开资料边界，不填充下级事实、余部人数、装备或阵位。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    if OUT.exists():
        existing = json.loads(OUT.read_text(encoding="utf-8"))
        if existing != value:
            raise SystemExit("拒绝覆盖已有不同的铁原2.0.0版本")
    else:
        OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"][PROFILE]
    binding = copy.deepcopy(profile[SOURCE_VERSION])
    binding["initial_definition_hash"] = hi.digest(value)
    if profile.get(VERSION) not in (None, binding):
        raise SystemExit("拒绝覆盖已有不同的铁原2.0.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
