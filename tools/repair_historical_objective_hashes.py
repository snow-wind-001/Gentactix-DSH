"""Repair derived objective-binding hashes without changing historical facts.

Objective bindings are versioned metadata.  When a historical snapshot gains a
source-scoped relation or measurement, its binding must point at the exact
definition digest.  This script only updates mismatched derived hashes and
refuses to alter guidance or source hashes.
"""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial


def repair():
    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    changed = []
    profile_battles = {row["profile_id"]: row["battle"] for row in historical_initial.catalog()
                       if row.get("profile_id")}
    for profile_id, versions in bindings.get("profiles", {}).items():
        profile_dir = ROOT / "data" / "historical_initial" / profile_id
        if not profile_dir.is_dir():
            raise ValueError(f"目标绑定引用不存在的历史档案目录：{profile_id}")
        battle = profile_battles.get(profile_id)
        if battle is None:
            raise ValueError(f"目标绑定引用未登记的历史档案：{profile_id}")
        for version, binding in versions.items():
            definition = historical_initial.definition(battle, version)
            actual = historical_initial.digest(definition)
            if binding.get("initial_definition_hash") != actual:
                old = binding.get("initial_definition_hash")
                binding["initial_definition_hash"] = actual
                changed.append({"profile_id": profile_id, "version": version,
                                "old": old, "new": actual})
    if changed:
        path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    return changed


def main():
    changed = repair()
    print(json.dumps({"changed": changed, "count": len(changed)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
