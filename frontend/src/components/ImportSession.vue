<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue';
import { api, ApiError } from '../api';
import { isConfirmedMissingSession, requireSavedSnapshot } from '../archiveReads';
import { clearFixedImportTicket, readFixedImportTicket, saveFixedImportTicket, type FixedImportTicket } from '../fixedImportTicket';
import { matchesArchive } from '../resumeSelection';
import { FIXED_ARCHIVE_COMPACT_LABEL, SESSION_IMPORT_LIMIT_LABEL, SESSION_IMPORT_MAX_BYTES } from '../sessionTransfer';
import type { FixedArchiveIdentity, ImportPreview, Snapshot } from '../types';

const props = defineProps<{ openImported: (value: Snapshot) => Promise<void> }>();
const emit = defineEmits<{ refreshSaved: [] }>();
const dialog = ref<HTMLDialogElement | null>(null), fileInput = ref<HTMLInputElement | null>(null);
const snapshotInput = ref<HTMLInputElement | null>(null);
const cancelButton = ref<HTMLButtonElement | null>(null);
const preview = ref<ImportPreview | null>(null), error = ref(''), committedId = ref('');
const previewRetry = ref(false);
const receiptNotice = ref('');
const openInvalidated = ref(false);
const receiptState = ref<'new' | 'unknown' | 'retry'>('new');
const retainedAttempt = computed(() => !!committedId.value || receiptState.value !== 'new');
type TransferPhase = 'importing' | 'checking' | 'opening';
const phase = ref<'idle' | 'reading' | 'validating' | TransferPhase>('idle');
const transferInProgress = computed(() => phase.value === 'importing' || phase.value === 'checking' || phase.value === 'opening');
const readingPreviousReceipt = ref(false);
const status = computed(() => readingPreviousReceipt.value ? '正在读取上次导入记录…' :
  ({idle:receiptNotice.value,reading:'正在读取本机文件…',validating:'正在校验文件…',importing:'正在恢复存档…',
  checking:'正在只读核对导入结果…',opening:'正在打开已导入战局…'}[phase.value]));
const readerLabels = {source_only:'仅浏览固定史料', dsh:'DSH 史料讲解', afsim:'AFSIM 史料重现'};
let documentJson: string | null = null, snapshotJson: string | null = null;
let documentIdentity: {sessionId?: string; turn?: number; datasetHash?: string; cursor?: number} | undefined;
let legacySessionId: string | undefined;
let requestId = '';
let fixedTicket: FixedImportTicket | undefined;
let dialogOpenSequence = 0;
let committedArchive: FixedArchiveIdentity | undefined;
let generation = 0;
let pendingReadInput: HTMLInputElement | undefined;
let pendingPreview: AbortController | undefined;
const primaryReadInProgress = computed(() => phase.value === 'reading' && pendingReadInput === fileInput.value);
type ImportTransfer = {controller:AbortController; phase:TransferPhase; timer:ReturnType<typeof setTimeout>};
let pendingTransfer: ImportTransfer | undefined;
function payload() { return { document_json: documentJson, ...(snapshotJson ? {snapshot_json:snapshotJson} : {}) }; }
function invalidatePreview() {
  const ticket = ++generation;
  pendingReadInput = undefined;
  pendingPreview?.abort();
  pendingPreview = undefined;
  previewRetry.value = false;
  if (phase.value === 'reading' || phase.value === 'validating') phase.value = 'idle';
  return ticket;
}
function reset() {
  invalidatePreview();
  documentJson = null; snapshotJson = null; requestId = ''; committedArchive = undefined;
  documentIdentity = undefined; legacySessionId = undefined;
  fixedTicket = undefined;
  preview.value = null; error.value = ''; committedId.value = ''; receiptNotice.value = '';
  openInvalidated.value = false; receiptState.value = 'new';
  if (fileInput.value) fileInput.value.value = '';
  if (snapshotInput.value) snapshotInput.value.value = '';
}
async function open() {
  const modal = dialog.value;
  if (!modal || transferInProgress.value || document.querySelector('dialog[open]')) return;
  const sequence = ++dialogOpenSequence;
  const reread = !retainedAttempt.value || openInvalidated.value;
  if (reread) reset();
  readingPreviousReceipt.value = reread;
  // Open before waiting for the native read so normal modal exclusivity
  // applies immediately, including to shortcuts triggered by the host menu.
  modal.showModal();
  if (reread) {
    const ticket = await readFixedImportTicket();
    if (sequence !== dialogOpenSequence || !modal.open) return;
    if (ticket) {
      fixedTicket = ticket;
      requestId = ticket.request_id;
      receiptState.value = 'unknown';
      error.value = '上次导入的保存结果未核对。可先查找原存档，无需重新选择或上传文件。';
    }
    readingPreviousReceipt.value = false;
  }
  await nextTick();
  if (sequence !== dialogOpenSequence || !modal.open) return;
  const focused = document.activeElement;
  if (focused !== cancelButton.value && focused !== modal && focused !== document.body) return;
  if (receiptState.value === 'unknown') modal.querySelector<HTMLElement>('[data-testid="import-check-receipt"]')?.focus();
  else if (retainedAttempt.value) modal.querySelector<HTMLElement>('[data-testid="import-confirm"]')?.focus();
  else fileInput.value?.focus();
}
function leave() {
  ++dialogOpenSequence;
  readingPreviousReceipt.value = false;
  if (retainedAttempt.value || openInvalidated.value) emit('refreshSaved');
  if (!retainedAttempt.value || openInvalidated.value) reset();
}
function close() {
  if (transferInProgress.value) return;
  leave(); dialog.value?.close();
}
function onCancel(event: Event) {
  if (transferInProgress.value) event.preventDefault();
  else leave();
}
function chooseDifferentFile() {
  if (transferInProgress.value) return;
  if (retainedAttempt.value) emit('refreshSaved');
  if (fixedTicket) void clearFixedImportTicket(fixedTicket);
  reset();
  void nextTick(() => fileInput.value?.focus());
}
onBeforeUnmount(() => {
  ++dialogOpenSequence;
  invalidatePreview();
  const current = pendingTransfer;
  if (current && finishTransfer(current)) current.controller.abort();
});
async function validatePreview(ticket: number) {
  preview.value = null;
  const validation = new AbortController();
  pendingPreview = validation;
  const timer = setTimeout(() => validation.abort(), 120000);
  try {
    const previewId = randomRequestId();
    const result = await api.previewImport({...payload(), preview_request_id:previewId}, validation.signal);
    if (ticket !== generation) return;
    if (!matchesSelectedFile(result,previewId)) {
      previewRetry.value = true;
      error.value = '校验结果与当前文件不一致。请重试校验当前文件。';
      return;
    }
    preview.value = result;
    previewRetry.value = result.conflict;
  } catch (e) {
    if (ticket !== generation) return;
    const timedOut = validation.signal.aborted;
    previewRetry.value = timedOut || !(e instanceof ApiError) || e.status >= 500 || [408,429].includes(e.status);
    error.value = timedOut ? '文件校验超时。可重试校验当前文件。'
      : previewRetry.value ? '暂时无法校验文件。可重试校验当前文件。'
      : e instanceof ApiError ? e.message : String(e);
  } finally {
    clearTimeout(timer);
    if (ticket === generation) { pendingPreview = undefined; phase.value = 'idle'; }
  }
}
function randomRequestId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
}
function objectField(value: unknown): Record<string,unknown> | undefined {
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string,unknown> : undefined;
}
function matchText(value: unknown) { return typeof value === 'string' ? value : undefined; }
function matchNumber(value: unknown) { return typeof value === 'number' ? value : undefined; }
function selectedDocumentIdentity(value: Record<string,unknown>) {
  const session = value.format === 'gentactix-session-v1' || value.format === 'gentactix-session-v2'
    ? objectField(value.session) : undefined;
  const content = session ?? value;
  const replay = objectField(objectField(content.war_state)?.history_replay);
  return {sessionId:matchText(session?.id),turn:matchNumber(content.turn_count),
    datasetHash:matchText(replay?.dataset_hash),cursor:matchNumber(replay?.cursor)};
}
function matchesSelectedFile(result: ImportPreview, previewId: string) {
  const id = documentIdentity?.sessionId ?? legacySessionId;
  if (!id || result?.session_id !== id) return false;
  const replay = result.historical_replay;
  if ((documentIdentity?.turn !== undefined && result.turn_count !== documentIdentity.turn) ||
      (documentIdentity?.datasetHash !== undefined && replay?.dataset_hash !== documentIdentity.datasetHash) ||
      (documentIdentity?.cursor !== undefined && replay?.cursor !== documentIdentity.cursor)) return false;
  if (result.preview_binding === undefined) return true; // Older backend: match the file's own metadata.
  const binding = result.preview_binding;
  const expected = binding?.file_fingerprints;
  return binding?.request_id === previewId && Array.isArray(expected) && expected.length === 2 &&
    typeof expected[0] === 'string' && /^[a-f0-9]{64}$/.test(expected[0]) &&
    (snapshotJson === null ? expected[1] === null : typeof expected[1] === 'string' && /^[a-f0-9]{64}$/.test(expected[1]));
}
async function retryPreview() {
  if (!previewRetry.value || phase.value !== 'idle' || !documentJson || retainedAttempt.value) return;
  const input = snapshotJson !== null ? snapshotInput.value : fileInput.value;
  const keyboard = document.activeElement?.matches('[data-testid="import-preview-retry"]');
  if (keyboard) input?.focus();
  const ticket = invalidatePreview();
  error.value = '';
  phase.value = 'validating';
  await validatePreview(ticket);
  if (ticket !== generation || !keyboard || document.activeElement !== input) return;
  if (previewRetry.value) focusAction('import-preview-retry');
  else if (preview.value && !preview.value.conflict) focusAction('import-confirm');
}
function stopLocalRead() {
  const input = pendingReadInput;
  if (!input || phase.value !== 'reading') return;
  invalidatePreview(); // This local byte read cannot be interrupted. Discard its eventual result.
  input.value = '';
  error.value = '已停止等待读取本机文件，可重新选择备份。';
  input.focus();
}
async function read(event: Event, legacy = false) {
  if (readingPreviousReceipt.value || transferInProgress.value || retainedAttempt.value) return;
  const input = event.target as HTMLInputElement;
  // A companion chosen by an already open picker must not invalidate the
  // primary read that it depends on.
  if (legacy && primaryReadInProgress.value) {
    input.value = '';
    return;
  }
  const ticket = invalidatePreview();
  preview.value = null; error.value = '';
  snapshotJson = null; legacySessionId = undefined; requestId = '';
  if (!legacy) {
    documentJson = null; documentIdentity = undefined;
    if (snapshotInput.value) snapshotInput.value.value = '';
  }
  const file = input.files?.[0];
  if (!file) return;
  pendingReadInput = input;
  phase.value = 'reading';
  try {
    if (file.size > SESSION_IMPORT_MAX_BYTES) {
      input.value = '';
      error.value = `文件超过 ${SESSION_IMPORT_LIMIT_LABEL}，不能直接导入。` +
        (legacy ? '' : `迁移固定史料时，请在原阅读器选择「${FIXED_ARCHIVE_COMPACT_LABEL}」。`);
      return;
    }
    let raw: string;
    {
      let bytes: ArrayBuffer;
      try { bytes = await file.arrayBuffer(); }
      catch { throw new Error('无法从本机读取所选文件，请重新选择该文件或其他备份。'); }
      if (ticket !== generation) return;
      // Do not let replacement characters make a damaged backup look like
      // valid JSON with silently changed text. A leading UTF-8 BOM is fine.
      try { raw = new TextDecoder('utf-8',{fatal:true}).decode(bytes); }
      catch { throw new Error('文件不是有效的 UTF-8。请使用原始备份，或核对原文件编码后另存为 UTF-8 再试。'); }
    }
    let value: unknown;
    try { value = JSON.parse(raw); } catch { throw new Error('无法读取 JSON，请选择有效的战局文件'); }
    const document = objectField(value);
    if (!document) throw new Error('JSON 顶层必须是对象');
    if (legacy) { snapshotJson = raw; legacySessionId = matchText(document.session_id); }
    else { documentJson = raw; documentIdentity = selectedDocumentIdentity(document); }
    if (!documentJson) throw new Error('请先选择战局 JSON 文件');
    pendingReadInput = undefined;
    phase.value = 'validating';
    await validatePreview(ticket);
  } catch (e) {
    if (ticket === generation) {
      input.value = '';
      error.value = e instanceof Error ? e.message : String(e);
    }
  } finally {
    if (ticket === generation) { pendingReadInput = undefined; phase.value = 'idle'; }
  }
}
function focusAction(id: string) {
  void nextTick(() => dialog.value?.querySelector<HTMLElement>(`[data-testid="${id}"]`)?.focus());
}
const noImportReceipt = '未收到本次导入的确认。请先核对是否已保存，系统不会自动重传文件。';
const importCheckUnavailable = '暂时无法核对导入结果。可再次核对，系统不会自动重传文件。';
function beginTransfer(nextPhase: TransferPhase) {
  const timer = setTimeout(() => stopTransfer(true),
    nextPhase === 'importing' ? 120000 : nextPhase === 'opening' ? 15000 : 8000);
  const transfer = {controller:new AbortController(),phase:nextPhase,timer};
  pendingTransfer = transfer; phase.value = nextPhase;
  error.value = ''; receiptNotice.value = '';
  focusAction('import-stop-wait');
  return transfer;
}
function finishTransfer(transfer: ImportTransfer) {
  if (pendingTransfer !== transfer) return false;
  clearTimeout(transfer.timer);
  pendingTransfer = undefined; phase.value = 'idle';
  return true;
}
function stopTransfer(timedOut = false) {
  const transfer = pendingTransfer;
  if (!transfer || !finishTransfer(transfer)) return;
  transfer.controller.abort();
  if (transfer.phase === 'opening') {
    error.value = `战局已导入，${timedOut ? '打开超时' : '已停止等待打开'}。可只读重试打开。`;
    focusAction('import-confirm');
  } else {
    receiptState.value = 'unknown';
    error.value = transfer.phase === 'checking' ? importCheckUnavailable : noImportReceipt;
    focusAction('import-check-receipt');
  }
}
const identityChanged = () => new ApiError(409, '存档身份已变化。', undefined, undefined, 'archive_identity_changed');
function expectedImportArchive() {
  if (fixedTicket) return {digest:fixedTicket.dataset_hash, reader:fixedTicket.reader ?? 'source_only'} as const;
  const replay = preview.value?.historical_replay;
  if (replay && (replay.reader === 'source_only' || (replay.reader === 'dsh' && replay.durable_import_receipt === true)))
    return {digest:replay.dataset_hash, reader:replay.reader};
}
function applyReceipt(result?: {session_id:string;turn_count:number;archive_identity?:FixedArchiveIdentity;import_request_id?:string},
  fromSubmission = false) {
  if (!result || result.session_id !== (fixedTicket?.session_id ?? preview.value?.session_id) ||
      !Number.isSafeInteger(result.turn_count) || result.turn_count < 0) throw Error('导入回执与当前预览不一致。');
  const digest = expectedImportArchive()?.digest;
  if (digest) {
    // Direct confirmation must identify this submission. A read-only lookup
    // already checked its outer request ID and can also read older receipts.
    if ((fromSubmission || result.import_request_id !== undefined) && result.import_request_id !== requestId)
      throw Error('无法确认导入请求。');
    if (!result.archive_identity || !/^[a-f0-9]{32}$/.test(result.archive_identity.instance))
      throw Error('导入回执缺少本机史料存档标识。');
    if (result.archive_identity.dataset_hash !== digest) throw identityChanged();
  }
  committedId.value = result.session_id;
  committedArchive = result.archive_identity;
  receiptState.value = 'new';
}
function invalidated(reason: unknown) {
  if (!(reason instanceof ApiError) ||
      !['archive_identity_changed','saved_session_missing','import_receipt_conflict'].includes(reason.code ?? '')) return false;
  const expected = committedId.value || fixedTicket?.session_id || preview.value?.session_id;
  if (reason.code === 'saved_session_missing' && (!expected || !isConfirmedMissingSession(reason,expected))) return false;
  openInvalidated.value = true;
  if (fixedTicket) void clearFixedImportTicket(fixedTicket);
  error.value = reason.code === 'saved_session_missing'
    ? '此存档已不存在，未自动打开。请关闭对话框，再选择原文件导入或打开其他存档。'
    : '此存档已替换或不属于本次导入，未自动打开。请关闭对话框，核对已保存战局后再打开。';
  emit('refreshSaved');
  focusAction('import-error');
  return true;
}
async function openCommitted() {
  const transfer = beginTransfer('opening');
  try {
    const response = await api.openImportedSession(committedId.value, committedArchive, transfer.controller.signal);
    if (pendingTransfer !== transfer) return;
    const restored = requireSavedSnapshot(response,committedId.value);
    const expected = expectedImportArchive();
    const settings = restored.settings;
    const sameReader = expected?.reader === 'source_only' ? settings?.history_source_only === true
      : settings?.product_mode === 'analysis' && settings.simulation_mode === 'replay' &&
        settings.execution_backend === 'narrative' && settings.history_source_only !== true;
    if ((committedArchive && !matchesArchive(committedArchive,restored.archive_identity)) ||
        (expected && (!sameReader || restored.war_state?.history_replay?.dataset_hash !== expected.digest))) throw identityChanged();
    const completed = fixedTicket;
    finishTransfer(transfer);
    dialog.value?.close(); reset();
    // Keep the receipt until the parent has recorded the newly opened archive.
    await props.openImported(restored);
    if (completed) await clearFixedImportTicket(completed);
  } catch (e) {
    if (!finishTransfer(transfer) || invalidated(e)) return;
    error.value = '战局已导入，暂时无法打开。可只读重试，或从已保存战局恢复。';
    focusAction('import-confirm');
  }
}
async function confirm() {
  if (readingPreviousReceipt.value || phase.value !== 'idle' || openInvalidated.value || receiptState.value === 'unknown' ||
      (!committedId.value && (!preview.value || preview.value.conflict))) return;
  if (committedId.value) { await openCommitted(); return; }
  const transfer = beginTransfer('importing');
  try {
    requestId ||= randomRequestId();
    const record = preview.value;
    const expected = expectedImportArchive();
    if (record && expected && /^[a-f0-9]{64}$/.test(expected.digest)) {
      fixedTicket = {session_id:record.session_id,request_id:requestId,dataset_hash:expected.digest,
        ...(expected.reader === 'dsh' ? {reader:'dsh'} : {})};
      const recorded = await saveFixedImportTicket(fixedTicket);
      if (pendingTransfer !== transfer) return;
      if (!recorded) {
        finishTransfer(transfer);
        if (receiptState.value === 'new') { fixedTicket = undefined; requestId = ''; }
        error.value = '无法保存本次导入的核对记录，未提交导入。已保留所选备份，恢复本页存储后可再确认。';
        focusAction('import-error');
        return;
      }
    }
    const binding = record?.preview_binding;
    const result = await api.importSession({...payload(),import_request_id:requestId,
      ...(binding ? {expected_preview_fingerprints:binding.file_fingerprints} : {})},transfer.controller.signal);
    if (pendingTransfer !== transfer) return;
    applyReceipt(result, true);
    finishTransfer(transfer);
    await openCommitted();
  } catch (e) {
    if (!finishTransfer(transfer) || invalidated(e)) return;
    if (e instanceof ApiError && e.code === 'import_preview_changed') {
      if (fixedTicket) void clearFixedImportTicket(fixedTicket);
      fixedTicket = undefined; requestId = ''; preview.value = null;
      receiptState.value = 'new'; previewRetry.value = true;
      error.value = e.message;
      focusAction('import-preview-retry');
      return;
    }
    const storageRejected = e instanceof ApiError && !!preview.value && !!requestId && e.sessionId === preview.value.session_id &&
      e.importRequestId === requestId &&
      ((e.status === 507 && e.code === 'import_storage_full') ||
       (e.status === 503 && e.code === 'import_storage_not_writable') ||
       (e.status === 502 && e.code === 'import_storage_write_failed'));
    if (storageRejected) {
      // This archive's writer explicitly did not publish. Keep the verified
      // files and let the user retry after restoring storage, without a GET.
      if (fixedTicket) void clearFixedImportTicket(fixedTicket);
      fixedTicket = undefined; requestId = ''; receiptState.value = 'new';
      receiptNotice.value = '';
      error.value = e.message;
      const focus = document.activeElement;
      if (focus?.matches('[data-testid="import-confirm"],[data-testid="import-stop-wait"]') ||
          focus === document.body || focus === dialog.value) {
        focusAction('import-confirm');
      }
      return;
    }
    if (e instanceof ApiError && e.status >= 400 && e.status < 500 && ![404,408].includes(e.status)
        && e.code !== 'archive_writer_busy') {
      // This request was explicitly rejected, not lost. The next action
      // must not resurrect it as an import that might still have committed.
      if (fixedTicket) void clearFixedImportTicket(fixedTicket);
      fixedTicket = undefined; requestId = ''; receiptState.value = 'new';
      if (e.code === 'import_target_exists' && preview.value) {
        preview.value = {...preview.value, conflict: true};
        previewRetry.value = true;
      }
      error.value = e.message;
      focusAction('import-error');
    } else {
      receiptState.value = 'unknown';
      error.value = noImportReceipt;
      focusAction('import-check-receipt');
    }
  }
}
async function checkReceipt() {
  const sid = fixedTicket?.session_id ?? preview.value?.session_id;
  if (phase.value !== 'idle' || !sid || !requestId || receiptState.value !== 'unknown' || openInvalidated.value) return;
  const transfer = beginTransfer('checking');
  try {
    const result = await api.importReceipt(sid,requestId,transfer.controller.signal);
    if (pendingTransfer !== transfer) return;
    if (result?.session_id !== sid || result.request_id !== requestId) throw Error('无法确认导入请求。');
    if (result.state === 'pending') {
      finishTransfer(transfer);
      receiptNotice.value = '本次导入仍在保存。稍后可再次核对，系统不会重传文件。';
      focusAction('import-check-receipt');
      return;
    }
    if (result.state === 'missing') {
      finishTransfer(transfer);
      if (fixedTicket && !documentJson) {
        const missing = fixedTicket;
        reset();
        error.value = '暂未找到本次导入的存档。请重新选择原文件，核对预览后再导入。';
        const sequence = dialogOpenSequence, selection = generation;
        void nextTick(() => {
          if (sequence === dialogOpenSequence && generation === selection && dialog.value?.open) fileInput.value?.focus();
        });
        void clearFixedImportTicket(missing);
        return;
      }
      receiptState.value = 'retry';
      error.value = '未找到本次导入的存档。可用同一请求重试导入原文件。';
      focusAction('import-confirm');
      return;
    }
    if (result.state !== 'ready') throw Error('导入结果尚未确认。');
    applyReceipt(result.receipt);
    finishTransfer(transfer);
    await openCommitted();
  } catch (reason) {
    if (!finishTransfer(transfer) || invalidated(reason)) return;
    error.value = reason instanceof ApiError && reason.code === 'archive_writer_busy'
      ? '另一进程正在保存该编号。请稍后核对，系统不会重传文件。' : importCheckUnavailable;
    focusAction('import-check-receipt');
  }
}
defineExpose({ open });
</script>

<template>
  <dialog ref="dialog" class="settings-dialog tactical-window import-dialog" aria-labelledby="import-title"
    @cancel="onCancel">
    <header class="window-heading"><span class="window-index">RESTORE SESSION</span><h2 id="import-title">导入已保存战局</h2></header>
    <div class="import-content">
      <p>选择导出的 JSON，核对预览后确认恢复。不会覆盖同 ID 战局或修改当前打开的战局。</p>
      <label>战局 JSON 文件<input ref="fileInput" type="file" accept=".json,application/json"
        :disabled="readingPreviousReceipt || transferInProgress || retainedAttempt" @change="read($event)" /></label>
      <details><summary>旧版导出兼容</summary><p>旧版文件未记录完整规则配置，还需选择当时保存的原会话快照 JSON。</p>
        <p v-if="primaryReadInProgress" class="muted">请等主备份读取完毕，再选择原会话快照。</p>
        <label>原会话快照 JSON<input ref="snapshotInput" type="file" accept=".json,application/json"
          :disabled="readingPreviousReceipt || transferInProgress || retainedAttempt || primaryReadInProgress" @change="read($event, true)" /></label>
      </details>
      <p v-if="status" role="status">{{ status }}</p>
      <p v-if="phase==='importing'" class="muted">停止等待不会撤回已发出的导入请求。</p>
      <p v-if="error" class="bad" role="alert" tabindex="-1" data-testid="import-error">{{ error }}</p>
      <p v-else-if="preview?.disk_only_conflict" class="bad" role="alert">磁盘已有同 ID 的存档，本次未载入。原文件已保留，请核对存档或选择其他文件。</p>
      <p v-else-if="preview?.conflict" class="bad" role="alert">该 ID 已存在，不能导入。请从已保存战局打开，或选择其他文件。</p>
      <button v-if="previewRetry" type="button" data-testid="import-preview-retry" @click="retryPreview">重试校验当前文件</button>
      <section v-if="preview" data-testid="import-preview" aria-label="导入预览">
        <h3>{{ preview.scenario }}</h3>
        <template v-if="preview.historical_replay">
          <p>{{ preview.session_id }} · {{ readerLabels[preview.historical_replay.reader] }}</p>
          <dl class="archive-details" data-testid="import-replay-details">
            <dt>固定史料版本</dt><dd>{{ preview.historical_replay.profile_version ?? '早期档案未登记版本号' }}</dd>
            <dt>阅读位置</dt><dd>第 {{ preview.historical_replay.cursor + 1 }} 条 / 共 {{ preview.historical_replay.total }} 条</dd>
            <dt>当前条目日期</dt><dd>{{ preview.historical_replay.date_label }}</dd>
            <dt>编制参考</dt><dd>{{ preview.unit_count }} 条</dd>
          </dl>
        </template>
        <template v-else>
          <p>{{ preview.session_id }} · T+{{ preview.turn_count }} · {{ preview.time_step }} · {{ preview.simulation_mode === 'open' ? '开放推演' : '历史回放' }}</p>
          <p>{{ preview.unit_count }} 个单位 · {{ preview.order_count }} 项命令 · {{ preview.agent_count }} 个单位 Agent</p>
        </template>
        <p v-for="warning in preview.warnings" :key="warning" class="muted">{{ warning }}</p>
      </section>
    </div>
    <footer class="window-footer">
      <button ref="cancelButton" autofocus :disabled="transferInProgress" @click="close">{{ retainedAttempt ? '关闭' : '取消' }}</button>
      <button v-if="phase==='reading'" @click="stopLocalRead">停止等待读取</button>
      <button v-if="transferInProgress" data-testid="import-stop-wait" @click="stopTransfer()">停止等待</button>
      <button v-if="receiptState==='unknown' && !openInvalidated" data-testid="import-check-receipt"
        :disabled="transferInProgress" @click="checkReceipt">核对导入结果</button>
      <button v-if="retainedAttempt && !transferInProgress" @click="chooseDifferentFile">另选文件</button>
      <button class="primary" data-testid="import-confirm"
        :disabled="readingPreviousReceipt || phase!=='idle' || openInvalidated || receiptState==='unknown' || (!committedId && (!preview || preview.conflict))"
        @click="confirm">{{ committedId ? '重试打开已导入战局' : receiptState==='retry' ? '用原请求重试导入' : '确认导入并打开' }}</button>
    </footer>
  </dialog>
</template>

<style scoped>
.import-content { padding: 18px 24px; max-height: 65vh; overflow: auto; }
label { display: block; margin: 18px 0; }
input { display: block; margin-top: 8px; width: 100%; }
section { border-top: 1px solid var(--line); margin-top: 16px; padding-top: 10px; overflow-wrap: anywhere; }
.archive-details { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 5px 14px; }
.archive-details dd { margin: 0; }
.window-footer { flex-wrap: wrap; }
.window-footer button { white-space: nowrap; }
</style>
