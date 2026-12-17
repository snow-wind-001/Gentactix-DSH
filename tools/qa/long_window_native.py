"""Run an isolated 48-hour AFSIM window in eight six-hour stages.

The roster IDs are sourced, but all strengths, positions and equipment come
from the numerical QA fixture.  This is a continuity/stability check, not a
historical Wuhan effectiveness claim.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import time
from pathlib import Path
from unittest.mock import patch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--stages", type=int, default=8)
    parser.add_argument("--out", type=Path, default=Path(".cache/qa/long-window-native-20261117"))
    args = parser.parse_args()
    if not args.live or not 1 <= args.stages <= 16:
        parser.error("Use --live with 1–16 six-hour stages")

    root = args.out.resolve()
    root.mkdir(parents=True, exist_ok=True)
    for key, suffix in (
        ("SESSION_DIR", "sessions"),
        ("TRACE_DIR", "traces"),
        ("DSH_HOME", "dsh-home"),
        ("DSH_WORKSPACE", "workspace"),
        ("ROLE_INDEX", "roles.json"),
    ):
        os.environ["GENTACTIX_" + key] = str(root / suffix)

    from backend import afsim_rules, afsim_world, harness_engine
    from gentactix import combined_arms
    from gentactix import historical_operations as ho, missions, sim_clock
    from tools.qa.large_formation_fixture import inputs

    snapshot, parameters = inputs()
    before = ho.initial(snapshot, parameters)
    initial = copy.deepcopy(before)
    checks = []
    total_wall = 0.0

    try:
        for stage in range(1, args.stages + 1):
            frozen = copy.deepcopy(before)
            start = time.monotonic()
            orders = []
            if stage in (2, 5):
                for team, enemy in (("red", "blue"), ("blue", "red")):
                    opponents = [u for u in before[enemy + "_units"] if u["personnel"]["current"] > 0]
                    for unit in before[team + "_units"][:4]:
                        if "fire" not in combined_arms.actions(before, unit, team) or not opponents:
                            continue
                        target = min(opponents, key=lambda other: missions.distance(unit, other))
                        maximum = combined_arms.weapon_limits(before, unit).get("fire", {}).get("max_range_m", unit["attack_range"])
                        if missions.distance(unit, target) * 1000 <= maximum + 1:
                            orders.append({"unit": unit["name"], "action": "fire", "target": target["name"]})
            scene = afsim_world.compile_scene(before, orders, 6 * 3600, native_rules=True)
            with patch.object(missions, "advance", side_effect=AssertionError("native AFSIM required")):
                positions, proof = afsim_world.run_scene({}, scene)
                after = afsim_rules.apply_telemetry(
                    proof.pop("native_effects"),
                    scene["native_model"],
                    scene,
                    afsim_world.apply_observations(before, positions, scene),
                )
            after["current_time"], after["simulation_clock"] = sim_clock.target(before, "6小时")
            after["afsim"] = proof
            missions.validate(after)
            assert frozen == before, "AFSIM mutated the input snapshot"
            assert len(after["red_units"]) == len(before["red_units"])
            assert len(after["blue_units"]) == len(before["blue_units"])
            for team in ("red", "blue"):
                for unit in after[team + "_units"]:
                    personnel = unit["personnel"]
                    assert personnel["committed"] == personnel["current"] + personnel["casualties"] + personnel["noncombat_losses"]
                    for equipment in unit["equipment"]:
                        assert equipment["committed"] == equipment["operational"] + equipment["damaged"] + equipment["destroyed"]
                    assert unit["logistics"]["food"] >= 0 and unit["logistics"]["ammo"] >= 0
            expected_seconds = stage * 6 * 3600
            assert after["simulation_clock"]["elapsed_seconds"] == expected_seconds
            row = {
                "stage": stage,
                "time": after["current_time"],
                "orders": len(orders),
                "units": len(after["red_units"]) + len(after["blue_units"]),
                "returncode": proof["returncode"],
                "wall_seconds": round(time.monotonic() - start, 3),
                "red_casualties": sum(u["personnel"]["casualties"] for u in after["red_units"]),
                "blue_casualties": sum(u["personnel"]["casualties"] for u in after["blue_units"]),
                "red_food": round(sum(u["logistics"]["food"] for u in after["red_units"]), 4),
                "blue_food": round(sum(u["logistics"]["food"] for u in after["blue_units"]), 4),
                "red_ammo": round(sum(u["logistics"]["ammo"] for u in after["red_units"]), 4),
                "blue_ammo": round(sum(u["logistics"]["ammo"] for u in after["blue_units"]), 4),
            }
            (root / f"stage-{stage:02d}.json").write_text(json.dumps(after, ensure_ascii=False), encoding="utf-8")
            checks.append(row)
            before = after
            total_wall += row["wall_seconds"]

        result = {
            "passed": True,
            "stages": checks,
            "elapsed_hours": args.stages * 6,
            "units": len(initial["red_units"]) + len(initial["blue_units"]),
            "scope": "48-hour native AFSIM continuity over numerical QA assumptions; not historical effectiveness calibration",
            "total_wall_seconds": round(total_wall, 3),
        }
        (root / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    finally:
        harness_engine.close_harness()


if __name__ == "__main__":
    raise SystemExit(main())
