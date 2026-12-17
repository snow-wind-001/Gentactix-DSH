"""Run an isolated versioned Iron blockade continuity check for 48 hours."""
import argparse
import copy
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--out", type=Path, default=Path(".cache/qa/iron-blockade-48h"))
    parser.add_argument("--version", default="2.2.0")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for key, suffix in (("SESSION_DIR", "sessions"), ("TRACE_DIR", "traces"),
                        ("DSH_HOME", "dsh-home"), ("DSH_WORKSPACE", "dsh-workspace"),
                        ("ROLE_INDEX", "roles.json"), ("LLM_CONFIG", "llm.enc")):
        os.environ["GENTACTIX_" + key] = str((args.out / suffix).resolve())
    os.environ.setdefault("GENTACTIX_NATIVE_RUNTIME", "1")
    os.environ["GENTACTIX_PROJECT_ROOT"] = str(ROOT)

    from fastapi.testclient import TestClient
    from backend import main as api, runtime_bridge, harness_engine as h
    from tools.qa.iron_blockade_fixture import BATTLE, PHASE, inputs
    VERSION = args.version

    runtime_bridge.register_dispatcher(api._native_tool_dispatch)
    client = TestClient(api.app)
    snapshot, parameters = inputs(version=VERSION)
    parameters = copy.deepcopy(parameters)
    parameters["goal"]["deadline_turn"] = 8
    parameters["goal"]["description"] = "隔离48小时连续性QA目标，不代表铁原历史胜负。"
    payload = {
        "scenario": f"铁原阻击战历史{VERSION} 48小时连续性QA",
        "battle": BATTLE,
        "historical_parameters": parameters,
        "historical_initial_version": VERSION,
        "time_step": "6小时",
        "execution_backend": "afsim",
        "simulation_mode": "open",
        "product_mode": "historical",
        "persist_roles": False,
    }
    result = {"passed": False, "test": f"iron_blockade_native_48h_v{VERSION}",
              "battle": BATTLE, "version": VERSION, "phase": PHASE,
              "live_external_engine": True, "live_llm": False,
              "python_fallback": False}
    try:
        created = client.post("/api/sessions", json=payload)
        assert created.status_code == 200, created.text
        sid = created.json()["session_id"]
        path = "/api/sessions/" + sid
        initialized = client.post(path + "/init")
        assert initialized.status_code == 200, initialized.text
        initial = initialized.json()["war_state"]
        expected_ids = [u["historical_unit_id"] for u in initial["red_units"] + initial["blue_units"]]
        expected_time = datetime.fromisoformat(initial["current_time"])
        personnel_total = sum(u["personnel"]["committed"] for u in initial["red_units"] + initial["blue_units"])
        assert initial["historical_initial"]["version"] == VERSION
        assert len(initial["red_units"]) == 5 and len(initial["blue_units"]) == 4
        turns = []
        for turn in range(1, 9):
            view = client.get(path + "/commands").json()
            orders = [{"unit_id": unit["id"], "action": "hold", "duration": "next"}
                      for unit in view["units"]]
            saved = client.put(path + "/commands", json={
                "expected_turn": view["turn"], "revision": view["revision"],
                "world_version": view["world_version"], "orders": orders,
                "control_team": "red", "director": True,
            })
            assert saved.status_code == 200, saved.text
            current = saved.json()
            advanced = client.post(path + "/next", json={
                "expected_turn": current["turn"], "revision": current["revision"],
                "world_version": current["world_version"], "batch_id": uuid.uuid4().hex,
            })
            assert advanced.status_code == 200, advanced.text
            body = advanced.json()
            world = body["war_state"]
            assert body["afsim"]["returncode"] == 0
            assert body["afsim"]["entity_count"] == 9
            assert world["historical_initial"] == initial["historical_initial"]
            assert [u["historical_unit_id"] for u in world["red_units"] + world["blue_units"]] == expected_ids
            assert sum(u["personnel"]["committed"] for u in world["red_units"] + world["blue_units"]) == personnel_total
            for unit in world["red_units"] + world["blue_units"]:
                personnel = unit["personnel"]
                assert personnel["committed"] == personnel["current"] + personnel["casualties"] + personnel["noncombat_losses"]
                assert all(item["committed"] == item["operational"] + item["damaged"] + item["destroyed"]
                           for item in unit["equipment"])
            expected_time += timedelta(hours=6)
            assert world["current_time"] == expected_time.strftime("%Y-%m-%d %H:%M")
            turns.append({"turn": turn, "time": world["current_time"],
                          "entity_count": body["afsim"]["entity_count"],
                          "wall_ms": body["afsim"]["wall_ms"],
                          "personnel_total": personnel_total})
        result.update(passed=True, turns=8, simulation_hours=48,
                      history_identity_preserved=True, conservation="passed_each_turn",
                      turns_detail=turns,
                      scope="QA估计参数和隔离截止回合；不是历史阵位、效能或战损标定")
    finally:
        (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        h.close_harness()
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
