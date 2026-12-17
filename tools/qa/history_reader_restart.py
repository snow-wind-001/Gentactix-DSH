"""Run the Linux browser reader through a cold backend restart using isolated storage."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
MODULE = "tools.qa.history_reader_restart"


def serve(directory, fd):
    import uvicorn
    from fastapi.staticfiles import StaticFiles
    from backend import afsim_history, main

    main.app.mount("/preview", StaticFiles(directory=directory / "dist", html=True))
    with (patch.object(main.harness_engine, "ask_xuanji", side_effect=AssertionError("unexpected model")) as model,
          patch.object(afsim_history, "execute", side_effect=AssertionError("unexpected simulator")) as simulator):
        uvicorn.run(main.app, fd=fd, log_level="warning")
        model.assert_not_called()
        simulator.assert_not_called()


@contextmanager
def backend(directory, stage):
    env = {"PATH":os.defpath, "HOME":str(directory), "LANG":"C.UTF-8",
           "GENTACTIX_NATIVE_RUNTIME":"0"}
    for name in ("SESSION_DIR", "TRACE_DIR", "ROLE_INDEX", "LLM_CONFIG", "VAULT_KEY_FILE", "DSH_HOME", "DSH_WORKSPACE"):
        env["GENTACTIX_" + name] = str(directory / name.lower())
    with socket.socket() as listener, (directory / f"{stage}.log").open("w") as log:
        listener.bind(("127.0.0.1", 0))
        fd = listener.fileno()
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        proc = subprocess.Popen([sys.executable, "-m", MODULE, "--serve", str(directory), "--fd", str(fd)],
                                cwd=ROOT, pass_fds=(fd,), env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"Backend exited. See {log.name}")
                try:
                    with urlopen(origin + "/api/battles", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError(f"Backend startup timed out. See {log.name}")
            yield origin
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
            try:
                code = proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            if code:
                raise RuntimeError(f"Backend exited with {code}. See {log.name}")


def cases_for(profiles=None):
    from gentactix import historical_initial, history_replay

    catalog = {row["profile_id"]: row["battle"] for row in historical_initial.catalog()}
    cases = []
    for selection in catalog if profiles is None else profiles:
        profile, separator, requested_version = selection.partition("@")
        battle = catalog[profile]
        version = requested_version if separator else history_replay.sealed_version_inventory(battle)["latest_registered_version"]
        if not version:
            raise ValueError(f"Missing archive version for {profile}")
        pack = history_replay.pin(battle, version=version)["pack"]
        cases.append(dict(profile=profile, battle=battle, version=version, total=len(pack["events"]),
                          coverage=historical_initial.definition(battle, version)["coverage"],
                          dates=[(event["date_label"], event["precision"]) for event in pack["events"]],
                          entries=[event["event"] for event in pack["events"]]))
    return cases


def build_preview(directory):
    with (directory / "build.log").open("w") as log:
        subprocess.run(["npm", "run", "build", "--", "--base=/preview/", "--outDir", str(directory / "dist")],
                       cwd=ROOT / "frontend", stdout=log, stderr=log, check=True)


def exercise_group(directory, cases):
    (directory / "cases.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    failed = []
    for stage in ("start", "restore"):
        with backend(directory, stage) as origin:
            with (directory / f"{stage}-browser.log").open("w") as log:
                completed = subprocess.run(
                    ["node", str(Path(__file__).with_suffix(".cjs")), str(directory), origin, stage],
                    cwd=ROOT, stdout=log, stderr=log, timeout=600,
                )
            if completed.returncode:
                failed.append(stage)
    return failed


def output_directory(out, prefix):
    qa_root = ROOT / ".cache/qa"
    qa_root.mkdir(parents=True, exist_ok=True)
    if out is None:
        return Path(tempfile.mkdtemp(prefix=prefix, dir=qa_root))
    out.mkdir(parents=True, exist_ok=False)
    return out.resolve()


def run(profiles, out=None):
    directory = output_directory(out,"reader-restart-")
    print(directory, flush=True)
    build_preview(directory)
    failed = exercise_group(directory,cases_for(profiles))
    if failed:
        raise RuntimeError(f"Reader browser stages failed: {', '.join(failed)}. See {directory}")


def run_catalog(out=None, jobs=3):
    directory = output_directory(out,"reader-catalog-")
    print(directory,flush=True)
    cases = cases_for()
    print(f"{len(cases)} archival readers / {sum(row['total'] for row in cases)} entries",flush=True)
    build_preview(directory)
    size = 6
    groups = [[] for _ in range((len(cases)+size-1)//size)]
    for case in sorted(cases,key=lambda row:row['total'],reverse=True):
        target = min((group for group in groups if len(group)<size),key=lambda group:sum(row['total'] for row in group))
        target.append(case)
    failures = {}
    coverage = {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        running = {}
        for index,group in enumerate(groups,1):
            folder = directory/f"batch-{index:02}"
            folder.mkdir()
            (folder/"dist").symlink_to(directory/"dist",target_is_directory=True)
            running[pool.submit(exercise_group,folder,group)] = (folder,group)
        for task in as_completed(running):
            folder,group = running[task]
            try:
                failed = task.result()
                if failed:
                    failures[folder.name] = failed
            except Exception as exc:
                failures[folder.name] = [str(exc)]
            verified = 0
            for row in group:
                stem = row['profile']+'@'+row['version']
                path = folder/(stem+'-complete.json')
                if not path.is_file():
                    continue
                receipt = json.loads(path.read_text(encoding='utf-8'))
                assert receipt['profile']==row['profile'] and receipt['version']==row['version']
                assert receipt['total']==receipt['entry']==row['total'] and receipt['page_errors']==0
                assert receipt['midpoint']==(row['total']+1)//2
                assert (folder/(stem+'-end.png')).is_file()
                coverage[row['profile']] = {**receipt,'evidence':folder.name}
                verified += 1
            print(f"{folder.name} {verified}/{len(group)} complete",flush=True)
            (directory/"coverage.json").write_text(json.dumps(coverage,indent=2)+'\n',encoding="utf-8")
    report = {"catalog_profiles":len(cases),"catalog_entries":sum(row['total'] for row in cases),
              "verified_profiles":len(coverage),"verified_entries":sum(row['total'] for row in coverage.values()),
              "failures":failures}
    (directory/"result.json").write_text(json.dumps(report,indent=2)+'\n',encoding="utf-8")
    print(json.dumps(report),flush=True)
    if failures or len(coverage)!=len(cases):
        raise RuntimeError(f"Catalogue run incomplete. See {directory}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--profile", action="append", help="Profile or profile@version to exercise; may be repeated")
    parser.add_argument("--all",action="store_true",help="Exercise the latest registered edition for every profile")
    parser.add_argument("--jobs",type=int,choices=range(1,5),default=3,help="Parallel isolated batches for --all")
    parser.add_argument("--out",type=Path,help="Use a new directory for the evidence files")
    args = parser.parse_args()
    if args.serve is None:
        if args.all and args.profile:
            parser.error("--all and --profile are mutually exclusive")
        if args.all:
            run_catalog(args.out,args.jobs)
        else:
            run(args.profile or ["AJ09-changsha2", "LM15-reunion"],args.out)
    else:
        serve(args.serve, args.fd)
