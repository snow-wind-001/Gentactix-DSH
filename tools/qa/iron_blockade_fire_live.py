"""Verify a real DSH plan followed by an explicit Iron QA firefight.

The fixture deliberately places the named units within their configured
teaching ranges.  It validates command control and native effects, not the
historical Iron Blockade deployment or casualty rate.
"""
import copy
import json
import os
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--version", default="2.2.0")
    parser.add_argument("--out", type=Path, default=Path(".cache/qa/iron-fire-live"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    root = ROOT
    for key, suffix in (("SESSION_DIR", "sessions"), ("TRACE_DIR", "traces"),
                        ("DSH_HOME", "dsh-home"), ("DSH_WORKSPACE", "dsh-workspace"),
                        ("ROLE_INDEX", "roles.json")):
        os.environ["GENTACTIX_" + key] = str((args.out / suffix).resolve())
    os.environ.setdefault("GENTACTIX_NATIVE_RUNTIME", "1")
    os.environ["GENTACTIX_PROJECT_ROOT"] = str(root)

    from fastapi.testclient import TestClient
    from backend import harness_engine as h, main as api, runtime_bridge
    from tools.qa.iron_blockade_fixture import BATTLE, PHASE, inputs

    runtime_bridge.register_dispatcher(api._native_tool_dispatch)
    client = TestClient(api.app)
    snapshot, parameters = inputs(version=args.version)
    parameters = copy.deepcopy(parameters)
    center = parameters["area"]["center"]
    for row in parameters["actors"].values():
        row["position"] = {"lat": center["lat"] + (0.001 if row["personnel"] == 3000 else -0.001),
                            "lng": center["lng"]}
        row["logistics"]["ammo"] = 100
        row["formation"]["shells"] = 400
        row["attack_range_m"] = 5000
    payload = {
        "scenario": f"铁原阻击战历史{args.version} DSH规划后显式交战QA",
        "battle": BATTLE,
        "historical_parameters": parameters,
        "historical_initial_version": args.version,
        "time_step": "6小时",
        "execution_backend": "afsim",
        "simulation_mode": "open",
        "product_mode": "historical",
        "persist_roles": False,
    }
    result = {"passed": False, "battle": BATTLE, "version": args.version,
              "phase": PHASE, "live_external_engine": True, "live_llm": True,
              "historical_fit_verified": False}
    started = time.monotonic()
    try:
        created = client.post("/api/sessions", json=payload)
        assert created.status_code == 200, created.text
        sid = created.json()["session_id"]
        path = "/api/sessions/" + sid
        initialized = client.post(path + "/init")
        assert initialized.status_code == 200, initialized.text
        before = initialized.json()["war_state"]
        assert before["historical_initial"]["version"] == args.version
        assert initialized.json()["afsim"]["entity_count"] == 9

        view = client.get(path + "/commands")
        assert view.status_code == 200, view.text
        current = view.json()
        planned = client.post(path + "/next", json={
            "expected_turn": current["turn"], "revision": current["revision"],
            "world_version": current["world_version"], "batch_id": uuid.uuid4().hex,
            "instruction": (
                f"先读取get_afsim_observation和retrieve_history，完成铁原{args.version} QA规划。"
                "为当前9个单位提交明确合法命令，保持历史身份和当前参数，不编造史实战损。"
            ),
        })
        assert planned.status_code == 200, planned.text
        planned_body = planned.json()
        session = api._SESSIONS[sid]
        planner_meta = copy.deepcopy(session["engine_last_meta"])
        assert planner_meta["finish_reason"] == "completed"
        assert len(session["trajectory"][-1].get("decisions") or []) == 9

        view = client.get(path + "/commands").json()
        red = [u for u in view["units"] if u["team"] == "red"]
        blue = [u for u in view["units"] if u["team"] == "blue"]
        def ammo(unit):
            return unit.get("ammo", (unit.get("logistics") or {}).get("ammo", 0)) or 0
        red_fire = [unit for unit in red if ammo(unit) >= 3]
        blue_fire = [unit for unit in blue if ammo(unit) >= 3]
        assert red_fire and blue_fire, "DSH first-turn plan consumed all QA fire work on one side"
        orders = [{"unit_id": unit["id"],
                   "action": "fire" if unit in red_fire else "hold",
                   **({"target_id": blue_fire[index % len(blue_fire)]["id"]} if unit in red_fire else {}),
                   "duration": "next"}
                  for index, unit in enumerate(red)]
        orders += [{"unit_id": unit["id"],
                    "action": "fire" if unit in blue_fire else "hold",
                    **({"target_id": red_fire[index % len(red_fire)]["id"]} if unit in blue_fire else {}),
                    "duration": "next"}
                   for index, unit in enumerate(blue)]
        saved = client.put(path + "/commands", json={
            "expected_turn": view["turn"], "revision": view["revision"],
            "world_version": view["world_version"], "orders": orders,
            "control_team": "red", "director": True,
        })
        assert saved.status_code == 200, saved.text
        current = saved.json()
        fired = client.post(path + "/next", json={
            "expected_turn": current["turn"], "revision": current["revision"],
            "world_version": current["world_version"], "batch_id": uuid.uuid4().hex,
        })
        assert fired.status_code == 200, fired.text
        after = fired.json()
        world = after["war_state"]
        assert after["afsim"]["returncode"] == 0
        assert after["afsim"]["model_skipped"] is True
        assert len(world["engagements"]) > 0
        assert any(unit["personnel"]["casualties"] > 0
                   for unit in world["red_units"] + world["blue_units"])
        for unit in world["red_units"] + world["blue_units"]:
            people = unit["personnel"]
            assert people["committed"] == people["current"] + people["casualties"] + people["noncombat_losses"]
            assert all(item["committed"] == item["operational"] + item["damaged"] + item["destroyed"]
                       for item in unit["equipment"])
        assert world["historical_initial"] == before["historical_initial"]
        result.update(passed=True, session_id=sid,
                      planner={"finish_reason": planner_meta["finish_reason"],
                               "decision_count": 9,
                               "fire_ready_red": len(red_fire), "fire_ready_blue": len(blue_fire)},
                      explicit_fire={"order_count": len(orders),
                                     "engagement_count": len(world["engagements"]),
                                     "afsim_model_skipped": after["afsim"]["model_skipped"],
                                     "time_after": world["current_time"]},
                      scope="QA近距部署与显式射击；不代表铁原历史阵位、武器效能或战损")
    except Exception as exc:
        result["error"] = str(exc)
        raise
    finally:
        result["wall_seconds"] = round(time.monotonic() - started, 2)
        (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        h.close_harness()
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
