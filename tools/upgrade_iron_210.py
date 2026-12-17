"""Resolve sourced parent/child operation scopes for Iron 2.1.0.

The operation narrative names the 188th Division as the relieving formation
and the 563rd/564th Regiments as the concrete blocking elements. This version
marks the parent as a reference in those operations to prevent double-counting
without changing the administrative tree or any unknown facts.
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
SOURCE_VERSION = "2.0.0"
VERSION = "2.1.0"
PROFILE = "KW05-fifth"
OUT = ROOT / "data" / "historical_initial" / PROFILE / f"{VERSION}.json"

PARENT_REFERENCE = {
    "KW05-Iron-relief-Jun3": "第188师作为接替编组参考，第563团为该事件登记的具体接替分队。",
    "KW05-Iron-563-Jun4-6": "第188师作为方向和建制参考，第563团承担本操作的具体计算元素。",
    "KW05-Iron-564-Jun9-10": "第188师作为方向和建制参考，第564团承担本操作的具体计算元素。",
}


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    for phase in value["phases"]:
        for operation in phase.get("operations", []):
            note = PARENT_REFERENCE.get(operation["id"])
            if not note:
                continue
            scope = operation["unit_scopes"]["kw.cn.division188"]
            scope["extent"] = "reference"
            scope["scope"] = note + "不作为该操作的独立人员、装备、库存或战损实体。"
    value["coverage"]["notes"].append(
        "2.1.0将第188师在563/564团具体阻击操作中的范围标为reference，保留行政建制和接替事实，避免父子操作双计。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    if OUT.exists():
        existing = json.loads(OUT.read_text(encoding="utf-8"))
        if existing != value:
            raise SystemExit("拒绝覆盖已有不同的铁原2.1.0版本")
    else:
        OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"][PROFILE]
    binding = copy.deepcopy(profile[SOURCE_VERSION])
    binding["initial_definition_hash"] = hi.digest(value)
    if profile.get(VERSION) not in (None, binding):
        raise SystemExit("拒绝覆盖已有不同的铁原2.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
