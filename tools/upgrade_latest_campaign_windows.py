"""Additive refresh for campaign windows whose latest pin trails its initial archive.

The script never edits an existing window. It creates the next patch-level
window revision and binds it to the latest frozen historical initial snapshot.
"""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import campaign_windows as cw
from gentactix import historical_initial as hi


def _version_key(value):
    return tuple(int(part) for part in value.split("."))


def stale_windows():
    rows = {}
    for path in cw.DATA_ROOT.glob("*/*.json"):
        value = cw.load(path.parent.name, path.stem)
        previous = rows.get(value["id"])
        if previous is None or _version_key(value["version"]) > _version_key(previous["version"]):
            rows[value["id"]] = value
    result = []
    for identity, value in sorted(rows.items()):
        latest_source = hi.versions(value["battle"])[-1]["version"]
        if value["historical_initial"]["version"] == latest_source:
            continue
        parts = list(_version_key(value["version"]))
        next_version = f"{parts[0]}.{parts[1] + 1}.0"
        result.append((identity, value, latest_source, next_version))
    return result


def build(value, source_version, next_version):
    refreshed = copy.deepcopy(value)
    snapshot = hi.initial(value["battle"], value["start_phase_id"], version=source_version)["historical_initial"]
    refreshed["version"] = next_version
    refreshed["historical_initial"] = {
        "profile_id": snapshot["profile_id"],
        "version": source_version,
        "definition_hash": snapshot["definition_hash"],
    }
    cw.validate_definition(refreshed, snapshot)
    return refreshed


def main():
    rows = stale_windows()
    written = []
    for identity, current, source_version, next_version in rows:
        value = build(current, source_version, next_version)
        path = cw.DATA_ROOT / identity / f"{next_version}.json"
        if path.exists():
            existing = json.loads(path.read_text(encoding="utf-8"))
            if existing != value:
                raise SystemExit(f"拒绝覆盖已有不同的会战窗口 {identity}@{next_version}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append({"id": identity, "version": next_version,
                        "source_version": source_version,
                        "path": str(path.relative_to(ROOT))})
    print(json.dumps({"written": written, "remaining_before_refresh": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
