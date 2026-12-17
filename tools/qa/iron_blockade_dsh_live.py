"""Run one real DSH planner turn for the versioned Iron blockade phase.

The numerical inputs come from the explicit QA fixture.  The script verifies
the historical roster binding and the DSH-to-AFSIM execution path, not
historical weapon effectiveness or historical casualties.
"""
import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--out", type=Path, default=Path(".cache/qa/iron-dsh-live"))
    parser.add_argument("--version", default="2.2.0")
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
    VERSION = args.version

    runtime_bridge.register_dispatcher(api._native_tool_dispatch)
    client = TestClient(api.app)
    _, parameters = inputs(version=VERSION)
    payload = {
        "scenario": f"铁原阻击战历史{VERSION}真实DSH QA",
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
              "live_external_engine": True, "live_llm": True}
    started = time.monotonic()
    try:
        created = client.post("/api/sessions", json=payload)
        assert created.status_code == 200, created.text
        sid = created.json()["session_id"]
        path = "/api/sessions/" + sid
        initialized = client.post(path + "/init")
        assert initialized.status_code == 200, initialized.text
        before = initialized.json()["war_state"]
        assert before["historical_initial"]["version"] == VERSION
        assert initialized.json()["afsim"]["returncode"] == 0
        assert initialized.json()["afsim"]["entity_count"] == 9

        view = client.get(path + "/commands")
        assert view.status_code == 200, view.text
        current = view.json()
        request = {
            "expected_turn": current["turn"],
            "revision": current["revision"],
            "world_version": current["world_version"],
            "batch_id": uuid.uuid4().hex,
            "instruction": (
                f"先读取get_afsim_observation和retrieve_history。铁原阻击战历史{VERSION}软件QA回合，"
                "双方每个可行动单位都提交明确合法命令，严格使用当前历史单位ID和能力。"
                "不要编造史实兵力、装备、阵位或战损，不把现代地名锚点当部署。"
            ),
        }
        advanced = client.post(path + "/next", json=request)
        assert advanced.status_code == 200, advanced.text
        session = api._SESSIONS[sid]
        trajectory = session["trajectory"][-1]
        after = session["war_state"]
        decisions = trajectory.get("decisions") or []
        external = trajectory.get("external_execution") or after.get("afsim") or {}
        assert session["engine_last_meta"]["finish_reason"] == "completed"
        assert len(decisions) == 9, len(decisions)
        assert external.get("returncode") == 0 and external.get("entity_count") == 9
        assert after["historical_initial"] == before["historical_initial"]
        result.update(
            passed=True,
            dsh={k: session["engine_last_meta"].get(k) for k in
                 ("finish_reason", "turns", "steps", "tokens", "elapsed_ms")},
            external_execution={k: external.get(k) for k in
                                ("source", "transport", "status", "returncode", "seconds",
                                 "wall_ms", "entity_count", "motion_revision", "combat_revision", "scope")},
            decisions={"receipt_count": len(decisions), "completed": len(decisions),
                       "actions": sorted({row.get("action") for row in decisions})},
            state={"time_after": after["current_time"], "red_units": len(after["red_units"]),
                   "blue_units": len(after["blue_units"]),
                   "engagements_recorded": len(after.get("engagements") or [])},
            historical_fit_verified=False,
            scope="真实DSH规划+AFSIM原生教学规则；QA估计参数，不是历史效能复原",
        )
    except Exception as exc:
        result["error"] = str(exc)
        raise
    finally:
        result["wall_seconds"] = round(time.monotonic() - started, 2)
        (args.out / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        h.close_harness()
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
