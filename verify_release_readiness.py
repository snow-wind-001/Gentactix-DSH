"""The periodic audit must state the historical-release boundary explicitly."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gentactix import historical_initial, history_replay
from tools.qa import frontend_periodic_probe
from tools.qa.frontend_periodic_probe import historical_readiness_probe, probe


def test_static_handoff_keeps_full_audit_evidence_separate() -> None:
    with TemporaryDirectory() as directory:
        out = Path(directory)
        full_report = out / "latest.json"
        previous = '{"status":"attention","historical_readiness":{"status":"attention"}}\n'
        full_report.write_text(previous, encoding="utf-8")
        with (patch.object(frontend_periodic_probe, "OUT", out),
              patch.object(frontend_periodic_probe, "historical_readiness_probe",
                           side_effect=AssertionError("the static handoff must return promptly")),
              patch.object(frontend_periodic_probe, "http_probe",
                           side_effect=AssertionError("the handoff has no registered live service")),
              patch.dict("os.environ", {"GENTACTIX_FRONTEND_PROBE_PORTS": ""}),
              patch("sys.argv", ["frontend_periodic_probe.py", "--write", "--static-only"]),
              patch("builtins.print")):
            outcome = frontend_periodic_probe.main()
        report = json.loads((out / "latest-static.json").read_bytes())
        assert outcome in (0, 1)
        assert report["scope"] == "read_only_static_bundle_and_optional_local_http"
        assert report["historical_readiness"] == {"status": "not_checked"}
        assert "release_readiness" not in report
        assert full_report.read_text(encoding="utf-8") == previous


def test_static_handoff_reports_missing_bundle_as_attention() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        frontend = root / "frontend"
        frontend.mkdir()
        (frontend / "src").symlink_to(frontend_periodic_probe.ROOT / "frontend/src")
        with (patch.object(frontend_periodic_probe, "ROOT", root),
              patch.dict("os.environ", {"GENTACTIX_FRONTEND_PROBE_PORTS": ""})):
            result = probe(static_only=True)
        assert not result["source"]["missing"]
        assert not result["dist"]["index_exists"]
        assert result["status"] == "attention"


def test_release_boundary() -> None:
    report = historical_readiness_probe()
    assert report["status"] == "pass"
    seals = report["replay_seals"]
    assert seals["status"] == "pass"
    assert seals["profiles"] == report["latest"]["profiles"]
    assert seals["versions"] >= seals["distinct_packs"] >= seals["profiles"]
    readiness = report["release_readiness"]
    assert readiness["status"] == "teaching_internal_only"
    assert readiness["reasons"]
    assert any("完整会战模型" in reason for reason in readiness["reasons"])
    differences = report["window_binding_lag"]
    counts = report["window_binding_change_counts"]
    assert sum(counts.values()) == len(differences)
    assert counts.get("archive_only", 0) == sum(
        row["change_kind"] == "archive_only" and not row["review_fields"] for row in differences)
    process = report["history_process"]
    assert sum(process["event_review_counts"].values()) == process["events_unbound"]
    assert process["event_review_counts"]["integrity_issue"] == process["events_with_invalid_bindings"] == 0
    phase_dates = process["phase_event_date_comparison_counts"]
    assert sum(phase_dates.values()) == process["events_bound"]
    assert phase_dates["disjoint"] == 0
    assert phase_dates["within_phase"] > 0
    phase_reviews = process["phase_event_date_review_counts"]
    assert phase_reviews["reviewed"] + phase_reviews["pending"] == phase_dates["partial_overlap"]
    assert phase_reviews["stale"] == 0
    assert process["hierarchy_overlap_candidates"] >= process["hierarchy_overlap_unresolved"]
    if process["hierarchy_overlap_unresolved"] == 0:
        assert not any("父子编制重叠" in reason for reason in readiness["reasons"])
    assert report["latest"]["process_ready_phases"] == 0
    assert report["default"]["process_ready_phases"] == 0
    gaps = report["unit_fact_gaps"]
    assert gaps["units"] == sum(gaps["evidence_scope_counts"].values())
    assert gaps["fields"] == sum(gaps[field] for field in ("personnel", "equipment", "position"))
    assert gaps["source_bound"] == gaps["evidence_scope_counts"]["participant"]


def test_missing_replay_seal_cannot_be_reported_as_ready() -> None:
    registry = history_replay._read_frozen_registry()
    profile = "AJ20-reception"
    versions = registry["profiles"][profile]
    latest = max(versions, key=historical_initial.version_sort_key)
    versions.pop(latest)
    with patch.object(history_replay, "_read_frozen_registry", return_value=registry):
        with patch.dict("os.environ", {"GENTACTIX_FRONTEND_PROBE_PORTS": ""}):
            result = probe()
    assert result["status"] == "attention"
    report = result["historical_readiness"]
    assert report["status"] == "attention"
    assert report["replay_seals"] == {"status": "attention", "error": f"{profile}/{latest} 缺少封存登记"}
    battle = next(r["battle"] for r in historical_initial.catalog() if r["profile_id"] == profile)
    pin_error, = report["history_process"]["pin_errors"]
    assert pin_error["battle"] == battle
    assert f"{profile}/{latest} 缺少封存登记" in pin_error["error"]
    assert "历史回放封存登记缺失或校验失败" in report["release_readiness"]["reasons"]
    assert report["latest"]["process_ready_phases"] == 0


def test_version_integrity_error_alone_blocks_release_candidate() -> None:
    totals = dict(profiles=1, nodes=1, phases=1, template_ready_phases=0, process_ready_phases=1,
                  campaign_selection_ready=1, coverage_all_true=1, non_null_facts={},
                  children_coverage={}, scoped_measurements=0)
    audit = {
        "latest": totals, "defaults": totals, "window_binding_lag": [],
        "unexpected_template_errors": [{"profile": "AJ09-changsha2", "version": "1.1.0", "phase": "dayun_sep7",
                                         "type": "GuidanceEvidenceError", "error": "目标资料摘要不一致"}],
    }
    with (patch("tools.qa.campaign_readiness_audit.audit", return_value=audit),
          patch("tools.qa.history_process_audit.audit", return_value=[]),
          patch("tools.freeze_replay_sources.run", return_value={"profiles": 1})):
        report = historical_readiness_probe()
    assert report["status"] == "attention"
    assert report["release_readiness"]["status"] == "teaching_internal_only"
    assert report["release_readiness"]["reasons"] == ["历史档案的版本绑定或模板校验失败"]


def test_archive_only_window_difference_keeps_existing_release_gate() -> None:
    totals = dict(profiles=1, nodes=1, phases=1, template_ready_phases=1, process_ready_phases=1,
                  campaign_selection_ready=1, coverage_all_true=1, non_null_facts={},
                  children_coverage={}, scoped_measurements=0)
    audit = {
        "latest": totals, "defaults": totals, "unexpected_template_errors": [],
        "window_binding_lag": [{"id": "sample", "change_kind": "archive_only", "review_fields": []}],
    }
    with (patch("tools.qa.campaign_readiness_audit.audit", return_value=audit),
          patch("tools.qa.history_process_audit.audit", return_value=[]),
          patch("tools.freeze_replay_sources.run", return_value={"profiles": 1})):
        report = historical_readiness_probe()
    assert report["window_binding_change_counts"] == {"archive_only": 1}
    assert report["release_readiness"]["status"] == "teaching_internal_only"
    assert report["release_readiness"]["reasons"] == ["存在最新会战窗口仍绑定旧历史初态版本"]


if __name__ == "__main__":
    test_static_handoff_keeps_full_audit_evidence_separate()
    test_static_handoff_reports_missing_bundle_as_attention()
    test_release_boundary()
    test_missing_replay_seal_cannot_be_reported_as_ready()
    test_version_integrity_error_alone_blocks_release_candidate()
    test_archive_only_window_difference_keeps_existing_release_gate()
    print("release readiness boundary: pass")
