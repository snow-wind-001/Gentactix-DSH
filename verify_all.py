"""Run all offline checks; optionally compile the Worker and verify its image.

    python verify_all.py
    python verify_all.py --check-timeout 900
    python verify_all.py --with-worker --with-container

Logs and machine-readable results are saved under .cache/qa/. No deployment or
live model calls are made. Python dependencies must already be installed.
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / ".cache" / "qa"

# Streamlit and visualization dependencies are kept in the application venv
# while the DSH SDK and desktop backend live in the isolated wargame
# environment.  Run checks that exercise Streamlit/viz paths on the venv so
# their full assertions execute instead of being skipped or missing, rather
# than mixing the two dependency sets.
STREAMLIT_CHECKS = {
    'verify_anchors', 'verify_adjudicator', 'verify_app_integration',
    'verify_battlefield', 'verify_engine', 'verify_features',
    'verify_integrity_panel', 'verify_roundtrip_guard', 'verify_streamlit_width',
    'verify_weapon_ranges', 'verify_workflow',
}


def positive_seconds(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("check timeout must be positive finite seconds") from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("check timeout must be positive finite seconds")
    return seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-worker", action="store_true", help="typecheck and bundle Worker without uploading")
    parser.add_argument("--with-container", action="store_true", help="build Docker image and check runtime battle data")
    parser.add_argument("--check-timeout", type=positive_seconds, default=600,
                        metavar="SECONDS", help="wall-clock budget per offline check (default: 600 seconds)")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    results = []
    env = os.environ.copy()
    # Do not let an activated ROS/system installation leak packages into the venv.
    # ROS exports more than PYTHONPATH.  Its prefix variables can activate
    # environment-specific package discovery and make pip check report an
    # unrelated launch-ros dependency as a project failure.
    for key in ('PYTHONPATH', 'AMENT_PREFIX_PATH', 'COLCON_PREFIX_PATH',
                'ROS_DISTRO', 'ROS_VERSION', 'ROS_PYTHON_VERSION',
                'ROS_LOCALHOST_ONLY'):
        env.pop(key, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["WRANGLER_SEND_METRICS"] = "false"
    # Cross-suite role/SDK fallbacks must never touch a real user's role index.
    isolated = OUTPUT / 'offline-runtime'
    for name, suffix in (('SESSION_DIR', 'sessions'), ('TRACE_DIR', 'traces'), ('ROLE_INDEX', 'roles.json'), ('DSH_HOME', '.dsh-wargame-home'), ('DSH_WORKSPACE', '.dsh-wargame-workspace'),
                         ('LLM_CONFIG', 'llm.enc'), ('VAULT_KEY_FILE', 'vault.key')):
        env['GENTACTIX_' + name] = str(isolated / suffix)
    ui_python = Path(os.environ.get('GENTACTIX_UI_TEST_PYTHON', str(ROOT / '.venv/bin/python')))
    if not ui_python.is_file():
        ui_python = Path(sys.executable)

    def run(name, command, timeout=None):
        timeout = args.check_timeout if timeout is None else timeout
        started = time.monotonic()
        path = OUTPUT / f"{name}.log"
        error = ""
        try:
            with path.open("w", encoding="utf-8") as log:
                result = subprocess.run(command, cwd=ROOT, env=env, stdout=log,
                                        stderr=subprocess.STDOUT, timeout=timeout)
            code = result.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            code, error = 1, str(exc)
            with path.open("a", encoding="utf-8") as log:
                log.write(f"\n{error}\n")
        output = path.read_text(encoding='utf-8', errors='replace')
        count = re.search(r'Ran (\d+) tests?', output)
        skipped = re.search(r'OK \(skipped=(\d+)\)', output)
        results.append({"name": name, "exit_code": code,
                        "unittest_cases": int(count[1]) if count else None,
                        "unittest_skipped": int(skipped[1]) if skipped else 0,
                        "seconds": round(time.monotonic() - started, 2),
                        "log": str(path.relative_to(ROOT)), "error": error})
        print(f"{'PASS' if code == 0 else 'FAIL'} {name} ({results[-1]['seconds']}s)", flush=True)
        if code:
            print(path.read_text(encoding="utf-8", errors="replace")[-3500:], flush=True)
        return code == 0

    run("dependencies", [sys.executable, "-m", "pip", "check"])
    for path in sorted(ROOT.glob("verify_*.py")):
        if path.name != Path(__file__).name:
            interpreter = str(ui_python) if path.stem in STREAMLIT_CHECKS else sys.executable
            run(path.stem, [interpreter, str(path)])
    run("measure_turn_degradation", [sys.executable, "measure_turn_degradation.py"])
    probe_path = OUTPUT / "probe_result.json"
    if run("live_probe_dry_run", [sys.executable, "live_adjudication_probe.py", "--dry-run", "--out", str(probe_path)]):
        payload = json.loads(probe_path.read_text(encoding="utf-8"))["checks"]
        if not (payload["movement_violations"] and payload["engagement_overreach"]
                and payload["supply_narrative_hits"] and payload["fingerprint_stable"]):
            results[-1]["exit_code"] = 1
            results[-1]["error"] = "Dry-run detector did not identify the deliberately invalid fixture"
            print("FAIL dry-run detector assertions", flush=True)

    if args.with_worker:
        npm, npx = shutil.which("npm") or "npm", shutil.which("npx") or "npx"
        run("typecheck", [npm, "run", "typecheck"])
        run("worker_build", [npx, "wrangler", "deploy", "--dry-run", "--containers-rollout", "none",
                             "--outdir", str(OUTPUT / "worker")])
        run("worker_runtime", [shutil.which('node') or 'node', 'tools/qa/worker_runtime.mjs'])
    if args.with_container:
        run("docker_build", ["docker", "build", "--platform", "linux/amd64", "-t", "gentactix:qa", "."], timeout=900)
        check = (
            "from pathlib import Path; from gentactix import adjudication_lib as lib, rag; "
            "spec = lib.resolve('长平之战'); "
            "assert Path('/app/logo.png').is_file(); "
            "assert Path('/app/.streamlit/config.toml').is_file(); "
            "assert spec.source_kind == 'library' and spec.calibrated, spec; "
            "assert rag.search('长平之战 白起'); "
            "print('Container assets, historical retrieval and battle parameters verified')"
        )
        run("docker_runtime_data", ["docker", "run", "--rm", "--entrypoint", "python", "gentactix:qa", "-c", check])

    failed = sum(result["exit_code"] != 0 for result in results)
    (OUTPUT / "results.json").write_text(json.dumps({
        "python": sys.version, "passed": len(results) - failed, "failed": failed,
        "check_timeout_seconds": args.check_timeout,
        "live_model_calls": False, "results": results,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n{len(results) - failed}/{len(results)} checks passed. Logs: {OUTPUT}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
