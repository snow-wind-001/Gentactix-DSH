from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "frontend/src/components/HistoryReplayPanel.vue"
ROSTER = ROOT / "frontend/src/components/HistoricalRosterPanel.vue"
TRANSITION_LABELS = ROOT / "frontend/src/historicalTransitionLabels.ts"
OBJECTIVE_COMPARISON = ROOT / "frontend/src/components/ArchiveObjectiveComparison.vue"


def test_fixed_archive_transfer_guides_the_reader_to_the_importable_format() -> None:
    app = (ROOT / "frontend/src/App.vue").read_text(encoding="utf-8")
    importer = (ROOT / "frontend/src/components/ImportSession.vue").read_text(encoding="utf-8")
    assert "sourceOnly ? FIXED_ARCHIVE_COMPACT_LABEL" in app
    assert "sourceOnly ? '展开 JSON（外部工具）'" in app
    assert "archiveExportLimitNotice(file.blob.size, compact)" in app
    assert 'data-testid="archive-export-notice" role="status"' in app
    assert "file.size > SESSION_IMPORT_MAX_BYTES" in importer
    assert "FIXED_ARCHIVE_COMPACT_LABEL" in importer


def test_history_replay_exposes_binding_status() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'data-testid="history-binding-status"' in text
    assert "实时部署" in text and "实时战损" in text
    assert "event_binding_status" in text
    assert 'data-testid="history-catalog-anchor-references"' in text
    assert 'data-testid="history-unit-scope-gaps"' in text
    assert 'data-testid="history-operation-transitions"' in text
    assert 'data-testid="history-operation-relations"' in text
    assert 'data-testid="history-operation-date-variants"' in text
    assert 'data-testid="history-document-reported-dates"' in text
    assert 'data-testid="archive-result-reported-date"' in text
    assert "本事件编制与任务变化" in text
    assert "historicalTransitionLabels as transitionLabels" in text
    assert "reorganization: '编制改编'" in TRANSITION_LABELS.read_text(encoding="utf-8")
    assert 'data-testid="archive-result-transition"' in text
    assert "跨阶段的人员、装备与库存继承仍待核" in text
    assert "日期并列说法" in text


def test_history_replay_keeps_legacy_fallback() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'data-testid="history-binding-status-legacy"' in text
    assert "旧版回放帧未提供事件绑定状态" in text


def test_history_replay_figures_show_scoped_citations_and_unknowns() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'data-testid="history-figures"' in text
    assert 'aria-label="统计出处"' in text
    assert '未登记出处位置' in text
    assert 'f.value == null' in text


def test_archival_search_exposes_phase_filter_and_separate_coverage_counts() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'aria-label="档案阶段"' in text
    assert 'data-testid="archive-phase-status"' in text
    assert "无阶段关联" in text
    assert "已绑定" in text and "已登记" in text
    assert "此版尚无此阶段的结构化事件" in text


def test_archival_date_roles_keep_single_date_and_reported_range_separate() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'aria-label="文书日期口径"' in text
    assert 'data-testid="archive-result-entry-date"' in text
    assert "row.kind === 'document' && row.event.date === day" in text
    assert 'record.bounds[0] <= day && day <= record.bounds[1]' in text
    assert "role === 'entry' ? entryDateMatch : role === 'reported' ? reportedDateMatch" in text
    assert "if (!day) archiveDateRole.value = 'any'" in text


def test_nested_archival_navigation_keeps_search_result_as_return_point() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'previewEvent(row.cursor, $event.currentTarget)' in text
    assert 'previewEvent(doc.cursor, $event.currentTarget, true)' in text
    assert 'previewEvent(f.documentCursor, $event.currentTarget, true)' in text
    start = text.index('async function previewEvent(')
    end = text.index('emit(\'preview-open\')', start)
    body = text[start:end]
    assert 'fromEntryDetail && preview.value' in body
    assert body.index('previewEntryTrigger') < body.index('stopPreviewRead()')
    assert body.index('if (!archivePreviewMatches(result,props.data,cursor))') < body.index('previewEntryTrigger = returnTrigger')
    assert "!trigger.closest('details:not([open])')" in text
    assert "eventSearch.value?.closest('details[open]')" in text


def test_phase_measurements_expose_readonly_document_navigation() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert "phaseDocumentCounts" in text
    assert "关联文书 {{selectedArchivePhase.documents}} 条" in text
    roster = ROSTER.read_text(encoding="utf-8")
    assert 'v-if="measurementDocuments.has(record.id)"' in roster
    assert "emit('open-archive', link.cursor)" in roster


def test_archival_appendix_shows_entries_in_place_of_unit_presence() -> None:
    roster = ROSTER.read_text(encoding="utf-8")
    assert 'v-if="selectedAppendix"' in roster
    assert 'aria-label="本阶段固定史料"' in roster
    assert "emit('open-archive', cursor)" in roster
    assert 'binding?.phase_id === appendix.id' in roster


def test_archival_appendix_exposes_only_its_registered_phase_relationships() -> None:
    text = ROSTER.read_text(encoding='utf-8')
    appendix = text[text.index('aria-label="本阶段固定史料"'):text.index('ref="measurementSection"')]
    assert 'v-if="selectedAppendix.relations?.length"' in appendix
    assert 'v-for="relation in selectedAppendix.relations"' in appendix
    assert ':evidence="relation.evidence" :sources="profile.definition.sources"' in appendix
    assert 'rosterParentContext(relation.child_id, relation.parent_id)' in appendix
    assert '所载上级' in appendix and '所涉单位' in appendix
    assert '不计入直属下级名单' in appendix
    assert '不补全余部' in appendix
    assert 'class="filters"' not in appendix
    assert 'v-for="{entry, cursor} in appendixEntries"' in appendix


def test_parent_review_links_to_its_frozen_archive_document() -> None:
    roster = ROSTER.read_text(encoding="utf-8")
    assert 'frozenDocumentCursors.has(source.archive_document_id)' in roster
    assert 'openParentReviewDocument(source.archive_document_id)' in roster
    assert "if (cursor !== undefined) emit('open-archive', cursor)" in roster


def test_roster_keeps_area_references_separate_from_unit_positions() -> None:
    roster = ROSTER.read_text(encoding="utf-8")
    assert "区域参考，非单位阵位" in roster
    assert "不适用于所选阶段" in roster
    assert 'aria-label="位置记录出处"' in roster
    assert ':evidence="u.facts.position.evidence"' in roster


def test_roster_compares_phase_relationships_with_the_same_version_roster() -> None:
    roster = ROSTER.read_text(encoding="utf-8")
    assert 'v-bind="rosterParentContext(u.id, entry.relation.parent_id)"' in roster
    assert 'v-bind="rosterParentContext(relation.child_id, u.id)"' in roster
    assert 'const rosterParentId = byId.value.get(childId)?.parent_id' in roster
    assert "rosterParentId === phaseParentId ? 'same_id' : 'different_id'" in roster
    context = (ROOT / 'frontend/src/components/HistoricalRosterParentContext.vue').read_text(encoding='utf-8')
    assert '名册未登记该单位上级' in context
    assert '与阶段所载单位为同一编号' in context
    assert '与阶段所载单位为不同编号' in context
    assert '不计入直属下级名单' in roster
    assert '未列下级及余部仍未知' in roster


def test_unit_lineage_links_only_to_direct_relations_in_pinned_archive() -> None:
    roster = ROSTER.read_text(encoding="utf-8")
    assert 'data-testid="historical-unit-transitions"' in roster
    assert 'new Set([...transition.from_unit_ids, ...transition.to_unit_ids])' in roster
    assert 'event.event_key === bound.operation_id' in roster
    assert 'entry.cursor !== undefined' in roster
    assert "emit('open-archive', entry.cursor)" in roster
    assert '仅显示档案中直接涉及本单位的关系' in roster


def test_readonly_source_details_explain_the_scope_of_each_source() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'v-if="s.facsimile_review"' in text
    assert 'v-if="s.limitations"' in text
    assert '{{s.limitations}}' in text


def test_archival_preview_review_has_separate_scope_and_sources() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'v-if="preview?.archive_review"' in text
    assert 'aria-label="史料复核意见"' in text
    assert '{{preview.archive_review.reason}}' in text
    assert 'v-for="source in preview.archive_review.evidence"' in text
    assert 'aria-label="复核补充出处"' in text
    assert 'v-for="source in preview.archive_review.supplementary_evidence"' in text
    assert 'v-else-if="preview?.archive_review_unavailable"' in text


def test_related_document_dates_explain_date_comparison_without_asserting_identity() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'related_document_dates' in text
    assert 'data-testid="history-related-document-dates"' in text
    assert '日期重合不等于同一事项' in text
    assert '该关联出处未登记可对读的事项日期' in text
    assert 'aria-label="文书所述事项的出处"' in text


def test_relative_time_disclosure_does_not_convert_linked_notes_to_frame_dates() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    projection = text.split('const documentTimeWording = computed(', 1)[1].split('const relatedHeading', 1)[0]
    assert 'preview.value ? preview.value.timeline : props.timeline' in text
    assert 'if (!data.value.source_operation) return []' in projection
    assert 'doc.dateReview.items' in projection
    assert "item.kind === 'reported' && item.bounds === null && label" in projection
    banner = text.split('data-testid="history-related-time-precision"', 1)[1].split('</section>', 1)[0]
    assert '不用于确认本帧的起止钟点' in banner
    assert "doc.relation === 'comparison'" in banner
    assert 'previewEvent(doc.cursor, $event.currentTarget, true)' in banner
    assert '档案条目精度' in text


def test_related_document_dates_remain_identifiable_when_details_are_closed() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'data-testid="history-related-entry-date"' in text
    assert "文书条目日期" in text
    assert 'data-testid="history-related-asserted-date"' in text
    assert "所述事项日期未登记" in text
    assert text.index('data-testid="history-related-asserted-date"') < text.index(
        'data-testid="history-related-document-dates"')


def test_related_place_review_is_read_only_and_bound_to_its_document() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert 'related_document_place_review' in text
    assert 'data-testid="history-related-place-review"' in text
    assert 'deployment_verified === false' in text
    assert 'doc.isDocument && placeReview?.document_id === doc.id' in text
    assert '不证明到场或阵位' in text


def test_replay_has_an_on_demand_readonly_objective_records_panel() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    compare = OBJECTIVE_COMPARISON.read_text(encoding="utf-8")
    assert 'v-if="archiveObjectivesOpen"' in text
    assert '对照档案目标资料登记' in text
    assert 'historicalArchiveComparison(battle, version, undefined, controller.signal)' in compare
    assert 'result.readonly !== true' in compare and 'result.bound_version !== version' in compare
    assert 'onCleanup(() => { obsolete = true; clearTimeout(timer); controller.abort(); })' in compare
    assert 'setTimeout(() => controller.abort(), ARCHIVAL_READ_TIMEOUT)' in compare
    assert '当前后端未返回逐阶段的登记状态' in compare
    assert "'未登记'" in compare and "'明示缺载'" in compare


if __name__ == "__main__":
    checks = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for check in checks:
        check()
    print(f"history replay UI contract: {len(checks)} passed")
