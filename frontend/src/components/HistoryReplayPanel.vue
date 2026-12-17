<script setup lang="ts">
import { historicalDatePrecision } from '../historicalDatePrecision';
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
import type { ArchivalEventPreview, HistoricalInitialSnapshot, HistoryCommentary, HistoryReplay, HistoryTimelineContext } from '../types';
import { api, ApiError } from '../api';
import { ARCHIVAL_READ_TIMEOUT, archivePreviewMatches, archivePreviewIdentityMatches, archiveReviewSourcesMatch,
  confirmArchiveIndexInvalidation, confirmArchivePreviewInvalidation, readInvalidation, type ArchiveReadInvalidation } from '../archiveReads';
import { historicalSourceUrl } from '../historicalSourceLinks';
import { historicalMeasurementDocuments } from '../historicalMeasurementDocuments';
import { historicalTransitionLabels as transitionLabels } from '../historicalTransitionLabels';
import HistoricalEvidenceList from './HistoricalEvidenceList.vue';
import HistoricalSourceLink from './HistoricalSourceLink.vue';
import ArchiveCommentary from './ArchiveCommentary.vue';
import ArchiveObjectiveComparison from './ArchiveObjectiveComparison.vue';
type ReplayEvent = HistoryReplay['event'];
const archiveKinds = {
  operation: '已关联部队或地域', document: '文书史料',
  unbound: '待关联事件', unresolved: '关联待核',
} as const;
type ArchiveKind = keyof typeof archiveKinds;
type ArchiveFilter = 'all' | ArchiveKind;
type ArchiveDateRole = 'any' | 'entry' | 'reported';
const props = defineProps<{
  data: HistoryReplay; timeline?: HistoryTimelineContext; initial?: HistoricalInitialSnapshot; browseSessionId?: string;
  archiveInstance?: string;
  requestedCursor?: number; syncSavedPosition: (signal: AbortSignal) => Promise<void>; commentary?: HistoryCommentary;
  panelVisible?: boolean; originReturnLabel?: string;
}>();
const emit = defineEmits<{ 'unit-select': [identity: string]; 'preview-open': []; 'request-handled': [];
  'return-to-origin': []; 'preview-closed': [];
  'archive-invalidated': [id: string, instance: string, why: ArchiveReadInvalidation] }>();
const query = ref('');
const archiveSearchOpen = ref(false);
const archiveObjectivesOpen = ref(false);
const archiveFilter = ref<ArchiveFilter>('all');
const archivePhaseFilter = ref('all');
const archiveUnitFilter = ref('');
const archiveDateRole = ref<ArchiveDateRole>('any');
const reviewSourceTerms = shallowRef(new Map<number, string[]>());
const reviewSourceStatus = ref<'idle' | 'loading' | 'unavailable'>('idle');
const reviewSourceRetry = ref(0);
const preview = ref<ArchivalEventPreview | null>(null);
const previewError = ref('');
const previewLoading = ref(false);
const previewReturning = ref(false);
const previewReturnFailed = ref(false);
const previewHeading = ref<HTMLElement | null>(null);
const savedHeading = ref<HTMLElement | null>(null);
const previewReadCancel = ref<HTMLButtonElement | null>(null);
const previewOriginReturn = ref<HTMLButtonElement | null>(null);
const eventSearch = ref<HTMLInputElement | null>(null);
const previewUnitId = ref<string | null>(null);
const previewUnitHeading = ref<HTMLElement | null>(null);
const showAllFigures = ref(false);
let previewUnitTrigger: HTMLElement | null = null;
let previewEntryTrigger: HTMLElement | null = null;
let pendingPreview: AbortController | undefined;
let pendingPreviewTrigger: HTMLElement | null = null;
let pendingReturn: AbortController | undefined;
const data = computed(() => preview.value?.replay ?? props.data);
const currentCommentary = computed(() => {
  const entry = props.commentary;
  return !preview.value && entry && entry.cursor === props.data.cursor &&
    entry.dataset_hash === props.data.dataset_hash ? entry : null;
});
const timeline = computed(() => preview.value ? preview.value.timeline : props.timeline);
const archiveEvents = computed(() => props.data.source_snapshot?.events ?? []);
const archiveUnits = computed(() => new Map(props.initial?.definition.units.map(unit => [unit.id, unit])));
const archivePhases = computed(() => new Map(props.initial?.definition.phases.map(phase => [phase.id, phase])));
const cumulativeDocuments = computed(() => props.initial?.definition.archive_reference_documents ?? {});
const documentPhases = computed(() => {
  const index = new Map<string, Set<string>>();
  const links = historicalMeasurementDocuments(props.initial, props.data);
  for (const phase of archivePhases.value.values()) {
    const documents = new Set(phase.archive_document_ids);
    for (const documentId of Object.keys(cumulativeDocuments.value[phase.id] ?? {})) documents.add(documentId);
    for (const measurement of phase.measurements ?? []) {
      const link = links.get(measurement.id);
      if (link) documents.add(link.documentId);
    }
    for (const documentId of documents) {
      const phases = index.get(documentId) ?? new Set<string>();
      phases.add(phase.id);
      index.set(documentId, phases);
    }
  }
  return index;
});
function citationLocator(entry: Pick<ReplayEvent, 'source_locator'>, source: ReplayEvent['sources'][number]) {
  return source.locator || (source.id ? entry.source_locator?.[source.id] : undefined);
}
function sourceReferences(entry: Pick<ReplayEvent, 'source_locator'> & Partial<Pick<ReplayEvent, 'sources'>>) {
  return (entry.sources ?? []).map(source => ({
    ...source,
    locator: citationLocator(entry, source),
  }));
}
function sourceReviewLabel(source: ReplayEvent['sources'][number], showUndeclared = false) {
  if (source.facsimile_review) {
    const original = source.original_archive_examined === true ? '馆藏原件已核' : '馆藏原件待核';
    return `公开影像已核读 · ${original}`;
  }
  if (source.original_archive_examined === false && (showUndeclared || source.evidence_kind === 'archive_publication')) {
    return '原件待核';
  }
  return showUndeclared && source.original_archive_examined === undefined ? '原件核对状态未登记' : '';
}
const figures = computed(() => props.data.figures.map((figure, index) => ({
  ...figure,
  index,
  sources: sourceReferences(figure),
  documentCursor: figure.archive_entry_id
    ? archiveEvents.value.findIndex(event => event.archive_entry_id === figure.archive_entry_id)
    : -1,
})));
const figuresByDocument = computed(() => {
  const index = new Map<string, (typeof figures.value)[number][]>();
  for (const figure of figures.value) {
    const documentId = figure.archive_entry_id;
    if (!documentId) continue;
    const entries = index.get(documentId) ?? [];
    entries.push(figure);
    index.set(documentId, entries);
  }
  return index;
});
const documentFigures = computed(() => {
  const documentId = data.value.event.archive_entry_id;
  return documentId ? figuresByDocument.value.get(documentId) ?? [] : [];
});
const figuresAreScoped = computed(() => documentFigures.value.length > 0 && !showAllFigures.value);
const measurementPeriods = computed(() => new Map(
  (preview.value?.measurement_periods ?? []).map(row => [row.measurement_id, row])));
const periodRelations = {
  within_phase: '统计期间在阶段日期内',
  partial_overlap: '统计期间与阶段日期部分重叠',
  before_phase: '统计期间早于归档阶段',
  after_phase: '统计期间晚于归档阶段',
  disjoint: '统计期间与阶段日期不重叠',
  incomparable: '资料未载可比较的完整日期',
};
const documentDateRelations = {
  within_phase: '文书日期落在归档阶段范围内',
  partial_overlap: '文书日期与归档阶段部分重叠',
  before_phase: '文书日期早于归档阶段',
  after_phase: '文书日期晚于归档阶段',
  disjoint: '文书日期与归档阶段不重叠',
  incomparable: '现有日期精度不足以比较',
};
const eventDocumentDateRelations = {
  within_phase: '日期落在本帧范围内',
  partial_overlap: '日期范围与本帧部分重叠',
  disjoint: '日期与本帧不重合',
  incomparable: '日期缺载或不可直接比较',
};
const displayedFigures = computed(() => (figuresAreScoped.value ? documentFigures.value : figures.value)
  .map(figure => ({...figure, periodContext: measurementPeriods.value.get(figure.id ?? '')})));
function normalizeSearchText(value: string) {
  return value.normalize('NFKC').toLowerCase().replace(/\s+/g, '');
}
function archiveQueryDay(term: string) {
  const parts = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(term) ?? /^(\d{4})年(\d{1,2})月(\d{1,2})日$/.exec(term);
  if (!parts || parts[1] === '0000') return undefined;
  const iso = `${parts[1]}-${parts[2].padStart(2, '0')}-${parts[3].padStart(2, '0')}`;
  const day = new Date(`${iso}T00:00:00Z`);
  return Number.isFinite(day.valueOf()) && day.toISOString().slice(0, 10) === iso ? iso : undefined;
}
const searchTerm = computed(() => normalizeSearchText(query.value));
const searchDay = computed(() => archiveQueryDay(searchTerm.value));
const exactDateRole = computed(() => searchDay.value ? archiveDateRole.value : 'any');
watch(searchDay, day => { if (!day) archiveDateRole.value = 'any'; });
function reportedDateLabel(bounds: [string, string] | null, sourceLabel?: string) {
  if (!bounds) return sourceLabel ? `${sourceLabel}（日界未载）` : '日期未载';
  const [start, end] = bounds;
  const range = start === end ? start : `${start} 至 ${end}`;
  return sourceLabel ? `${sourceLabel}（${range}）` : range;
}
function archiveKind(event: ReplayEvent): ArchiveKind {
  if (event.archive_entry_id) return 'document';
  if (event.historical_binding && event.historical_binding.operation_id === event.event_key) return 'operation';
  return event.event_key ? 'unresolved' : 'unbound';
}
const archiveIndex = computed(() => {
  const counts = {operation: 0, document: 0, unbound: 0, unresolved: 0};
  const phaseCounts = new Map<string, number>();
  const phaseDocumentCounts = new Map<string, number>();
  const historicalSources = props.initial?.definition.sources;
  let unlinked = 0;
  const items = archiveEvents.value.map((event, cursor) => {
    const kind = archiveKind(event);
    counts[kind] += 1;
    const binding = kind === 'operation' ? event.historical_binding : undefined;
    const phase = binding ? archivePhases.value.get(binding.phase_id) : undefined;
    const operation = phase?.operations?.find(op => op.id === binding?.operation_id);
    const linkedPhase = operation ? phase : undefined;
    const documentId = event.archive_entry_id;
    const phaseIds = linkedPhase ? [linkedPhase.id] : [...(documentPhases.value.get(documentId ?? '') ?? [])];
    if (!phaseIds.length) unlinked += 1;
    const counter = linkedPhase ? phaseCounts : phaseDocumentCounts;
    for (const phaseId of phaseIds) counter.set(phaseId, (counter.get(phaseId) ?? 0) + 1);
    const phaseLabels = phaseIds.flatMap(id => archivePhases.value.get(id)?.label ?? []);
    const comparisons = documentId ? phaseIds.flatMap(id => {
      const scope = cumulativeDocuments.value[id]?.[documentId];
      return scope ? [id, scope] : [];
    }) : [];
    const documentPlaces = event.archive_entry_id
      ? props.initial?.definition.archive_document_places?.[event.archive_entry_id] : undefined;
    const reportedDates = documentId ? props.initial?.definition.archive_document_reported_dates?.[documentId] ?? [] : [];
    const unitIds = new Set(operation?.unit_ids);
    for (const place of documentPlaces ?? []) {
      for (const mention of place.unit_mentions ?? []) {
        if (mention.roster_unit_id) unitIds.add(mention.roster_unit_id);
      }
    }
    const relatedFigures = event.archive_entry_id ? figuresByDocument.value.get(event.archive_entry_id) : undefined;
    const transitions = operation?.transitions ?? [];
    const transitionKinds = [...new Set(transitions.map(transition => transitionLabels[transition.kind] ?? transition.kind))];
    const indexedEvidence = [...(operation?.evidence ?? []), ...transitions.flatMap(transition => transition.evidence),
      ...reportedDates.flatMap(record => record.evidence)];
    const terms = [event.date_label, event.event, event.event_key, event.archive_entry_id,
      ...event.sources.flatMap(source => [source.id, source.title, source.publisher,
        citationLocator(event, source), source.facsimile_review, source.limitations]),
      ...phaseLabels, ...comparisons,
      ...(operation?.unit_ids.flatMap(id => [id, archiveUnits.value.get(id)?.name]) ?? []),
      ...(operation?.places.map(place => place.name) ?? []),
      ...indexedEvidence.flatMap(({source_id, locator}) => {
        const source = historicalSources?.[source_id];
        return [source_id, locator, source?.title, source?.publisher, source?.facsimile_review, source?.limitations];
      }),
      ...transitionKinds,
      ...transitions.flatMap(transition => [transition.id, transition.kind, transition.scope]),
      ...reportedDates.flatMap(record => [record.scope, record.source_date_label, ...(record.bounds ?? [])]),
      ...(documentPlaces?.flatMap(place => [place.name, place.scope,
        ...(place.unit_mentions?.flatMap(unit => [unit.name, unit.scope, unit.roster_unit_id]) ?? [])]) ?? []),
      ...(relatedFigures?.flatMap(figure => [figure.id, figure.metric]) ?? []),
    ].flatMap(label => label ? [normalizeSearchText(label)] : []);
    return {event, cursor, kind, phaseIds, phaseLabels, unitIds, terms, transitionKinds, reportedDates};
  });
  return {counts, phaseCounts, phaseDocumentCounts, unlinked, items};
});
const archivePhaseOptions = computed(() => Array.from(archivePhases.value.values(), phase => {
  const key = `phase:${phase.id}`;
  return {key, phase, linked: archiveIndex.value.phaseCounts.get(phase.id) ?? 0,
    documents: archiveIndex.value.phaseDocumentCounts.get(phase.id) ?? 0};
}));
const selectedArchivePhase = computed(() => archivePhaseOptions.value.find(option => option.key === archivePhaseFilter.value));
const archiveUnitOptions = computed(() => {
  const ids = new Set(archiveIndex.value.items.flatMap(row => [...row.unitIds]));
  return Array.from(archiveUnits.value.values()).filter(unit => ids.has(unit.id));
});
const matchingEvents = computed(() => {
  const term = searchTerm.value;
  const day = searchDay.value;
  const containsTerm = (text: string) => text.includes(term) || (!!day && day !== term && text.includes(day));
  const scoped = archiveIndex.value.items.filter(({kind, phaseIds, unitIds}) =>
    (archiveFilter.value === 'all' || kind === archiveFilter.value)
    && (!archiveUnitFilter.value || unitIds.has(archiveUnitFilter.value))
    && (archivePhaseFilter.value === 'all' || (archivePhaseFilter.value === 'unlinked'
      ? !phaseIds.length : phaseIds.some(id => `phase:${id}` === archivePhaseFilter.value))));
  return scoped.flatMap(row => {
    // The display label and free text are not authoritative day fields.
    const entryDateMatch = !!day && row.kind === 'document' && row.event.date === day;
    const reportedDateKinds = [...new Set(day ? row.reportedDates.filter(record =>
      record.bounds && record.bounds[0] <= day && day <= record.bounds[1]).map(record => record.kind) : [])];
    const reportedDateMatch = reportedDateKinds.length > 0;
    const role = exactDateRole.value;
    const reviewSourceMatch = role === 'any' && !!term
      && !!reviewSourceTerms.value.get(row.cursor)?.some(containsTerm);
    const matches = role === 'entry' ? entryDateMatch : role === 'reported' ? reportedDateMatch
      : !term || entryDateMatch || reportedDateMatch || reviewSourceMatch
        || String(row.cursor + 1) === term || row.terms.some(containsTerm);
    return matches ? [{...row, reviewSourceMatch, entryDateMatch, reportedDateMatch, reportedDateKinds}] : [];
  });
});
watch([() => props.browseSessionId, () => props.data.dataset_hash, () => props.archiveInstance,
  archiveSearchOpen, () => props.panelVisible, reviewSourceRetry],
  async ([sessionId, digest, instance, open, visible], _previous, onCleanup) => {
    // The supplementary register can change without changing the frozen archive.
    // Index only terms verified by the current response, not an earlier lookup.
    reviewSourceTerms.value = new Map();
    reviewSourceStatus.value = 'idle';
    if (!sessionId || !digest || !open || visible === false) return;
    const request = new AbortController();
    let current = true;
    const timeout = setTimeout(() => {
      request.abort();
      if (current) reviewSourceStatus.value = 'unavailable';
    }, ARCHIVAL_READ_TIMEOUT);
    onCleanup(() => { current = false; clearTimeout(timeout); request.abort(); });
    reviewSourceStatus.value = 'loading';
    try {
      const result = await api.archivalReviewSources(sessionId, digest, request.signal, instance);
      if (!current || request.signal.aborted) return;
      // A foreign success body cannot prove the opened archive was replaced.
      // Only the guarded endpoint's explicit invalidation error can retire it.
      if (!archiveReviewSourcesMatch(result, sessionId, props.data, instance)) {
        const why = await confirmArchiveIndexInvalidation(result, sessionId, digest, instance, request.signal);
        if (!current || request.signal.aborted) return;
        if (instance && why) { emit('archive-invalidated',sessionId,instance,why); return; }
        reviewSourceStatus.value = 'unavailable';
        return;
      }
      reviewSourceTerms.value = new Map(result.entries.map(({cursor, terms}) => [
        cursor, terms.map(normalizeSearchText),
      ]));
      reviewSourceStatus.value = result.archive_review_unavailable ? 'unavailable' : 'idle';
    } catch (error) {
      if (current && !request.signal.aborted) {
        const why = readInvalidation(error,sessionId);
        if (instance && why) emit('archive-invalidated',sessionId,instance,why);
        else reviewSourceStatus.value = 'unavailable';
      }
    } finally { clearTimeout(timeout); }
  });
function stopPreviewRead() {
  const pending = pendingPreview;
  const trigger = pendingPreviewTrigger;
  pendingPreview = undefined;
  pendingPreviewTrigger = null;
  pending?.abort();
  previewLoading.value = false;
  return trigger;
}
function stopPreviewReturn() {
  const pending = pendingReturn;
  pendingReturn = undefined;
  pending?.abort();
  previewReturning.value = false;
}
function resetPreview() {
  stopPreviewRead();
  stopPreviewReturn();
  preview.value = null;
  previewError.value = '';
  previewReturnFailed.value = false;
  previewUnitId.value = null;
  previewUnitTrigger = null;
  previewEntryTrigger = null;
  showAllFigures.value = false;
}
async function restorePreviewFocus(trigger: HTMLElement | null) {
  await nextTick();
  if (props.panelVisible === false) return;
  if (trigger?.isConnected && !trigger.closest('details:not([open])') && trigger.getClientRects().length) trigger.focus();
  else if (eventSearch.value?.closest('details[open]')) eventSearch.value.focus();
  else (previewHeading.value ?? savedHeading.value)?.focus();
}
function cancelPreviewRead() { void restorePreviewFocus(stopPreviewRead() ?? previewOriginReturn.value); }
async function closePreview(useLocal = false) {
  if (previewReturning.value || (useLocal && !previewReturnFailed.value)) return;
  const trigger = previewEntryTrigger;
  const currentPreview = preview.value;
  if (!currentPreview) return;
  const initialFocus = document.activeElement;
  stopPreviewRead();
  if (!useLocal && props.browseSessionId) {
    const request = new AbortController();
    pendingReturn = request;
    previewReturning.value = true;
    previewReturnFailed.value = false;
    previewError.value = '';
    const timeout = setTimeout(() => request.abort(), ARCHIVAL_READ_TIMEOUT);
    try {
      await props.syncSavedPosition(request.signal);
      await nextTick(); // Apply a newer cursor while the preview still owns the return action.
    } catch {
      if (pendingReturn === request) {
        previewReturnFailed.value = true;
        previewError.value = '暂时无法核对已保存位置。可重试，或先返回本机当前显示的位置。';
      }
      return;
    } finally {
      clearTimeout(timeout);
      if (pendingReturn === request) {
        previewReturning.value = false;
        pendingReturn = undefined;
      }
    }
    if (request.signal.aborted || preview.value !== currentPreview) return;
  }
  const activeBeforeClose = document.activeElement;
  resetPreview();
  emit('preview-closed');
  await nextTick();
  // Restore the path for the return action, but leave a newly focused search
  // or filter alone if the reader moved there while the position was checked.
  if (activeBeforeClose === initialFocus ||
      (activeBeforeClose && !activeBeforeClose.isConnected && document.activeElement === document.body)) {
    await restorePreviewFocus(trigger);
  }
}
watch(archiveSearchOpen, open => {
  if (!open && pendingPreviewTrigger?.closest('[data-testid="archive-search"]')) stopPreviewRead();
});
watch(() => props.panelVisible, visible => {
  if (visible === false) { stopPreviewRead(); stopPreviewReturn(); }
});
watch([() => props.browseSessionId, () => props.data.dataset_hash, () => props.archiveInstance], () => {
  query.value = '';
  archiveFilter.value = 'all';
  archivePhaseFilter.value = 'all';
  archiveUnitFilter.value = '';
  archiveDateRole.value = 'any';
  resetPreview();
});
watch(() => props.data.cursor, () => { if (!previewReturning.value) resetPreview(); });
watch(() => props.requestedCursor, (cursor) => {
  if (cursor === undefined) return;
  void previewEvent(cursor);
  emit('request-handled');
}, { immediate: true, flush: 'post' });
onBeforeUnmount(resetPreview);
async function previewEvent(cursor: number, trigger?: EventTarget | null, fromEntryDetail = false) {
  // Controls in a preview are removed when it changes. Keep the original
  // entry point when following related material, but not for a new result.
  const returnTrigger = fromEntryDetail && preview.value
    ? previewEntryTrigger : trigger instanceof HTMLElement ? trigger : null;
  const source = trigger instanceof HTMLElement ? trigger : null;
  const resultList = source?.closest<HTMLDetailsElement>('details[data-testid="archive-search"]');
  const sid = props.browseSessionId, instance = props.archiveInstance;
  if (!sid || previewReturning.value || props.panelVisible === false) return;
  const initialFocus = document.activeElement;
  stopPreviewRead();
  previewError.value = '';
  previewReturnFailed.value = false;
  const request = new AbortController();
  pendingPreview = request;
  pendingPreviewTrigger = source;
  const digest = props.data.dataset_hash;
  previewLoading.value = true;
  const timeout = setTimeout(() => request.abort(), ARCHIVAL_READ_TIMEOUT);
  try {
    const result = await api.archivalEvent(sid, cursor, digest, request.signal, instance);
    if (request !== pendingPreview || (resultList && !resultList.open)) return;
    request.signal.throwIfAborted();
    if (!archivePreviewMatches(result,props.data,cursor)) {
      previewError.value = '返回的史料条目与当前档案不符，请重新选择条目。';
      return;
    }
    if (!archivePreviewIdentityMatches(result,digest,instance)) {
      const why = await confirmArchivePreviewInvalidation(result,sid,digest,instance,request.signal);
      if (request !== pendingPreview || (resultList && !resultList.open)) return;
      request.signal.throwIfAborted();
      if (instance && why) emit('archive-invalidated',sid,instance,why);
      else previewError.value = '返回的史料条目与当前档案不符，请重新选择条目。';
      return;
    }
    previewEntryTrigger = returnTrigger;
    previewUnitId.value = null;
    previewUnitTrigger = null;
    showAllFigures.value = false;
    preview.value = result;
    emit('preview-open');
    await nextTick();
    if (request === pendingPreview && (document.activeElement === initialFocus ||
        document.activeElement === previewReadCancel.value)) previewHeading.value?.focus();
  } catch (error) {
    if (request === pendingPreview) {
      const why = request.signal.aborted ? undefined : readInvalidation(error,sid);
      if (instance && why) emit('archive-invalidated',sid,instance,why);
      else if (request.signal.aborted) previewError.value = '读取史料条目超时，请重新选择条目。';
      else if (error instanceof ApiError && error.code === 'saved_session_missing' && !why)
        previewError.value = '暂时无法核对当前史料条目。请重新选择条目。';
      else previewError.value = String(error);
    }
  } finally {
    clearTimeout(timeout);
    if (request === pendingPreview) {
      const active = document.activeElement;
      const restoreFocus = previewError.value && (active === previewReadCancel.value ||
        (!source && previewOriginReturn.value && active === document.body));
      pendingPreview = undefined;
      pendingPreviewTrigger = null;
      previewLoading.value = false;
      if (restoreFocus) void restorePreviewFocus(source ?? previewOriginReturn.value);
    }
  }
}
const unitNames = computed(() => new Map(data.value.source_operation?.units.map(unit => [unit.id, unit.name])));
const previewUnit = computed(() => preview.value && previewUnitId.value
  ? archiveUnits.value.get(previewUnitId.value) : undefined);
const previewScope = computed(() => previewUnit.value
  ? preview.value?.replay.source_operation?.unit_scopes?.[previewUnit.value.id] : undefined);
async function selectUnit(identity: string, event: MouseEvent) {
  const selectedPreview = preview.value;
  if (!selectedPreview) {
    emit('unit-select', identity);
    return;
  }
  previewUnitTrigger = event.currentTarget as HTMLElement;
  previewUnitId.value = identity;
  await nextTick();
  if (preview.value === selectedPreview && previewUnitId.value === identity) {
    previewUnitHeading.value?.focus();
  }
}
function closePreviewUnit() {
  previewUnitId.value = null;
  previewUnitTrigger?.focus();
  previewUnitTrigger = null;
}
const sources = computed(() => props.initial?.definition.sources);
const eventSources = computed(() => sourceReferences(data.value.event));
const unitName = (identity: string) => unitNames.value.get(identity) ?? archiveUnits.value.get(identity)?.name ?? identity;
const scopeLabels:Record<string,string>={whole:'全建制',elements:'部分部队',reference:'仅关联参考'};
const bindingLabels:Record<string,string>={operation_bound:'已绑定来源操作',archive_document:'文书史料',event_key_unresolved:'有事件键但未解析操作',event_unbound:'未绑定具名操作'};
const unitBindingLabels:Record<string,string>={scoped:'已声明投入范围',identified:'仅有关联身份',
  document_named:'文书具名及地域',none:'未关联单位范围'};
const geographyLabels:Record<string,string>={coordinate_reference:'坐标参考（仍非部署）',named_reference:'地名参考',none:'无地理参考'};
const evidenceLabels: Record<string, string> = {
  published_account: '公开史料', curated_published_account: '公开史料摘编',
  source_conflict: '史料存在分歧', received_text_with_disputes: '传世文献（有异文）',
  teaching_window: '教学时间窗', unverified: '待核',
};
const timelineLabels = {
  earlier: '本条的记载日期早于上一条',
  overlap: '本条与上一条的记载日期重合',
  incomparable: '两条的日期无法直接比较',
};
const timelineNote = computed(() => {
  const relation = timeline.value?.relation;
  return relation && relation !== 'first' && relation !== 'later' ? timelineLabels[relation] : '';
});
const sourceNotes = computed(() => (data.value.uncertainties ?? [])
  .filter(note => note !== data.value.ordering?.scope));
const sourceEvidenceLabel = computed(() => data.value.event_binding_status?.binding === 'archive_document'
  ? '文书史料' : evidenceLabels[data.value.event.evidence_status ?? ''] || '史料卡摘编');
const relatedDocumentDates = computed(() => new Map(
  (timeline.value?.related_document_dates ?? []).map(entry => {
    const nonoverlapping = entry.items.filter(item => item.frame_relation === 'disjoint').length;
    return [entry.cursor, {
      ...entry, label: `所述事项日期 ${entry.items.length} 项${nonoverlapping ? ` · ${nonoverlapping} 项不重合` : ''}`,
    }];
  })));
const relatedPlaceReview = computed(() => {
  const review = timeline.value?.related_document_place_review;
  return review?.deployment_verified === false ? review : undefined;
});
const relatedDocumentPlaces = computed(() => new Map(
  (relatedPlaceReview.value?.documents ?? []).map(doc => [doc.document_entry_number - 1, doc])));
const placeStatusLabels: Record<string, string> = {
  participant_same_locator_candidate: '参战范围与同页段日期线索',
  participant_same_source_candidate: '参战范围与同源日期线索',
  participant_scope_only: '参战范围有记载，日期待核',
  event_scope_unstated: '关联单位的投入范围未载',
  reference_only: '仅作单位参考',
  context_only: '仅文书上下文',
  no_linked_document: '无关联文书',
};
const placeExtentLabels: Record<string, string> = {
  whole: '史料以全建制为记载对象', elements: '史料记载部分部队', reference: '仅作参考',
};
const placeUnitLabels = computed(() => new Map(props.initial?.definition.units.map(unit => [unit.id, unit.name])));
const relatedEntries = computed(() => [
  ...(data.value.related_documents ?? []).map(doc => ({...doc, isDocument: true})),
  ...(data.value.related_context ?? []).map(doc => ({...doc, isDocument: false})),
  ...(data.value.related_phase_events ?? []).map(doc => ({...doc, isDocument: false})),
].map(doc => {
  const review = relatedDocumentDates.value.get(doc.cursor);
  const dateReview = review?.document_id === doc.id ? review : undefined;
  const placeReview = relatedDocumentPlaces.value.get(doc.cursor);
  const places = doc.isDocument && placeReview?.document_id === doc.id ? placeReview : undefined;
  const dates = doc.isDocument
    ? props.initial?.definition.archive_document_reported_dates?.[doc.id] ?? dateReview?.items ?? []
    : [];
  const assertedDateLabels = [...new Set(dates.map(date =>
    `${date.kind === 'planned' ? '计划' : '记载'} · ${reportedDateLabel(date.bounds, date.source_date_label)}`))];
  return {...doc, dateReview, assertedDateLabels, placeReview: places};
}));
const documentTimeWording = computed(() => {
  if (!data.value.source_operation) return [];
  return relatedEntries.value.flatMap(doc => {
    // Read the server's citation-scoped comparison, not every dated remark
    // in the document or a best-effort conversion of its prose to a clock.
    if (!doc.isDocument || !doc.dateReview) return [];
    const labels = [...new Set(doc.dateReview.items.flatMap(item => {
      const label = item.source_date_label?.trim();
      return item.kind === 'reported' && item.bounds === null && label ? [label] : [];
    }))];
    return labels.length ? [{...doc, labels}] : [];
  });
});
const relatedHeading = computed(() => data.value.related_phase_events?.length ? '关联阶段史料'
  : data.value.related_context?.length ? '关联史料' : '关联文书');
</script>
<template>
  <section class="history-replay" data-testid="history-replay" aria-label="严格史料重现">
    <details v-if="initial" class="archive-search" :open="archiveObjectivesOpen"
      @toggle="archiveObjectivesOpen = ($event.currentTarget as HTMLDetailsElement).open">
      <summary>对照档案目标资料登记</summary>
      <ArchiveObjectiveComparison v-if="archiveObjectivesOpen" :battle="data.battle" :version="initial.version" />
    </details>
    <details v-if="browseSessionId && archiveEvents.length" class="archive-search" data-testid="archive-search" :open="archiveSearchOpen"
      @toggle="archiveSearchOpen = ($event.currentTarget as HTMLDetailsElement).open">
      <summary>查找史料条目</summary>
      <div class="archive-filters">
        <label>关键词
          <input ref="eventSearch" v-model="query" type="search" maxlength="120" aria-label="查找史料事件"
            aria-describedby="archive-date-search-help" placeholder="日期、阶段、地名、部队或出处" />
        </label>
        <label>条目类型
          <select v-model="archiveFilter" aria-label="史料条目类型">
            <option value="all">全部（{{archiveEvents.length}}）</option>
            <option v-for="(label, kind) in archiveKinds" :key="kind" :value="kind">
              {{label}}（{{archiveIndex.counts[kind]}}）
            </option>
          </select>
        </label>
        <label v-if="archivePhaseOptions.length" class="archive-phase-filter">档案阶段
          <select v-model="archivePhaseFilter" aria-label="档案阶段">
            <option value="all">全部阶段</option>
            <option v-for="option in archivePhaseOptions" :key="option.key" :value="option.key">
              {{option.phase.archive_only ? '附录 · ' : ''}}{{option.phase.label}}（{{option.linked + option.documents}}）
            </option>
            <option value="unlinked">无阶段关联（{{archiveIndex.unlinked}}）</option>
          </select>
        </label>
        <label v-if="archiveUnitOptions.length">关联部队
          <select v-model="archiveUnitFilter" aria-label="关联部队">
            <option value="">全部条目</option>
            <option v-for="unit in archiveUnitOptions" :key="unit.id" :value="unit.id">{{unit.name}}</option>
          </select>
        </label>
      </div>
      <small id="archive-date-search-help" class="muted">输入完整日期可选择文书日期口径，例如 1938-09-30 或 1938年9月30日。</small>
      <div v-if="searchDay" class="archive-date-role" role="region" aria-label="文书日期查找">
        <label>文书日期口径
          <select v-model="archiveDateRole" aria-label="文书日期口径" aria-describedby="archive-date-role-help">
            <option value="any">所有匹配（含关键词）</option>
            <option value="entry">仅文书条目日期</option>
            <option value="reported">仅文书所述日期</option>
          </select>
        </label>
        <small id="archive-date-role-help" class="muted">条目日期按档案登记的单日匹配。所述日期按文书记载的日期范围匹配，包含已标注的计划。</small>
      </div>
      <p v-if="selectedArchivePhase" class="archive-phase-status muted" data-testid="archive-phase-status">
        <strong>{{selectedArchivePhase.phase.label}}</strong>
        阶段登记日期 {{selectedArchivePhase.phase.date.label}} ·
        <template v-if="selectedArchivePhase.phase.archive_only">史料附录。</template>
        <template v-if="selectedArchivePhase.phase.operations?.length || selectedArchivePhase.linked">已绑定 {{selectedArchivePhase.linked}} / 已登记 {{selectedArchivePhase.phase.operations?.length ?? 0}} 条事件。</template>
        <template v-else-if="!selectedArchivePhase.phase.archive_only">此版尚无此阶段的结构化事件。</template>
        <template v-if="selectedArchivePhase.documents">关联文书 {{selectedArchivePhase.documents}} 条。</template>
      </p>
      <p class="archive-result-count muted" role="status">
        <span v-if="initial">档案版本 {{initial.version}} · </span>
        <template v-if="exactDateRole === 'any' && query.trim() && reviewSourceStatus === 'loading' && !matchingEvents.length">正在查找补充出处…</template>
        <template v-else>{{matchingEvents.length ? `显示 ${matchingEvents.length} / ${archiveEvents.length} 条` : '没有匹配的史料条目。'}}</template>
        <span v-if="exactDateRole === 'any' && reviewSourceStatus === 'unavailable'" data-testid="archive-review-search-unavailable">
          部分或全部补充出处暂不可查，原条目仍可检索。
          <button type="button" @click="reviewSourceRetry++; eventSearch?.focus()">重新读取补充出处</button>
        </span>
      </p>
      <ol v-if="matchingEvents.length" class="archive-results" aria-label="史料查找结果">
        <li v-for="row in matchingEvents" :key="row.cursor">
          <button type="button" :aria-label="'查看第 ' + (row.cursor + 1) + ' 条史料'"
            :aria-current="row.cursor === props.data.cursor ? 'step' : undefined"
            @click="previewEvent(row.cursor, $event.currentTarget)">
            <span class="archive-result-header">
              <strong>第 {{ row.cursor + 1 }} 条 · {{ row.event.date_label }}</strong>
              <small class="archive-result-kind">{{archiveKinds[row.kind]}}<template v-if="row.reviewSourceMatch"> · 补充出处匹配</template><template v-if="row.phaseLabels.length"> · {{row.phaseLabels.join('、')}}</template><template v-if="row.cursor === props.data.cursor"> · 保存位置</template></small>
            </span>
            <small v-if="row.entryDateMatch" data-testid="archive-result-entry-date">文书条目日期匹配</small>
            <small v-if="row.reportedDateMatch" data-testid="archive-result-reported-date">所述日期范围包含检索日 · {{row.reportedDateKinds.map(kind => kind === 'planned' ? '计划' : '资料记述').join('、')}}</small>
            <small v-if="row.transitionKinds.length" data-testid="archive-result-transition">{{row.transitionKinds.join('、')}}</small>
            <small>{{row.event.event.slice(0, 64)}}{{row.event.event.length > 64 ? '…' : ''}}</small>
          </button>
        </li>
      </ol>
    </details>
    <div v-if="previewLoading" class="preview-read-status">
      <p role="status">正在读取史料条目…</p>
      <button ref="previewReadCancel" type="button" @click="cancelPreviewRead">取消读取史料条目</button>
    </div>
    <p v-if="previewError" role="alert">{{previewError}}</p>
    <header :class="{'preview-header':preview,'archive-origin-header':originReturnLabel}">
      <strong v-if="preview" ref="previewHeading" tabindex="-1" data-testid="archival-preview-heading">只读预览 · 第 {{data.cursor + 1}} 条</strong>
      <strong v-else ref="savedHeading" tabindex="-1">史料重现 · {{ data.cursor + 1 }} / {{ data.total }}</strong>
      <span v-if="!preview">{{ data.status === 'completed' ? '已读至本版档案末条' : '档案浏览顺序' }}</span>
      <div v-if="preview || originReturnLabel" class="preview-return-actions">
        <button v-if="originReturnLabel" ref="previewOriginReturn" type="button" @click="emit('return-to-origin')">{{originReturnLabel}}</button>
        <button v-if="preview" type="button" :aria-disabled="previewReturning || undefined" @click="closePreview()">{{previewReturning ? '正在同步已保存位置…' : '返回已保存位置'}}</button>
        <button v-if="preview && previewReturnFailed" type="button" @click="closePreview(true)">返回本机当前显示位置</button>
      </div>
    </header>
    <p v-if="preview" class="muted">打开预览时，阅读进度已保存于第 {{ preview.committed_cursor + 1 }} 条。</p>
    <h3 class="entry-heading">
      <span v-if="data.event.archive_entry_id" class="entry-date-kind">文书条目日期</span>
      {{ data.event.date_label }}
    </h3><p>{{ data.event.event }}</p>
    <p>档案条目精度：{{ historicalDatePrecision(data.event.precision) }} · 证据：{{ sourceEvidenceLabel }}</p>
    <ArchiveCommentary v-if="currentCommentary" :entry="currentCommentary.cursor + 1" :text="currentCommentary.explanation" />
    <section v-if="documentTimeWording.length" class="timeline-context archive-time-wording"
      :key="data.dataset_hash + ':' + data.cursor" aria-label="时间原词与史料精度" data-testid="history-related-time-precision">
      <p>关联文书有未注明日界的时间原词，不用于确认本帧的起止钟点。</p>
      <details>
        <summary>查看时间原词（{{documentTimeWording.length}} 份文书）</summary>
        <ul>
          <li v-for="doc in documentTimeWording" :key="doc.id + ':' + doc.cursor">
            <span v-for="word in doc.labels" :key="word" class="archive-time-word">{{word}}</span>
            <small v-if="doc.relation === 'comparison'">不同出处对读</small>
            <p>{{doc.note}}</p>
            <button v-if="browseSessionId" type="button" class="figure-document-button"
              @click="previewEvent(doc.cursor, $event.currentTarget, true)">查看第 {{doc.cursor + 1}} 条文书</button>
          </li>
        </ul>
      </details>
    </section>
    <section v-if="preview?.archive_review" class="archive-annotations archive-editorial-review" aria-label="史料复核意见"
      data-testid="archive-editorial-review">
      <h4>史料复核意见</h4>
      <p>{{preview.archive_review.reason}}</p>
      <ul aria-label="复核所用原条目出处">
        <li v-for="source in preview.archive_review.evidence" :key="source.id">
          <HistoricalSourceLink :title="source.title" :url="source.url" />
          <p class="event-locator">{{source.locator}}</p>
        </li>
      </ul>
      <div v-if="preview.archive_review.supplementary_evidence?.length">
        <h5 class="event-locator">补充出处</h5>
        <ul aria-label="复核补充出处">
          <li v-for="source in preview.archive_review.supplementary_evidence" :key="source.id">
            <HistoricalSourceLink :title="source.title" :url="source.url" />
            <p class="event-locator">{{source.locator}}</p>
            <p class="event-locator">{{source.scope}}</p>
          </li>
        </ul>
      </div>
    </section>
    <p v-else-if="preview?.archive_review_unavailable" class="muted" role="status">暂无法读取史料复核意见，原条目仍可查阅。</p>
    <section v-if="preview?.phase_date_review" class="timeline-context archive-editorial-review"
      aria-label="阶段日期复核" data-testid="archive-phase-date-review">
      <h4>阶段日期复核</h4>
      <dl>
        <dt>档案阶段日期</dt><dd>{{preview.phase_date_review.phase_date}}</dd>
        <dt>关联事件日期</dt><dd>{{preview.phase_date_review.event_date}}</dd>
      </dl>
      <p>{{preview.phase_date_review.reason}}</p>
      <ul aria-label="阶段日期复核出处">
        <li v-for="source in preview.phase_date_review.evidence" :key="source.source_id + source.locator">
          <HistoricalSourceLink :title="source.title" :url="source.url" />
          <p class="event-locator">{{source.locator}}</p>
        </li>
      </ul>
    </section>
    <p v-else-if="preview?.phase_date_review_unavailable" class="muted" role="status">暂无法读取阶段日期复核，原条目仍可查阅。</p>
    <section v-if="timelineNote || timeline?.linked_date_scope" class="timeline-context" aria-label="史料日期关系">
      <div v-if="timelineNote" data-testid="history-timeline-relation">
        <strong>{{timelineNote}}</strong>
        <p v-if="timeline?.previous">上一条记载为 {{timeline.previous.label}}。帧序号表示档案浏览顺序。</p>
      </div>
      <div v-if="timeline?.linked_date_scope" data-testid="history-linked-date-scope">
        <strong>本帧与关联条目的日期范围存在差异</strong>
        <dl>
          <dt>本帧记载</dt><dd>{{timeline.current.label}}</dd>
          <dt>关联条目记载</dt><dd>{{timeline.linked_date_scope.label}}</dd>
        </dl>
      </div>
    </section>
    <section v-if="timeline?.document_phase_dates?.length" class="timeline-context document-phase-dates" aria-label="文书与归档阶段"
      data-testid="history-document-phase-dates">
      <h4>文书与归档阶段</h4>
      <dl>
        <dt>文书条目日期</dt><dd>{{data.event.date_label}}</dd>
      </dl>
      <div v-for="entry in timeline.document_phase_dates" :key="entry.phase_id">
        <dl>
          <dt>归档阶段</dt><dd>{{entry.phase_label}}</dd>
          <dt>阶段日期</dt><dd>{{entry.phase_date}}</dd>
        </dl>
        <p>{{documentDateRelations[entry.disjoint_order ?? entry.relation]}}</p>
        <details>
          <summary>归档范围与出处</summary>
          <p>{{entry.phase_scope}}</p>
          <ul v-if="entry.phase_date_sources.length">
            <li v-for="source in entry.phase_date_sources" :key="source.source_id + source.locator">
              <HistoricalSourceLink :title="source.title" :url="source.url" />
              <p class="event-locator">{{source.locator}}</p>
            </li>
          </ul>
        </details>
      </div>
    </section>
    <section v-if="timeline?.document_reference_phases?.length" class="timeline-context"
      aria-label="累计阶段对读" data-testid="history-document-reference-phases">
      <h4>累计阶段对读</h4>
      <div v-for="entry in timeline.document_reference_phases" :key="entry.phase_id">
        <dl>
          <dt>参考阶段</dt><dd>{{entry.phase_label}}</dd>
          <dt>参考时段</dt><dd>{{entry.phase_date}}</dd>
        </dl>
        <p>{{entry.document_scope}}</p>
      </div>
    </section>
    <section v-if="data.document_reported_dates?.length" class="timeline-context document-reported-dates"
      aria-label="文书所述事项日期" data-testid="history-document-reported-dates">
      <h4>文书所述事项日期</h4>
      <ul>
        <li v-for="(record, index) in data.document_reported_dates" :key="index">
          <strong>{{record.kind === 'planned' ? '计划' : '资料记述'}} · {{reportedDateLabel(record.bounds, record.source_date_label)}}</strong>
          <p>{{record.scope}}</p>
          <ul aria-label="所述日期出处">
            <li v-for="source in record.sources" :key="source.id + '/' + source.locator">
              <HistoricalSourceLink :title="source.title" :url="source.url" />
              <p class="event-locator">{{source.locator}}</p>
            </li>
          </ul>
        </li>
      </ul>
    </section>
    <p v-if="data.event.variant_group">存在并列来源说法，本帧不替代或叠加其他版本。</p>
    <p>{{ data.scope }} {{ data.evidence }}</p>
    <p v-if="data.ordering" data-testid="history-order-scope" class="muted">{{data.ordering.scope}}</p>
    <section v-if="data.document_places?.length" class="archive-annotations" aria-label="文书地点"
      aria-describedby="history-document-place-scope">
      <h4>文书地点（{{data.document_places.length}} 处）</h4>
      <p id="history-document-place-scope" class="muted">
        按档案登记顺序列出，仅供对照史料。编号不表示移动路线，也不能据此认定到场或部署。
      </p>
      <ol aria-label="文书所载地点">
        <li v-for="place in data.document_places" :key="place.name">
          <strong>{{place.name}}</strong>
          <p>{{place.scope}}</p>
          <ul aria-label="地点出处">
            <li v-for="(source, index) in place.sources" :key="index">
              <HistoricalSourceLink :title="source.title" :url="source.url" />
              <small v-if="sourceReviewLabel(source, true)"> · {{sourceReviewLabel(source, true)}}</small>
              <p v-if="source.facsimile_review" class="event-locator">{{source.facsimile_review}}</p>
              <p class="event-locator">{{source.locator}}</p>
            </li>
          </ul>
          <ul v-if="place.unit_mentions?.length"
            :aria-label="place.name + (place.unit_mentions.some(unit => unit.kind === 'organization') ? '所载机构或单位' : '所载单位')">
            <li v-for="unit in place.unit_mentions" :key="unit.name">
              <strong>{{unit.name}}</strong>
              <small v-if="unit.kind === 'organization'"> · 文书所载机构</small>
              <small v-else-if="!unit.roster_unit_id"> · 文书具名</small>
              <p>{{unit.scope}}</p>
              <ul aria-label="具名主体出处">
                <li v-for="(source, index) in unit.sources" :key="index">
                  <HistoricalSourceLink :title="source.title" :url="source.url" />
                  <p class="event-locator">{{source.locator}}</p>
                </li>
              </ul>
            </li>
          </ul>
        </li>
      </ol>
    </section>
    <section v-if="relatedEntries.length" class="archive-annotations" :aria-label="relatedHeading"
      data-testid="history-related-entries">
      <h4>{{relatedHeading}}</h4>
      <p v-if="data.related_phase_events?.length" class="muted">按史料日期对读，不表示阶段接替。</p>
      <p v-if="relatedPlaceReview" class="muted" data-testid="history-related-place-scope">
        地域线索 · {{placeStatusLabels[relatedPlaceReview.status] || '待查证'}}。不证明到场或阵位。
      </p>
      <ul>
        <li v-for="doc in relatedEntries" :key="doc.id + ':' + doc.cursor">
          <button v-if="browseSessionId" type="button" class="figure-document-button"
            @click="previewEvent(doc.cursor, $event.currentTarget, true)">
            查看第 {{doc.cursor + 1}} 条<template v-if="!doc.isDocument"> · {{doc.date_label}}</template>
          </button>
          <strong v-else>第 {{doc.cursor + 1}} 条<template v-if="!doc.isDocument"> · {{doc.date_label}}</template></strong>
          <small v-if="doc.phase" class="archive-chronology-label">{{doc.phase.relation === 'earlier' ? '较早记载' : '较晚记载'}} · {{doc.phase.label}}</small>
          <small v-if="doc.relation === 'comparison'">不同出处对读</small>
          <dl v-if="doc.isDocument" class="related-date-overview">
            <div data-testid="history-related-entry-date">
              <dt>文书条目日期</dt>
              <dd>{{doc.date_label}}</dd>
            </div>
            <div data-testid="history-related-asserted-date">
              <dt>所述事项日期</dt>
              <dd v-if="doc.assertedDateLabels.length">
                <span v-for="label in doc.assertedDateLabels" :key="label">{{label}}</span>
              </dd>
              <dd v-else class="muted">所述事项日期未登记</dd>
            </div>
          </dl>
          <p>{{doc.note}}</p>
          <details v-if="doc.dateReview?.items.length" class="related-document-dates"
            data-testid="history-related-document-dates">
            <summary>{{doc.dateReview.label}}</summary>
            <p>本帧日期 {{data.event.date_label}}。只比较日期范围，日期重合不等于同一事项。</p>
            <ul aria-label="文书事项日期与本帧对读">
              <li v-for="(date, index) in doc.dateReview.items" :key="index">
                <strong>{{date.kind === 'planned' ? '计划' : '资料记述'}} · {{reportedDateLabel(date.bounds, date.source_date_label)}}</strong>
                <span class="related-date-status" :data-relation="date.frame_relation">
                  {{eventDocumentDateRelations[date.frame_relation]}}
                </span>
                <p>{{date.scope}}</p>
                <ul aria-label="文书所述事项的出处">
                  <li v-for="(source, index) in date.sources" :key="index">
                    <HistoricalSourceLink :title="source.title" :url="source.url" />
                    <p class="event-locator">{{source.locator}}</p>
                  </li>
                </ul>
              </li>
            </ul>
          </details>
          <p v-else-if="doc.dateReview" class="muted">该关联出处未登记可对读的事项日期。</p>
          <details v-if="doc.placeReview?.unit_place_mentions.length" class="related-document-dates"
            data-testid="history-related-place-review">
            <summary>具名地域与出处（{{doc.placeReview.unit_place_mentions.length}} 项）</summary>
            <ul aria-label="具名地域线索">
              <li v-for="mention in doc.placeReview.unit_place_mentions" :key="mention.unit_id + '/' + mention.place">
                <strong>{{mention.place}} · {{placeUnitLabels.get(mention.unit_id) || mention.unit_id}}</strong>
                <p>{{placeExtentLabels[mention.event_extent ?? ''] || '投入范围未载'}}。{{mention.document_scope}}</p>
                <small>{{mention.reported_date_overlap_at_same_locator ? '同页段事项日期有重叠'
                  : mention.reported_date_overlap_in_same_source ? '有同源日期重叠，未匹配同一页段'
                  : '未核到与本帧重叠的同源事项日期'}}</small>
                <ul aria-label="地域线索出处">
                  <li v-for="(source, index) in mention.sources" :key="index">
                    <HistoricalSourceLink :title="source.title" :url="source.url" />
                    <p class="event-locator">{{source.locator}}</p>
                  </li>
                </ul>
              </li>
            </ul>
          </details>
          <ul aria-label="关联出处">
            <li v-for="(source, index) in doc.sources" :key="index">
              <HistoricalSourceLink :title="source.title" :url="source.url" />
              <small v-if="sourceReviewLabel(source, true)"> · {{sourceReviewLabel(source, true)}}</small>
              <p v-if="source.facsimile_review" class="event-locator">{{source.facsimile_review}}</p>
              <p class="event-locator">{{source.locator}}</p>
            </li>
          </ul>
        </li>
      </ul>
    </section>
    <details v-if="sourceNotes.length" class="scope-notes" data-testid="history-source-notes">
      <summary>史料异文与缺载（{{sourceNotes.length}}）</summary>
      <ul><li v-for="(note, index) in sourceNotes" :key="index">{{note}}</li></ul>
    </details>
    <details v-if="figures.length" :key="data.dataset_hash" class="scope-notes" data-testid="history-figures">
      <summary>{{figuresAreScoped ? '关联统计' : '史料统计'}}（{{displayedFigures.length}} 条）</summary>
      <label v-if="documentFigures.length && documentFigures.length < figures.length" class="figure-scope-toggle">
        <input v-model="showAllFigures" type="checkbox" />
        显示全档统计（{{figures.length}} 条）
      </label>
      <ul class="figure-list" aria-label="史料统计条目">
        <li v-for="f in displayedFigures" :key="f.index">
          <details>
            <summary>
              <span class="figure-summary-text">
                <span class="figure-heading">
                  <strong>{{f.side}} · {{f.metric}}</strong>
                  <span>{{f.value == null ? '数值缺载' : `${f.value}${f.qualifier ?? ''}`}}</span>
                  <small>{{evidenceLabels[f.evidence_status ?? ''] || '证据等级未标注'}}</small>
                </span>
                <small class="figure-scope">{{f.scope}}</small>
              </span>
            </summary>
            <div v-if="f.periodContext" class="timeline-context" data-testid="archive-statistic-period">
              <strong>{{periodRelations[f.periodContext.disjoint_order ?? f.periodContext.relation]}}</strong>
              <dl>
                <dt>统计期间</dt><dd>{{f.periodContext.period.label}}</dd>
                <dt>归档阶段</dt><dd>{{f.periodContext.phase.label}} · {{f.periodContext.phase.date_label}}</dd>
                <dt>文书题录日期</dt><dd>{{data.event.date_label}}</dd>
              </dl>
            </div>
            <p v-if="f.note">{{f.note}}</p>
            <ul v-if="f.sources.length" class="figure-citations" aria-label="统计出处">
              <li v-for="source in f.sources" :key="source.id || source.title">
                <HistoricalSourceLink :title="source.title" :url="source.url" />
                <small v-if="source.publisher"> · {{source.publisher}}</small>
                <small v-if="source.facsimile_review"> · {{sourceReviewLabel(source)}}</small>
                <small class="figure-locator">{{source.locator || '未登记出处位置'}}</small>
                <small v-if="source.facsimile_review" class="figure-locator">{{source.facsimile_review}}</small>
              </li>
            </ul>
            <p v-else class="muted">此版本未登记此条出处。</p>
            <button v-if="browseSessionId && f.documentCursor >= 0" v-show="f.documentCursor !== data.cursor"
              type="button" class="figure-document-button" @click="previewEvent(f.documentCursor, $event.currentTarget, true)">
              查看关联文书
            </button>
          </details>
        </li>
      </ul>
    </details>
    <section v-if="data.event_binding_status" class="binding-status" data-testid="history-binding-status" aria-label="史料事件绑定状态">
      <div class="binding-status__header"><strong>事件绑定状态</strong><span>{{data.event_binding_status.version}}</span></div>
      <dl>
        <div><dt>来源操作</dt><dd>{{bindingLabels[data.event_binding_status.binding] || data.event_binding_status.binding}}</dd></div>
        <div><dt>单位范围</dt><dd>{{unitBindingLabels[data.event_binding_status.unit_binding] || data.event_binding_status.unit_binding}}</dd></div>
        <div><dt>地理信息</dt><dd>{{geographyLabels[data.event_binding_status.geography_reference] || data.event_binding_status.geography_reference}}</dd></div>
        <div><dt>实时部署</dt><dd>{{data.event_binding_status.live_deployment ? '已提供' : '未提供'}}</dd></div>
        <div><dt>实时战损</dt><dd>{{data.event_binding_status.live_losses ? '已提供' : '未提供'}}</dd></div>
      </dl>
      <div v-if="data.event_binding_status.catalog_anchor_references?.length" class="anchor-references" data-testid="history-catalog-anchor-references">
        <strong>目录地理参考（非部队阵位）</strong>
        <p v-for="reference in data.event_binding_status.catalog_anchor_references" :key="reference.place + reference.anchor">
          {{reference.place}} → {{reference.anchor}} · {{reference.metadata.kind || '参考点'}}
          <small v-if="reference.metadata.uncertainty_km"> · 误差约{{reference.metadata.uncertainty_km}} km</small>
          <a v-if="historicalSourceUrl(reference.metadata.source_url)" :href="historicalSourceUrl(reference.metadata.source_url)"
            target="_blank" rel="noopener noreferrer">目录地名依据</a>
        </p>
      </div>
      <div v-if="data.event_binding_status.unit_scope_gaps?.length" class="scope-gaps" data-testid="history-unit-scope-gaps">
        <strong>投入范围缺口</strong>
        <p>以下具名单位没有完整的本事件投入范围声明，不能按整建制计算：</p>
        <span v-for="gap in data.event_binding_status.unit_scope_gaps" :key="gap.unit_id">{{unitName(gap.unit_id)}} · {{gap.status === 'undeclared' ? '本条未登记各单位投入范围' : gap.status === 'partial' ? '本条仅登记了其他单位的投入范围' : '投入范围待核'}}</span>
      </div>
      <p class="muted">{{data.event_binding_status.scope}}</p>
    </section>
    <p v-else class="binding-status__legacy muted" data-testid="history-binding-status-legacy">旧版回放帧未提供事件绑定状态；关联部队仍仅按史料参考解释。</p>
    <section v-if="data.source_operation" class="source-operation" data-testid="history-operation-binding">
      <strong>本事件部队与地域关联</strong>
      <p>{{data.source_operation.description}}</p>
      <p>具名单位：{{data.source_operation.units.map(u=>u.name).join('、')}}</p>
      <ul v-if="data.source_operation.unit_scopes" data-testid="history-unit-scopes" aria-label="本事件单位投入范围">
        <li v-for="(scope,identity) in data.source_operation.unit_scopes" :key="identity">
          <strong>{{unitName(identity)}} · {{scopeLabels[scope.extent]}}</strong>
          <p>{{scope.scope}}</p>
          <button v-if="unitNames.has(identity) && (!preview || archiveUnits.has(identity))" class="source-unit-button" type="button"
            :aria-label="'查看'+unitNames.get(identity)+'资料'" @click="selectUnit(identity, $event)">查看单位资料</button>
          <HistoricalEvidenceList :evidence="scope.evidence" :sources="sources" />
        </li>
      </ul>
      <p v-else class="muted">本事件未单列各单位投入范围；关联名称不表示全建制到场或行动。</p>
      <ul v-if="preview && !data.source_operation.unit_scopes" aria-label="预览条目的具名单位">
        <li v-for="unit in data.source_operation.units" :key="unit.id">
          <button v-if="archiveUnits.has(unit.id)" type="button" @click="selectUnit(unit.id, $event)">查看{{unit.name}}资料</button>
        </li>
      </ul>
      <section v-if="previewUnit" class="preview-unit-card" data-testid="archival-preview-unit" aria-label="预览单位档案">
        <header>
          <h4 ref="previewUnitHeading" tabindex="-1">{{previewUnit.name}}</h4>
          <button type="button" @click="closePreviewUnit">关闭预览单位资料</button>
        </header>
        <dl>
          <dt>档案层级</dt><dd>{{previewUnit.echelon}}</dd>
          <dt>档案上级</dt><dd>{{previewUnit.parent_id ? unitName(previewUnit.parent_id) : '未载或独立列示'}}</dd>
          <dt>本条投入范围</dt><dd>{{previewScope ? scopeLabels[previewScope.extent] : '史料具名，投入范围未载'}}</dd>
        </dl>
        <div v-if="previewScope" role="group" aria-label="本条投入范围出处">
          <p>{{previewScope.scope}}</p>
          <HistoricalEvidenceList :evidence="previewScope.evidence" :sources="sources" />
        </div>
        <div role="group" aria-label="单位档案出处">
          <strong>单位档案出处</strong>
          <HistoricalEvidenceList :evidence="previewUnit.evidence" :sources="sources" />
        </div>
      </section>
      <section v-if="data.source_operation.date_variants?.length" class="operation-date-variants" data-testid="history-operation-date-variants" aria-label="本事件日期并列说法">
        <strong>日期并列说法</strong>
        <p>当前主时间锚点仍采用 {{data.source_operation.date.label}}。以下说法仅作为来源差异保留。</p>
        <article v-for="variant in data.source_operation.date_variants" :key="variant.label + variant.scope">
          <b>{{variant.label}}</b> · {{variant.scope}}
          <HistoricalEvidenceList :evidence="variant.evidence" :sources="sources" />
        </article>
      </section>
      <section v-if="data.source_operation.transitions?.length" class="operation-transitions" data-testid="history-operation-transitions" aria-label="本事件编制与任务变化">
        <strong>本事件编制与任务变化</strong>
        <p class="muted">跨阶段的人员、装备与库存继承仍待核。</p>
        <article v-for="transition in data.source_operation.transitions" :key="transition.id">
          <p><b>{{transitionLabels[transition.kind] || transition.kind}}</b> ·
            {{transition.from_unit_ids.map(unitName).join('、')}}
            → {{transition.to_unit_ids.map(unitName).join('、')}}</p>
          <p>{{transition.scope}}</p>
          <HistoricalEvidenceList :evidence="transition.evidence" :sources="sources" />
        </article>
      </section>
      <details v-if="data.source_operation.relations?.length" class="operation-relations" data-testid="history-operation-relations">
        <summary>阶段指挥与配属关系</summary>
        <div v-for="relation in data.source_operation.relations" :key="relation.id">
          <p>{{unitName(relation.parent_id)}} → {{unitName(relation.child_id)}} · {{relation.kind}}。{{relation.scope}}</p>
          <HistoricalEvidenceList :evidence="relation.evidence" :sources="sources" />
        </div>
      </details>
      <section v-if="data.source_operation.places.length" data-testid="history-place-evidence" aria-label="地点出处">
        <div v-for="place in data.source_operation.places" :key="place.name">
          <p>{{place.name}} · {{place.position?'地名/区域参考，非精确阵位':'坐标待核，未绘成部队位置'}}</p>
          <HistoricalEvidenceList :evidence="place.evidence" :sources="sources" />
        </div>
      </section>
      <section data-testid="history-operation-evidence" aria-label="关联条目出处">
        <strong>关联条目出处</strong>
        <HistoricalEvidenceList :evidence="data.source_operation.evidence" :sources="sources" />
      </section>
      <p class="muted">{{data.source_operation.limitations}}</p>
    </section>
    <ul aria-label="本帧史料出处">
      <li v-for="s in eventSources" :key="JSON.stringify([s.id || s.title, s.locator])">
        <HistoricalSourceLink :title="s.title" :url="s.url" />
        <small v-if="s.publisher"> · {{ s.publisher }}</small>
        <small v-if="s.id"> · {{ s.id }}</small>
        <small v-if="sourceReviewLabel(s)"> · {{sourceReviewLabel(s)}}</small>
        <p class="event-locator" :class="{muted: !s.locator}">{{s.locator || '未登记出处位置'}}</p>
        <p v-if="s.facsimile_review" class="event-locator">{{s.facsimile_review}}</p>
        <p v-if="s.limitations" class="event-locator">{{s.limitations}}</p>
      </li>
    </ul>
    <details v-if="data.forces.length"><summary>史料提及部队（不表示当前部署）</summary><p v-for="(f,i) in data.forces" :key="i">{{ f.side }} · {{ f.unit }}：{{ f.description }}</p></details>
    <p class="muted">需要改变决策时，请从想定管理创建开放推演。事件回放缺少完整部署，不能直接冒充可计算反事实。</p>
  </section>
</template>
<style scoped>
.history-replay { padding: 18px; color: #c9d7dc; font-size: 13px; line-height: 1.7; }
header { display: flex; justify-content: space-between; color: #e5d09e; gap: 12px; }
h3 { color: #e5edf0; } a { color: #87d5ce; } details { margin-top: 12px; } summary { cursor: pointer; }
.entry-heading { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 8px; }
.entry-date-kind { color: #aac9ce; font-size: 12px; font-weight: 500; }
.archive-annotations { margin-block: 14px; padding-inline-start: 12px; border-inline-start: 2px solid #87b9b8; }
.archive-editorial-review { padding-inline-end: 10px; overflow-wrap: anywhere; }
.archive-annotations ul { list-style: none; margin: 0; padding: 0; }
.archive-annotations li + li { margin-top: 8px; }
.archive-annotations h4 { margin-block: 0 8px; }
.archive-annotations button { max-width: 100%; text-align: start; }
.archive-chronology-label { display: block; margin-block-start: 4px; }
.related-date-overview { display: grid; gap: 3px; margin: 6px 0 8px; }
.related-date-overview > div { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 10px; align-items: baseline; }
.related-date-overview dt { color: #aac9ce; font-size: 12px; }
.related-date-overview dd { display: flex; flex-wrap: wrap; column-gap: 10px; min-width: 0; margin: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.related-document-dates { margin: 6px 0 8px; padding: 4px 8px; border: 1px solid #31515b; border-radius: 5px; overflow-wrap: anywhere; }
.related-document-dates > summary { color: #d2e6e4; }
.related-document-dates > ul > li { border-block-start: 1px solid #31515b; padding-block-start: 4px; }
.related-date-status { display: inline-block; margin-inline-start: 6px; color: #aac9ce; font-size: 12px; }
.related-date-status[data-relation="disjoint"] { color: #edc995; }
.source-operation{margin-block:14px;padding:12px;border-left:2px solid #87b9b8;background:#102a37}.source-operation strong{color:#dce7e9}
.source-unit-button{display:block;margin:0 0 4px}
.preview-unit-card{margin-block:12px;padding:10px;border:1px solid #385e6b;border-radius:5px}
.preview-unit-card header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px}
.preview-unit-card h4{margin:0}
.preview-unit-card dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:4px 12px;margin-block:8px}
.preview-unit-card dd{margin:0;overflow-wrap:anywhere}
.archive-search{margin:0 0 14px;padding:8px 10px;border:1px solid #31515b;border-radius:6px;background:#0d222d}
.archive-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,165px),1fr));gap:8px;margin-top:8px}
.archive-filters label{display:block;min-width:0}
.archive-phase-filter{grid-column:1/-1}
.archive-filters :is(input,select){box-sizing:border-box;display:block;width:100%;margin-top:4px}
.archive-date-role{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,165px),1fr));gap:8px;align-items:end;margin-top:8px}
.archive-date-role label{display:block;min-width:0}
.archive-date-role select{box-sizing:border-box;display:block;width:100%;margin-top:4px}
.archive-filters select,.archive-date-role select{
  appearance:none;color-scheme:dark;padding-inline-end:32px;
  background-image:linear-gradient(45deg,transparent 50%,#a9c8d4 50%),linear-gradient(135deg,#a9c8d4 50%,transparent 50%);
  background-position:right 16px center,right 11px center;
  background-size:5px 5px;background-repeat:no-repeat;
}
@media (forced-colors:active){
  .archive-filters select,.archive-date-role select{appearance:auto;color-scheme:normal;background-image:none}
}
.archive-result-count,.archive-phase-status{margin:6px 0 2px}
.archive-phase-status strong{display:block;color:#c9d7dc;overflow-wrap:anywhere}
.archive-results{list-style:none;padding:0;margin:6px 0;max-height:230px;overflow:auto}
.archive-results button{width:100%;margin:2px 0;text-align:start;white-space:normal}
.archive-results small{display:block;color:#adbac8}
.archive-result-header{display:flex;flex-wrap:wrap;gap:0 8px;align-items:baseline}
.archive-result-header .archive-result-kind{color:#b0cbcf}
.archive-results button[aria-current="step"]{border-color:#a28e62}
.preview-header{align-items:center;border-left:2px solid #c5a96b;padding-inline-start:8px}
.archive-origin-header{align-items:center;flex-wrap:wrap}
.preview-read-status,.preview-return-actions{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px}
.preview-return-actions button[aria-disabled="true"]{opacity:.45;cursor:default}
.event-locator{margin:0;color:#adbac8;font-size:11px}
.timeline-context{margin:12px 0;padding:8px 12px;border-left:2px solid #c5a96b;background:#182b31}.timeline-context strong{color:#e8d39e}.timeline-context p{margin:4px 0}.timeline-context dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:4px 12px;margin:6px 0}.timeline-context dd{margin:0;overflow-wrap:anywhere}
.archive-time-wording{overflow-wrap:anywhere}
.archive-time-wording summary{cursor:pointer;color:#e8d39e}
.archive-time-wording ul{list-style:none;margin:6px 0 0;padding:0}
.archive-time-wording li + li{border-block-start:1px solid #31515b;margin-block-start:6px;padding-block-start:6px}
.archive-time-word{color:#e8d39e;font-weight:600;margin-inline-end:8px}
.document-phase-dates{container-type:inline-size}
.document-reported-dates h4{margin-block:0 8px}
.document-reported-dates ul{list-style:none;margin:0;padding:0}
.document-reported-dates > ul > li + li{margin-block-start:8px;padding-block-start:8px;border-block-start:1px solid #31515b}
@container (max-width:260px){
  .document-phase-dates dl{grid-template-columns:minmax(0,1fr);gap:2px}
  .document-phase-dates dt{color:#adbac8;font-size:12px}
  .document-phase-dates dd + dt{margin-top:4px}
}
.scope-notes{margin:10px 0;padding:7px 10px;border:1px solid #31515b;border-radius:6px}
.scope-notes summary{cursor:pointer}.scope-notes ul{margin:6px 0 0;padding-inline-start:1.5em}
.figure-scope-toggle{display:flex;align-items:center;gap:6px;width:fit-content;margin:6px 0;color:#adbac8;cursor:pointer}
.scope-notes .figure-list{list-style:none;padding:0}
.figure-list>li{border-top:1px solid #31515b;padding:6px 0;overflow-wrap:anywhere}
.figure-list details{margin:0}
.figure-list summary{display:flex;align-items:flex-start;gap:6px}
.figure-list summary::-webkit-details-marker{display:none}
.figure-list summary::before{content:'';flex:none;margin-top:8px;border-block:4px solid transparent;border-inline-start:5px solid currentColor}
.figure-list details[open]>summary::before{transform:rotate(90deg)}
.figure-summary-text{min-width:0}
.figure-list p{margin:6px 0}
.figure-heading{display:flex;flex-wrap:wrap;gap:0 8px;align-items:baseline}
.figure-heading>span{color:#e5d09e;font-variant-numeric:tabular-nums}
.figure-heading small,.figure-scope,.figure-locator{color:#adbac8}
.figure-scope,.figure-locator{display:block}
.figure-citations li + li{margin-top:4px}
.figure-document-button{margin-top:5px}
.binding-status{margin-block:14px;padding:12px 14px;border:1px solid #31515b;border-radius:8px;background:#0d222d}.binding-status__header{display:flex;justify-content:space-between;gap:12px;color:#dce7e9}.binding-status__header span{font-size:11px;color:#89abb2}.binding-status dl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px 18px;margin:10px 0}.binding-status dl div{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #1d3943;padding-bottom:4px}.binding-status dt{color:#89abb2}.binding-status dd{margin:0;color:#e6f0ef;text-align:right}.binding-status__legacy{margin:14px 0;padding:10px 12px;border-left:2px solid #71868a;background:#11242b}
.anchor-references{margin-top:10px;padding:8px 10px;border-left:2px solid #c5a96b;background:#182b31}.anchor-references strong{color:#e8d39e}.anchor-references p{margin:4px 0;color:#c9d7dc}.anchor-references small{color:#91a9ad}
.scope-gaps{margin-top:10px;padding:8px 10px;border-left:2px solid #c47d66;background:#2b2020}.scope-gaps strong{color:#f0b49b}.scope-gaps p{margin:4px 0;color:#d8c7c2}.scope-gaps span{display:inline-block;margin:3px 6px 0 0;padding:2px 6px;border:1px solid #68433a;border-radius:4px;color:#ecc7ba;font-size:11px}
.operation-transitions{margin-top:10px;padding:9px 10px;border-left:2px solid #d3a85f;background:#2a2a20}.operation-transitions strong{color:#eed39a}.operation-transitions article{margin-top:8px;padding-top:7px;border-top:1px solid #524b32}.operation-transitions p{margin:3px 0}.operation-transitions small{display:block;color:#adbaaa}.operation-relations{margin-top:10px;padding-top:8px;border-top:1px solid #304752}.operation-relations p{margin:6px 0;color:#c9d7dc}
.operation-date-variants{margin-top:10px;padding:9px 10px;border-left:2px solid #889cc3;background:#1b2433}.operation-date-variants strong{color:#cbd8f1}.operation-date-variants p{margin:4px 0}.operation-date-variants article{margin-top:7px;padding-top:6px;border-top:1px solid #39465e}.operation-date-variants small{display:block;color:#adbacd}
@media (max-width:560px){.binding-status dl{grid-template-columns:1fr}.binding-status dl div{justify-content:flex-start}.binding-status dd{text-align:left}}
</style>
