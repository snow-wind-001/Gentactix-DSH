"""Read-only frontend smoke probe used by the four-hour handoff.

It never builds, installs, starts a server, or mutates a session.  Browser
interaction remains a per-campaign acceptance step; this probe records static
bundle integrity, an optional local frontend health endpoint, and a read-only
historical catalogue summary.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".cache/qa/periodic-frontend"
TZ = ZoneInfo("Asia/Shanghai")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def http_probe(url: str) -> dict:
    try:
        request = urllib.request.Request(url, headers={"Accept": "text/html,application/json"})
        with urllib.request.urlopen(request, timeout=3) as response:
            body = response.read(4096)
            return {"url": url, "ok": 200 <= response.status < 400,
                    "status": response.status, "bytes_sampled": len(body)}
    except Exception as exc:  # read-only diagnostic; do not fail the handoff task
        return {"url": url, "ok": False, "error": type(exc).__name__}


def historical_readiness_probe() -> dict:
    """Summarize source coverage without promoting any field to a live fact."""
    try:
        from tools import freeze_replay_sources
        from tools.qa import campaign_readiness_audit
        from tools.qa.history_process_audit import (
            UNIT_FACT_EVIDENCE_PRIORITIES, audit as process_audit, event_review_totals,
            phase_event_date_review_totals, phase_event_date_totals,
        )

        report = campaign_readiness_audit.audit()
        latest = report["latest"]
        defaults = report["defaults"]
        process_rows = process_audit()
        try:
            replay_seals = {"status": "pass", **freeze_replay_sources.run(check=True)}
        except (OSError, ValueError) as exc:
            replay_seals = {"status": "attention", "error": str(exc)}
        replay_pin_errors = [
            {"battle": row["battle"], "error": association["pin_error"]}
            for row in process_rows
            if (association := row["event_association"])["pin_error"] is not None
        ]
        latest_process = {
            "unresolved_event_keys": sum(
                r["event_association"]["source_events_unresolved_keys"] for r in process_rows),
            "invalid_event_bindings": sum(
                r["event_association"]["source_events_invalid_bindings"] for r in process_rows),
            "unit_fact_gaps": sum(r["event_association"]["unit_fact_gap_count"] for r in process_rows),
            "operation_scope_gaps": sum(r["event_association"]["operation_scope_gap_count"] for r in process_rows),
            "hierarchy_overlap_candidates": sum(
                r["event_association"]["hierarchy_overlap_candidate_count"] for r in process_rows),
            "hierarchy_overlap_unresolved": sum(
                r["event_association"].get("hierarchy_overlap_unresolved_count", 0)
                for r in process_rows),
            "coordinate_references": sum(
                r["event_association"]["operations_with_position_references"] for r in process_rows),
            "full_campaign_model": all(
                r["capabilities"]["executable_template"]["full_campaign_model"] for r in process_rows),
        }
        release_reasons = []
        if report["unexpected_template_errors"]:
            release_reasons.append("历史档案的版本绑定或模板校验失败")
        if latest["coverage_all_true"] != latest["profiles"]:
            release_reasons.append("历史编制/开局部署/实力覆盖未全部完成")
        if latest_process["unit_fact_gaps"]:
            release_reasons.append("单位人员、装备或位置事实仍有缺口")
        if latest_process["operation_scope_gaps"]:
            release_reasons.append("事件操作仍有未声明投入范围")
        if latest_process["hierarchy_overlap_unresolved"]:
            release_reasons.append("存在父子编制重叠候选待人工消歧")
        if not latest_process["full_campaign_model"]:
            release_reasons.append("完整会战模型尚未被声明为可执行")
        window_binding_lag = report.get("window_binding_lag", [])
        if window_binding_lag:
            release_reasons.append("存在最新会战窗口仍绑定旧历史初态版本")
        if replay_pin_errors:
            release_reasons.append("存在无法冻结的历史回放来源包")
        if replay_seals["status"] != "pass":
            release_reasons.append("历史回放封存登记缺失或校验失败")
        if latest_process["unresolved_event_keys"]:
            release_reasons.append("存在未解析到所选档案版本的回放事件键")
        if latest_process["invalid_event_bindings"]:
            release_reasons.append("存在未通过校验的史料事件或文书关联")
        return {
            "status": "attention" if (report["unexpected_template_errors"]
                or replay_pin_errors or latest_process["unresolved_event_keys"]
                or latest_process["invalid_event_bindings"]
                or replay_seals["status"] != "pass") else "pass",
            "replay_seals": replay_seals,
            "latest": {
                "profiles": latest["profiles"], "nodes": latest["nodes"],
                "phases": latest["phases"], "template_ready_phases": latest["template_ready_phases"],
                "process_ready_phases": latest["process_ready_phases"],
                "campaign_selection_ready": latest["campaign_selection_ready"],
                "coverage_all_true": latest["coverage_all_true"],
                "non_null_facts": latest["non_null_facts"],
                "children_coverage": latest["children_coverage"],
                "scoped_measurements": latest["scoped_measurements"],
            },
            "default": {
                "profiles": defaults["profiles"], "nodes": defaults["nodes"],
                "phases": defaults["phases"], "template_ready_phases": defaults["template_ready_phases"],
                "process_ready_phases": defaults["process_ready_phases"],
                "campaign_selection_ready": defaults["campaign_selection_ready"],
                "coverage_all_true": defaults["coverage_all_true"],
                "non_null_facts": defaults["non_null_facts"],
                "children_coverage": defaults["children_coverage"],
                "scoped_measurements": defaults["scoped_measurements"],
            },
            "unexpected_template_errors": len(report["unexpected_template_errors"]),
            "history_process": {
                "battles": len(process_rows),
                "source_events": sum(r["event_association"]["source_event_count"] for r in process_rows),
                "events_with_keys": sum(r["event_association"]["source_events_with_event_key"] for r in process_rows),
                "events_bound": sum(r["event_association"]["source_events_bound"] for r in process_rows),
                "archive_documents": sum(r["event_association"]["source_archive_documents"] for r in process_rows),
                "events_unbound": sum(r["event_association"]["source_events_unbound"] for r in process_rows),
                "event_review_counts": event_review_totals(process_rows),
                "unbound_events_missing_source_locator": sum(
                    r["event_association"]["unbound_events_missing_source_locator"] for r in process_rows),
                "events_with_unresolved_keys": latest_process["unresolved_event_keys"],
                "events_with_invalid_bindings": latest_process["invalid_event_bindings"],
                "date_scope_differences": sum(
                    len(r["event_association"]["date_scope_differences"]) for r in process_rows),
                "phase_event_date_comparison_counts": phase_event_date_totals(process_rows),
                "phase_event_date_review_counts": phase_event_date_review_totals(process_rows),
                "pin_errors": replay_pin_errors,
                "operations_with_scopes": sum(r["event_association"]["operations_with_unit_scopes"] for r in process_rows),
                "operations_with_position_references": sum(
                    r["event_association"]["operations_with_position_references"] for r in process_rows),
                "hierarchy_overlap_candidates": latest_process["hierarchy_overlap_candidates"],
                "hierarchy_overlap_unresolved": latest_process["hierarchy_overlap_unresolved"],
                "phases_with_model_scope": sum(
                    r["event_association"]["phase_scopes_with_center"] for r in process_rows),
                "scope": "只读事件关联摘要；不证明逐事件部署、战损或历史效能。",
            },
            "window_binding_lag": window_binding_lag,
            "window_binding_change_counts": dict(Counter(
                row.get("change_kind", "review_required") for row in window_binding_lag)),
            "unit_fact_gaps": {
                "units": sum(r["event_association"]["units_with_fact_gaps"] for r in process_rows),
                "fields": latest_process["unit_fact_gaps"],
                "personnel": sum(r["event_association"]["fact_gap_counts"]["personnel"] for r in process_rows),
                "equipment": sum(r["event_association"]["fact_gap_counts"]["equipment"] for r in process_rows),
                "position": sum(r["event_association"]["fact_gap_counts"]["position"] for r in process_rows),
                "source_bound": sum(r["event_association"]["source_bound_fact_gap_count"] for r in process_rows),
                "evidence_scope_counts": {
                    scope: sum(r["event_association"]["fact_gap_evidence_scope_counts"][scope]
                               for r in process_rows)
                    for scope in UNIT_FACT_EVIDENCE_PRIORITIES
                },
                "priority_counts": {
                    priority: sum(r["event_association"]["unit_fact_priority_counts"][priority]
                                  for r in process_rows)
                    for priority in ("P1", "P2", "P3")
                },
                "operation_scope_gaps": sum(
                    r["event_association"]["operation_scope_gap_count"] for r in process_rows),
                "hierarchy_overlap_candidates": sum(
                    r["event_association"]["hierarchy_overlap_candidate_count"] for r in process_rows),
                "hierarchy_overlap_unresolved": sum(
                    r["event_association"].get("hierarchy_overlap_unresolved_count", 0)
                    for r in process_rows),
                "scope": "只读单位级缺口计量；不生成人数、装备或阵位。",
            },
            "process_capabilities": {
                "code_support_all": all(all(r['capabilities']['code_support'].values()) for r in process_rows),
                "battles_with_unit_scope": sum(r['capabilities']['historical_binding']['unit_scope'] for r in process_rows),
                "battles_with_named_place": sum(r['capabilities']['historical_binding']['named_place'] for r in process_rows),
                "battles_with_coordinate_reference": sum(r['capabilities']['historical_binding']['coordinate_reference'] for r in process_rows),
                "battles_with_catalog_anchor_reference": sum(
                    r['capabilities']['historical_binding']['catalog_anchor_reference'] for r in process_rows),
                "scope": "代码能力、历史绑定和模板准入分开计量；不证明历史效能完成。",
            },
            "release_readiness": {
                "status": "teaching_internal_only" if release_reasons else "historical_release_candidate",
                "reasons": release_reasons,
                "scope": "这是资料与模型准入边界，不是战役胜负判定。",
            },
            "scope": "只读结构摘要；不证明历史完整性、效能标定或真实模型通过。",
        }
    except Exception as exc:  # keep the periodic task diagnostic and bounded
        return {"status": "unavailable", "error": type(exc).__name__, "message": str(exc)[:500]}


def probe(*, static_only: bool = False) -> dict:
    frontend = ROOT / "frontend"
    dist = frontend / "dist"
    index = dist / "index.html"
    required_sources = [
        frontend / "src/App.vue",
        frontend / "src/components/LaunchScreen.vue",
        frontend / "src/components/HistoricalScenarioComposer.vue",
        frontend / "src/components/CommandCenter.vue",
        frontend / "src/components/MapView.vue",
        frontend / "src/components/HistoryReplayPanel.vue",
        frontend / "src/styles.css",
    ]
    result: dict = {
        "checked_at": datetime.now(TZ).isoformat(),
        "scope": ("read_only_static_bundle_and_optional_local_http" if static_only
                  else "read_only_static_bundle_local_http_and_historical_audit"),
        "source": {},
        "api_contract": {},
        "dist": {},
        "http": [],
        "historical_readiness": {},
        "manual_browser_evidence": [],
    }
    result["source"] = {
        "required_files": {str(p.relative_to(ROOT)): p.is_file() for p in required_sources},
        "missing": [str(p.relative_to(ROOT)) for p in required_sources if not p.is_file()],
    }
    api_source = frontend / "src/api.ts"
    api_text = api_source.read_text(encoding="utf-8", errors="replace") if api_source.is_file() else ""
    historical_source = (frontend / "src/components/HistoricalScenarioComposer.vue").read_text(
        encoding="utf-8", errors="replace") if (frontend / "src/components/HistoricalScenarioComposer.vue").is_file() else ""
    history_replay_source = (frontend / "src/components/HistoryReplayPanel.vue").read_text(
        encoding="utf-8", errors="replace") if (frontend / "src/components/HistoryReplayPanel.vue").is_file() else ""
    result["api_contract"] = {
        "source_exists": api_source.is_file(),
        "query_backend_override": "URLSearchParams(window.location.search).get('backend')" in api_text,
        "packaged_loopback_default": '"http://127.0.0.1:8700"' in api_text,
        "trailing_slash_normalized": ".replace(/\\/$/, '')" in api_text,
    }
    result["source_contract"] = {
        "historical_version_status": "historical-version-status" in historical_source,
        "window_estimate_summary": "historical-window-estimate-summary" in historical_source,
        "fact_counts": "historical-fact-counts" in historical_source,
        "native_runtime_gap": "historical-native-runtime-gap" in historical_source,
        "historical_release_boundary": "historical-release-boundary" in historical_source,
        "history_binding_status": "history-binding-status" in history_replay_source and "实时部署" in history_replay_source,
    }
    dist_files = sorted(p for p in dist.rglob("*") if p.is_file()) if dist.is_dir() else []
    scripts: list[str] = []
    if index.is_file():
        text = index.read_text(encoding="utf-8", errors="replace")
        scripts = re.findall(r'<script[^>]+src=["\']([^"\']+)', text)
    missing_assets = []
    for src in scripts:
        rel = src.split("?", 1)[0].lstrip("/")
        if rel and not (dist / rel).is_file():
            missing_assets.append(rel)
    js_files = [p for p in dist_files if p.suffix == ".js"]
    largest_js = max(js_files, key=lambda p: p.stat().st_size, default=None)
    result["dist"] = {
        "exists": dist.is_dir(),
        "index_exists": index.is_file(),
        "file_count": len(dist_files),
        "index_sha256": sha256(index) if index.is_file() else None,
        "missing_script_assets": missing_assets,
    }
    result["performance"] = {
        "largest_js": str(largest_js.relative_to(ROOT)) if largest_js else None,
        "largest_js_bytes": largest_js.stat().st_size if largest_js else None,
        "largest_js_kib": round(largest_js.stat().st_size / 1024, 1) if largest_js else None,
        "vite_warning_threshold_bytes": 500 * 1024,
        "largest_js_over_warning_threshold": bool(
            largest_js and largest_js.stat().st_size > 500 * 1024
        ),
    }
    result["historical_readiness"] = ({"status": "not_checked"} if static_only
                                      else historical_readiness_probe())
    ports = os.environ.get("GENTACTIX_FRONTEND_PROBE_PORTS", "").strip()
    for raw in filter(None, (x.strip() for x in ports.split(","))):
        try:
            port = int(raw)
            if not 1024 <= port <= 65535:
                raise ValueError("port range")
        except ValueError:
            result["http"].append({"port": raw, "ok": False, "error": "invalid_port"})
            continue
        result["http"].append({"port": port, "root": http_probe(f"http://127.0.0.1:{port}/"),
                                "health": http_probe(f"http://127.0.0.1:{port}/api/health")})
    contract_ok = all(result["api_contract"].values()) and all(result["source_contract"].values())
    history_ok = static_only or result["historical_readiness"]["status"] == "pass"
    bundle_ok = result["dist"]["index_exists"] and scripts and not missing_assets
    result["status"] = "pass" if (not result["source"]["missing"] and bundle_ok
                                 and contract_ok and history_ok) else "attention"
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", required=True)
    parser.add_argument("--static-only", action="store_true",
                        help="write current frontend checks without running the historical audit")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    result = probe(static_only=args.static_only)
    filename = "latest-static.json" if args.static_only else "latest.json"
    (OUT / filename).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
