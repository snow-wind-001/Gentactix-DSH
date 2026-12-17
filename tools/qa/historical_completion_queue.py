"""Build a read-only, source-aware queue for historical archive completion.

The queue ranks current latest archive versions. It never writes historical
facts, changes the default version, or claims that a parameterized template is
historically calibrated.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.qa import campaign_readiness_audit, history_process_audit
from gentactix import historical_initial, historical_links, history_replay
from gentactix.historical_reviews import (
    parent_review_states, read_parent_source_reviews, resolve_parent_source_reviews,
)


def figure_inventory(frozen: list[dict], editorial: list[dict], measurement_links=None) -> list[dict]:
    """Compare complete records, including source and scope, without reconciling their values."""
    measurement_links = measurement_links or {}
    editorial_ids = {row["id"] for row in editorial if "id" in row}

    def key(row):
        values = {key: value for key, value in row.items() if key != "archive_entry_id"}
        reference = measurement_links.get(row.get("id"))
        if reference and row["id"] not in editorial_ids and row.get("archive_entry_id") == reference["document_id"]:
            original = {key: value for key, value in values.items() if key != "id"}
            if history_replay._digest(original) == reference["figure_digest"]:
                values = original
        return json.dumps(values, ensure_ascii=False, sort_keys=True)

    editorial_matches = Counter(map(key, editorial))
    frozen_matches = Counter(map(key, frozen))
    inventory = []
    for origin, figures, other in (("frozen_only", frozen, editorial_matches),
                                   ("editorial_only", editorial, frozen_matches)):
        for figure in figures:
            identity = key(figure)
            present_in_both = other[identity] > 0
            if present_in_both:
                other[identity] -= 1
                if origin == "editorial_only":
                    continue
            sources = figure["sources"]
            locators = figure.get("source_locator", {})
            located = {identity for identity, location in locators.items()
                       if isinstance(location, str) and location.strip()}
            missing = [source["id"] for source in sources if source["id"] not in located]
            if not sources:
                locator_status = "no_source"
            elif not missing:
                locator_status = "complete"
            elif len(missing) < len(sources):
                locator_status = "partial"
            else:
                locator_status = "missing"
            inventory.append({
                "origin": "both" if present_in_both else origin,
                "archive_entry_id": figure.get("archive_entry_id"),
                **{name: figure.get(name) for name in
                   ("side", "metric", "value", "qualifier", "scope", "note", "evidence_status")},
                "locator_status": locator_status,
                "missing_source_ids": missing,
                "source_locator": locators,
                "source_urls": {source["id"]: source.get("url") for source in sources},
            })
    return inventory


def parent_coverage_review(definition: dict, edition_review=None) -> list[dict]:
    """List unresolved archival membership with the exact edition's references."""
    units = {unit["id"]: unit for unit in definition["units"]}
    sources = definition["sources"]
    coverage = historical_initial.direct_children_coverage(units.values())
    notes = resolve_parent_source_reviews(definition, edition_review, coverage=coverage)
    source_states = parent_review_states(coverage, notes)
    phase_relationships = historical_links.phase_relationships(definition)

    def citations(references):
        return [{**ref, "title": sources[ref["source_id"]]["title"],
                 "url": sources[ref["source_id"]]["url"]} for ref in references]

    rows = []
    for identity, source_state in source_states.items():
        parent = coverage[identity]
        unit = units[identity]
        children = parent["registered_direct_children"]
        if parent.get("declared_coverage_status") == "complete":
            status = "unbound_complete_declaration"
            action = "核对旧完整声明的史料范围及直属名单。"
        elif not children:
            status = "direct_list_missing"
            action = "从覆盖引文核对是否载有直属名单。"
        elif parent["coverage_status"] == "undeclared":
            status = "coverage_undeclared"
            action = "查明已有名单的统计范围并登记覆盖出处。"
        else:
            status = "scope_needs_review"
            action = "核对名录的适用范围及未列下级。"
        scope_review = notes.get(identity)
        if scope_review:
            if source_state == "source_uncertain":
                action = "复核原件或同日期名册，确认所列番号与隶属关系。"
            elif status == "direct_list_missing":
                action = "所引范围已核，另找能确认直属名单的材料。"
            elif status == "scope_needs_review":
                action = "所引范围已核，另查未列下级的直属材料。"
        rows.append({
            **{key: parent[key] for key in ("parent_id", "parent_name", "coverage_status", "coverage_scope",
                                            "unlisted_membership_unknown")},
            "declared_coverage_status": unit.get("children_coverage", {}).get("status"),
            "review_status": status,
            "review_action": action,
            "source_review_state": source_state,
            "source_scope_review": scope_review,
            "registered_direct_child_count": len(children),
            "phase_relationships": phase_relationships.get(parent["parent_id"], []),
            "registered_direct_children": [
                {**child, "identity_sources": citations(units[child["id"]]["evidence"])}
                for child in children
            ],
            "coverage_sources": citations(parent["coverage_evidence"]),
            "parent_identity_sources": citations(unit["evidence"]),
        })
    return rows


def _unit_document_place_review(identity, place_label, event, comparison):
    matches = [row for row in comparison["unit_place_mentions"]
               if row["unit_id"] == identity and row["place"] == place_label]
    labels = [place["name"] for place in event["event_places"]]
    relation = ("named_place_same_source" if matches else
                "same_name_without_scoped_source" if place_label in labels else "unit_context_only")
    return {
        "place_relation": relation,
        "event_place_labels": labels,
        "place_evidence": [source for row in matches for source in row["sources"]],
        "position_review_status": history_replay.document_position_review_status(matches, [comparison]),
        "deployment_verified": False,
    }


def unit_fact_provenance(initial: dict, frozen: dict, phase_evidence: dict, gaps: list[dict]) -> dict:
    """Locate leads for missing facts within their own frozen archive."""
    definition = initial["definition"]
    sources = definition["sources"]
    frames = frozen["events"]
    documents = {frame["archive_entry_id"]: (index, frame) for index, frame in enumerate(frames, 1)
                 if "archive_entry_id" in frame}
    measurement_links = definition.get("archive_measurement_figures", {})
    missing = {row["id"] for row in gaps}

    def citations(evidence):
        return [{**ref, "title": sources[ref["source_id"]]["title"],
                 "url": sources[ref["source_id"]]["url"]} for ref in evidence]

    rows = {
        unit["id"]: {"identity_evidence": citations(unit["evidence"]), "phase_presence": [],
                     "events": [], "documents": [], "measurements": []}
        for unit in definition["units"] if unit["id"] in missing
    }
    operations_by_phase = {phase["id"]: {op["id"]: op for op in phase.get("operations", [])}
                           for phase in definition["phases"]}
    for phase in definition["phases"]:
        phase_id = phase["id"]
        operations = operations_by_phase[phase_id]
        address = {"phase_id": phase_id, "phase_label": phase["label"], "phase_date": phase["date"]["label"],
                   "phase_archive_only": bool(phase.get("archive_only"))}
        for unit in phase_evidence[phase_id]["units"]:
            if unit["unit_id"] not in rows:
                continue
            row = rows[unit["unit_id"]]
            if presence := unit["presence"]:
                row["phase_presence"].append({**address, "status": presence["status"],
                                              "evidence": citations(presence["evidence"])})
            for ref in unit["event_refs"]:
                operation = operations[ref["operation_id"]]
                entry_number = ref["entry_number"]
                scope = (operation.get("unit_scopes") or {}).get(unit["unit_id"], {})
                row["events"].append({
                    **address, "operation_id": operation["id"], "operation_kind": operation["kind"],
                    "operation_date": operation["date"], "entry_number": entry_number,
                    "replay_bound": ref["replay_bound"],
                    "replay_date_label": frames[entry_number - 1]["date_label"] if entry_number else None,
                    "extent": ref["extent"], "scope": scope.get("scope"),
                    "evidence": citations(ref["evidence"]),
                    "event_places": [
                        {"name": place["name"], "coordinate_reference": place["position"] is not None,
                         "evidence": citations(place["evidence"])} for place in operation["places"]
                    ],
                })
        for measurement in phase.get("measurements", []):
            identities = [identity for identity in measurement["unit_ids"] if identity in rows]
            if not identities:
                continue
            detail = {**address, "measurement_id": measurement["id"],
                      **{field: measurement[field] for field in (
                          "date", "metric", "statistic", "quantity", "population", "limitations", "unit_ids")},
                      "evidence": citations(measurement["evidence"])}
            if link := measurement_links.get(measurement["id"]):
                number, frame = documents[link["document_id"]]
                detail["document"] = {"archive_entry_id": link["document_id"], "entry_number": number,
                                      "date_label": frame["date_label"]}
            for identity in identities:
                rows[identity]["measurements"].append(detail)
    bound_events = {identity: {event["entry_number"]: event for event in row["events"] if event["replay_bound"]}
                    for identity, row in rows.items()}
    comparisons = {}
    for cursor, reference in history_replay._archive_reference_index(frozen, initial).items():
        places = reference.get("document_places", [])
        if not places:
            continue
        frame = frames[cursor]
        document = {"entry_number": cursor + 1, "date_label": frame["date_label"],
                    "sources": history_replay.event_citations(frame), **reference}
        for place in places:
            for mention in place.get("unit_mentions", []):
                identity = mention.get("roster_unit_id")
                if identity not in rows:
                    continue
                # A document may be linked to events about several different units.
                # Include context only where both entries explicitly link to this unit.
                linked_events = []
                for context in reference.get("related_context", []):
                    event = bound_events[identity].get(context["cursor"] + 1)
                    if event:
                        pair = (cursor, context["cursor"])
                        if pair not in comparisons:
                            operation = operations_by_phase[event["phase_id"]][event["operation_id"]]
                            comparisons[pair] = history_replay.event_document_comparison(
                                frames[context["cursor"]], operation,
                                {**context, "id": frame["archive_entry_id"]}, document)
                        linked_events.append({
                            "operation_id": event["operation_id"], "phase_id": event["phase_id"],
                            "entry_number": event["entry_number"], "date_label": context["date_label"],
                            "extent": event["extent"], "relation": context.get("relation", "same_source"),
                            "note": context["note"], "evidence": context["sources"],
                            **_unit_document_place_review(identity, place["name"], event, comparisons[pair]),
                        })
                rows[identity]["documents"].append({
                    "archive_entry_id": frames[cursor]["archive_entry_id"], "entry_number": cursor + 1,
                    "date_label": frames[cursor]["date_label"], "place": place["name"], "place_scope": place["scope"],
                    "scope": mention["scope"], "evidence": mention["sources"], "linked_events": linked_events,
                })
    return rows


def build_parent_source_queue() -> list[dict]:
    """Validate the latest edition and its sealed evidence, without readiness audits."""
    source_reviews = read_parent_source_reviews()
    frozen_registry = history_replay._read_frozen_registry()
    rows = []
    for record in historical_initial.catalog():
        if record['status'] != 'profiled':
            continue
        profile, battle = record['profile_id'], record['battle']
        folder = historical_initial.DATA_ROOT / profile
        versions = {path.stem for path in folder.glob('*.json')}
        sealed = frozen_registry['profiles'].get(profile, {})
        if not isinstance(sealed, dict):
            raise ValueError(f'{profile} 的封存版本索引非法')
        # Check the latest edition even if it exists only on disk or only in
        # the registry. Neither case should silently report an older edition.
        versions.update(sealed)
        if not versions:
            raise ValueError(f'{profile} 缺少可核的历史初态版本')
        version = max(versions, key=historical_initial.version_sort_key)
        try:
            definition, definition_hash = historical_initial._definition_from_catalog_row(
                record, version, with_digest=True)
            initial = {'profile_id': profile, 'version': version, 'definition': definition,
                       'definition_hash': definition_hash}
            pack = history_replay._frozen_pack(battle, initial, frozen_registry)
            if pack is None:
                raise ValueError('缺少封存来源包登记')
            review = parent_coverage_review(definition, source_reviews.get(profile, {}).get(version))
        except ValueError as exc:
            raise ValueError(f'{profile}/{version} 编制出处复核失败：{exc}') from exc
        rows.append({'battle': battle, 'profile_id': profile, 'version': version,
                     'initial_definition_hash': definition_hash, 'frozen_source_hash': pack['dataset_hash'],
                     'parent_coverage_review': review})
    return sorted(rows, key=lambda row: row['profile_id'])


def build_queue() -> list[dict]:
    source_reviews = read_parent_source_reviews()
    report = campaign_readiness_audit.audit()
    frozen_registry = history_replay._read_frozen_registry()
    rows = []
    for record in report["versions"]:
        if not record["is_latest"]:
            continue
        definition = historical_initial.definition(record["battle"], record["version"])
        initial = {"profile_id": record["id"], "version": record["version"], "definition": definition,
                   "definition_hash": historical_initial.digest(definition)}
        frozen = history_replay._frozen_pack(record["battle"], initial, frozen_registry)
        if frozen is None:
            raise ValueError(f"{record['id']}/{record['version']} 缺少封存登记，不能审核已发布数字")
        editorial = history_replay.dataset(record["battle"])
        operation_scope_gaps, hierarchy_overlap_gaps = history_process_audit.operation_scope_audit(definition)
        bound_frames = {}
        bound_operations = set()
        for number, event in enumerate(frozen["events"], start=1):
            if binding := event.get("historical_binding"):
                identity = binding["operation_id"]
                bound_operations.add(identity)
                bound_frames.setdefault(binding["phase_id"], []).append({
                    "operation_id": identity, "entry_number": number,
                })
        unit_fact_gaps = history_process_audit.unit_fact_review_rows(definition, bound_operations)
        unit_fact_gaps.sort(key=lambda row: row["fact_priority"])
        phase_evidence = history_process_audit.phase_unit_evidence(definition, bound_frames)
        scope_counts = history_process_audit.unit_fact_scope_counts(unit_fact_gaps)
        parent_review = parent_coverage_review(
            definition, source_reviews.get(record["id"], {}).get(record["version"]))
        parent_source_counts = Counter(row["source_review_state"] for row in parent_review)
        fact_gap_counts = {field: sum(field in unit["missing"] for unit in unit_fact_gaps)
                           for field in history_process_audit.UNIT_FACT_FIELDS}
        position_kinds = record['position_kinds']
        known_position = position_kinds.get('unit_position', 0)
        ready_phases = sum(bool(phase["template_ready"]) for phase in record["phases"])
        measurements = record["scoped_measurements"]["count"]
        campaign_ready = bool(record["campaign_selection"]["selection_ready"])
        coverage_complete = all(record["coverage"].get(key, False) for key in (
            "order_of_battle_complete", "opening_deployment_complete", "strength_complete"))
        if coverage_complete:
            priority = "P0"
        elif ready_phases and measurements:
            priority = "P1"
        elif ready_phases or campaign_ready:
            priority = "P2"
        else:
            priority = "P3"
        blockers = []
        if record["non_null_facts"]["personnel"] == 0:
            blockers.append("人员事实缺载")
        if record["non_null_facts"]["equipment"] == 0:
            blockers.append("装备事实缺载")
        if known_position < record["nodes"]:
            blockers.append("部署事实不完整")
        if not coverage_complete:
            blockers.append("覆盖声明不完整")
        coverage = record["children_coverage"]
        if parent_review:
            blockers.append("下级覆盖仍有部分/未知项")
        next_step = ("先逐节点登记下级覆盖与余部，再逐单位绑定同日到场、兵力、装备和部署来源"
                     if (ready_phases or campaign_ready) and parent_review
                     else "逐单位绑定同日到场、兵力、装备和部署来源"
                     if ready_phases or campaign_ready else "先建立可核局部阶段和来源绑定")
        rows.append({
            "priority": priority,
            "battle": record["battle"],
            "profile_id": record["id"],
            "version": record["version"],
            "nodes": record["nodes"],
            "template_ready_phases": ready_phases,
            "scoped_measurements": measurements,
            "frozen_source_hash": frozen["dataset_hash"],
            "initial_definition_hash": initial["definition_hash"],
            "figure_inventory": figure_inventory(
                frozen["figures"], editorial["figures"] + history_replay.archive_figure_rows(definition),
                definition.get("archive_measurement_figures")),
            "campaign_selection_ready": campaign_ready,
            "coverage_complete": coverage_complete,
            "coverage_complete_nodes": coverage["complete"],
            "coverage_partial_nodes": coverage["partial"],
            "coverage_unknown_nodes": coverage["unknown"],
            "coverage_undeclared_nodes": coverage["undeclared"],
            "parent_coverage_review_count": len(parent_review),
            "parent_coverage_source_review_count": len(parent_review) - parent_source_counts["unreviewed"],
            "parent_source_scope_reviewed_count": parent_source_counts["scope_reviewed"],
            "parent_source_uncertain_count": parent_source_counts["source_uncertain"],
            "parent_source_unreviewed_count": parent_source_counts["unreviewed"],
            "parent_coverage_review": parent_review,
            "known_personnel": record["non_null_facts"]["personnel"],
            "known_equipment": record["non_null_facts"]["equipment"],
            "known_position": known_position,
            "position_area_reference_count": position_kinds.get('deployment_area_reference', 0),
            "unit_fact_gap_count": len(unit_fact_gaps),
            "fact_gap_counts": fact_gap_counts,
            "source_bound_fact_gap_count": scope_counts["participant"],
            "fact_gap_evidence_scope_counts": scope_counts,
            "unit_fact_gaps": unit_fact_gaps,
            "unit_fact_provenance": unit_fact_provenance(initial, frozen, phase_evidence, unit_fact_gaps),
            "phase_unit_evidence": phase_evidence,
            "operation_scope_gap_count": len(operation_scope_gaps),
            "operation_scope_gaps": operation_scope_gaps,
            "hierarchy_overlap_candidate_count": len(hierarchy_overlap_gaps),
            "hierarchy_overlap_unresolved_count": sum(
                candidate["disposition"] != "reference_declared"
                for candidate in hierarchy_overlap_gaps),
            "hierarchy_overlap_candidates": hierarchy_overlap_gaps,
            "blockers": blockers,
            "next_step": next_step,
        })
    rows.sort(key=lambda row: (row["priority"], -row["scoped_measurements"],
                               -row["template_ready_phases"], row["battle"]))
    return rows


def write_parent_coverage_csv(path: Path, rows: list[dict], *, only_source_followup: bool = False) -> None:
    """Write the same pinned records, with an optional editorial follow-up filter."""
    identity_fields = ["battle", "profile_id", "version", "initial_definition_hash", "frozen_source_hash"]
    detail_fields = ["parent_id", "parent_name", "coverage_status", "declared_coverage_status",
                     "coverage_scope", "unlisted_membership_unknown", "registered_direct_child_count",
                     "review_status", "review_action", "source_review_state"]
    source_fields = ["coverage_sources", "parent_identity_sources", "registered_direct_children",
                     "phase_relationships", "source_scope_review"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=identity_fields + detail_fields + source_fields)
        writer.writeheader()
        for row in rows:
            identity = {key: row[key] for key in identity_fields}
            for entry in row["parent_coverage_review"]:
                if only_source_followup and entry["source_review_state"] not in {"source_uncertain", "unreviewed"}:
                    continue
                writer.writerow({
                    **identity, **{key: entry.get(key) for key in detail_fields},
                    **{key: json.dumps(entry[key], ensure_ascii=False) for key in source_fields},
                })


def _write_parent_source_report(output: Path, rows: list[dict]) -> dict:
    parent_path = output.with_name('parent-coverage-review.csv')
    followup_path = output.with_name('parent-source-followup.csv')
    if output in (parent_path, followup_path):
        raise ValueError('编制出处 JSON 路径不能与 CSV 路径同名')
    counts = Counter(entry['source_review_state'] for row in rows for entry in row['parent_coverage_review'])
    totals = {key: counts[key] for key in ('scope_reviewed', 'source_uncertain', 'unreviewed')}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({
        'format': 'historical-parent-source-queue-1',
        'scope': '只审核各档最新版的编制出处。未核历史版本、效能、模型或实际到场。',
        'source_review_counts': totals,
        'rows': rows,
    }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    write_parent_coverage_csv(parent_path, rows)
    write_parent_coverage_csv(followup_path, rows, only_source_followup=True)
    return {'rows': len(rows), 'source_review_counts': totals, 'output': str(output),
            'parent_coverage_review_csv': str(parent_path), 'parent_source_followup_csv': str(followup_path)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    parser.add_argument('--parent-source-only', action='store_true',
                        help='Only verify latest editions and export the two parent-source review CSVs')
    args = parser.parse_args()
    if args.parent_source_only:
        output = args.output or ROOT / '.cache/qa/current-parent-source-audit/parent-source-review.json'
        print(json.dumps(_write_parent_source_report(output, build_parent_source_queue()), ensure_ascii=False))
        return 0
    if args.output is None:
        args.output = ROOT / '.cache/qa/current-campaign-audit/historical-completion-queue.json'
    rows = build_queue()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "format": "historical-completion-queue-1",
        "scope": "只读排序；不证明史实完整性、效能标定或真实模型通过。",
        "rows": rows,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    csv_path = args.output.with_suffix(".csv")
    nested = {"figure_inventory", "phase_unit_evidence", "parent_coverage_review", "unit_fact_provenance"}
    fields = [key for key in rows[0] if key not in nested] if rows else []
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({**{key: row[key] for key in fields}, "blockers": "；".join(row["blockers"])})
    figure_path = args.output.with_name("figure-review.csv")
    with figure_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["battle", "profile_id", "version", "frozen_source_hash", "origin", "side", "metric",
                  "value", "qualifier", "scope", "note", "evidence_status", "locator_status",
                  "missing_source_ids", "source_locator", "source_urls", "archive_entry_id"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            identity = {field: row[field] for field in fields[:4]}
            for figure in row["figure_inventory"]:
                data = {**identity, **figure}
                for field in ("value", "missing_source_ids", "source_locator", "source_urls"):
                    data[field] = json.dumps(data[field], ensure_ascii=False)
                writer.writerow(data)
    scope_gap_path = args.output.with_name("operation-scope-gaps.csv")
    with scope_gap_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["battle", "profile_id", "version", "operation_id", "phase_id",
                  "scope_status", "missing_unit_ids"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            for gap in row["operation_scope_gaps"]:
                writer.writerow({"battle": row["battle"], "profile_id": row["profile_id"],
                                 "version": row["version"], "operation_id": gap["operation_id"],
                                 "phase_id": gap["phase_id"], "scope_status": gap["scope_status"],
                                 "missing_unit_ids": "、".join(gap["missing_unit_ids"])})
    overlap_path = args.output.with_name("hierarchy-overlap-candidates.csv")
    with overlap_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["battle", "profile_id", "version", "operation_id", "phase_id",
                  "parent_id", "child_id", "disposition"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            for candidate in row["hierarchy_overlap_candidates"]:
                writer.writerow({"battle": row["battle"], "profile_id": row["profile_id"],
                                 "version": row["version"], **{field: candidate.get(field) for field in fields[3:]}})
    phase_units_path = args.output.with_name("phase-unit-review.csv")
    with phase_units_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["battle", "profile_id", "version", "frozen_source_hash", "phase_id", "unit_id",
                  "name", "team", "declared_presence", "event_scope", "presence_evidence", "event_refs"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            identity = {field: row[field] for field in fields[:4]}
            for phase_id, stage in row["phase_unit_evidence"].items():
                for unit in stage["units"]:
                    presence = unit["presence"] or {}
                    writer.writerow({**identity, "phase_id": phase_id,
                                     **{field: unit[field] for field in ("unit_id", "name", "team", "event_scope")},
                                     "declared_presence": presence.get("status"),
                                     "presence_evidence": json.dumps(presence.get("evidence", []), ensure_ascii=False),
                                     "event_refs": json.dumps(unit["event_refs"], ensure_ascii=False)})
    unit_facts_path = args.output.with_name("unit-fact-review.csv")
    with unit_facts_path.open("w", encoding="utf-8-sig", newline="") as handle:
        archive_fields = ["battle", "profile_id", "version", "initial_definition_hash", "frozen_source_hash"]
        gap_fields = ["name", "team", "echelon", "parent_id", "children_coverage", "evidence_scope", "fact_priority",
                      "position_evidence_kind", "position_evidence_phase_id"]
        provenance_fields = ["identity_evidence", "phase_presence", "event_provenance", "document_provenance",
                             "measurement_provenance"]
        fields = archive_fields + ["unit_id", *gap_fields, "missing", *provenance_fields]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            archive = {key: row[key] for key in archive_fields}
            for gap in row["unit_fact_gaps"]:
                identity = gap["id"]
                evidence = row["unit_fact_provenance"][identity]
                writer.writerow({
                    **archive, "unit_id": identity, **{key: gap[key] for key in gap_fields},
                    "missing": json.dumps(gap["missing"], ensure_ascii=False),
                    "identity_evidence": json.dumps(evidence["identity_evidence"], ensure_ascii=False),
                    "phase_presence": json.dumps(evidence["phase_presence"], ensure_ascii=False),
                    "event_provenance": json.dumps(evidence["events"], ensure_ascii=False),
                    "document_provenance": json.dumps(evidence["documents"], ensure_ascii=False),
                    "measurement_provenance": json.dumps(evidence["measurements"], ensure_ascii=False),
                })
    parent_path = args.output.with_name("parent-coverage-review.csv")
    followup_path = args.output.with_name("parent-source-followup.csv")
    write_parent_coverage_csv(parent_path, rows)
    write_parent_coverage_csv(followup_path, rows, only_source_followup=True)
    print(json.dumps({"rows": len(rows), "output": str(args.output), "csv": str(csv_path),
                      "figure_review_csv": str(figure_path),
                      "operation_scope_gaps_csv": str(scope_gap_path),
                      "hierarchy_overlap_csv": str(overlap_path),
                      "phase_unit_review_csv": str(phase_units_path),
                      "unit_fact_review_csv": str(unit_facts_path),
                      "parent_coverage_review_csv": str(parent_path),
                      "parent_source_followup_csv": str(followup_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
