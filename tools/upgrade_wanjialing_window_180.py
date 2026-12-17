"""Bind the Wanjialing teaching window to the latest frozen historical initial.

This is an additive window revision. Existing window pins and saved games keep
their original source version and definition hash.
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

BATTLE = "抗日战争-万家岭战役-1938.09下旬至1938.10"
PROFILE = "AJ07-wanjialing"
WINDOW_ID = "WJL-oct6-10"
SOURCE_VERSION = "2.3.0"
BASE_WINDOW_VERSION = "1.7.0"
VERSION = "1.8.0"
OUT = ROOT / "data" / "campaign_windows" / WINDOW_ID / f"{VERSION}.json"


def build():
    value = copy.deepcopy(cw.load(WINDOW_ID, BASE_WINDOW_VERSION))
    snapshot = hi.initial(BATTLE, value["start_phase_id"], version=SOURCE_VERSION)["historical_initial"]
    value["version"] = VERSION
    value["historical_initial"] = {
        "profile_id": PROFILE,
        "version": SOURCE_VERSION,
        "definition_hash": snapshot["definition_hash"],
    }
    cw.validate_definition(value, snapshot)
    return value


def main():
    value = build()
    if OUT.exists():
        existing = json.loads(OUT.read_text(encoding="utf-8"))
        if existing != value:
            raise SystemExit("拒绝覆盖已有不同的万家岭会战窗口1.8.0")
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pinned = cw.pin(WINDOW_ID, VERSION)
    print(json.dumps({
        "path": str(OUT),
        "window": f"{WINDOW_ID}@{VERSION}",
        "historical_initial": pinned["definition"]["historical_initial"],
        "actors": len(cw.select(
            hi.initial(BATTLE, value["start_phase_id"], version=SOURCE_VERSION)["historical_initial"],
            pinned,
        )),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
