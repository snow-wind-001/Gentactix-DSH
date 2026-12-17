"""Real AFSIM load and one controlled turn for the Iron Triangle phase."""
import argparse
import copy
import json
import os
import sys
from pathlib import Path
import uuid
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--out", type=Path, default=Path(".cache/qa/iron-blockade-native"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for key, suffix in (("SESSION_DIR", "sessions"), ("TRACE_DIR", "traces"),
                        ("DSH_HOME", "dsh-home"), ("DSH_WORKSPACE", "dsh-workspace"),
                        ("ROLE_INDEX", "roles.json")):
        os.environ["GENTACTIX_" + key] = str((args.out / suffix).resolve())
    os.environ["GENTACTIX_LLM_CONFIG"] = str((args.out / "llm.enc").resolve())
    os.environ.setdefault("GENTACTIX_NATIVE_RUNTIME", "1")
    os.environ.setdefault("GENTACTIX_PROJECT_ROOT", str(ROOT))

    from fastapi.testclient import TestClient
    from backend import agent_tools, harness_engine as h, main as api, runtime_bridge, session_store
    from gentactix import missions
    from tools.qa.iron_blockade_fixture import BATTLE, PHASE, VERSION, inputs

    runtime_bridge.register_dispatcher(api._native_tool_dispatch)
    client = TestClient(api.app)
    snapshot, parameters = inputs()
    payload = {
        "scenario": f"铁原阻击战历史{VERSION}真实AFSIM QA",
        "battle": BATTLE,
        "historical_parameters": parameters,
        "historical_initial_version": VERSION,
        "time_step": "6小时",
        "execution_backend": "afsim",
        "simulation_mode": "open",
        "product_mode": "historical",
        "persist_roles": False,
    }
    result = {"passed": False, "battle": BATTLE, "version": VERSION, "phase": PHASE,
              "live_external_engine": True, "live_llm": False}
    try:
        created = client.post("/api/sessions", json=payload)
        assert created.status_code == 200, created.text
        sid = created.json()["session_id"]
        path = "/api/sessions/" + sid
        initialized = client.post(path + "/init")
        assert initialized.status_code == 200, initialized.text
        before_snapshot = initialized.json()
        before = before_snapshot["war_state"]
        assert before["historical_initial"]["version"] == VERSION
        assert before["historical_initial"]["phase_id"] == PHASE
        assert len(before["red_units"]) == 5 and len(before["blue_units"]) == 4
        assert before_snapshot["afsim"]["returncode"] == 0
        assert before_snapshot["afsim"]["entity_count"] == 9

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
        with patch.object(h, "get_ai_response", side_effect=AssertionError("Iron QA must not call LLM")), \
             patch.object(missions, "advance", side_effect=AssertionError("Iron QA must not use Python combat fallback")):
            advanced = client.post(path + "/next", json={
                "expected_turn": current["turn"], "revision": current["revision"],
                "world_version": current["world_version"], "batch_id": uuid.uuid4().hex,
            })
        assert advanced.status_code == 200, advanced.text
        after_snapshot = advanced.json()
        after = after_snapshot["war_state"]
        assert after_snapshot["afsim"]["returncode"] == 0
        assert after_snapshot["afsim"]["entity_count"] == 9
        assert after["historical_initial"] == before["historical_initial"]
        assert [u["historical_unit_id"] for u in after["red_units"] + after["blue_units"]] == \
               [u["historical_unit_id"] for u in before["red_units"] + before["blue_units"]]
        for unit in after["red_units"] + after["blue_units"]:
            personnel = unit["personnel"]
            assert personnel["committed"] == personnel["current"] + personnel["casualties"] + personnel["noncombat_losses"]
            assert all(item["committed"] == item["operational"] + item["damaged"] + item["destroyed"]
                       for item in unit["equipment"])
        observed = agent_tools.execute_tool_call(api._SESSIONS[sid], after,
            {"tool": "get_afsim_observation", "args": {"limit": 16, "detail": True}})
        assert observed["ok"] and observed["execution"]["verified"] and len(observed["units"]) == 9
        result.update(passed=True, entity_count=9, simulation_seconds=after_snapshot["afsim"]["seconds"],
                      execution_ms=after_snapshot["afsim"]["wall_ms"], ledger="historical_identity_and_teaching_conservation")
        (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(result, ensure_ascii=False))
        return 0
    finally:
        h.close_harness()


if __name__ == "__main__":
    raise SystemExit(main())
