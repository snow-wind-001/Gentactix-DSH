<script setup lang="ts">
import {savedProgressLabel, type SavedSession} from "./savedSession";
// 薄 UI 编排：与 app.py 的侧栏/地图/战报三区结构对齐，
// 所有「数据实况」caption（交战统计、史料注入、守恒提示）照搬旧版文案口径。
import { computed, defineAsyncComponent, nextTick, onMounted, onBeforeUnmount, reactive, ref, watch } from "vue";
import { api, ApiError, resumeBackendAddress, type DesktopBackendStatus } from "./api";
import { ARCHIVAL_READ_TIMEOUT, InvalidSavedSnapshot, confirmGuardedArchiveInvalidation, isConfirmedMissingSession,
  readRecoverySnapshot, requireSavedSnapshot, savedArchiveFrameMatches, type ArchiveReadInvalidation } from './archiveReads';
import { clearPendingFixedLaunch, parseFixedLaunch, readPendingFixedLaunch, savePendingFixedLaunch,
  clearPendingDocumentaryLaunch, parseDocumentaryLaunch, readPendingDocumentaryLaunch, savePendingDocumentaryLaunch,
  clearPendingArchiveLaunchFallback, readPendingArchiveLaunchFallback, savePendingArchiveLaunchFallback,
  type ArchiveLaunchTicket } from './fixedLaunchTicket';
import { clearFixedDeleteTicket, fixedDeleteTicket, readFixedDeleteTickets, rowForFixedDelete, sameFixedDelete,
  saveFixedDeleteTicket, type FixedDeleteTicket } from './fixedDeleteTicket';
import { clearDocumentaryRetryId, readDocumentaryRetryId, storeDocumentaryRetryId } from './documentaryRetryStorage';
import { clearWebResumeIfSelected, readWebResume, saveWebResume } from "./webResume";
import { hasUnreadableResumeMirror, readResumeMirror, readScopedResumeMirror, writeResumeMirror } from './resumeMirror';
import { latestWebResume, nextResumeRevision, type ResumeRevision, type WebResumeRecord } from './webResumeRevision';
import { matchesArchive, parseResumeSelection, resumeId, resumeSelectionFor, sameResumeSelection,
  type ResumeSelection } from './resumeSelection';
import ArchiveCommentary from './components/ArchiveCommentary.vue';
// 启动页和核心阅读工作台随应用加载，不依赖额外的入口脚本请求。
import HistoryReplayPanel from './components/HistoryReplayPanel.vue';
import ImportSession from './components/ImportSession.vue';
import LaunchScreen from './components/LaunchScreen.vue';
import DesktopTitleBar from './components/DesktopTitleBar.vue';
import LlmSettings from './components/LlmSettings.vue';
import MapWorkbench from './components/MapWorkbench.vue';
import BackendRevisionNotice from './components/BackendRevisionNotice.vue';
import { executorUnavailable } from './runtimeAvailability';
import { archiveExportLimitNotice, FIXED_ARCHIVE_COMPACT_LABEL, SESSION_EXPORT_IDLE_MS, SESSION_IMPORT_LIMIT_LABEL } from "./sessionTransfer";
import type { Battle, Health, NumericFlag, Snapshot, CommandPreview, ScenarioSelection, RuntimeProgress, RuntimeOperation, OperationOutcome, SyntheticConfiguration, Notice,FormationConversionCommit, FixedArchiveIdentity } from "./types";
// 其余分析页继续按需加载。
const AFSimPanel = defineAsyncComponent(() => import('./components/AFSimPanel.vue'));
const AirOperationsPanel = defineAsyncComponent(() => import('./components/AirOperationsPanel.vue'));
const CombinedArmsPanel = defineAsyncComponent(() => import('./components/CombinedArmsPanel.vue'));
const HistoricalRosterPanel = defineAsyncComponent(() => import('./components/HistoricalRosterPanel.vue'));
const CommandCenter = defineAsyncComponent(() => import('./components/CommandCenter.vue'));
const UnitInspector = defineAsyncComponent(() => import('./components/UnitInspector.vue'));
const ForceOrganizationPanel = defineAsyncComponent(() => import('./components/ForceOrganizationPanel.vue'));
const MilitaryPlottingPanel = defineAsyncComponent(() => import('./components/MilitaryPlottingPanel.vue'));
import type CommandCenterType from './components/CommandCenter.vue';
import type ForceOrganizationPanelType from './components/ForceOrganizationPanel.vue';
import type MilitaryPlottingPanelType from './components/MilitaryPlottingPanel.vue';
import type {PlotItem,PlottingView,MapPoint} from './types';
const MissionPanel = defineAsyncComponent(() => import("./components/MissionPanel.vue"));
import { normalizeStep, stepOptions } from "./timeSteps";
import MapView from "./components/MapView.vue";
import appPackage from '../package.json';
const BattlefieldPanel = defineAsyncComponent(() => import("./components/BattlefieldPanel.vue"));
const AdjudicationPanel = defineAsyncComponent(() => import("./components/AdjudicationPanel.vue"));
const CausalPanel = defineAsyncComponent(() => import("./components/CausalPanel.vue"));
import { RENDERER_VERSION, summarizeEngagements } from "./tactical";
import { mdToHtml } from "./markdown";
import { productIconUrl } from './productAssets';

const TIME_STEPS = computed(() => stepOptions(opts.time_step));
const appVersion = appPackage.version;
const desktopTitlebarVisible = typeof window !== 'undefined' && window.gentactix?.desktopChrome === true;
const turnInstruction = ref("");
const commandCenter = ref<InstanceType<typeof CommandCenterType> | null>(null);
const commandPreview = ref<CommandPreview | null>(null);
const selectedUnit = ref<{ team: string; name: string; historicalId?: string } | null>(null);
const replayInspectorClose = ref<HTMLButtonElement|null>(null);
const commandPicking = ref<'move' | 'fire' | null>(null);
const forcePanel=ref<InstanceType<typeof ForceOrganizationPanelType>|null>(null),forcePicking=ref(false);
function pickForceTarget(){forcePicking.value=true;commandCenter.value?.close();plotPicking.value=false;workbench.value?.focusMap();}
function mapCommandTarget(point:MapPoint){if(forcePicking.value){forcePanel.value?.mapPoint(point);forcePicking.value=false;workbench.value?.openAnalysis('forces');}else commandCenter.value?.mapTarget(point);}
function selectMapUnit(team:string,name:string){workbench.value?.focusMap();if(strictReplay.value)selectedUnit.value={team,name};else commandCenter.value?.select(team,name);}
async function forceChanged(){await commandCenter.value?.refresh();}
async function submitFormation(sid:string,request:FormationConversionCommit){
 if(busy.value)throw Error('当前操作尚未完成，请稍后使用原请求重试');
 busy.value='正在保存实体编组…';
 try{
  const response=await api.commitFormation(sid,request);
  const current=await api.get(sid);
  if(sessionId.value===sid){
   commandSnapshot(current);selectedUnit.value=null;commandPreview.value=null;
   await commandCenter.value?.applyConversion(response.conversion_result.current_command_map);
   await forcePanel.value?.refresh();
  }
  return response;
 }finally{if(sessionId.value===sid)busy.value='';}
}

const plottingPanel=ref<InstanceType<typeof MilitaryPlottingPanelType>|null>(null);
const plotPicking=ref(false),plotPreview=ref<PlotItem[]>([]);
function plottingChanged(value:PlottingView){if(snap.value)snap.value={...snap.value,plotting:value};}
function plottingPick(value:boolean){plotPicking.value=value;if(value){commandCenter.value?.close();workbench.value?.focusMap();}}
async function selectPlotting(id:string){tab.value='plotting';workbench.value?.openAnalysis('plotting');await nextTick();plottingPanel.value?.edit(id);}
function plottingPoint(point:MapPoint){plottingPanel.value?.mapPoint(point);}
let resumeSelection = 0;
let resumeInMemory: ResumeSelection | null = null;
let webResumeInMemory: WebResumeRecord | undefined;
let desktopResumeUnreadable = false;
const resumeSelectionUnreadable = ref(false);
function currentWebResume() {
  try { return latestWebResume(readScopedResumeMirror(localStorage, resumeBackendAddress), webResumeInMemory); }
  catch { return webResumeInMemory; }
}
function hasDesktopResumeStore(desktop = window.gentactix): boolean {
  return Boolean(desktop?.readResumeId && desktop?.writeResumeId);
}
function readBrowserResume(): ResumeSelection | null {
  if (desktopResumeUnreadable) return null;
  if (!hasDesktopResumeStore()) {
    const record = currentWebResume();
    if (record) return record.selection;
  }
  try { return readResumeMirror(localStorage, resumeBackendAddress); }
  catch { return resumeInMemory; }
}
function storeBrowserResume(selection: ResumeSelection | null, revision: ResumeRevision | null = null) {
  desktopResumeUnreadable = false;
  resumeSelectionUnreadable.value = false;
  resumeInMemory = selection;
  if (!hasDesktopResumeStore()) webResumeInMemory = {selection,revision};
  try { writeResumeMirror(localStorage, resumeBackendAddress, selection, revision); }
  catch { /* Selection is still available in memory and through durable storage. */ }
}
function readBrowserResumeFallback() {
  const selection = readBrowserResume();
  if (!selection) {
    try { resumeSelectionUnreadable.value = hasUnreadableResumeMirror(localStorage, resumeBackendAddress); }
    catch { /* An inaccessible store does not prove that a previous choice existed. */ }
  }
  return selection;
}
async function rememberSession(selection: ResumeSelection) {
  const desktop = window.gentactix;
  const nativeStore = hasDesktopResumeStore(desktop);
  const revision = nativeStore ? null : nextResumeRevision(currentWebResume()?.revision);
  resumeSelection++;
  storeBrowserResume(selection, revision);
  try {
    if (nativeStore) await desktop!.writeResumeId?.(selection);
    else await saveWebResume(resumeBackendAddress, {selection,revision});
  } catch { /* Browser pointer is still available. */ }
}
async function forgetSessionIfSelected(selection: ResumeSelection) {
  const desktop = window.gentactix;
  const nativeStore = hasDesktopResumeStore(desktop);
  const wasSelected = sameResumeSelection(readBrowserResume(), selection);
  const revision = wasSelected && !nativeStore ? currentWebResume()?.revision : null;
  if (wasSelected) {
    resumeSelection++;
    storeBrowserResume(null, revision);
  }
  try {
    if (nativeStore) {
      if (desktop!.clearResumeIfSelected) await desktop!.clearResumeIfSelected(selection);
      else if (wasSelected && typeof selection === 'string') await desktop!.writeResumeId?.(null);
    } else await clearWebResumeIfSelected(resumeBackendAddress, selection, revision);
  } catch { /* The local mirror was already checked. */ }
}
async function readSavedResume() {
  const sequence = resumeSelection;
  const desktop = window.gentactix;
  const nativeStore = hasDesktopResumeStore(desktop);
  try {
    if (!nativeStore) {
      const durable = await readWebResume(resumeBackendAddress);
      if (sequence !== resumeSelection) return;
      const record = latestWebResume(durable,currentWebResume());
      if (record) {
        storeBrowserResume(record.selection,record.revision);
        if (record.revision && record !== durable) void saveWebResume(resumeBackendAddress,record);
      } else {
        const local = readBrowserResumeFallback();
        if (local) storeBrowserResume(local);
      }
      return;
    }
    const native = await desktop!.readResumeId?.().catch(() => 'unreadable' as const);
    if (sequence !== resumeSelection) return;
    const desktopId = parseResumeSelection(native);
    if (desktopId === undefined && native !== undefined) {
      // A stale browser mirror is not the user's choice when the newer native
      // marker exists but cannot be read. Keep both until an explicit choice.
      desktopResumeUnreadable = true;
      resumeSelectionUnreadable.value = true;
      return;
    }
    if (desktopId !== undefined) storeBrowserResume(desktopId);
    else {
      const browserId = readBrowserResumeFallback();
      if (browserId) await desktop!.writeResumeId?.(browserId);
    }
  } catch { /* Older desktops and browser sessions keep their own pointer. */ }
}
function commandSnapshot(value: Snapshot) {
  let remembered: Promise<void> | undefined;
  if (value.session_id !== sessionId.value || (value.archive_identity &&
      !matchesArchive(value.archive_identity, snap.value?.archive_identity))) {
    sessionId.value = value.session_id;
    remembered = rememberSession(resumeSelectionFor(value.session_id, value.archive_identity));
    restoreOptions(value);
  }
  apply(value);
  return remembered;
}

const health = ref<Health | null>(null);
const healthChecking = ref(true);
const desktopBackend = ref<DesktopBackendStatus | null>(window.gentactix?.backendStatus
  ? { phase: 'restarting', reason: '', canRestart: false } : null);
const desktopBootstrapComplete = ref(!desktopBackend.value);
const desktopRetryButton = ref<HTMLButtonElement>();
const desktopSyncing = ref(false), desktopSyncFailed = ref(false);
const desktopBlocked = computed(() => !desktopBootstrapComplete.value ||
  (!!desktopBackend.value && desktopBackend.value.phase !== 'ready') ||
  desktopSyncing.value || desktopSyncFailed.value);
const settingsAvailable = ref(!desktopBackend.value);
const settingsOpened = ref(false);
watch(desktopBlocked, blocked => {
  if (!blocked) settingsAvailable.value = true;
});
const desktopMessage = computed(() => {
  if (desktopBackend.value?.phase === 'restarting') return '正在启动本机后端…';
  if (desktopSyncing.value || (!desktopBootstrapComplete.value && desktopBackend.value?.phase === 'ready'))
    return '后端已连接，正在读取已保存位置…';
  if (desktopSyncFailed.value) return '后端已连接，但暂时读不到已保存位置。';
  switch (desktopBackend.value?.reason) {
    case 'occupied': return '本机端口被另一服务占用，未连接该服务。';
    case 'stopping': return '上一个本机后端仍在退出，请稍后重试。';
    case 'start_timeout': return '本机后端未在等待时间内就绪，可重试或查看应用日志。';
    case 'start_failed': return '本机后端未能启动，可重试或查看应用日志。';
    default: return '本机后端已退出。';
  }
});
let desktopRead: AbortController | undefined;
let unsubscribeBackend: (() => void) | undefined;
let desktopStateSequence = 0;
async function syncDesktopReading() {
  if (desktopSyncing.value || desktopBackend.value?.phase !== 'ready') return;
  const request = new AbortController();
  desktopRead = request;
  desktopSyncing.value = true; desktopSyncFailed.value = false;
  const sid = sessionId.value;
  const previous = snap.value;
  const digest = previous?.war_state?.history_replay?.dataset_hash;
  const expected = previous?.archive_identity ?? undefined;
  const stillOpen = () => desktopRead === request && sid === sessionId.value &&
    (!expected || matchesArchive(expected,snap.value?.archive_identity));
  const timeout = setTimeout(() => request.abort(), 15000);
  try {
    if (!sid) {
      if (!await refreshBackend(!launchTookControl)) throw Error('Could not refresh the local backend');
    } else {
      const saved = await readRecoverySnapshot(sid,expected,request.signal);
      if (!stillOpen()) return;
      if (digest && saved.war_state?.history_replay?.dataset_hash !== digest)
        throw Error('Recovered snapshot does not match the open archive');
      apply(saved);
      error.value = '';
      void refreshHealth();
      void refreshRecentSessions();
    }
    if (desktopRead === request && interruptedSessionLaunch) {
      interruptedSessionLaunch = false;
      if (!error.value) error.value = launchOutcomeUnknown;
    }
  } catch (reason) {
    if (stillOpen() && !retireMissingReader(sid,reason)) {
      const replaced = reason instanceof ApiError && reason.status === 409 && reason.code === 'archive_identity_changed';
      if (!replaced || !retireFixedReader(sid,'replaced')) desktopSyncFailed.value = true;
    }
  } finally {
    clearTimeout(timeout);
    if (desktopRead === request) { desktopRead = undefined; desktopSyncing.value = false; }
  }
}
function receiveDesktopBackend(status: DesktopBackendStatus) {
  const previous = desktopBackend.value?.phase;
  desktopBackend.value = status;
  if (status.phase === 'ready') {
    if (desktopBootstrapComplete.value && previous && previous !== 'ready') void syncDesktopReading();
  } else {
    desktopRead?.abort(); desktopRead = undefined;
    if (stopSessionLaunch()) interruptedSessionLaunch = true;
    stopArchiveExport();
    abortManualOpen();
    stopFixedLaunchWait();
    archiveAdvanceRequest?.abort(); archiveReceiptRead?.abort(); archiveReceiptRead = undefined;
    stopDocumentaryAnnotation();
    stopAutomaticRestore();
    catalogRequest?.abort(); catalogRequest = undefined;
    recentRequest?.controller.abort(); recentRequest = undefined;
    catalogState.value = 'unavailable';
    sessionListLoading.value = false; sessionListUnavailable.value = true; sessionStorageUnavailable.value = false;
    remainingSessionRestores.value = 0;
    desktopSyncing.value = false; desktopSyncFailed.value = false;
    healthRequest?.abort(); healthRequest = undefined;
    health.value = null; healthChecking.value = false;
    if (recoveredOperation.value) { recoveredOperation.value = null; busy.value = ''; }
  }
}
async function retryDesktopBackend() {
  if (desktopBackend.value?.phase === 'ready') { await syncDesktopReading(); return; }
  if (!desktopBackend.value?.canRestart || !window.gentactix?.restartBackend) return;
  const sequence = desktopStateSequence;
  const hadFocus = document.activeElement === desktopRetryButton.value;
  try {
    const result = await window.gentactix.restartBackend();
    if (sequence === desktopStateSequence && result) receiveDesktopBackend(result);
  } catch { /* Keep the existing recovery message and allow another try. */ }
  finally {
    if (hadFocus) {
      await nextTick();
      if (document.activeElement === document.body) desktopRetryButton.value?.focus({preventScroll:true});
    }
  }
}
const afsimBlocker = computed(() => executorUnavailable('afsim', health.value, healthChecking.value));
const afsimReady = computed(() => !afsimBlocker.value);
const battles = ref<Battle[]>([]);
const corpus = ref<{ files: number; chunks: number; chars: number; dir: string } | null>(null);
const snap = ref<Snapshot | null>(null);
const sessionId = ref<string>("");
const startupRestoreErrors = ref<string[]>([]);
const startupRestoreReasons = ref<Record<string,string>>({});
const checkpointIssues = ref<Record<string,string>>({});
const sessionListUnavailable = ref(false);
const sessionStorageUnavailable = ref(false);
const sessionListLoading = ref(true);
const remainingSessionRestores = ref(0);
const catalogState = ref<'loading'|'ready'|'unavailable'>('loading');
let catalogRequest: AbortController | undefined;
let restoreRequest: AbortController | undefined;
let recentRequest: { controller: AbortController; changes: Map<string, SavedSession | null> } | undefined;
async function refreshRecentSessions() {
  recentRequest?.controller.abort();
  const request = {controller:new AbortController(),changes:new Map<string, SavedSession | null>()};
  recentRequest = request; sessionListLoading.value = true;
  remainingSessionRestores.value = 0;
  let lowestRemaining = Infinity, progressAt = performance.now();
  try {
    while (recentRequest === request && !request.controller.signal.aborted) {
      const timeout = setTimeout(() => request.controller.abort(), ARCHIVAL_READ_TIMEOUT);
      const result = await api.sessions(request.controller.signal).finally(()=>clearTimeout(timeout));
      if (recentRequest !== request) return;
      const local = [...request.changes.values()].filter((row):row is SavedSession => row !== null).reverse();
      recentSessions.value = local.concat(result.sessions.filter(session =>
        session.initialized && !request.changes.has(session.session_id)));
      startupRestoreErrors.value = result.startup_restore_errors ?? [];
      startupRestoreReasons.value = result.startup_restore_reasons ?? {};
      checkpointIssues.value = Object.fromEntries(Object.entries(result.checkpoint_issues ?? {})
        .filter(([filename]) => !startupRestoreErrors.value.includes(filename)));
      sessionListUnavailable.value = false;
      sessionStorageUnavailable.value = false;
      const remaining = result.remaining_restore_count ?? 0;
      remainingSessionRestores.value = remaining;
      if (!remaining) break;
      if (remaining < lowestRemaining) {
        lowestRemaining = remaining;
        progressAt = performance.now();
      } else if (performance.now() - progressAt >= ARCHIVAL_READ_TIMEOUT) {
        // Another reader can hold a deferred file lock while every list
        // response still succeeds. Keep verified rows and offer a manual retry.
        sessionListUnavailable.value = true;
        break;
      }
      await new Promise(resolve=>setTimeout(resolve,300));
    }
  } catch (reason) {
    if (recentRequest === request) {
      sessionListUnavailable.value = true;
      sessionStorageUnavailable.value = reason instanceof ApiError && reason.status === 503 &&
        reason.code === 'saved_session_storage_unavailable';
    }
  } finally {
    if (recentRequest === request) {
      recentRequest = undefined; sessionListLoading.value = false;
    }
  }
}
function refreshRecentSessionsFromList() {
  if (!sessionListLoading.value && !busy.value) void refreshRecentSessions();
}
const recentSessions = ref<SavedSession[]>([]);
function noteRecentSession(id: string, row: SavedSession | null) {
  const others = recentSessions.value.filter(session => session.session_id !== id);
  recentSessions.value = row ? [row, ...others] : others;
  // Keep newer local updates and confirmed deletions over a delayed list snapshot.
  if (recentRequest) {
    recentRequest.changes.delete(id);
    recentRequest.changes.set(id,row);
  }
}
const screen = ref<'launch' | 'workspace'>('launch');
const launcher = ref<InstanceType<typeof LaunchScreen> | null>(null);
const workspaceClock = ref<HTMLElement | null>(null);
const archiveUnavailable = ref<'' | 'missing' | 'replaced' | 'unreadable'>('');
const settingsDialog = ref<HTMLDialogElement | null>(null);
const importDialog = ref<InstanceType<typeof ImportSession> | null>(null);
let launchTookControl = false;
function stopAutomaticRestore() {
  const pending = restoreRequest;
  restoreRequest = undefined;
  pending?.abort();
}
function takeLaunchControl() {
  // A deliberate action in the launcher takes precedence even if reading the
  // browser's last selection has not finished and there is no request yet.
  launchTookControl = true;
  stopAutomaticRestore();
}
function openScenarioManager() {
  if (busy.value) return;
  takeLaunchControl();
  screen.value = 'launch';
  if (!recentRequest && !desktopBlocked.value) void refreshRecentSessions();
}
function openScenarioManagerFromDesktop() {
  if (busy.value || document.querySelector('dialog[open]')) return;
  openScenarioManager();
  void nextTick(() => {
    if (screen.value === 'launch' && !desktopBlocked.value && !busy.value && !document.querySelector('dialog[open]'))
      launcher.value?.showScenarioManager(true);
  });
}
function openImport() {
  if (busy.value || document.querySelector('dialog[open]')) return;
  takeLaunchControl();
  void importDialog.value?.open();
}
const RECORDING_RECENT_ARCHIVE = '正在记录最近打开的存档…';
async function showWorkspaceAfterRecording(recording?: Promise<void>) {
  const enteringArchive = screen.value === 'launch' && archivalFocusEnabled.value;
  const openedId = sessionId.value;
  archiveUnavailable.value = '';
  if (recording) {
    const waitLabel = RECORDING_RECENT_ARCHIVE;
    busy.value = waitLabel;
    try {
      await recording;
      screen.value = 'workspace';
    } finally {
      if (busy.value === waitLabel) busy.value = '';
    }
  } else screen.value = 'workspace';
  if (enteringArchive) {
    await nextTick();
    if (openedId === sessionId.value && !desktopBlocked.value && archivalFocusEnabled.value &&
        document.activeElement === document.body && !document.querySelector('dialog[open]')) {
      workspaceClock.value?.focus({preventScroll:true});
    }
  }
}
function returnToWorkspace() {
  takeLaunchControl();
  if (archivalFocusEnabled.value) void showWorkspaceAfterRecording();
  else screen.value = 'workspace';
}
async function importedSession(value: Snapshot) {
  stopAutomaticRestore();
  const recording = commandSnapshot(value);
  restoreOptions(value);
  await showWorkspaceAfterRecording(recording);
  recoverRunningOperation(value.session_id);
  void refreshRecentSessions();
}
const deleteDialog = ref<HTMLDialogElement | null>(null);
const pendingDelete = ref<SavedSession | null>(null);
const deletePhase = ref<'delete' | 'check'>();
const deleting = computed(() => deletePhase.value !== undefined);
const deleteError = ref('');
const deleteNotice = ref('');
const deleteInvalidated = ref(false);
const unconfirmedDeletions = reactive(new Set<string>());
const deleteKey = (saved: SavedSession) => JSON.stringify(resumeSelectionFor(saved.session_id, saved.archive_identity));
const deleteUnconfirmed = computed(() => !!pendingDelete.value && unconfirmedDeletions.has(deleteKey(pendingDelete.value)));
const pendingFixedDeletes = ref<FixedDeleteTicket[]>([]);
const pendingFixedDeleteRows = computed(() => pendingFixedDeletes.value.map(ticket => {
  const saved = rowForFixedDelete(ticket);
  return recentSessions.value.find(row => deleteKey(row) === deleteKey(saved)) ?? saved;
}));
async function restoreFixedDeleteTickets() {
  for (const ticket of await readFixedDeleteTickets()) {
    if (pendingFixedDeletes.value.some(item => sameFixedDelete(item,ticket))) continue;
    pendingFixedDeletes.value.push(ticket);
    unconfirmedDeletions.add(deleteKey(rowForFixedDelete(ticket)));
  }
}
async function recordFixedDeletion(saved: SavedSession) {
  const ticket = fixedDeleteTicket(saved);
  if (!ticket) return !saved.archive_identity;
  const recorded = await saveFixedDeleteTicket(ticket);
  if (recorded && !pendingFixedDeletes.value.some(item => sameFixedDelete(item,ticket))) pendingFixedDeletes.value.push(ticket);
  return recorded;
}
function resolveFixedDeletion(saved: SavedSession) {
  unconfirmedDeletions.delete(deleteKey(saved));
  const ticket = fixedDeleteTicket(saved);
  if (!ticket) return;
  pendingFixedDeletes.value = pendingFixedDeletes.value.filter(item => !sameFixedDelete(item,ticket));
  void clearFixedDeleteTicket(ticket);
}
const UNCONFIRMED_DELETE = '未收到删除结果，请先核对存档是否已删除。系统未自动重试。';
const UNCONFIRMED_CHECK = '暂时无法核对删除结果。可以再次核对，存档不会被自动删除。';
type DeleteWait = {controller: AbortController; phase: 'delete' | 'check'; label: string; timer: ReturnType<typeof setTimeout>};
let pendingDeleteWait: DeleteWait | undefined;
const settingsPanel = ref<InstanceType<typeof LlmSettings> | null>(null);
const workbench = ref<InstanceType<typeof MapWorkbench> | null>(null);
let unsubscribeMenu: (() => void) | undefined;
function openSettings() {
  const dialog = settingsDialog.value;
  if (!settingsAvailable.value || !dialog || document.querySelector('dialog[open]')) return;
  if (screen.value === 'launch') takeLaunchControl();
  // First mount reads the settings once. Reopening an existing panel keeps
  // its unsaved draft and only refreshes when the panel allows it.
  const panel = settingsPanel.value;
  settingsOpened.value = true;
  dialog.showModal();
  void panel?.reload();
}
async function requestDelete(saved: SavedSession) {
  if (busy.value) return;
  takeLaunchControl();
  pendingDelete.value = saved;
  deleteError.value = deleteUnconfirmed.value ? UNCONFIRMED_DELETE : '';
  deleteNotice.value = ''; deleteInvalidated.value = false;
  await nextTick(); deleteDialog.value?.showModal();
}
function showDeleteError(message: string) {
  deleteError.value = message;
  void nextTick(() => deleteDialog.value?.querySelector<HTMLElement>('[role="alert"]')?.focus());
}
function finishDeleteWait(wait: DeleteWait) {
  if (pendingDeleteWait !== wait) return false;
  clearTimeout(wait.timer);
  pendingDeleteWait = undefined;
  deletePhase.value = undefined;
  if (busy.value === wait.label) busy.value = '';
  return true;
}
function stopDeleteWait() {
  const wait = pendingDeleteWait, saved = pendingDelete.value;
  if (!wait || !saved || !finishDeleteWait(wait)) return;
  wait.controller.abort();
  unconfirmedDeletions.add(deleteKey(saved));
  showDeleteError(wait.phase === 'delete' ? UNCONFIRMED_DELETE : UNCONFIRMED_CHECK);
}
function beginDeleteWait(phase: DeleteWait['phase']) {
  const label = phase === 'delete' ? '正在删除存档…' : '正在核对删除结果…';
  const timer = setTimeout(stopDeleteWait, phase === 'delete' ? 12000 : 8000);
  const wait = {controller:new AbortController(), phase, label, timer};
  pendingDeleteWait = wait;
  deletePhase.value = phase; busy.value = label;
  deleteError.value = ''; deleteNotice.value = '';
  void nextTick(() => {
    if (pendingDeleteWait === wait) deleteDialog.value?.querySelector<HTMLButtonElement>('[data-delete-stop]')?.focus();
  });
  return wait;
}
function archiveHoldsDeleteTarget(saved: SavedSession, actual?: FixedArchiveIdentity | null) {
  return saved.archive_identity ? matchesArchive(saved.archive_identity, actual) : !actual;
}
function applyConfirmedDelete(saved: SavedSession) {
  resolveFixedDeletion(saved);
  const {session_id: id, archive_identity: identity} = saved;
  const row = recentSessions.value.find(session => session.session_id === id);
  if (!row || archiveHoldsDeleteTarget(saved, row.archive_identity)) noteRecentSession(id, null);
  if (sessionId.value === id && archiveHoldsDeleteTarget(saved, snap.value?.archive_identity)) {
    sessionId.value = ''; snap.value = null; screen.value = 'launch';
    progress.value = {}; notices.value = []; error.value = ''; chatInput.value = '';
    tab.value = 'reports';
  }
  void forgetSessionIfSelected(resumeSelectionFor(id, identity));
  deleteDialog.value?.close(); pendingDelete.value = null;
  void nextTick(() => document.querySelector<HTMLButtonElement>('.creation-modes button[aria-selected="true"]')?.focus());
}
function invalidateDelete(saved: SavedSession) {
  resolveFixedDeletion(saved);
  deleteInvalidated.value = true;
  showDeleteError('此存档已替换，本次未删除新存档。请关闭对话框，核对刷新后的存档，再决定是否删除。');
  const oldView = saved.archive_identity && matchesArchive(saved.archive_identity, snap.value?.archive_identity);
  if (!oldView || !retireFixedReader(saved.session_id, 'replaced')) void refreshRecentSessions();
}
async function confirmDelete() {
  const saved = pendingDelete.value;
  if (!saved || busy.value || deleting.value || deleteInvalidated.value || deleteUnconfirmed.value) return;
  const selected = readBrowserResume();
  if (typeof selected === 'string' ? selected === saved.session_id :
      selected && sameResumeSelection(selected, resumeSelectionFor(saved.session_id, saved.archive_identity))) stopAutomaticRestore();
  const wait = beginDeleteWait('delete');
  let requestId: string | undefined;
  try {
    const recorded = await recordFixedDeletion(saved);
    if (pendingDeleteWait !== wait) return;
    if (!recorded) {
      finishDeleteWait(wait);
      showDeleteError('无法保存本次删除的核对记录，未提交删除。存档仍在，可恢复本页存储后再确认。');
      return;
    }
    const identity = saved.archive_identity;
    requestId = identity ? Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte=>byte.toString(16).padStart(2,'0')).join('') : undefined;
    const reply = await api.deleteSession(saved.session_id, identity, wait.controller.signal, requestId);
    if (reply?.ok !== true || reply.session_id !== saved.session_id ||
        (identity && (reply.delete_request_id !== requestId || !matchesArchive(identity,reply.deleted_archive_identity))))
      throw Error('Invalid deletion acknowledgement');
    if (finishDeleteWait(wait)) applyConfirmedDelete(saved);
  } catch (e) {
    if (!finishDeleteWait(wait)) return;
    if (isConfirmedMissingSession(e,saved.session_id)) {
      applyConfirmedDelete(saved); return;
    }
    const storageRejection = e instanceof ApiError && e.code === 'saved_session_delete_failed';
    const currentStorageRejection = storageRejection && e.status === 500 && (!saved.archive_identity ||
      (!!requestId && e.sessionId === saved.session_id && e.deleteRequestId === requestId));
    if (e instanceof ApiError && e.status === 409 && e.code === 'archive_identity_changed') {
      invalidateDelete(saved);
    } else if (e instanceof ApiError && (currentStorageRejection ||
      (!storageRejection && e.status >= 400 && e.status < 500 && ![404, 408].includes(e.status)))) {
      resolveFixedDeletion(saved);
      showDeleteError(e.message);
    } else {
      unconfirmedDeletions.add(deleteKey(saved));
      showDeleteError(UNCONFIRMED_DELETE);
    }
  }
}
async function checkDeleteResult() {
  const saved = pendingDelete.value;
  if (!saved || busy.value || deleting.value || deleteInvalidated.value || !deleteUnconfirmed.value) return;
  const wait = beginDeleteWait('check');
  try {
    const reply = await api.checkSessionDeletion(saved.session_id, wait.controller.signal);
    if (saved.archive_identity && reply.archive_identity === undefined)
      throw Error('Invalid deletion status');
    if (!archiveHoldsDeleteTarget(saved, reply.archive_identity)) {
      const expected = saved.archive_identity, reported = reply.archive_identity;
      if (!expected || !reported || !parseResumeSelection({id:saved.session_id,archiveIdentity:reported}))
        throw Error('Invalid deletion status');
      const why = await confirmGuardedArchiveInvalidation(saved.session_id,expected.dataset_hash,expected.instance,wait.controller.signal);
      if (!why) throw Error('Invalid deletion status');
      if (!finishDeleteWait(wait)) return;
      if (why === 'missing') applyConfirmedDelete(saved);
      else invalidateDelete(saved);
      return;
    }
    if (!finishDeleteWait(wait)) return;
    if (reply.archive_delete_pending === true) {
      deleteNotice.value = '后台仍在处理删除。稍后可再次核对，系统不会重发删除请求。';
      void nextTick(() => deleteDialog.value?.querySelector<HTMLElement>('[data-delete-notice]')?.focus());
      return;
    }
      resolveFixedDeletion(saved);
    deleteNotice.value = '原存档目前仍在。如仍需删除，请再次确认。';
    void nextTick(() => deleteDialog.value?.querySelector<HTMLElement>('[data-delete-notice]')?.focus());
  } catch (e) {
    if (!finishDeleteWait(wait)) return;
    if (isConfirmedMissingSession(e,saved.session_id)) {
      applyConfirmedDelete(saved);
    } else if (e instanceof ApiError && e.code === 'archive_writer_busy') {
      showDeleteError('另一进程正在写入此存档，暂不能核对删除结果。请稍后再次核对，系统不会重发删除请求。');
    } else {
      showDeleteError(UNCONFIRMED_CHECK);
    }
  }
}
const openingSaved = ref(false);
const manualOpenFeedback = ref<{message:string; failed:boolean} | null>(null);
const SAVED_READ_TIMEOUT_MS = 15000;
const MANUAL_OPEN_LABEL = '正在读取存档…';
type ManualOpen = { controller: AbortController; saved: SavedSession; timeout?: ReturnType<typeof setTimeout> };
let manualOpen: ManualOpen | undefined;
function finishManualOpen(request: ManualOpen) {
  if (manualOpen !== request) return false;
  clearTimeout(request.timeout);
  manualOpen = undefined;
  openingSaved.value = false;
  if (busy.value === MANUAL_OPEN_LABEL) busy.value = '';
  return true;
}
function abortManualOpen() {
  const request = manualOpen;
  if (!request || !finishManualOpen(request)) return;
  request.controller.abort();
  return request;
}
function cancelManualOpen() {
  const request = abortManualOpen();
  if (!request) return;
  manualOpenFeedback.value = {message:'已取消读取，未切换存档。', failed:false};
  void nextTick(() => {
    const row = document.querySelector<HTMLButtonElement>(
      `.saved-battle[data-session-id="${CSS.escape(request.saved.session_id)}"] .open-battle`);
    (row?.offsetParent ? row : document.querySelector<HTMLElement>('[data-testid="manual-open-feedback"]'))?.focus();
  });
}
function showManualOpenFailure(message: string) {
  const feedback = {message, failed:true};
  manualOpenFeedback.value = feedback;
  void nextTick(() => {
    if (!openingSaved.value && manualOpenFeedback.value?.message === feedback.message)
      document.querySelector<HTMLElement>('[data-testid="manual-open-feedback"]')?.focus();
  });
}
async function resumeSession(saved: SavedSession) {
  if (busy.value || desktopBlocked.value) return;
  takeLaunchControl();
  const id = saved.session_id;
  const request: ManualOpen = {controller:new AbortController(), saved};
  manualOpen = request;
  openingSaved.value = true;
  busy.value = MANUAL_OPEN_LABEL;
  manualOpenFeedback.value = null;
  error.value = '';
  void nextTick(() => {
    if (manualOpen === request) document.querySelector<HTMLButtonElement>('[data-testid="manual-open-cancel"]')?.focus();
  });
  request.timeout = setTimeout(() => {
    if (manualOpen !== request) return;
    abortManualOpen();
    showManualOpenFailure('读取存档超时。可重新打开，或选择其他存档。');
  }, SAVED_READ_TIMEOUT_MS);
  let snapshot: Snapshot;
  try {
    snapshot = requireSavedSnapshot(await api.get(id, request.controller.signal),id);
  } catch (reason) {
    if (!finishManualOpen(request)) return;
    if (isConfirmedMissingSession(reason,id)) {
      if (!retireMissingReader(id, reason)) {
        noteRecentSession(id, null);
        void forgetSessionIfSelected(resumeSelectionFor(id, saved.archive_identity));
        void refreshRecentSessions();
      }
      showManualOpenFailure('此存档已不存在。请另选存档，或重新导入原文件。');
    } else if (reason instanceof ApiError && reason.code === 'saved_session_checkpoint_unreadable') {
      showManualOpenFailure(reason.message);
      void refreshRecentSessions();
    } else {
      showManualOpenFailure('暂时无法读取此存档。可重新打开，或选择其他存档。');
    }
    return;
  }
  if (!finishManualOpen(request)) return;
  const expected = saved.archive_identity;
  const actual = snapshot.archive_identity;
  if (expected && !matchesArchive(expected, actual)) {
    const sameView = snap.value?.archive_identity?.instance === expected.instance;
    if (!sameView || !retireFixedReader(id, 'replaced')) void refreshRecentSessions();
    showManualOpenFailure('此存档已替换，未打开。请核对更新后的存档，再重新选择。');
    return;
  }
  progress.value = {}; operationOutcome.value = null;
  sessionId.value = id;
  trackSessionOperation(id);
  apply(snapshot);
  restoreOptions(snapshot);
  await showWorkspaceAfterRecording(rememberSession(resumeSelectionFor(id, snapshot.archive_identity)));
  recoverRunningOperation(id);
}
function startScenario(value: ScenarioSelection) {
  takeLaunchControl();
  const documentary = value.product_mode === 'analysis' && value.simulation_mode === 'replay' && value.execution_backend === 'narrative';
  if ((value.history_source_only || documentary) && launchAwaitingReceipt.value) return;
  if (value.history_source_only) {
    const launch_id = Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');
    void runFixedLaunch({launch_id,battle:value.battle,source_version:value.historical_source_version ?? null},'open');
    return;
  }
  if (documentary) {
    const launch_id = Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');
    void runFixedLaunch({launch_id,battle:value.battle,source_version:value.historical_source_version ?? null,
      documentary:{scenario:value.scenario,time_step:value.time_step,use_rag:value.use_rag,use_adjudicator:value.use_adjudicator,
        use_agent_tools:opts.use_agent_tools,use_live_intel:opts.use_live_intel,persist_roles:opts.persist_roles,agent_mode:opts.agent_mode}},'open');
    return;
  }
  if (value.execution_backend === 'afsim') { opts.use_agent_tools = false; opts.use_live_intel = false; opts.agent_mode = 'native'; }
  Object.assign(opts, value); if (value.mission_id||value.historical_parameters) { opts.use_agent_tools = false; opts.use_live_intel = false; } void init();
}
onBeforeUnmount(() => unsubscribeMenu?.());

const opts = reactive({
  scenario: "长平之战，前262年，秦赵上党对峙",
  time_step: "30分钟",
  use_adjudicator: false,
  battle: "" as string, // "" = 自动匹配
  use_rag: false, // 与旧 Streamlit 侧栏同默认：默认关闭，开启才受史料约束
  use_live_intel: false,
  use_agent_tools: false, // 智能体回合：默认关，开启后每回合多次模型往返
  persist_roles: true,
  agent_mode: 'native',
  simulation_mode: 'open', mission_id: '' as string | null,
  product_mode: undefined as ScenarioSelection['product_mode'],
  execution_backend: 'narrative' as 'narrative' | 'afsim',
  synthetic_configuration: null as SyntheticConfiguration | null,
  scenario_draft_id: null as string | null,
  historical_parameters:null as ScenarioSelection['historical_parameters'],
  historical_source_version:null as string|null,
  history_source_only: false,
});

const selftest = ref(false);
const ragOpen = ref(false);

// 战役文件里的 time_step 提示：选中某场战役即预填建议回合跨度
const battleHint = computed(() => battles.value.find((b) => b.name === opts.battle)?.time_step ?? "");
function applyBattleHint() {
  const hint = battleHint.value;
  opts.mission_id = '';
  opts.synthetic_configuration = null;
  opts.scenario_draft_id = null;
  opts.historical_parameters=null;
  opts.historical_source_version=null;
  if (hint) opts.time_step = normalizeStep(hint);
}

const busy = ref("");
const progress = ref<RuntimeProgress>({});
const operationOutcome = ref<OperationOutcome | null>(null);
const cancelPending = ref(false), progressDisconnected = ref(false);
const documentaryCancelReceiptPending = ref(false);
const activeSessionOperation = ref<{sid:string;id:string}|null>(null);
const canCancelSession = computed(() => !!busy.value && !cancelPending.value &&
  (!progressDisconnected.value || canCancelUsingLastDocumentaryProgress()) &&
  activeSessionOperation.value?.sid === sessionId.value);
const showOperationCancel = computed(() => !!busy.value && (!recoveredOperation.value || recoveredOperation.value.activeSeen));
const cancelDisabled = computed(() => !canCancelSession.value || desktopBlocked.value);
function trackSessionOperation(sid: string, id?: string | null) {
  if (id && activeSessionOperation.value?.sid === sid && activeSessionOperation.value.id === id) return;
  activeSessionOperation.value = id ? {sid,id} : null;
  cancelPending.value = false;
  documentaryCancelReceiptPending.value = false;
}
type ArchiveAdvance = { sid: string; datasetHash: string; archiveInstance?: string; turn: number;
  documentaryTotal?: number; resumeCheck?: boolean; refused?: boolean };
type ActiveArchiveReceipt = { advance: ArchiveAdvance; id: string | null };
const ARCHIVE_RECEIPT_WAIT = '正在等待后台确认翻页…';
const ARCHIVE_RECEIPT_READING = '正在核对已保存的史料…';
const pendingArchiveReceipts = reactive(new Map<string, ArchiveAdvance>());
const archiveReceiptKey = (sid: string, digest: string, instance?: string) => JSON.stringify([sid,digest,instance]);
const advanceReceiptKey = (attempt: ArchiveAdvance) => archiveReceiptKey(attempt.sid, attempt.datasetHash, attempt.archiveInstance);
const archiveReceiptCheck = computed(() => {
  const saved = snap.value;
  const digest = saved?.war_state?.history_replay?.dataset_hash;
  return saved?.session_id === sessionId.value && digest
    ? pendingArchiveReceipts.get(archiveReceiptKey(saved.session_id,digest,saved.archive_identity?.instance)) : undefined;
});
let archiveReceiptRead: AbortController | undefined;
let archiveAdvanceRequest: AbortController | undefined;
let documentaryAnnotationRefusal: ArchiveAdvance | undefined;
let workspaceDisposed = false;
type RecoveredOperation = {sid:string;id:string|null;activeSeen:boolean;settling:number;archiveAdvance?:ArchiveAdvance};
const recoveredOperation=ref<RecoveredOperation|null>(null);
const waitingArchiveReceipt = computed(() => recoveredOperation.value?.archiveAdvance ? recoveredOperation.value : null);
function retireMissingReader(sid: string, reason: unknown) {
  return isConfirmedMissingSession(reason,sid) && retireFixedReader(sid, 'missing');
}
function readerIdentityChanged(incoming: FixedArchiveIdentity | null | undefined) {
  if ((!sourceOnly.value && !documentaryReader.value?.archive_identity) ||
      incoming === undefined || !snap.value?.war_state?.history_replay) return false;
  const previous = snap.value.archive_identity;
  return !incoming || incoming.dataset_hash !== snap.value.war_state.history_replay.dataset_hash ||
    (!!previous && incoming.instance !== previous.instance);
}
async function readCurrentArchiveProgress(sid: string, signal: AbortSignal) {
  const expected = snap.value?.session_id === sid ? snap.value.archive_identity : undefined;
  const stillBound = () => sessionId.value === sid &&
    (!expected || matchesArchive(expected,snap.value?.archive_identity));
  const unmatched = () => new Error('后台状态与当前档案不一致。');
  const status = await api.progress(sid,signal);
  signal.throwIfAborted();
  if (!stillBound()) throw unmatched();
  if (!readerIdentityChanged(status.archive_identity)) return {status};
  const reported = status.archive_identity;
  if (!expected || !reported || !parseResumeSelection({id:sid,archiveIdentity:reported})) throw unmatched();
  // A successful status can be routed from a different registration even
  // when it echoes the requested ID. Don't adopt the status or close the
  // reader without an explicit error from the independently guarded read.
  const invalidation = await confirmGuardedArchiveInvalidation(sid,expected.dataset_hash,expected.instance,signal);
  signal.throwIfAborted();
  if (!stillBound() || !invalidation) throw unmatched();
  return {invalidation};
}
function retireFixedReader(sid: string, why: 'missing' | 'replaced') {
  if ((!sourceOnly.value && !documentaryReader.value) || sessionId.value !== sid || snap.value?.session_id !== sid)
    return false;
  if (screen.value === 'launch' && busy.value && !recoveredOperation.value) return false;
  const moveFocus = screen.value === 'workspace';
  const binding = resumeSelectionFor(sid, snap.value.archive_identity);
  if (sameResumeSelection(readBrowserResume(), binding)) stopAutomaticRestore();
  archiveAdvanceRequest?.abort();
  archiveReceiptRead?.abort();
  stopDocumentaryAnnotation();
  if (archiveReceiptCheck.value) pendingArchiveReceipts.delete(advanceReceiptKey(archiveReceiptCheck.value));
  stopArchiveExport();
  recoveredOperation.value = null;
  trackSessionOperation('');
  operationOutcome.value = null;
  progress.value = {};
  progressDisconnected.value = false;
  desktopSyncFailed.value = false;
  busy.value = '';
  error.value = '';
  notices.value = [];
  sessionId.value = '';
  snap.value = null;
  tab.value = 'reports';
  if (why === 'missing') noteRecentSession(sid, null);
  screen.value = 'launch';
  archiveUnavailable.value = why;
  // The replacement is a real saved archive and might already be selected
  // in another window, with the very same id.
  if (why === 'missing') void forgetSessionIfSelected(binding);
  void refreshRecentSessions();
  if (moveFocus) void nextTick(() => document.querySelector<HTMLElement>(
    why === 'missing' ? '[data-testid="archive-no-longer-saved"]' : '[data-testid="archive-was-replaced"]',
  )?.focus());
  return true;
}
function retireArchiveRead(sid: string, instance: string, why: ArchiveReadInvalidation) {
  if (snap.value?.archive_identity?.instance === instance) retireFixedReader(sid,why);
}
function recoverRunningOperation(sid:string, receipt?: ActiveArchiveReceipt){
  if(!sid||sid!==sessionId.value||busy.value||(!receipt&&archiveReceiptCheck.value))return;
  // A restored fixed reader at its terminal frame has no remaining advance
  // to recover. The normal read-only observer still checks its identity.
  if (!receipt && fixedReaderFinished.value) return;
  recoveredOperation.value={sid,id:receipt?.id??null,activeSeen:!!receipt,settling:0,archiveAdvance:receipt?.advance};
  operationOutcome.value=null;progress.value={};cancelPending.value=false;
  busy.value=receipt?ARCHIVE_RECEIPT_WAIT:'正在确认后台任务…';
}
function stopWaitingForArchiveReceipt(wait = waitingArchiveReceipt.value) {
  if (!wait || waitingArchiveReceipt.value !== wait) return;
  const restoreFocus = document.activeElement?.matches('[data-testid="archive-receipt-stop"]');
  recoveredOperation.value = null;
  trackSessionOperation(sessionId.value);
  progress.value = {};
  if (busy.value === ARCHIVE_RECEIPT_WAIT) busy.value = '';
  if (restoreFocus) void nextTick(() => document.querySelector<HTMLButtonElement>('[data-testid="archive-receipt-check"]')?.focus());
}
watch(waitingArchiveReceipt, (wait, _, cleanup) => {
  if (!wait) return;
  const deadline = setTimeout(() => stopWaitingForArchiveReceipt(wait), 12000);
  cleanup(() => clearTimeout(deadline));
});
function setChildBusy(label: string) {
  if(manualOpen || recoveredOperation.value)return;
  if (label && !busy.value) { operationOutcome.value = null; progress.value = {}; error.value = ''; }
  busy.value = label;
}
function setSettingsTesting(testing: boolean) {
  const label = '正在通过DSH测试当前连接…';
  if (testing && !busy.value) setChildBusy(label);
  else if (!testing && busy.value === label) setChildBusy('');
}
watch([busy, sessionId], ([label, sid], old, cleanup) => {
  if (sid !== old?.[1]) {
    progress.value = {}; operationOutcome.value = null; trackSessionOperation(sid);
    progressDisconnected.value = false;
    documentaryAnnotationRefusal = undefined;
  }
  if (!sid) return;
  // Saving the local selection is not a backend job. Poll when that handoff
  // finishes instead of starting a request that its next render will abort.
  if (label === RECORDING_RECENT_ARCHIVE && (sourceOnly.value || documentaryReader.value)) return;
  if(recoveredOperation.value?.sid!==sid)recoveredOperation.value=null;
  let active = true, seenActive = false;
  let timer: ReturnType<typeof setTimeout> | undefined, request: AbortController | undefined;
  const poll = async () => {
    request = new AbortController();
    const timeout = setTimeout(() => request?.abort(), 5000);
    try {
      const checked = await readCurrentArchiveProgress(sid, request.signal);
      if (active) {
        if (!checked.status) {
          if (retireFixedReader(sid,checked.invalidation)) active = false;
          return;
        }
        const data = checked.status;
        const refusal = documentaryAnnotationRefusal;
        if (!label && refusal && screen.value === 'workspace' && isCurrentArchiveAdvance(refusal)) {
          // A rejected request did not start a task for this window. Read the
          // resulting checkpoint after the occupied session settles, without
          // adopting its running or terminal status as this window's own.
          trackSessionOperation(sid);
          progressDisconnected.value = false;
          if (!data.active) {
            await syncSavedArchivePosition(request.signal);
            if (active && documentaryAnnotationRefusal === refusal) documentaryAnnotationRefusal = undefined;
          }
          return;
        }
        const annotation = documentaryAnnotationRequest;
        const documentaryAdvance = localDocumentaryAdvance();
        const wrongAnnotation = data.active && annotation?.base.session_id === sid && annotation.label === label &&
          (!annotation.requestId || data.progress.annotation_request_id !== annotation.requestId ||
           data.progress.label !== (annotation.phase === 'chat' ? '璇玑问答' : '战略复盘'));
        const wrongAdvance = data.active && documentaryAdvance?.base.session_id === sid && !matchesDocumentaryAdvanceProgress(documentaryAdvance,data.progress);
        if (wrongAnnotation || wrongAdvance) {
          // A second window can be waiting for its own POST while another
          // request is the active operation for this archive.
          trackSessionOperation(sid);
          progress.value = {};
          progressDisconnected.value = false;
          return;
        }
        trackSessionOperation(sid, data.active ? (data.operation_id ?? data.progress.operation_id) : null);
        seenActive ||= data.active;
        if (data.active) progress.value = {...data.progress,operation_id:data.operation_id??data.progress.operation_id};
        else if (data.last_operation && data.last_operation.operation_id === progress.value.operation_id)
          progress.value = {...data.last_operation,receiving:!!busy.value};
        else if (seenActive) progress.value = {...progress.value,receiving:true};
        progressDisconnected.value = false;
        if(data.active){
          const recovering = recoveredOperation.value;
          if (!archiveReceiptCheck.value && (!busy.value || recovering?.sid === sid)) {
            const documentary = documentaryReader.value;
            const advance = currentFixedArchiveAdvance(sid) ??
              (documentary?.session_id === sid && data.progress.label === '史料事件重现'
                ? documentaryArchiveAdvance(documentary) : undefined);
            if (advance) {
              pendingArchiveReceipts.set(advanceReceiptKey(advance),advance);
              const id = data.operation_id ?? data.progress?.operation_id ?? null;
              if (recovering?.sid === sid) {
                recovering.archiveAdvance = advance;
                busy.value = ARCHIVE_RECEIPT_WAIT;
              } else recoverRunningOperation(sid, {advance,id});
            }
          }
          if(!busy.value&&!archiveReceiptCheck.value){
            recoveredOperation.value={sid,id:data.operation_id??null,activeSeen:true,settling:0};
            operationOutcome.value=null;error.value='';cancelPending.value=false;busy.value=data.progress.label||'后台任务进行中…';
          }
          const recovered=recoveredOperation.value;
          if(recovered?.sid===sid){
            recovered.id=data.operation_id??recovered.id;recovered.activeSeen=true;recovered.settling=0;
            screen.value='workspace';
          }
        }else if(recoveredOperation.value?.sid===sid){
          const recovered=recoveredOperation.value;
          if (recovered.archiveAdvance) {
            const advance = recovered.archiveAdvance;
            const saved = await readArchiveReceiptSnapshot(advance, request.signal);
            if (!active || recoveredOperation.value !== recovered || sessionId.value !== sid) return;
            finishArchiveReceiptCheck(advance, saved);
            recoveredOperation.value=null;busy.value='';cancelPending.value=false;
            return;
          }
          const failed=recovered.id&&data.failed_operation?.operation_id===recovered.id?data.failed_operation:null;
          const completed=recovered.id&&data.completed_operation?.operation_id===recovered.id?data.completed_operation:null;
          const terminal:RuntimeOperation|null=recovered.activeSeen
            ? failed ? {...failed,outcome:failed.cancelled?'cancelled':'failed'}
              : completed ? {...completed,outcome:'success'} : null
            : data.last_operation??null;
          // An observer can end just before its artifact is stored. Stay unknown.
          if(recovered.activeSeen&&!terminal&&++recovered.settling<3)return;
          if(recovered.activeSeen||terminal){
            const fresh=await api.get(sid,request.signal);
            if(!active||sessionId.value!==sid)return;
            if (fresh.session_id !== sid) throw Error('后台状态与当前档案不一致。');
            if (readerIdentityChanged(fresh.archive_identity) && retireFixedReader(sid, 'replaced')) {
              active = false;
              return;
            }
            apply(fresh);
            if(terminal){
              progress.value={...terminal,receiving:false};
              operationOutcome.value=terminal.outcome;
              if (terminal.outcome==='cancelled' && documentaryReader.value) {
                error.value='';
                notices.value=[{level:'warning',message:terminal.error?.startsWith('已取消')
                  ? terminal.error : '史料操作已取消，未提交结果。'}];
              }
              else if(terminal.outcome!=='success')error.value=terminal.error||'后台任务未提交，请查看运行摘要。';
              else {error.value='';notices.value=[{level:'info',message:'后台任务已完成，已刷新当前战局。'}];}
            }else{
              operationOutcome.value=null;
              notices.value=[{level:'warning',message:'后台任务已结束并刷新战局；结束结果未确认，请查看运行摘要。'}];
            }
          }else if(data.failed_operation){
            operationOutcome.value=null;
            notices.value=[{level:'warning',message:'此旧存档保留未提交的失败记录，操作先后顺序未登记：'+(data.failed_operation.error||'请查看运行摘要。')}];
          }
          recoveredOperation.value=null;busy.value='';cancelPending.value=false;
        }
      }
    } catch (reason) {
      if (!active) return;
      if (retireMissingReader(sid, reason)) { active = false; return; }
      progressDisconnected.value = true;
      const pending = recoveredOperation.value;
      if (pending?.sid === sid && !pending.activeSeen && snap.value?.session_id === sid && sourceOnly.value && strictReplay.value) {
        // A status failure alone cannot block a fixed archive. The server still checks its saved cursor on every advance.
        recoveredOperation.value = null;
        busy.value = '';
      } else if (pending?.sid === sid && !pending.activeSeen && documentaryReader.value?.session_id === sid) {
        const advance = documentaryArchiveAdvance(documentaryReader.value);
        if (!advance) return;
        // Resume already has a readable chapter but does not know whether an
        // operation is running. Give the guarded read its own deadline, even
        // when the status request exhausted the first one.
        const attempt = {...advance,resumeCheck:true};
        clearTimeout(timeout);
        const guarded = new AbortController();
        request = guarded;
        const deadline = setTimeout(() => guarded.abort(), 5000);
        const saved = await readArchiveReceiptSnapshot(attempt,guarded.signal).finally(() => clearTimeout(deadline));
        if (!active || recoveredOperation.value !== pending || !isCurrentArchiveAdvance(attempt)) return;
        finishArchiveReceiptCheck(attempt,saved,true);
        // If a guarded read could not prove the saved position, leave a
        // read-only check instead of locking the whole workbench.
        recoveredOperation.value = null;
        busy.value = '';
      }
    }
    finally { clearTimeout(timeout); if (active) timer = setTimeout(poll, busy.value?1000:3000); }
  };
  void poll();
  cleanup(() => { active = false; request?.abort(); if (timer) clearTimeout(timer); });
});
const error = ref("");
const notices = ref<Notice[]>([]);
const importantNotices=computed(()=>notices.value.filter(n=>n.level==='warning'||n.level==='error'));
const routineNotices=computed(()=>notices.value.filter(n=>n.level!=='warning'&&n.level!=='error'));
watch(notices,(messages,_previous,cleanup)=>{
  if(messages.length){const timer=setTimeout(()=>{notices.value=[];},12000);cleanup(()=>clearTimeout(timer));}
});
type AnalysisTab = 'forces' | 'reports' | 'history' | 'roster' | 'battlefield' | 'air' | 'combined' | 'adjudication' | 'causal' | 'review' | 'chat' | 'summary' | 'plotting';
const tab = ref<AnalysisTab>('reports');
const sourceOnly = computed(() => snap.value?.settings?.history_source_only === true);
const replayArchive = computed(() => snap.value?.war_state?.history_replay);
const archiveSavedDate = computed(() => {
  const event = replayArchive.value?.event;
  if (!event) return null;
  return {
    label: event.archive_entry_id ? '文书条目日期' : '史料日期',
    shortLabel: event.archive_entry_id ? '文书日期' : '史料日期',
    value: event.date_label || '未登记',
  };
});
const workspaceDateTitle = computed(() => {
  const historyDate = archiveSavedDate.value;
  return historyDate ? `${historyDate.label} · ${historyDate.value}` : snap.value?.war_state?.current_time;
});
const currentCommentary = computed(() => {
  const entry = snap.value?.history_commentary, archived = replayArchive.value;
  return !sourceOnly.value && entry && archived && entry.cursor === archived.cursor &&
    entry.dataset_hash === archived.dataset_hash ? entry : null;
});
const archiveBrowseSession = computed(() =>
  snap.value?.settings?.product_mode === 'analysis' && replayArchive.value?.source_snapshot
    ? sessionId.value : undefined);
const requestedArchiveCursor = ref<number>();
const archiveRosterPhase = ref<string>();
type ArchiveEvidenceOrigin = {
  sid: string; instance?: string; datasetHash: string; cursor: number;
  requestId?: string; scrollTop: number;
} & ({ kind: 'context' | 'evidence'; messageIndex: number; answer: string } |
     { kind: 'review'; text: string });
const archiveEvidenceOrigin = ref<ArchiveEvidenceOrigin>();
watch(sessionId, () => { requestedArchiveCursor.value = undefined; });
watch([sessionId, () => snap.value?.war_state?.historical_initial?.definition_hash], () => {
  archiveRosterPhase.value = undefined;
});
function openArchiveEvidence(cursor: number, origin?: ArchiveEvidenceOrigin) {
  if (!Number.isSafeInteger(cursor) || cursor < 0 || !archiveBrowseSession.value ||
      !replayArchive.value?.source_snapshot?.events[cursor]) return;
  archiveEvidenceOrigin.value = origin;
  requestedArchiveCursor.value = cursor;
  tab.value = 'history';
  workbench.value?.openAnalysis('history');
}
function sameEvidenceArchive(origin: ArchiveEvidenceOrigin) {
  return !!documentaryReader.value && archiveBrowseSession.value === origin.sid &&
    snap.value?.archive_identity?.instance === origin.instance && replayArchive.value?.dataset_hash === origin.datasetHash;
}
const archiveReturnLabel = computed(() => {
  const origin = archiveEvidenceOrigin.value;
  if (!origin || !sameEvidenceArchive(origin)) return undefined;
  return origin.kind === 'review' ? '返回本次复盘' : '返回本次问答';
});
watch([sessionId, () => snap.value?.archive_identity?.instance, () => replayArchive.value?.dataset_hash], () => {
  archiveEvidenceOrigin.value = undefined;
});
watch(tab, active => { if (active !== 'history') archiveEvidenceOrigin.value = undefined; });
function archiveOriginScroll(trigger: EventTarget | null) {
  return trigger instanceof HTMLElement ? trigger.closest('.drawer-scroll')?.scrollTop ?? 0 : 0;
}
function openReviewArchive(trigger: EventTarget | null) {
  const review = snap.value?.review;
  const context = review?.archive_context;
  const sid = archiveBrowseSession.value;
  if (!context || !review.text || !sid || !canOpenArchiveContext(context)) return;
  openArchiveEvidence(context.cursor, {
    sid, instance:snap.value?.archive_identity?.instance, datasetHash:context.dataset_hash,
    cursor:context.cursor, kind:'review', requestId:review.request_id, text:review.text,
    scrollTop:archiveOriginScroll(trigger),
  });
}
function openQuestionArchive(cursor: number, index: number, kind: 'context' | 'evidence', trigger: EventTarget | null) {
  const archive = replayArchive.value;
  const message = snap.value?.chat_messages[index];
  const sid = archiveBrowseSession.value;
  if (!documentaryReader.value || !sid || !archive || message?.role !== 'assistant') {
    openArchiveEvidence(cursor);
    return;
  }
  const question = snap.value?.chat_messages[index-1];
  openArchiveEvidence(cursor, {
    sid, instance:snap.value?.archive_identity?.instance, datasetHash:archive.dataset_hash,
    cursor, kind, messageIndex:index, answer:message.content,
    requestId:question?.role === 'user' ? question.question_request_id : undefined,
    scrollTop:archiveOriginScroll(trigger),
  });
}
function archiveOriginControl(origin: ArchiveEvidenceOrigin) {
  if (origin.kind === 'review') {
    const review = snap.value?.review;
    return review?.request_id === origin.requestId && review?.text === origin.text &&
        review.archive_context?.cursor === origin.cursor && review.archive_context.dataset_hash === origin.datasetHash
      ? document.querySelector<HTMLButtonElement>('[data-testid="review-archive-context"] button') : null;
  }
  const messages = snap.value?.chat_messages ?? [];
  const questionIndex = origin.requestId
    ? messages.findIndex(message => message.role === 'user' && message.question_request_id === origin.requestId) : -1;
  const index = origin.requestId ? (questionIndex < 0 ? -1 : questionIndex + 1) : origin.messageIndex;
  const answer = messages[index];
  return answer?.role === 'assistant' && answer.content === origin.answer
    ? document.querySelector<HTMLButtonElement>(
      `[data-question-reply="${index}"] [data-archive-source-kind="${origin.kind}"][data-archive-source-cursor="${origin.cursor}"]`)
    : null;
}
async function returnToArchiveOrigin() {
  const origin = archiveEvidenceOrigin.value;
  if (!origin || !sameEvidenceArchive(origin)) return;
  archiveEvidenceOrigin.value = undefined;
  requestedArchiveCursor.value = undefined;
  const destination = origin.kind === 'review' ? 'review' : 'chat';
  workbench.value?.openAnalysis(destination);
  await nextTick();
  if (tab.value !== destination || !sameEvidenceArchive(origin)) return;
  const target = archiveOriginControl(origin);
  if (!target) {
    document.getElementById('analysis-tab-' + destination)?.focus();
    return;
  }
  const details = target.closest('details');
  if (details) details.open = true;
  const scroller = target.closest<HTMLElement>('.drawer-scroll');
  if (scroller) scroller.scrollTop = origin.scrollTop;
  target.focus({preventScroll:true});
  target.scrollIntoView({block:'nearest'});
}
function canOpenArchiveContext(context: NonNullable<Snapshot['chat_messages'][number]['archive_context']>) {
  const archive = replayArchive.value;
  return !!documentaryReader.value && !!archiveBrowseSession.value && context.dataset_hash === archive?.dataset_hash &&
    Number.isSafeInteger(context.cursor) && context.cursor >= 0 && !!archive?.source_snapshot?.events[context.cursor];
}
const modelAnalysisTabs = ['plotting', 'review', 'chat'];
const analysisTabs = computed(() => [
  {id:'reports',label:'动态战报',short:'战报'},
  {id:'roster',label:'历史部队编制',short:'编制'},
  ...(!strictReplay.value?[{id:'forces',label:'兵团指挥与编组',short:'兵团'}]:[]),
  ...(!sourceOnly.value ? [{id:'plotting',label:'军事标图',short:'标图'}] : []),
  ...(strictReplay.value ? [{id:'history',label:'史料事件与来源',short:'史料'}] : [{id:'battlefield',label:'态势与战损',short:'战损'}]),
  ...(snap.value?.war_state?.air_operations ? [{id:'air',label:'航空任务',short:'航空'}] : []),
  ...(snap.value?.war_state?.combined_arms ? [{id:'combined',label:'兵种与保障',short:'保障'}] : []),
  ...(!strictReplay.value ? [{id:'adjudication',label:'裁决与守恒',short:'裁决'},{id:'causal',label:'因果与轨迹',short:'因果'}] : []),
  ...(!sourceOnly.value ? [{id:'review',label:'参谋长复盘',short:'复盘'}, {id:'chat',label:'璇玑问答',short:'问答'}] : []),
  {id:'summary',label:'运行摘要与数据质量',short:'摘要'},
]);
function selectAnalysis(id: string) {
  if (!analysisTabs.value.some(t => t.id === id)) return;
  tab.value = id as AnalysisTab;
}
const turnComplete = computed(() => snap.value?.war_state?.mission?.status === 'completed' || snap.value?.war_state?.history_replay?.status === 'completed');
const fixedReaderFinished = computed(() => sourceOnly.value && snap.value?.war_state?.history_replay?.status === 'completed');
const strictReplay = computed(() => !!snap.value?.war_state?.history_replay);
const archivalFocusEnabled = computed(() => strictReplay.value && (sourceOnly.value ||
  (snap.value?.settings?.product_mode === 'analysis' && snap.value?.settings?.execution_backend === 'narrative')));
const documentaryReader = computed(() => {
  const base = snap.value;
  return strictReplay.value && base?.settings?.product_mode === 'analysis' &&
    base.settings.execution_backend === 'narrative' && !base.settings.history_source_only ? base : null;
});
const documentaryReaderFinished = computed(() => !!documentaryReader.value && turnComplete.value);
// The command panel is lazy-loaded.  Do not let the workspace advance through
// the legacy direct API path while AFSIM/open command mode is still mounting.
// That path lacks the command batch id and otherwise returns a confusing 409.
const commandCenterReady = computed(() => strictReplay.value || !!commandCenter.value);
const advanceDisabled = computed(() => desktopBlocked.value || !!busy.value || !!archiveReceiptCheck.value ||
  !hasState() || turnComplete.value || !commandCenterReady.value);
const archiveEdition = computed(() => snap.value?.war_state?.historical_initial?.version || '未登记');
const replaySelectedUnit = computed(() => {
  const selected = selectedUnit.value;
  if (!selected) return null;
  const units = selected.team==='red' ? snap.value?.war_state?.red_units : snap.value?.war_state?.blue_units;
  const rows = units?.filter(unit => selected.historicalId
    ? unit.historical_unit_id === selected.historicalId : unit.name === selected.name) ?? [];
  return rows.length===1 ? rows[0]! : null;
});
function selectReplayUnit(identity: string) {
  const unit = snap.value?.war_state?.history_replay?.source_operation?.units.find(row => row.id === identity);
  if (!unit) return;
  selectedUnit.value = { team: unit.team, name: unit.name, historicalId: identity };
  workbench.value?.focusMap();
  void nextTick(() => replayInspectorClose.value?.focus());
}
const replaySelectedSymbol=computed(()=>{const selected=selectedUnit.value;const entry=snap.value?.plotting?.units.find(u=>u.team===selected?.team&&u.name===selected?.name);return entry?snap.value?.plotting?.unit_symbols[entry.id]:undefined;});
const executionLabel = computed(() => {
  const settings = snap.value?.settings;
  const afsim = settings?.execution_backend === 'afsim';
  if (sourceOnly.value) return '历史战役回溯分析 · 纯史料浏览';
  if (settings?.product_mode === 'analysis') {
    return afsim ? '历史战役回溯分析 · AFSIM 回放与 DSH 讲解' : '历史战役回溯分析 · DSH 讲解';
  }
  if (settings?.product_mode) {
    const title = settings.product_mode === 'historical' ? '历史战局推演' : '合成教学演习';
    return title + (afsim ? ' · DSH + AFSIM' : ' · DSH独立推演');
  }
  if (strictReplay.value) return '历史战役回溯分析';
  if (snap.value?.war_state?.mission) return '合成教学演习';
  return afsim ? '历史战局推演 · 仅运动预览' : '历史战局推演 · 模型叙事';
});
function documentaryQuestionBinding(base: Snapshot) {
  return [base.session_id, base.archive_identity?.instance,
    base.war_state?.history_replay?.dataset_hash, base.turn_count] as const;
}

const ordinaryChatInput = ref('');
const documentaryDrafts = reactive(new Map<string, string>());
const activeDocumentaryDraft = computed(() => {
  const base = documentaryReader.value;
  return base && base.session_id === sessionId.value ? JSON.stringify(documentaryQuestionBinding(base)) : null;
});
const chatInput = computed({
  get() {
    const binding = activeDocumentaryDraft.value;
    return binding ? documentaryDrafts.get(binding) ?? '' : ordinaryChatInput.value;
  },
  set(text: string) {
    const binding = activeDocumentaryDraft.value;
    if (!binding) ordinaryChatInput.value = text;
    else if (text) documentaryDrafts.set(binding, text);
    else documentaryDrafts.delete(binding);
  },
});

onMounted(async () => {
  document.title = `GenTactix-DSH ${appVersion} · 历史战役推演工作台`;
  unsubscribeMenu = window.gentactix?.onMenuAction?.((action) => {
    if (screen.value === 'launch' && desktopBlocked.value) return;
    if (action === 'open-llm-settings') openSettings();
    if (action === 'new-scenario') openScenarioManagerFromDesktop();
  });
  unsubscribeBackend = window.gentactix?.onBackendState?.(status => {
    desktopStateSequence++;
    receiveDesktopBackend(status);
  });
  const sequence = desktopStateSequence;
  const [initial] = await Promise.all([
    window.gentactix?.backendStatus?.().catch(() => null), readSavedResume(), restoreFixedLaunchTicket(), restoreFixedDeleteTickets(),
  ]);
  if (sequence === desktopStateSequence && desktopBackend.value) {
    receiveDesktopBackend(initial ?? { phase: 'offline', reason: 'start_failed',
      canRestart: !!window.gentactix?.restartBackend });
  }
  desktopBootstrapComplete.value = true;
  if (desktopBlocked.value) return;
  if (await refreshBackend(!launchTookControl)) return;
  for (let attempt = 0; attempt < 2 && catalogState.value === 'unavailable' && !desktopBlocked.value; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 1200));
    if (catalogState.value !== 'unavailable' || desktopBlocked.value || await refreshBattleCatalog()) break;
  }
});
let healthRequest: AbortController | undefined;
async function refreshHealth() {
  healthRequest?.abort();
  const request = new AbortController();
  healthRequest = request;
  healthChecking.value = true;
  const timeout = setTimeout(() => request.abort(), 8000);
  try {
    const result = await api.health(request.signal);
    if (request !== healthRequest) return;
    health.value = result;
    if (result.runtime?.enabled === false && !sessionId.value) opts.agent_mode = 'json';
  } catch {
    if (request === healthRequest) health.value = null;
  } finally {
    clearTimeout(timeout);
    if (request === healthRequest) healthChecking.value = false;
  }
}
onBeforeUnmount(() => {
  const request = healthRequest; healthRequest = undefined; request?.abort();
  unsubscribeBackend?.(); desktopRead?.abort(); desktopRead = undefined;
  workspaceDisposed = true;
  stopSessionLaunch();
  stopArchiveExport();
  abortManualOpen();
  const launch = fixedLaunchWait;
  if (launch && finishFixedLaunchWait(launch)) launch.controller.abort();
  const deleteWait = pendingDeleteWait;
  if (deleteWait && finishDeleteWait(deleteWait)) deleteWait.controller.abort();
  archiveAdvanceRequest?.abort(); archiveReceiptRead?.abort();
  stopDocumentaryAnnotation();
  stopAutomaticRestore();
  catalogRequest?.abort(); catalogRequest = undefined;
  recentRequest?.controller.abort(); recentRequest = undefined;
});
const corpusUnavailable = ref(false);
let corpusRequest: AbortController | undefined;
async function refreshCorpus() {
  corpusRequest?.abort();
  const request = new AbortController();
  corpusRequest = request;
  corpusUnavailable.value = false;
  try {
    const result = await api.corpus(request.signal);
    if (!request.signal.aborted) corpus.value = result;
  } catch {
    if (!request.signal.aborted) {
      corpus.value = null;
      corpusUnavailable.value = true;
    }
  }
}
onBeforeUnmount(() => corpusRequest?.abort());

async function refreshBattleCatalog() {
  catalogRequest?.abort();
  const request = new AbortController();
  catalogRequest = request; catalogState.value = 'loading';
  const timeout = setTimeout(() => request.abort(), 8000);
  try {
    const result = await api.battles(request.signal);
    if (catalogRequest !== request) return false;
    battles.value = result.battles;
    catalogState.value = 'ready';
    return true;
  } catch {
    if (catalogRequest === request) catalogState.value = 'unavailable';
    return false;
  } finally {
    clearTimeout(timeout);
    if (catalogRequest === request) catalogRequest = undefined;
  }
}

async function restoreLastSession() {
  stopAutomaticRestore();
  // On reopen, show the unresolved launch first without replacing the
  // previously selected archive or sending another creation request.
  if (fixedLaunchTicket) return false;
  const saved = readBrowserResume();
  if (!saved) return false;
  const id = resumeId(saved);
  const request = new AbortController();
  restoreRequest = request;
  const stillSelected = () => restoreRequest === request && sameResumeSelection(readBrowserResume(), saved);
  const timeout = setTimeout(() => request.abort(), 15000);
  try {
    const savedState = await readRecoverySnapshot(id,typeof saved === 'string' ? undefined : saved.archiveIdentity, request.signal);
    if (!stillSelected()) return false;
    apply(savedState);
    restoreOptions(savedState);
    sessionId.value = id;
    archiveUnavailable.value = ''; screen.value = 'workspace';
    if (typeof saved === 'string' && savedState.archive_identity)
      void rememberSession(resumeSelectionFor(id, savedState.archive_identity));
    recoverRunningOperation(id);
    return true;
  } catch (e) {
    if (!stillSelected()) return false;
    if (isConfirmedMissingSession(e,id)) {
      const displayed = snap.value?.session_id === id ? resumeSelectionFor(id,snap.value.archive_identity) : null;
      if (!sameResumeSelection(displayed,saved) || !retireFixedReader(id,'missing')) {
        archiveUnavailable.value = 'missing';
        await forgetSessionIfSelected(saved);
      }
    } else if (typeof saved !== 'string' && e instanceof ApiError && e.status === 409 && e.code === 'archive_identity_changed') {
      if (matchesArchive(saved.archiveIdentity, snap.value?.archive_identity)) retireFixedReader(id,'replaced');
      archiveUnavailable.value = 'replaced';
    } else if (e instanceof ApiError && e.status === 409 && e.code === 'saved_session_checkpoint_unreadable') {
      archiveUnavailable.value = 'unreadable';
    } else {
      if (archiveUnavailable.value === 'unreadable') archiveUnavailable.value = '';
      error.value = '暂时无法恢复上次会话。已保留存档标识，可重新连接后继续。';
    }
    return false;
  } finally {
    clearTimeout(timeout);
    if (restoreRequest === request) restoreRequest = undefined;
  }
}

async function refreshBackend(restoreSelection = true) {
  error.value = '';
  void refreshHealth();
  void refreshCorpus();
  void refreshRecentSessions();
  const [catalogue, restored] = await Promise.all([
    refreshBattleCatalog(), restoreSelection ? restoreLastSession() : false,
  ]);
  return catalogue || restored;
}

function restoreOptions(s: Snapshot) {
  Object.assign(opts, { scenario: s.scenario, time_step: normalizeStep(s.time_step), simulation_mode: 'open', mission_id: '', execution_backend: 'narrative', product_mode:undefined,synthetic_configuration:null,scenario_draft_id:null,historical_parameters:null,historical_source_version:null,history_source_only:false,
    battle: s.adjudication.battle_choice || '', use_adjudicator: s.adjudication.enabled,
    use_rag: s.rag.enabled, ...s.settings });
  const binding=s.war_state?.mission?.definition.historical_calculation;
  if(s.settings?.product_mode==='analysis')opts.historical_source_version=s.war_state?.historical_initial?.version??null;
  if(binding&&s.settings?.product_mode==='historical'){
    opts.historical_parameters=JSON.parse(JSON.stringify(binding.parameters));
    opts.mission_id='';
  }
}

function apply(s: Snapshot) {
  if(snap.value?.session_id!==s.session_id){selectedUnit.value=null;commandPreview.value=null;commandPicking.value=null;}
  if (s.war_state?.history_replay && (!snap.value?.war_state?.history_replay ||
      (s.settings?.history_source_only && modelAnalysisTabs.includes(tab.value)))) tab.value = 'history';
  if (!s.war_state?.history_replay && tab.value === 'history') tab.value = 'reports';
  snap.value = s;
  if (s.war_state) noteRecentSession(s.session_id,
    { session_id: s.session_id, turn_count: s.turn_count, scenario: s.scenario,
      archive_progress: s.archive_progress, archive_identity: s.archive_identity });
  notices.value = s.notices;
}

async function syncSavedArchivePosition(signal: AbortSignal, checkPosition = false) {
  const sid = archiveBrowseSession.value;
  const base = snap.value;
  const frame = base?.war_state?.history_replay;
  const digest = frame?.dataset_hash;
  if (!sid || !frame || !digest || base?.session_id !== sid) throw new Error('当前没有可同步的史料存档。');
  const stillOpen = () => !signal.aborted && snap.value === base && sessionId.value === sid;
  const changed = () => new Error('存档或阅读位置已有变化，请重新打开所需条目。');
  const rejectUnverifiedRegistration = async (reported: FixedArchiveIdentity) => {
    const instance = base.archive_identity?.instance;
    if (instance && stillOpen() && parseResumeSelection({id:sid,archiveIdentity:reported})) {
      const why = await confirmGuardedArchiveInvalidation(sid,digest,instance,signal);
      if (why && stillOpen()) retireFixedReader(sid,why);
    }
    throw changed();
  };
  let minimum = base.turn_count;
  if (checkPosition) {
    // Re-read only the cursor on the common path to keep large archives responsive.
    const position = await api.archivalPosition(sid, digest, signal, base.archive_identity?.instance).catch(error => {
      if (stillOpen() && error instanceof ApiError && error.code === 'archive_identity_changed')
        retireFixedReader(sid, 'replaced');
      if (stillOpen()) retireMissingReader(sid,error);
      if (error instanceof ApiError && error.status === 404) return null; // Older backends lack this route.
      throw error;
    });
    if (!stillOpen()) throw changed();
    if (position) {
      if (position.session_id !== sid || position.readonly !== true ||
          !Number.isInteger(position.committed_cursor) || position.committed_cursor < 0) throw changed();
      const reported = position.archive_identity;
      if (reported !== undefined) {
        if (!reported || !parseResumeSelection({id:sid,archiveIdentity:reported})) throw changed();
        if (readerIdentityChanged(reported)) await rejectUnverifiedRegistration(reported);
      }
      if (position.dataset_hash !== digest || position.committed_cursor < minimum ||
          position.committed_cursor >= frame.total) throw changed();
      if (position.committed_cursor === minimum) return;
      minimum = position.committed_cursor;
    }
  }
  const fresh = requireSavedSnapshot(await api.get(sid, signal),sid);
  const freshFrame = fresh.war_state?.history_replay;
  if (!stillOpen() || fresh.session_id !== sid) throw changed();
  // A full refresh must not drop the verified registration used by later reads.
  if (base.archive_identity && !fresh.archive_identity) throw changed();
  if (fresh.archive_identity && readerIdentityChanged(fresh.archive_identity))
    await rejectUnverifiedRegistration(fresh.archive_identity);
  if (fresh.turn_count < minimum || fresh.turn_count >= frame.total ||
      !savedArchiveFrameMatches(freshFrame,frame,fresh.turn_count)) throw changed();
  apply(fresh);
}

function confirmSavedArchivePosition(signal: AbortSignal) { return syncSavedArchivePosition(signal, true); }

function isArchiveCursorConflict(error: unknown) {
  return error instanceof ApiError && error.status === 409 &&
    (error.code === 'archive_cursor_changed' ||
      (error.code === undefined && error.message.startsWith('史料帧已变化，请刷新后重试')));
}

function isArchiveStorageFailure(error: ApiError) {
  return error.code === 'archive_storage_full' || error.code === 'archive_storage_not_writable' ||
    error.code === 'archive_storage_write_failed';
}

async function recoverArchiveCursor(error: unknown) {
  if (!isArchiveCursorConflict(error)) return false;
  const request = new AbortController();
  const timeout = setTimeout(() => request.abort(), 8000);
  try {
    await syncSavedArchivePosition(request.signal);
    notices.value = [{level:'warning', message:'已同步到最新保存位置。本次没有推进，请重新选择下一事件。'}];
    return true;
  } catch { return false; }
  finally { clearTimeout(timeout); }
}

async function recoverDocumentaryAdvance(base: Snapshot, reason: unknown,
  waitForReceipt: (receipt: ActiveArchiveReceipt) => void) {
  const attempt = documentaryArchiveAdvance(base);
  const stillOpen = () => !workspaceDisposed && !desktopBlocked.value &&
    sessionId.value === base.session_id && snap.value === base;
  if (reason instanceof ApiError && reason.code === 'archive_identity_changed')
    return !stillOpen() || retireFixedReader(base.session_id, 'replaced');
  const conflict = isArchiveCursorConflict(reason);
  const lost = reason instanceof InvalidSavedSnapshot || reason instanceof TypeError || reason instanceof SyntaxError ||
    (reason instanceof ApiError && [502, 503, 504].includes(reason.status) &&
      !reason.message.startsWith('史料重现未提交：'));
  if (!attempt || (!conflict && !lost)) return false;
  if (!stillOpen()) return true;
  if (lost) {
    const pending = await checkArchiveReceipt(attempt);
    if (pending && stillOpen()) waitForReceipt(pending);
    return true;
  }
  const read = new AbortController();
  const timeout = setTimeout(() => read.abort(), ARCHIVAL_READ_TIMEOUT);
  try {
    const fresh = await getArchiveAdvanceSnapshot(attempt,read.signal);
    if (!stillOpen()) return true;
    if (!matchesArchiveAdvanceContent(attempt,fresh,base)) throw new InvalidSavedSnapshot();
    if (fresh.turn_count === base.turn_count) return false;
    if (!hasSavedCommentary(fresh,attempt.datasetHash)) throw new InvalidSavedSnapshot();
    apply(fresh);
    notices.value = [{level:'warning', message:'已同步到最新保存的讲解。本次没有推进。'}];
    return true;
  } catch (error) {
    if (!stillOpen()) return true;
    if (error instanceof ApiError && error.status === 409 && error.code === 'archive_identity_changed' &&
        retireFixedReader(base.session_id,'replaced')) return true;
    if (retireMissingReader(base.session_id,error)) return true;
    pendingArchiveReceipts.set(advanceReceiptKey(attempt),attempt);
    return true;
  } finally { clearTimeout(timeout); }
}

function matchesArchiveAdvance(attempt: ArchiveAdvance, value: Snapshot | null): value is Snapshot {
  const frame = value?.war_state?.history_replay;
  const settings = value?.settings;
  const correctReader = attempt.documentaryTotal === undefined ? settings?.history_source_only === true :
    settings?.product_mode === 'analysis' && settings.execution_backend === 'narrative' && !settings.history_source_only &&
    frame?.total === attempt.documentaryTotal;
  return !!value && value.session_id === attempt.sid && correctReader && frame?.dataset_hash === attempt.datasetHash &&
    (!attempt.archiveInstance || matchesArchive({instance:attempt.archiveInstance,dataset_hash:attempt.datasetHash},value.archive_identity)) &&
    Number.isSafeInteger(value.turn_count) && frame.cursor === value.turn_count &&
    value.turn_count >= attempt.turn && value.turn_count < frame.total;
}

function matchesArchiveAdvanceContent(attempt: ArchiveAdvance, value: Snapshot | null,
  opened: Snapshot | null): value is Snapshot {
  const frame = opened?.war_state?.history_replay;
  return !!frame && matchesArchiveAdvance(attempt,value) &&
    savedArchiveFrameMatches(value.war_state?.history_replay,frame,value.turn_count);
}

function documentaryArchiveAdvance(base: Snapshot): ArchiveAdvance | undefined {
  const frame = base.war_state?.history_replay;
  if (frame?.dataset_hash && Number.isSafeInteger(frame.total) && frame.total > base.turn_count)
    return {sid:base.session_id,datasetHash:frame.dataset_hash,archiveInstance:base.archive_identity?.instance,
      turn:base.turn_count,documentaryTotal:frame.total};
}

function hasSavedCommentary(saved: Snapshot, datasetHash: string) {
  const entry = saved.history_commentary;
  return entry?.cursor === saved.turn_count && entry.dataset_hash === datasetHash &&
    typeof entry.explanation === 'string' && !!entry.explanation.trim();
}

function isCurrentArchiveAdvance(attempt: ArchiveAdvance): boolean {
  return !workspaceDisposed && !desktopBlocked.value && sessionId.value === attempt.sid && matchesArchiveAdvance(attempt, snap.value);
}

function currentFixedArchiveAdvance(sid: string): ArchiveAdvance | undefined {
  const saved = snap.value;
  const digest = saved?.war_state?.history_replay?.dataset_hash;
  if (saved?.session_id === sid && saved.settings?.history_source_only === true && digest)
    return {sid,datasetHash:digest,archiveInstance:saved.archive_identity?.instance,turn:saved.turn_count};
}

function finishArchiveReceiptCheck(attempt: ArchiveAdvance, saved: Snapshot | null, silentWhenUnchanged = false) {
  if (!isCurrentArchiveAdvance(attempt)) return;
  if (!matchesArchiveAdvanceContent(attempt,saved,snap.value) || saved.turn_count < snap.value!.turn_count ||
      (attempt.documentaryTotal !== undefined && (attempt.resumeCheck || saved.turn_count > attempt.turn) &&
        !hasSavedCommentary(saved,attempt.datasetHash))) {
    pendingArchiveReceipts.set(advanceReceiptKey(attempt),attempt);
    return;
  }
  apply(saved);
  pendingArchiveReceipts.delete(advanceReceiptKey(attempt));
  const entry = saved.turn_count + 1;
  const advanced = saved.turn_count > attempt.turn;
  if (silentWhenUnchanged && !advanced) return;
  const message = attempt.resumeCheck
    ? (advanced ? `已从存档同步到第 ${entry} 条讲解。` : `已核对存档仍在第 ${entry} 条。`)
    : attempt.refused
    ? (advanced ? '已同步到最新保存位置。本次没有推进，请重新选择下一事件。'
      : `已核对存档仍在第 ${entry} 条。本次没有推进。`)
    : attempt.documentaryTotal !== undefined
    ? advanced
      ? '未收到讲解回执，已从存档恢复此条讲解。'
      : `未收到讲解回执，已核对存档仍在第 ${entry} 条。没有自动重试，可再次翻页。`
    : advanced
      ? `未收到本次翻页回执，已同步到存档第 ${entry} 条。没有自动重试翻页。`
      : `未收到本次翻页回执，目前仍保存于第 ${entry} 条。没有自动重试，可确认后再次翻页。`;
  notices.value = [{level:'warning', message}];
}

function handleArchiveReceiptReadError(attempt: ArchiveAdvance, reason: unknown) {
  if (!isCurrentArchiveAdvance(attempt)) return;
  if (reason instanceof ApiError && reason.status === 409 && reason.code === 'archive_identity_changed')
    retireFixedReader(attempt.sid, 'replaced');
  else retireMissingReader(attempt.sid, reason);
}

async function getArchiveAdvanceSnapshot(attempt: ArchiveAdvance, signal: AbortSignal) {
  const identity = attempt.archiveInstance ? {instance:attempt.archiveInstance,dataset_hash:attempt.datasetHash} : undefined;
  const saved = requireSavedSnapshot(await api.checkArchiveAdvance(attempt.sid,identity,signal),attempt.sid);
  signal.throwIfAborted();
  // This endpoint already guards the original registration. Its explicit
  // conflict is authoritative, but a 200 from another archive isn't.
  if (identity && !matchesArchive(identity,saved.archive_identity)) throw new InvalidSavedSnapshot();
  return saved;
}

async function readArchiveReceiptSnapshot(attempt: ArchiveAdvance, signal: AbortSignal) {
  try {
    return await getArchiveAdvanceSnapshot(attempt,signal);
  } catch (reason) {
    if (!signal.aborted) handleArchiveReceiptReadError(attempt, reason);
    return null;
  }
}

async function checkArchiveReceipt(attempt: ArchiveAdvance): Promise<ActiveArchiveReceipt | undefined> {
  if (!isCurrentArchiveAdvance(attempt)) return;
  pendingArchiveReceipts.set(advanceReceiptKey(attempt),attempt);
  const request = new AbortController();
  archiveReceiptRead = request;
  const timeout = setTimeout(() => request.abort(), 5000);
  try {
    // A refused write cannot own an active operation. Check the saved cursor
    // under the reader guard without adopting another window's operation.
    if (attempt.resumeCheck || attempt.refused) {
      const saved = await readArchiveReceiptSnapshot(attempt,request.signal);
      if (archiveReceiptRead === request && !request.signal.aborted) finishArchiveReceiptCheck(attempt,saved);
      return;
    }
    const checked = await readCurrentArchiveProgress(attempt.sid, request.signal);
    if (archiveReceiptRead !== request || !isCurrentArchiveAdvance(attempt)) return;
    if (!checked.status) { retireFixedReader(attempt.sid,checked.invalidation); return; }
    const status = checked.status;
    if (status.active === true) {
      if (attempt.documentaryTotal !== undefined && status.progress?.label !== '史料事件重现') return;
      return {advance:attempt, id:status.operation_id ?? status.progress?.operation_id ?? null};
    }
    if (status.active !== false) return;
    // Read the saved position only after seeing the operation inactive.
    // A snapshot started in parallel might have observed the pre-commit cursor.
    const saved = await readArchiveReceiptSnapshot(attempt, request.signal);
    if (archiveReceiptRead === request && !request.signal.aborted) finishArchiveReceiptCheck(attempt,saved);
  } catch (reason) {
    if (archiveReceiptRead === request && !request.signal.aborted) {
      handleArchiveReceiptReadError(attempt, reason);
      if (attempt.documentaryTotal !== undefined && isCurrentArchiveAdvance(attempt)) {
        // Status polling can fail independently of the guarded read. A
        // newer saved chapter proves progress; the old chapter proves nothing.
        const saved = await readArchiveReceiptSnapshot(attempt,request.signal);
        if (archiveReceiptRead === request && !request.signal.aborted && saved && saved.turn_count > attempt.turn)
          finishArchiveReceiptCheck(attempt,saved);
      }
    }
  } finally {
    clearTimeout(timeout);
    if (archiveReceiptRead === request) archiveReceiptRead = undefined;
  }
}

async function retryArchiveReceiptCheck() {
  const attempt = archiveReceiptCheck.value;
  if (!attempt || busy.value || !isCurrentArchiveAdvance(attempt)) return;
  const trigger = document.activeElement;
  const restoreFocus = trigger?.matches('[data-testid="archive-receipt-check"]');
  busy.value = ARCHIVE_RECEIPT_READING;
  let pending: ActiveArchiveReceipt | undefined;
  try { pending = await checkArchiveReceipt(attempt); }
  finally { if (busy.value === ARCHIVE_RECEIPT_READING) busy.value = ''; }
  if (pending && isCurrentArchiveAdvance(attempt)) recoverRunningOperation(attempt.sid, pending);
  if (restoreFocus) {
    await nextTick();
    if (!isCurrentArchiveAdvance(attempt) || screen.value !== 'workspace' ||
        (document.activeElement !== document.body && document.activeElement !== trigger)) return;
    const selector = waitingArchiveReceipt.value ? '[data-testid="archive-receipt-stop"]' :
      busy.value ? undefined : archiveReceiptCheck.value ? '[data-testid="archive-receipt-check"]:not(:disabled)' :
      turnComplete.value ? '[data-testid="top-controls"]' : '.workspace-quick-actions .advance-button:not(:disabled)';
    if (selector) document.querySelector<HTMLButtonElement>(selector)?.focus({preventScroll:true});
  }
}

async function advanceFixedArchive(attempt: ArchiveAdvance) {
  let pending: ActiveArchiveReceipt | undefined;
  const succeeded = await run('正在载入下一史料事件…', async () => {
    const request = new AbortController();
    archiveAdvanceRequest = request;
    const timeout = setTimeout(() => request.abort(), 8000);
    try {
      const requestId = Array.from(crypto.getRandomValues(new Uint8Array(16)),
        byte=>byte.toString(16).padStart(2,'0')).join('');
      const response = await api.nextFixedArchive(attempt.sid, attempt.turn, attempt.datasetHash,
        requestId, attempt.archiveInstance, request.signal);
      const saved = requireSavedSnapshot(response,attempt.sid);
      if (response?.archive_advance_request_id !== requestId || !matchesArchiveAdvanceContent(attempt,saved,snap.value) ||
          saved.turn_count !== attempt.turn + 1 ||
          !isCurrentArchiveAdvance(attempt) || saved.turn_count < snap.value!.turn_count)
        throw new Error('未收到有效的翻页回执。');
      return saved;
    } finally {
      clearTimeout(timeout);
      if (archiveAdvanceRequest === request) archiveAdvanceRequest = undefined;
    }
  }, true, async reason => {
    if (!isCurrentArchiveAdvance(attempt)) return true;
    if (reason instanceof ApiError && reason.status === 409 && reason.code === 'archive_identity_changed')
      return retireFixedReader(attempt.sid, 'replaced');
    if (isArchiveCursorConflict(reason)) {
      busy.value = ARCHIVE_RECEIPT_READING;
      await checkArchiveReceipt({...attempt,refused:true});
      return true;
    }
    if (reason instanceof ApiError && reason.status === 409 && reason.code === 'archive_writer_busy') {
      pendingArchiveReceipts.set(advanceReceiptKey(attempt),{...attempt,refused:true});
      return true;
    }
    if (retireMissingReader(attempt.sid, reason)) return true;
    if (reason instanceof ApiError && (isArchiveStorageFailure(reason) || reason.message.startsWith('史料重现未提交：') ||
        (reason.status < 500 && ![404,408].includes(reason.status)))) return false;
    if (!isCurrentArchiveAdvance(attempt)) return true;
    busy.value = ARCHIVE_RECEIPT_READING;
    pending = await checkArchiveReceipt(attempt);
    return true;
  });
  if (pending && isCurrentArchiveAdvance(attempt)) recoverRunningOperation(attempt.sid, pending);
  if (succeeded) turnInstruction.value = '';
}

class DocumentaryAnnotationReceiptUnconfirmed extends Error {}

async function run(label: string, fn: () => Promise<Snapshot>, presentOutcome = true,
  recover?: (error: unknown) => Promise<boolean>, ownsView = () => true) {
  if (desktopBlocked.value || !ownsView()) return false;
  const previousOperation = snap.value?.engine_meta?.operation_id;
  operationOutcome.value = null; progress.value = {}; trackSessionOperation(sessionId.value);
  busy.value = label;
  error.value = "";
  try {
    await nextTick();
    if (!ownsView()) return false;
    const value=await fn();
    if (!ownsView()) return false;
    apply(value);
    if(presentOutcome&&value.engine_meta?.operation_id&&value.engine_meta.operation_id!==previousOperation)
      progress.value={...value.engine_meta};
    operationOutcome.value = presentOutcome ? 'success' : null;
    return true;
  } catch (e) {
    if (!ownsView()) return false;
    if (recover && await recover(e)) return false;
    if (e instanceof DocumentaryAnnotationReceiptUnconfirmed) {
      operationOutcome.value = 'unconfirmed';
      notices.value = [{level:'warning', message:e.message}];
      return false;
    }
    if (e instanceof ApiError && (e.code === 'documentary_annotation_cancelled' || e.code === 'documentary_advance_cancelled')) {
      operationOutcome.value = 'cancelled';
      notices.value = [{level:'warning', message:e.message}];
      return false;
    }
    error.value = e instanceof ApiError && (isArchiveStorageFailure(e) || e.code === 'documentary_annotation_busy')
      ? e.message : String(e);
    operationOutcome.value = /已取消|用户.*取消/.test(error.value) ? 'cancelled' : 'failed';
    return false;
  } finally {
    if (ownsView()) { busy.value = ""; trackSessionOperation(sessionId.value); }
  }
}

type FixedLaunchFeedback = {kind:'wait'|'check'|'retry'|'failed'|'cancelled'; message:string};
type FixedLaunchWait = {controller:AbortController; label:string; timer:ReturnType<typeof setTimeout>};
const fixedLaunchFeedback = ref<FixedLaunchFeedback | null>(null);
const launchAwaitingReceipt = computed(() => fixedLaunchFeedback.value !== null &&
  fixedLaunchFeedback.value.kind !== 'failed' && fixedLaunchFeedback.value.kind !== 'cancelled');
const cancellingDocumentaryLaunch = ref(false);
let fixedLaunchWait: FixedLaunchWait | undefined;
let fixedLaunchTicket: ArchiveLaunchTicket | undefined;
const showDocumentaryLaunchCancel = computed(() => {
  const kind = fixedLaunchFeedback.value?.kind;
  return (kind === 'wait' || kind === 'check') && !!fixedLaunchTicket && 'documentary' in fixedLaunchTicket;
});
const unknownFixedLaunch = '未收到打开结果。请先核对是否已保存，系统未自动再建一份。';
async function restoreFixedLaunchTicket() {
  let saved: ArchiveLaunchTicket | undefined;
  try { saved = parseFixedLaunch(await window.gentactix?.readPendingFixedLaunch?.()); }
  catch { /* A missing native marker can still have a tab-scoped backup. */ }
  if (!saved) {
    try { saved = parseDocumentaryLaunch(await window.gentactix?.readPendingDocumentaryLaunch?.()); }
    catch { /* The browser copy can still be available. */ }
  }
  if (!saved) {
    try { saved = readPendingArchiveLaunchFallback(window,resumeBackendAddress); }
    catch { /* A different browser store can still be available. */ }
  }
  if (!saved) {
    try { saved = readPendingFixedLaunch(sessionStorage,resumeBackendAddress) ??
        readPendingDocumentaryLaunch(sessionStorage,resumeBackendAddress); }
    catch { /* Invalid or unavailable browser storage is not a pending ticket. */ }
  }
  if (!saved || fixedLaunchTicket || sessionId.value) return;
  fixedLaunchTicket = saved;
  updateFixedLaunchFeedback('check','documentary' in saved
    ? '上次打开讲解档案的结果未核对。可先查找原档案，不会再次创建。'
    : '上次打开固定史料的结果未核对。可先查找原档案，不会再次创建。',false);
}
async function recordFixedLaunchTicket(ticket: ArchiveLaunchTicket) {
  let browserRecorded = false, desktopRecorded = false;
  try {
    if ('documentary' in ticket) savePendingDocumentaryLaunch(sessionStorage,resumeBackendAddress,ticket);
    else savePendingFixedLaunch(sessionStorage,resumeBackendAddress,ticket);
    browserRecorded = true;
  } catch {
    try { browserRecorded = savePendingArchiveLaunchFallback(window,resumeBackendAddress,ticket); }
    catch { /* The desktop can still persist the request. */ }
  }
  try {
    desktopRecorded = ('documentary' in ticket ?
      await window.gentactix?.writePendingDocumentaryLaunch?.(ticket) :
      await window.gentactix?.writePendingFixedLaunch?.(ticket)) === true;
  }
  catch { /* Current-tab recovery is still available when its storage works. */ }
  return browserRecorded || desktopRecorded;
}
async function releaseFixedLaunchTicket(ticket: ArchiveLaunchTicket) {
  if (fixedLaunchTicket?.launch_id !== ticket.launch_id) return;
  fixedLaunchTicket = undefined;
  try { clearPendingArchiveLaunchFallback(window,resumeBackendAddress,ticket.launch_id); }
  catch { /* A surviving marker can only be reconciled read-only. */ }
  if ('documentary' in ticket) {
    try { clearPendingDocumentaryLaunch(sessionStorage,resumeBackendAddress,ticket.launch_id); }
    catch { /* Only this window's stored launch may be cleared. */ }
    try { await window.gentactix?.clearPendingDocumentaryLaunch?.(ticket.launch_id); }
    catch { /* A surviving marker can only be reconciled read-only. */ }
    return;
  }
  try { clearPendingFixedLaunch(sessionStorage,resumeBackendAddress,ticket.launch_id); }
  catch { /* The desktop marker is checked separately. */ }
  try { await window.gentactix?.clearPendingFixedLaunch?.(ticket.launch_id); }
  catch { /* A surviving marker can only be reconciled again read-only. */ }
}
function updateFixedLaunchFeedback(kind: FixedLaunchFeedback['kind'], message: string, moveFocus = true) {
  fixedLaunchFeedback.value = {kind,message};
  if (moveFocus) void nextTick(() => document.querySelector<HTMLElement>(
    kind === 'failed' || kind === 'cancelled' ? '[data-testid="fixed-launch-feedback"]' : `[data-testid="fixed-launch-${kind}"]`,
  )?.focus());
}
function finishFixedLaunchWait(wait: FixedLaunchWait) {
  if (fixedLaunchWait !== wait) return false;
  clearTimeout(wait.timer);
  fixedLaunchWait = undefined;
  if (busy.value === wait.label) busy.value = '';
  return true;
}
function stopFixedLaunchWait() {
  const wait = fixedLaunchWait;
  if (!wait || !finishFixedLaunchWait(wait)) return;
  wait.controller.abort();
  updateFixedLaunchFeedback('check',unknownFixedLaunch);
}

async function cancelDocumentaryLaunch() {
  const ticket = fixedLaunchTicket, wait = fixedLaunchWait;
  if (!ticket || !('documentary' in ticket) || !showDocumentaryLaunchCancel.value ||
      cancellingDocumentaryLaunch.value || desktopBlocked.value) return;
  cancellingDocumentaryLaunch.value = true;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  const stillViewing = () => !workspaceDisposed && fixedLaunchTicket === ticket && fixedLaunchWait === wait;
  function show(message: string) {
    if (stillViewing()) updateFixedLaunchFeedback(wait ? 'wait' : 'check',message,false);
  }
  try {
    const status = await api.documentaryArchiveLaunchStatus(ticket.launch_id,controller.signal);
    if (!stillViewing()) return;
    if (status.launch_id !== ticket.launch_id) throw Error('Unexpected documentary launch receipt');
    if (status.state !== 'pending' || !status.operation_id) {
      show(status.state === 'ready' ? '首条讲解已经保存，可核对后打开。' : '暂未发现可取消的生成任务，请核对打开结果。');
      return;
    }
    const result = await api.cancelDocumentaryArchiveLaunch(ticket.launch_id,status.operation_id,controller.signal);
    show(result.accepted ? '已请求取消首条讲解，等待后台确认。' : '原生成任务已结束，请核对打开结果。');
  } catch {
    show('暂时无法确认是否取消。请稍后核对打开结果。');
  } finally {
    clearTimeout(timeout);
    cancellingDocumentaryLaunch.value = false;
  }
}

function validFixedLaunchSnapshot(ticket: ArchiveLaunchTicket, saved?: Snapshot): saved is Snapshot {
  const frame = saved?.war_state?.history_replay;
  const modeMatches = 'documentary' in ticket ? saved?.settings?.product_mode === 'analysis' &&
    saved.settings.execution_backend === 'narrative' && !saved.settings.history_source_only &&
    saved.history_commentary?.cursor === saved.turn_count : saved?.settings?.history_source_only === true;
  return !!saved && saved.session_id === ticket.launch_id.slice(0,12) &&
    modeMatches && saved.adjudication?.battle_choice === ticket.battle &&
    !!frame?.dataset_hash && Number.isSafeInteger(saved.turn_count) && saved.turn_count >= 0 && frame.cursor === saved.turn_count &&
    saved.archive_identity?.dataset_hash === frame.dataset_hash &&
    /^[a-f0-9]{32}$/.test(saved.archive_identity.instance) &&
    (ticket.source_version === null || saved.war_state?.historical_initial?.version === ticket.source_version);
}
async function runFixedLaunch(ticket: ArchiveLaunchTicket, phase: 'open' | 'check') {
  if (!ticket.battle || busy.value || desktopBlocked.value || fixedLaunchWait) return;
  const documentary = 'documentary' in ticket;
  stopAutomaticRestore();
  fixedLaunchTicket = ticket;
  const label = phase === 'open' ? (documentary ? '正在生成并保存首条讲解…' : '正在打开并保存首条史料…') : '正在核对史料打开结果…';
  const wait = {controller:new AbortController(), label,
    timer:setTimeout(stopFixedLaunchWait,phase === 'open' ? (documentary ? 45000 : 12000) : 8000)};
  fixedLaunchWait = wait; busy.value = label; error.value = '';
  updateFixedLaunchFeedback('wait',phase === 'open'
    ? `${documentary ? '正在生成首条讲解。' : '正在打开并保存首条史料。'}停止等待不会撤回已发出的请求。`
    : '正在读取保存状态，不会创建档案。',false);
  void nextTick(() => {
    if (fixedLaunchWait === wait) document.querySelector<HTMLButtonElement>('[data-testid="fixed-launch-stop"]')?.focus();
  });
  try {
    let saved: Snapshot | undefined;
    if (phase === 'open') {
      const recorded = await recordFixedLaunchTicket(ticket);
      if (fixedLaunchWait !== wait) return;
      if (!recorded) {
        finishFixedLaunchWait(wait);
        void releaseFixedLaunchTicket(ticket);
        updateFixedLaunchFeedback('failed','无法保存本次打开的核对记录，未创建档案。可打开已保存战局，或恢复本页存储后再试。');
        return;
      }
      saved = documentary ? await api.openNewDocumentaryArchive(ticket,wait.controller.signal)
        : await api.openNewFixedArchive(ticket,wait.controller.signal);
    } else {
      const status = await (documentary ? api.documentaryArchiveLaunchStatus(ticket.launch_id,wait.controller.signal)
        : api.fixedArchiveLaunchStatus(ticket.launch_id,wait.controller.signal));
      if (fixedLaunchWait !== wait) return;
      if (status?.launch_id !== ticket.launch_id) throw Error('Unexpected archive launch status');
      if (status.state === 'missing' || status.state === 'pending') {
        finishFixedLaunchWait(wait);
        if (status.state === 'missing')
          updateFixedLaunchFeedback('retry','未发现此请求的存档。可用同一请求重试打开原档案。');
        else updateFixedLaunchFeedback('check',documentary ? '后台仍在处理首条讲解。请稍后再核对，不要重复创建。'
          : '后台正在保存首条史料。请稍后再核对，不要重复创建。');
        return;
      }
      if (status.state !== 'ready') throw Error('Invalid archive launch status');
      saved = status.snapshot;
    }
    const snapshot = requireSavedSnapshot(saved,ticket.launch_id.slice(0,12));
    if (!validFixedLaunchSnapshot(ticket,snapshot)) throw Error('Invalid archive launch receipt');
    if (!finishFixedLaunchWait(wait)) return;
    fixedLaunchFeedback.value = null;
    operationOutcome.value = null; progress.value = {}; error.value = '';
    const selectionRecorded = commandSnapshot(snapshot);
    await showWorkspaceAfterRecording((async () => {
      await selectionRecorded;
      await releaseFixedLaunchTicket(ticket);
    })());
    // A fresh launch receipt already carries the committed entry. The idle
    // observer will see peer activity without reopening startup recovery.
    if (!documentary && phase === 'check') recoverRunningOperation(snapshot.session_id);
    void refreshRecentSessions();
  } catch (reason) {
    if (!finishFixedLaunchWait(wait)) return;
    const isCurrentReply = reason instanceof ApiError &&
      (reason.launchId === undefined || reason.launchId === ticket.launch_id);
    if (isCurrentReply && reason.code === 'documentary_launch_cancelled') {
      void releaseFixedLaunchTicket(ticket);
      updateFixedLaunchFeedback('cancelled',reason.message);
    } else if (isCurrentReply && (reason.code === 'fixed_launch_conflict' || reason.code === 'documentary_launch_conflict' ||
        (phase === 'open' && (reason.code === 'fixed_launch_not_saved' || reason.code === 'documentary_launch_not_saved' || reason.status === 422)))) {
      void releaseFixedLaunchTicket(ticket);
      updateFixedLaunchFeedback('failed',reason.message);
    } else {
      const text = phase === 'open' ? unknownFixedLaunch : '暂时无法核对打开结果。请稍后再核对，不会重复创建。';
      updateFixedLaunchFeedback('check',text);
    }
  }
}
function retryFixedLaunch(phase: 'open' | 'check') {
  if (fixedLaunchTicket && fixedLaunchFeedback.value?.kind === (phase === 'open' ? 'retry' : 'check'))
    void runFixedLaunch(fixedLaunchTicket,phase);
}
function dismissMissingFixedLaunch() {
  const ticket = fixedLaunchTicket;
  if (!ticket || fixedLaunchFeedback.value?.kind !== 'retry' || fixedLaunchWait) return;
  void releaseFixedLaunchTicket(ticket); fixedLaunchFeedback.value = null;
  void nextTick(() => document.querySelector<HTMLButtonElement>('[data-testid="launch-start"]:not(:disabled)')?.focus());
}

const launchOutcomeUnknown = '未收到完整的创建结果。请先核对已保存战局，系统不会自动重试。';
let interruptedSessionLaunch = false;
type SessionLaunch = {controller:AbortController; previous:string; created?:string};
let sessionLaunch: SessionLaunch | undefined;
function stopSessionLaunch() {
  const launch = sessionLaunch;
  if (!launch) return false;
  sessionLaunch = undefined;
  launch.controller.abort();
  if (sessionId.value === (launch.created ?? launch.previous)) {
    sessionId.value = launch.previous;
    trackSessionOperation(launch.previous);
    busy.value = '';
  }
  return true;
}

async function init() {
  if (busy.value || desktopBlocked.value || (screen.value === 'workspace' && sourceOnly.value)) return;
  operationOutcome.value = null;
  error.value = "";
  if (!opts.scenario.trim()) { error.value = "请先输入推演场景"; return; }
  const unavailable = executorUnavailable(opts.history_source_only ? 'source' : opts.execution_backend,
    health.value, healthChecking.value);
  if (unavailable) { error.value = unavailable; return; }
  if (!opts.history_source_only && opts.use_agent_tools && opts.agent_mode === 'native' && !health.value?.runtime?.enabled) {
    error.value = '后端未启用原生运行时插件，请重启新版后端或选择兼容JSON模式'; return;
  }
  busy.value = "创建会话…";
  const controller = new AbortController();
  const launch: SessionLaunch = {controller, previous:sessionId.value};
  sessionLaunch = launch;
  const ownsLaunch = () => sessionLaunch === launch && sessionId.value === (launch.created ?? launch.previous);
  const timer = setTimeout(() => {
    if (ownsLaunch() && stopSessionLaunch()) error.value = launchOutcomeUnknown;
  }, 30000);
  try {
    const receipt = await api.createSession({
      scenario: opts.scenario,
      time_step: opts.time_step,
      use_adjudicator: opts.use_adjudicator,
      battle: opts.battle || null,
      use_rag: opts.use_rag,
      use_live_intel: opts.use_live_intel,
      use_agent_tools: opts.use_agent_tools,
      persist_roles: opts.persist_roles,
      agent_mode: opts.agent_mode, simulation_mode: opts.simulation_mode, mission_id: opts.mission_id || null,
      execution_backend: opts.execution_backend,
      synthetic_configuration: opts.synthetic_configuration,
      scenario_draft_id: opts.scenario_draft_id,
      product_mode:opts.product_mode,
      historical_parameters:opts.historical_parameters,
      historical_source_version:opts.historical_source_version,
      history_source_only:opts.history_source_only,
    }, controller.signal);
    if (!ownsLaunch()) return;
    const session_id = receipt?.session_id;
    if (typeof session_id !== 'string' || !/^[a-f0-9]{12}$/.test(session_id)) {
      stopSessionLaunch();
      error.value = launchOutcomeUnknown;
      return;
    }
    launch.created = session_id;
    sessionId.value = session_id;
  } catch (e) {
    if (!ownsLaunch()) return;
    sessionLaunch = undefined;
    busy.value = "";
    error.value = e instanceof ApiError ? String(e) : launchOutcomeUnknown;
    return;
  } finally {
    clearTimeout(timer);
  }
  const created = launch.created;
  const succeeded = await run(opts.simulation_mode==='replay'?'正在读取史料关键节点…':opts.execution_backend==='afsim'?'正在装载AFSIM初态…':'DSH正在初始化战局…',
    async () => requireSavedSnapshot(await api.init(created, controller.signal), created), true, undefined, ownsLaunch);
  if (!ownsLaunch()) return;
  sessionLaunch = undefined;
  if (succeeded) {
    await showWorkspaceAfterRecording(rememberSession(resumeSelectionFor(sessionId.value, snap.value?.archive_identity)));
  } else {
    if (busy.value === "创建会话…") busy.value = "";
    sessionId.value = launch.previous;
  }
}

async function keepAdvanceKeyboardFocus(button: HTMLButtonElement, advance: () => Promise<void>,
  nextControl: () => HTMLButtonElement | null) {
  let moved = false;
  const onFocus = (event: FocusEvent) => { if (event.target !== button) moved = true; };
  const onPointer = () => { moved = true; };
  document.addEventListener('focusin',onFocus,true);
  document.addEventListener('pointerdown',onPointer,true);
  try {
    await advance();
    await nextTick();
    if (moved || screen.value !== 'workspace' ||
        (document.activeElement !== document.body && document.activeElement !== button)) return;
    const target = nextControl();
    if (target?.isConnected && !target.disabled && target.getClientRects().length)
      target.focus({preventScroll:true});
  } finally {
    document.removeEventListener('focusin',onFocus,true);
    document.removeEventListener('pointerdown',onPointer,true);
  }
}

function advanceFromKeyboard(attempt: ArchiveAdvance, button: HTMLButtonElement) {
  return keepAdvanceKeyboardFocus(button, () => advanceFixedArchive(attempt), () => {
    if (!isCurrentArchiveAdvance(attempt)) return null;
    if (!button.disabled) return button;
    if (waitingArchiveReceipt.value)
      return document.querySelector<HTMLButtonElement>('[data-testid="archive-receipt-stop"]');
    if (archiveReceiptCheck.value)
      return document.querySelector<HTMLButtonElement>('[data-testid="archive-receipt-check"]');
    return fixedReaderFinished.value ? document.querySelector<HTMLButtonElement>('[data-testid="top-controls"]') : null;
  });
}

async function advanceDocumentaryArchive(base: Snapshot, label: string) {
  const attempt = documentaryArchiveAdvance(base);
  if (!attempt) return;
  const request = new AbortController();
  const active = {base,label,controller:request,id:documentaryRequestId()};
  let pending: ActiveArchiveReceipt | undefined;
  archiveAdvanceRequest = request;
  documentaryAdvanceRequest = active;
  const ownsView = () => archiveAdvanceRequest === request && !request.signal.aborted && isCurrentArchiveAdvance(attempt);
  try {
    if (await run(label, async () => {
      const response = await api.nextHistory(attempt.sid,attempt.turn,request.signal,base.archive_identity,active.id);
      const saved = requireSavedSnapshot(response,attempt.sid);
      if (!matchesArchiveAdvanceContent(attempt,saved,base) || saved.turn_count !== attempt.turn + 1 ||
          saved.turn_count < (snap.value?.turn_count ?? 0) || !hasSavedCommentary(saved,attempt.datasetHash))
        throw new InvalidSavedSnapshot();
      return saved;
    }, true, reason => recoverDocumentaryAdvance(base,reason,receipt => { pending = receipt; }), ownsView))
      turnInstruction.value = '';
  } finally {
    if (documentaryAdvanceRequest === active) documentaryAdvanceRequest = undefined;
    // Retirement or disconnection may abandon the request without running
    // the workspace's normal completion callback. Do not clear newer work.
    if (archiveAdvanceRequest === request) {
      archiveAdvanceRequest = undefined;
      if (busy.value === label) busy.value = '';
    }
  }
  if (pending && isCurrentArchiveAdvance(attempt)) recoverRunningOperation(attempt.sid,pending);
}

const next = async (event?: MouseEvent) => {
  if (!commandCenterReady.value && !busy.value && !desktopBlocked.value) {
    error.value = '战棋指挥面板尚未载入，请稍候再推进；本轮未执行。';
    return;
  }
  if (advanceDisabled.value) return;
  const archive = currentFixedArchiveAdvance(sessionId.value);
  if (archive) {
    const button = event?.currentTarget;
    if (event?.detail === 0 && button instanceof HTMLButtonElement && document.activeElement === button)
      await advanceFromKeyboard(archive,button);
    else await advanceFixedArchive(archive);
    return;
  }
  const label = strictReplay.value
    ? opts.execution_backend==='afsim' ? 'AFSIM正在重现下一史料事件…' : 'DSH正在讲解下一史料事件…'
    : `正在推演未来 ${snap.value?.time_step ?? ""} 的战况…`;
  const documentary = documentaryReader.value;
  const advance = async () => {
    if (documentary) { await advanceDocumentaryArchive(documentary,label); return; }
    if (await run(label, async () => {
      if (!strictReplay.value) return commandCenter.value!.next(turnInstruction.value);
      return api.nextHistory(sessionId.value, snap.value!.turn_count);
    }, true, sourceOnly.value ? recoverArchiveCursor : undefined)) turnInstruction.value = "";
  };
  const button = event?.currentTarget;
  if (documentary && event?.detail === 0 && button instanceof HTMLButtonElement && document.activeElement === button) {
    await keepAdvanceKeyboardFocus(button, advance, () => {
      const current = documentaryReader.value;
      if (workspaceDisposed || desktopBlocked.value || sessionId.value !== documentary.session_id ||
          !current || current.war_state?.history_replay?.dataset_hash !== documentary.war_state?.history_replay?.dataset_hash ||
          (documentary.archive_identity && !matchesArchive(documentary.archive_identity, current.archive_identity)))
        return null;
      if (!button.disabled) return button;
      if (waitingArchiveReceipt.value) return document.querySelector<HTMLButtonElement>('[data-testid="archive-receipt-stop"]');
      if (archiveReceiptCheck.value) return document.querySelector<HTMLButtonElement>('[data-testid="archive-receipt-check"]');
      return documentaryReaderFinished.value ? document.querySelector<HTMLButtonElement>('[data-testid="top-controls"]') : null;
    });
  } else await advance();
};
function ownsDocumentaryView(base: Snapshot) {
  const current = documentaryReader.value;
  return !workspaceDisposed && sessionId.value === base.session_id && !!current &&
    current.turn_count === base.turn_count &&
    current.war_state?.history_replay?.dataset_hash === base.war_state?.history_replay?.dataset_hash &&
    (!base.archive_identity || matchesArchive(base.archive_identity, current.archive_identity));
}

function documentaryAnnotationSnapshot(base: Snapshot, payload: unknown) {
  const result = requireSavedSnapshot(payload,base.session_id);
  const attempt = documentaryArchiveAdvance(base);
  if (!attempt || !matchesArchiveAdvance(attempt,result) || result.turn_count !== base.turn_count ||
      !result.chat_messages.every(item => item && typeof item.role === 'string' && typeof item.content === 'string') ||
      !result.notices.every(item => item && typeof item.level === 'string' && typeof item.message === 'string') ||
      (result.review.text != null && typeof result.review.text !== 'string') ||
      (result.review.reasoning != null && typeof result.review.reasoning !== 'string')) throw new InvalidSavedSnapshot();
  return result;
}

function annotationSourceMatches(base: Snapshot, source?: {dataset_hash:string;cursor:number}) {
  return source === undefined || source?.dataset_hash === base.war_state?.history_replay?.dataset_hash &&
    source?.cursor === base.turn_count;
}

type DocumentaryAnnotationAttempt = {controller:AbortController;label:string;base:Snapshot;phase:'chat'|'review';requestId?:string};
let documentaryAnnotationRequest: DocumentaryAnnotationAttempt | undefined;
type DocumentaryAdvanceAttempt = {controller:AbortController;label:string;base:Snapshot;id:string};
let documentaryAdvanceRequest: DocumentaryAdvanceAttempt | undefined;
function localDocumentaryAdvance() {
  const request = documentaryAdvanceRequest;
  return request && archiveAdvanceRequest === request.controller && !request.controller.signal.aborted &&
    request.label === busy.value && ownsDocumentaryView(request.base) ? request : undefined;
}
function matchesDocumentaryAdvanceProgress(request: DocumentaryAdvanceAttempt, reading: RuntimeProgress) {
  return reading.label === '史料事件重现' && reading.archive_advance_request_id === request.id;
}
function canCancelUsingLastDocumentaryProgress() {
  const target = activeSessionOperation.value;
  if (!progressDisconnected.value || !target || !/^[a-f0-9]{32}$/.test(target.id) ||
      progress.value.operation_id !== target.id) return false;
  const advance = localDocumentaryAdvance();
  if (advance) return target.sid === advance.base.session_id && matchesDocumentaryAdvanceProgress(advance,progress.value);
  const request = documentaryAnnotationRequest;
  if (!request || request.controller.signal.aborted || request.label !== busy.value || !ownsDocumentaryView(request.base)) return false;
  // Status and cancellation use separate endpoints. Only try the last
  // identified local annotation; the backend still requires its exact ID.
  return target.sid === request.base.session_id && progress.value.label === (request.phase === 'chat' ? '璇玑问答' : '战略复盘');
}
const documentaryRetryActive = computed(() => !!busy.value && !!(documentaryAnnotationRequest || localDocumentaryAdvance()) &&
  !progressDisconnected.value && ['retry_wait','retrying'].includes(progress.value.runtime_state ?? ''));
const documentaryStatusUnavailable = computed(() => !!busy.value && !!(documentaryAnnotationRequest || localDocumentaryAdvance()) &&
  progressDisconnected.value);
const documentaryQuestionInput = ref<HTMLInputElement>();
let documentaryCancelFocus: {base:Snapshot; button:HTMLButtonElement; panel:AnalysisTab; advance:boolean} | undefined;

watch(busy, async value => {
  if (value || !documentaryCancelFocus) return;
  const {base,button,panel,advance} = documentaryCancelFocus;
  documentaryCancelFocus = undefined;
  await nextTick();
  const active = document.activeElement;
  if (busy.value || operationOutcome.value !== 'cancelled' || !ownsDocumentaryView(base) || tab.value !== panel ||
      (active !== button && active !== document.body)) return;
  if (advance) {
    document.querySelector<HTMLButtonElement>('.workspace-command-bar .advance-button:not(:disabled)')?.focus({preventScroll:true});
    return;
  }
  const input = panel === 'chat' ? documentaryQuestionInput.value : undefined;
  if (input?.getClientRects().length && !input.disabled) input.focus({preventScroll:true});
  else if (panel === 'chat' || panel === 'review') document.getElementById('analysis-tab-' + panel)?.focus();
  else document.querySelector<HTMLButtonElement>('[data-testid="top-controls"]')?.focus();
});

function cancelWorkspaceOperation(event: MouseEvent) {
  const base = documentaryReader.value, button = event.currentTarget;
  if (base && (documentaryRetryActive.value || canCancelUsingLastDocumentaryProgress()) && !cancelDisabled.value &&
      button instanceof HTMLButtonElement && document.activeElement === button)
    documentaryCancelFocus = {base,button,panel:tab.value,advance:!!localDocumentaryAdvance()};
  void cancel();
}

function stopDocumentaryAnnotation() {
  const active = documentaryAnnotationRequest;
  if (!active) return;
  documentaryAnnotationRequest = undefined;
  active.controller.abort();
  if (busy.value === active.label) { busy.value = ''; trackSessionOperation(sessionId.value); }
}

async function runDocumentaryAnnotation(phase: 'chat'|'review', label: string, base: Snapshot,
  request: (signal: AbortSignal, bindRequest: (id: string) => void) => Promise<Snapshot>) {
  if (desktopBlocked.value || !ownsDocumentaryView(base)) return false;
  const active: DocumentaryAnnotationAttempt = {controller:new AbortController(),label,base,phase};
  documentaryAnnotationRequest = active;
  const signal = active.controller.signal;
  const ownsRequest = () => documentaryAnnotationRequest === active && !signal.aborted && !desktopBlocked.value &&
    ownsDocumentaryView(base);
  try {
    // A successful old response can be valid for the same entry but older
    // than the snapshot recovered after a disconnect.
    return await run(label, () => request(signal, id => { active.requestId = id; }), true, async reason => {
      if (!(reason instanceof ApiError)) return false;
      if (reason.code === 'documentary_annotation_busy') documentaryAnnotationRefusal = documentaryArchiveAdvance(base);
      return reason.code === 'archive_identity_changed' && retireFixedReader(base.session_id, 'replaced');
    }, ownsRequest);
  } finally {
    if (documentaryAnnotationRequest === active) stopDocumentaryAnnotation();
  }
}

// An unanswered receipt belongs to its own question and archive entry, not to the latest draft.
const pendingDocumentaryQuestions = new Map<string, string>();
const pendingDocumentaryReviews = new Map<string, string>();

function documentaryRequestId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');
}

async function documentaryRetryDigest(value: string) {
  if (!crypto.subtle) return null;
  try {
    const bytes = new TextEncoder().encode(value);
    const digest = await crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
  } catch { return null; }
}

async function documentaryQuestionRetryKey(base: Snapshot, text: string) {
  const fingerprint = base.archive_identity ? await documentaryRetryDigest(text) : null;
  // Do not persist the body of either the question or its answer.
  return fingerprint ? 'gentactix-documentary-question:' +
    JSON.stringify([resumeBackendAddress, documentaryQuestionBinding(base), fingerprint]) : null;
}

type DocumentaryRetryTicket = {key: string | null; storageDigest: string | null; desktopKey: string | null; id: string};

async function prepareDocumentaryRetry(base: Snapshot, pending: Map<string, string>, binding: string,
  key: string | null): Promise<DocumentaryRetryTicket> {
  const storageDigest = key ? await documentaryRetryDigest(key) : null;
  const desktopKey = window.gentactix?.readPendingDocumentaryAnnotation ? storageDigest : null;
  let id = pending.get(binding) ?? readDocumentaryRetryId(resumeBackendAddress,key,storageDigest);
  if (!id && desktopKey) {
    try {
      const saved = await window.gentactix?.readPendingDocumentaryAnnotation?.(desktopKey);
      if (saved && /^[a-f0-9]{32}$/.test(saved)) id = saved;
    } catch { /* The tab-local retry path remains available. */ }
  }
  if (!ownsDocumentaryView(base)) throw new Error('已切换史料，未提交原请求。');
  id ??= documentaryRequestId();
  const browserRecorded = storeDocumentaryRetryId(resumeBackendAddress,key,storageDigest,id);
  let desktopRecorded = false;
  if (desktopKey) {
    try { desktopRecorded = await window.gentactix?.writePendingDocumentaryAnnotation?.(desktopKey,id) === true; }
    catch { /* The tab-local retry path remains available. */ }
  }
  if (!ownsDocumentaryView(base)) throw new Error('已切换史料，未提交原请求。');
  if (key && !browserRecorded && !desktopRecorded)
    throw new Error('无法保存本次史料操作的核对记录，未提交模型请求。可查看已有结果，或恢复本页存储后再试。');
  pending.set(binding, id);
  return {key, storageDigest, desktopKey, id};
}

async function finishDocumentaryRetry(pending: Map<string, string>, binding: string, ticket: DocumentaryRetryTicket) {
  if (pending.get(binding) !== ticket.id) return;
  pending.delete(binding);
  clearDocumentaryRetryId(resumeBackendAddress,ticket.key,ticket.storageDigest,ticket.id);
  if (ticket.desktopKey) {
    try { await window.gentactix?.clearPendingDocumentaryAnnotation?.(ticket.desktopKey, ticket.id); }
    catch { /* A stale desktop token is safe to confirm again. */ }
  }
}

function annotationReceiptUnconfirmed(reason: unknown, failurePrefix: string) {
  return reason instanceof InvalidSavedSnapshot || reason instanceof TypeError || reason instanceof SyntaxError ||
    (reason instanceof ApiError && [408, 500, 502, 503, 504].includes(reason.status) && !reason.message.startsWith(failurePrefix));
}

async function readDocumentaryAnnotationReceipt(base: Snapshot, signal: AbortSignal) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), ARCHIVAL_READ_TIMEOUT);
  const stop = () => controller.abort();
  signal.addEventListener('abort',stop,{once:true});
  try {
    signal.throwIfAborted();
    const response = await api.openImportedSession(base.session_id, base.archive_identity ?? undefined, controller.signal);
    signal.throwIfAborted();
    return documentaryAnnotationSnapshot(base,response);
  } catch (reason) {
    if (reason instanceof ApiError && reason.code === 'archive_identity_changed') throw reason;
  } finally { clearTimeout(timeout); signal.removeEventListener('abort',stop); }
}

async function sendDocumentaryQuestion(base: Snapshot, text: string) {
  const binding = JSON.stringify([...documentaryQuestionBinding(base), text]);
  let ticket: DocumentaryRetryTicket | undefined;
  let restored = false;
  let trimmed = false;
  const sent = await runDocumentaryAnnotation('chat', '史料问答正在核对公开来源…', base, async (signal,bindRequest) => {
    const key = await documentaryQuestionRetryKey(base, text);
    signal.throwIfAborted();
    ticket = await prepareDocumentaryRetry(base, pendingDocumentaryQuestions, binding, key);
    signal.throwIfAborted();
    const requestId = ticket.id;
    const isSavedQuestion = (saved: Snapshot | undefined): saved is Snapshot => {
      if (!saved) return false;
      const messages = saved.chat_messages;
      const found = messages.findIndex(item => item.role === 'user' && item.question_request_id === requestId &&
        item.question_cursor === base.turn_count && item.content === text);
      const answer = found >= 0 ? messages[found + 1] : undefined;
      return answer?.role === 'assistant' && !!answer.content.trim() && annotationSourceMatches(base,answer.archive_context);
    };
    if (isSavedQuestion(base)) {
      const saved = await readDocumentaryAnnotationReceipt(base,signal);
      signal.throwIfAborted();
      if (isSavedQuestion(saved)) {
        restored = true;
        return saved;
      }
      if (!ownsDocumentaryView(base)) throw new Error('已切换史料，未重发原问题。');
    }
    try {
      bindRequest(requestId);
      const response = await api.chat(base.session_id, text, {turn:base.turn_count, archive:base.archive_identity}, requestId,signal);
      const saved = documentaryAnnotationSnapshot(base,response);
      trimmed = saved.documentary_question_receipt?.status === 'trimmed' &&
        saved.documentary_question_receipt.request_id === requestId;
      if (!trimmed && !isSavedQuestion(saved)) throw new InvalidSavedSnapshot();
      return saved;
    } catch (reason) {
      if (signal.aborted || !annotationReceiptUnconfirmed(reason, '璇玑问答失败：') || !ownsDocumentaryView(base)) throw reason;
      const saved = await readDocumentaryAnnotationReceipt(base,signal);
      if (isSavedQuestion(saved)) {
        restored = true;
        return saved;
      }
      throw new DocumentaryAnnotationReceiptUnconfirmed('未收到问答回执，保存结果尚未确认。重连后可重新打开档案查看，或用原问题重试。');
    }
  });
  if (sent && ticket) await finishDocumentaryRetry(pendingDocumentaryQuestions, binding, ticket);
  if (sent && ownsDocumentaryView(base)) {
    if (trimmed) notices.value = [{level:'warning', message:'这条问答此前已保存，已超出最近 20 组对话的保留范围。本次没有重新生成。'}];
    else if (restored) notices.value = [{level:'warning', message:'未收到问答回执，已从存档恢复本次回答。'}];
  }
  return sent;
}

async function sendDocumentaryReview(base: Snapshot) {
  const binding = JSON.stringify(documentaryQuestionBinding(base));
  // Keep only the request identifier across a same-tab reload, scoped to the
  // local archive registration and entry. The saved review stays in the archive.
  const storageKey = base.archive_identity
    ? 'gentactix-documentary-review:' + JSON.stringify([resumeBackendAddress, binding]) : null;
  let ticket: DocumentaryRetryTicket | undefined;
  let restored = false, superseded = false;
  const sent = await runDocumentaryAnnotation('review', '正在整理当前史料…', base, async (signal,bindRequest) => {
    ticket = await prepareDocumentaryRetry(base, pendingDocumentaryReviews, binding, storageKey);
    signal.throwIfAborted();
    const requestId = ticket.id;
    const isSavedReview = (saved: Snapshot | undefined): saved is Snapshot =>
      saved?.review.request_id === requestId && saved.review.request_cursor === base.turn_count &&
      !!saved.review.text?.trim() && annotationSourceMatches(base,saved.review.archive_context);
    if (isSavedReview(base)) {
      const saved = await readDocumentaryAnnotationReceipt(base,signal);
      signal.throwIfAborted();
      if (isSavedReview(saved)) {
        restored = true;
        return saved;
      }
      if (!ownsDocumentaryView(base)) throw new Error('已切换史料，未重发原复盘。');
    }
    try {
      bindRequest(requestId);
      const response = await api.review(base.session_id, {turn:base.turn_count, archive:base.archive_identity}, requestId,signal);
      const saved = documentaryAnnotationSnapshot(base,response);
      superseded = saved.documentary_review_receipt?.status === 'superseded' &&
        saved.documentary_review_receipt.request_id === requestId;
      if (!superseded && !isSavedReview(saved)) throw new InvalidSavedSnapshot();
      return saved;
    } catch (reason) {
      if (signal.aborted || !annotationReceiptUnconfirmed(reason, '总参谋长复盘失败：') || !ownsDocumentaryView(base)) throw reason;
      const saved = await readDocumentaryAnnotationReceipt(base,signal);
      if (isSavedReview(saved)) {
        restored = true;
        return saved;
      }
      throw new DocumentaryAnnotationReceiptUnconfirmed('未收到复盘回执，保存结果尚未确认。可重新打开档案查看，或重试核对本次复盘。');
    }
  });
  if (sent && ticket) await finishDocumentaryRetry(pendingDocumentaryReviews, binding, ticket);
  if (sent && ownsDocumentaryView(base)) {
    if (superseded) notices.value = [{level:'warning',message:'这次复盘此前已保存。当前显示较新的复盘，本次没有重新生成。'}];
    else if (restored) notices.value = [{level:'warning',message:'未收到复盘回执，已从存档恢复本次复盘。'}];
  }
  return sent;
}

function review() {
  if (sourceOnly.value || busy.value || desktopBlocked.value) return;
  const doc = documentaryReader.value;
  if (doc) return sendDocumentaryReview(doc);
  return run("参谋长正在深度复盘…", () => api.review(sessionId.value));
}

async function cancel() {
  const target = activeSessionOperation.value;
  if (cancelDisabled.value || !target) return;
  const documentaryAdvance = localDocumentaryAdvance();
  cancelPending.value = true;
  documentaryCancelReceiptPending.value = false;
  try {
    const response = await api.cancel(target.sid, target.id);
    if (activeSessionOperation.value !== target || sessionId.value !== target.sid) return;
    notices.value = [{level:'info',message:response.note}];
    if (response.accepted === false) trackSessionOperation(target.sid);
  } catch (e) {
    if (activeSessionOperation.value !== target || sessionId.value !== target.sid) return;
    cancelPending.value = false;
    if (documentaryAdvance && (e instanceof TypeError || e instanceof SyntaxError ||
        (e instanceof ApiError && [502,503,504].includes(e.status)))) {
      // This only describes the cancel response, not the advance. The next
      // terminal reply clears the pending indicator with the operation ID.
      documentaryCancelReceiptPending.value = true;
    } else error.value = String(e);
  }
}

function sendChatOnEnter(event: KeyboardEvent) {
  // The keyup used to fire after compositionend, when the Enter that
  // confirmed an IME candidate no longer had the composing flag.
  if (event.defaultPrevented || event.isComposing || event.keyCode === 229 || event.repeat) return;
  event.preventDefault();
  void sendChat();
}

async function sendChat() {
  const q = chatInput.value.trim();
  if (!q || !sessionId.value || busy.value || desktopBlocked.value) return;
  chatInput.value = "";
  const doc = documentaryReader.value;
  const previousMessages = snap.value?.chat_messages.slice() ?? [];
  if (snap.value) snap.value.chat_messages.push({ role: "user", content: q });
  const sent = doc ? await sendDocumentaryQuestion(doc, q)
    : await run("璇玑思考中…", () => api.chat(sessionId.value, q));
  if (!sent && (!doc || snap.value === doc)) {
    if (snap.value) snap.value.chat_messages = previousMessages;
  }
  if (!sent && (!doc || ownsDocumentaryView(doc)) && !chatInput.value) chatInput.value = q;
}

const exporting = ref(false);
const exportVerifying = ref(false);
const exportReceivedMiB = ref(0);
const exportFeedback = ref<{text:string; failed:boolean} | null>(null);
const archiveExportNotice = ref('');
type ExportRequest = { controller: AbortController; watchdog?: ReturnType<typeof setTimeout>; timedOut: boolean };
let exportRequest: ExportRequest | undefined;
function finishArchiveExport(request: ExportRequest) {
  clearTimeout(request.watchdog);
  if (exportRequest !== request) return;
  exportRequest = undefined;
  exporting.value = false;
  exportVerifying.value = false;
  exportReceivedMiB.value = 0;
}
function stopArchiveExport(userCancelled = false) {
  const request = exportRequest;
  if (!request) return;
  const restoreFocus = userCancelled && document.activeElement?.matches('[data-testid="archive-export-cancel"]');
  finishArchiveExport(request);
  request.controller.abort();
  if (userCancelled) exportFeedback.value = {text:'已取消导出，未保存下载文件。', failed:false};
  if (restoreFocus) void nextTick(() => document.querySelector<HTMLButtonElement>('[data-testid="top-controls"]')?.focus());
}
watch(sessionId, () => { stopArchiveExport(); archiveExportNotice.value = ''; exportFeedback.value = null; });
async function exportJson(compact = true) {
  const sid = sessionId.value;
  if (!sid || exportRequest || desktopBlocked.value) return;
  const fixedArchive = sourceOnly.value;
  const protectedReader = fixedArchive || !!documentaryReader.value?.archive_identity;
  const datasetHash = protectedReader ? snap.value?.war_state?.history_replay?.dataset_hash : undefined;
  const instance = protectedReader ? snap.value?.archive_identity?.instance : undefined;
  const archive = datasetHash ? {instance, datasetHash} : undefined;
  const request: ExportRequest = {controller:new AbortController(), timedOut:false};
  exportRequest = request;
  archiveExportNotice.value = '';
  exportFeedback.value = null;
  exporting.value = true;
  const onBytes = (bytes: number) => {
    if (exportRequest !== request || request.controller.signal.aborted) return;
    clearTimeout(request.watchdog);
    request.watchdog = setTimeout(() => {
      request.timedOut = true;
      request.controller.abort();
    }, SESSION_EXPORT_IDLE_MS);
    exportReceivedMiB.value = Math.floor(bytes / (1024 * 1024));
  };
  const stillOpen = () => exportRequest === request && sessionId.value === sid &&
    (!protectedReader || ((sourceOnly.value || !!documentaryReader.value) && snap.value?.war_state?.history_replay?.dataset_hash === datasetHash &&
      snap.value?.archive_identity?.instance === instance));
  const onBodyComplete = () => {
    // The response body is complete. Reading and hashing the Blob can take
    // time locally, but it cannot be a stalled download after this point.
    clearTimeout(request.watchdog);
    request.watchdog = undefined;
    if (stillOpen()) exportVerifying.value = true;
  };
  onBytes(0);
  try {
    const file = await api.exportFile(sid, compact, request.controller.signal, onBytes, archive, onBodyComplete);
    if (!stillOpen()) return;
    request.controller.signal.throwIfAborted();
    if (fixedArchive) archiveExportNotice.value = archiveExportLimitNotice(file.blob.size, compact);
    const url = URL.createObjectURL(file.blob);
    const link = document.createElement('a');
    link.href = url; link.download = file.filename;
    try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(url), 1000); }
  } catch (e) {
    if (stillOpen()) {
      if (protectedReader && !request.controller.signal.aborted &&
        (retireMissingReader(sid, e) ||
         (e instanceof ApiError && e.status === 409 && e.code === 'archive_identity_changed' &&
          retireFixedReader(sid, 'replaced')))) return;
      const text = request.timedOut ? '导出超过 60 秒未收到数据，请重试。'
        : `导出失败：${e instanceof Error ? e.message : String(e)}`;
      exportFeedback.value = {text, failed:true};
    }
  } finally { finishArchiveExport(request); }
}

const hasState = () => !!snap.value?.war_state;

// ---- 地图下方「数据实况」：与 app.py 的 caption 同一口径 ----
const engStats = computed(() => snap.value?.war_state ? summarizeEngagements(snap.value.war_state) : null);
const engCaption = computed(() => {
  const e = engStats.value;
  if (!e) return "";
  if (snap.value?.settings?.execution_backend === 'afsim' && !selftest.value) {
    const tasks = snap.value.war_state?.air_operations?.missions ?? [];
    if (snap.value.afsim?.phase === 'initial_state_validation') return 'AFSIM初态已载入，战局尚未推进；暂无本轮交战与航空事件。';
    return `本轮AFSIM记录：地面交战 ${e.valid} 处；航空任务 ${tasks.length} 项（打击 ${tasks.filter(t => t.outcome === 'strike').length}，中止 ${tasks.filter(t => t.outcome === 'aborted').length}）。航空任务独立显示航路与战果，不计入地面射界扇区。`;
  }
  if (e.total === 0) {
    return `⚔️ 本回合交战：0 处 —— AI 未输出 engagements（双方尚未接触），所以地图上没有扇区可画，` +
      `不是渲染失效。可展开侧栏「🔧 渲染自检」一键验证（当前渲染器 ${RENDERER_VERSION}）。`;
  }
  const parts = [`定向扇区 ${e.sector} 处`];
  if (e.ring) parts.push(`降级空心环 ${e.ring} 处（AI 未给攻击方位）`);
  let note = "";
  if (e.skipped) {
    const unique = [...new Set(e.reasons)].join("、");
    note = ` · ⚠️ 另有 ${e.skipped} 处被丢弃：${unique}`;
  }
  return `⚔️ 本回合交战：${e.valid} 处（${parts.join("；")}）${note}`;
});

const ragLast = computed(() => snap.value?.rag.last ?? null);
const ragMapCaption = computed(() => {
  const m = ragLast.value;
  if (!m?.enabled) return "";
  if (m.injected) {
    const first = m.hits[0];
    return `📚 本回合注入史料 ${m.injected} 段 · 主要来源：${first?.doc_title ?? ""}·${first?.section ?? ""}`;
  }
  return `📚 本回合无史料注入：${m.note} —— 数字与时间线不可追溯，仅作推演参考。`;
});

// ---- 裁决实况（旧版地图下方的汇总 caption + 越界警告，一眼可扫） ----
const adjLast = computed(() => snap.value?.adjudication.last ?? null);
const violations = computed(() => snap.value?.adjudication.violations ?? []);
const adjCaption = computed(() => {
  const a = adjLast.value;
  if (!a) return "";
  const s = a.summary;
  return `⚖️ 裁决 ${a.version} · 指纹 ${a.fingerprint}：单位 ${s.units} · 本回合可接触 ${s.can_contact} · ` +
    `粮道被断 ${s.supply_cut} · 被围 ${s.encircled}（半包围 ${s.partial}）· 退路已断 ${s.retreat_cut} · ` +
    `士气崩溃 ${s.morale_broken} / 动摇 ${s.morale_shaken}`;
});

// ---- 守恒面板：名单回填 / 歼灭 / 可疑 / 数值异常（app.py 同款文案） ----
const roster = computed(() => snap.value?.integrity.roster ?? null);
const numericFlags = computed(() => snap.value?.integrity.numeric_flags ?? []);
function flagLine(f: NumericFlag): string {
  if (f.kind === "hp_gain") return `${f.name} hp ${f.prev} → ${f.new}（+${f.delta}）`;
  if (f.kind === "hp_zero_alive") return `${f.name} hp 已归零但仍在编制里（地图会留一个满编军标）`;
  return `${f.name} hp 为负（${f.new}）`;
}
</script>

<template>
  <div class="desktop-root" :class="{ 'workspace-mode': screen === 'workspace', 'operation-running': !!busy, 'has-desktop-titlebar': desktopTitlebarVisible }">
  <DesktopTitleBar v-if="desktopTitlebarVisible" />
  <section v-if="desktopBlocked" class="desktop-backend-recovery" role="status" data-testid="desktop-backend-recovery">
    <div><strong>{{desktopMessage}}</strong>
      <p v-if="desktopBackend?.reason === 'occupied'">关闭占用 {{ resumeBackendAddress }} 的服务后再重试。原存档未改动。</p>
      <p v-else-if="hasState()">保留上次读取的画面，不会自动重做未确认的操作。</p>
      <p v-else>连接后可重新读取已保存的存档，不会自动重做未确认的操作。</p>
    </div>
    <button v-if="desktopBackend?.canRestart || desktopSyncFailed" ref="desktopRetryButton" type="button" @click="retryDesktopBackend">
      {{desktopSyncFailed ? '重试读取存档' : '重启本机后端'}}
    </button>
  </section>
  <LaunchScreen v-if="screen === 'launch'" ref="launcher" :inert="desktopBlocked" :battles="battles" :catalog-state="catalogState" :health="health" :health-checking="healthChecking" :busy="busy" :error="error" :archive-unavailable="archiveUnavailable" :can-resume="hasState()" :can-cancel-session="canCancelSession" :recent-sessions="recentSessions" :startup-restore-errors="startupRestoreErrors" :startup-restore-reasons="startupRestoreReasons" :session-list-loading="sessionListLoading" :session-list-unavailable="sessionListUnavailable" :opening-saved="openingSaved" :manual-open-feedback="manualOpenFeedback"
    :fixed-launch-feedback="fixedLaunchFeedback" :fixed-launch-offline="desktopBlocked" :show-documentary-launch-cancel="showDocumentaryLaunchCancel" :cancelling-documentary-launch="cancellingDocumentaryLaunch"
    @stop-fixed-launch="stopFixedLaunchWait" @check-fixed-launch="retryFixedLaunch('check')" @retry-fixed-launch="retryFixedLaunch('open')" @dismiss-fixed-launch="dismissMissingFixedLaunch" @cancel-documentary-launch="cancelDocumentaryLaunch"
    :session-storage-unavailable="sessionStorageUnavailable" :resume-selection-unreadable="resumeSelectionUnreadable" :checkpoint-issues="checkpointIssues" :pending-fixed-deletes="pendingFixedDeleteRows" :remaining-session-restores="remainingSessionRestores"
    @engage="takeLaunchControl" @settings="openSettings" @import="openImport" @resume="returnToWorkspace" @start="startScenario" @reconnect="refreshBackend()" @refresh-health="refreshHealth" @refresh-catalog="refreshBattleCatalog" @refresh-sessions="refreshRecentSessionsFromList" @resume-session="resumeSession" @cancel-manual-open="cancelManualOpen" @delete-session="requestDelete" @cancel="cancel" @busy="setChildBusy" />
  <template v-else>
  <header class="workspace-command-bar" :class="{'fixed-reader-command-bar':sourceOnly,'documentary-retry-command-bar':documentaryRetryActive || documentaryStatusUnavailable}">
    <div class="product-mark"><img :src="productIconUrl" alt=""><strong>GenTactix <span>DSH</span></strong><span class="layout-version">地图工作台 · {{ appVersion }}</span></div>
    <div ref="workspaceClock" class="workspace-clock" v-if="hasState()" :title="workspaceDateTitle"
      :role="archivalFocusEnabled ? 'group' : undefined" :tabindex="archivalFocusEnabled ? -1 : undefined"
      :aria-label="archivalFocusEnabled ? `史料工作台 · 史料事件 ${snap!.turn_count + 1}${workspaceDateTitle ? ` · ${workspaceDateTitle}` : ''}` : undefined">
      <b>{{ strictReplay ? '史料事件 ' + (snap!.turn_count + 1) : 'T+' + snap!.turn_count }}</b>
      <span data-testid="workspace-saved-date" :title="workspaceDateTitle">{{ archiveSavedDate ? `${archiveSavedDate.shortLabel} · ${archiveSavedDate.value}` : snap?.war_state?.current_time }}</span>
    </div>
    <div class="workspace-quick-actions"><span id="workspace-operation-status"></span><span v-if="!busy || fixedReaderFinished" class="workspace-mode-label" data-testid="execution-kind">{{ executionLabel }}{{ turnComplete ? (strictReplay ? ' · 史料帧已读完' : ' · 局部目标：' + (snap?.war_state?.mission?.winner === 'red' ? '红方胜' : snap?.war_state?.mission?.winner === 'blue' ? '蓝方胜' : '目标未达成')) : '' }}</span><button v-if="showOperationCancel" @click="cancelWorkspaceOperation" :disabled="cancelDisabled" :title="documentaryRetryActive ? '取消本次生成和后续自动重试' : undefined">{{ cancelPending ? '取消中' : documentaryRetryActive ? '停止重试' : '取消' }}</button><button class="advance-button" @click="next" :disabled="advanceDisabled" :aria-label="fixedReaderFinished ? '固定史料已读完' : documentaryReaderFinished ? '史料讲解已读完' : strictReplay ? '推进下一史料事件' : '推进一轮'">{{ fixedReaderFinished || documentaryReaderFinished ? '已读完' : busy ? '处理中' : strictReplay ? (turnComplete ? '已读完' : '下一事件') : '推进一轮' }} <span aria-hidden="true">→</span></button></div>
    <p v-if="hasState()&&!strictReplay&&!commandCenterReady" class="muted" data-testid="command-center-loading">正在载入战棋指挥面板，载入完成后才能推进本轮；当前没有提交任何命令。</p>
  </header>
  <div v-if="turnComplete&&snap?.war_state?.mission" class="phase-outcome" data-testid="phase-outcome" role="status"><span><strong>本阶段已结算</strong> · {{snap.war_state.mission.reason}}。{{snap.war_state.mission.reason==='截止回合目标未达成'?'当前存档采用限时规则；到期后停止推进。':'继续推演按钮已停用，原战局与决策记录已保留。'}}</span><button @click="workbench?.openStatus()">查看目标与结算</button></div>
  <div v-if="(sourceOnly || documentaryReader) && snap?.archive_progress?.directory_sync_unconfirmed" class="phase-outcome"
    role="status" data-testid="archive-directory-sync-notice">
    {{ sourceOnly ? '本条进度已写入，但存储未能确认最后一步同步。可先导出备份。' : '史料存档文件已写入，但存储未能确认最后一步同步。可先导出备份。' }}
  </div>
  <MapWorkbench ref="workbench" :archive-reader="sourceOnly" :tabs="analysisTabs" :active-tab="tab" :picking="!!commandPicking||plotPicking||forcePicking" :busy="busy" :progress="progress" :outcome="operationOutcome" :error="error" :cancelling="cancelPending" :disconnected="progressDisconnected" :documentary-retrying="documentaryRetryActive" @select="selectAnalysis" @panel-open="commandCenter?.close()">
    <template #left>
      <div v-if="sourceOnly" class="sidebar archive-reader-details" data-testid="archive-reader-details">
        <dl>
          <dt>档案</dt><dd>{{ replayArchive?.battle || snap?.scenario || '未登记' }}</dd>
          <dt>封存版本</dt><dd data-testid="archive-reader-edition">{{ archiveEdition }}</dd>
          <dt>保存位置</dt><dd v-if="replayArchive" data-testid="archive-reader-position">第 {{ replayArchive.cursor + 1 }} 条 / 共 {{ replayArchive.total }} 条</dd><dd v-else>未登记</dd>
          <template v-if="archiveSavedDate">
            <dt>{{ archiveSavedDate.label }}</dt><dd data-testid="archive-reader-date">{{ archiveSavedDate.value }}</dd>
          </template>
        </dl>
        <p class="muted">从右侧「史料」查看逐条出处和预览。预览不改变已保存的阅读位置。</p>
        <BackendRevisionNotice :build="health?.build" />
      </div>
      <div v-else class="sidebar">
      <div class="health" v-if="health">
        <span class="dot" :class="health.harness_started ? 'on' : 'idle'"></span>
        {{ health.engine }} · {{ health.model }}<br/>
        <small>{{ health.base_url }}</small>
      </div>
      <div class="health bad" v-else>后端未连接</div>
      <BackendRevisionNotice :build="health?.build" remind-to-save />

      <label>推演场景</label>
      <textarea v-model="opts.scenario" rows="3" :disabled="!!busy"></textarea>

      <label>当前使用类型</label><p class="muted">{{ executionLabel }}。更改类型请从想定管理新建，保留当前战局。</p>
      <label for="workspace-executor">执行方式</label><select id="workspace-executor" v-model="opts.execution_backend" :disabled="!!busy || opts.simulation_mode === 'replay'" @change="opts.execution_backend === 'afsim' && (opts.use_agent_tools = false, opts.use_live_intel = false)"><option value="narrative">{{sourceOnly?'纯史料浏览':strictReplay?'DSH 史料讲解':'模型叙事推演'}}</option><option value="afsim" :disabled="!afsimReady">{{strictReplay?'AFSIM 史料重现':'DSH 控制 · AFSIM 后台推演'}}</option></select>
      <p v-if="!sourceOnly && afsimBlocker" class="muted" data-testid="workspace-afsim-verification-gap">{{afsimBlocker}}</p>
      <label v-if="opts.simulation_mode !== 'replay'">⏱️ 单回合时间跨度</label>
      <select v-if="opts.simulation_mode !== 'replay'" v-model="opts.time_step" :disabled="!!busy || !!opts.mission_id">
        <option v-for="t in TIME_STEPS" :key="t">{{ t }}</option>
      </select>

      <label class="toggle"><input type="checkbox" v-model="opts.use_adjudicator" :disabled="!!busy" />
        ⚖️ 启用确定性裁决（几何层，默认关闭）</label>
        <p v-if="opts.use_adjudicator" class="muted">内核 <code>{{ health?.adjudicator_version ?? "未知" }}</code> · 只裁决<b>机动 / 补给 / 包围</b>，不裁决伤亡数字。</p>
        <label>🎯 战场裁决库</label>
        <select v-model="opts.battle" :disabled="!!busy" @change="applyBattleHint">
          <option value="">自动匹配（按场景描述）</option>
          <option v-for="b in battles" :key="b.name" :value="b.name">{{ b.name }}</option>
        </select>
        <p class="muted" v-if="battles.length === 0">裁决库为空：adjudication/ 下还没有战役文件，将使用默认几何。</p>
        <p class="muted" v-else-if="battleHint && opts.simulation_mode !== 'replay'">这场战役建议回合跨度 <b>{{ battleHint }}</b>；实际可用机动距离受规则与状态约束。</p>
      <p class="muted" v-if="opts.simulation_mode === 'replay'">严格回放按史料事件推进；固定回合跨度与开放几何、战损规则不参与历史结果重现。</p>
      <p class="muted" v-else-if="!opts.use_adjudicator && !opts.mission_id">{{ opts.execution_backend === 'afsim' ? '几何审计关闭；AFSIM仍执行已支持的运动模型，未知战损与库存不凭空补造。' : '裁决已关闭：模型自行推演走位与胜负，同一想定两次运行结果不同。' }}</p>

      <label class="toggle"><input type="checkbox" v-model="opts.use_agent_tools" :disabled="!!busy || !!opts.mission_id || opts.execution_backend === 'afsim'" />
        🤖 智能体回合（先侦察试算、后下令，默认关闭）</label>
      <p class="muted" v-if="opts.mission_id">{{ snap?.settings?.execution_backend === 'afsim' ? 'DSH按需观察并下令，AFSIM后台执行教学模型和产生数据；旧工具循环不参与。' : '固定局部想定使用DSH命令生成和事件轨迹，状态由程序结算；领域工具循环暂不接入此模式。' }}</p>
      <p class="muted" v-if="opts.use_agent_tools">
        原生模式使用运行时步骤与工具预算；兼容模式至多4次JSON往返。<b>耗时显著增加</b>；
        工具全部只读，战局仍由系统统一提交。</p>
      <select v-if="opts.use_agent_tools" v-model="opts.agent_mode" :disabled="!!busy" aria-label="智能体工具模式"><option value="native" :disabled="!health?.runtime?.enabled">DSH原生领域工具</option><option value="json">兼容JSON协议</option></select>
      <p v-if="opts.use_agent_tools && !health?.runtime?.enabled" class="muted">原生插件未加载，当前使用兼容JSON协议。</p>
      <label class="toggle"><input type="checkbox" v-model="opts.persist_roles" :disabled="!!busy" />连续角色记忆（决策轨迹始终记录）</label>
      <p v-if="opts.execution_backend === 'afsim' && opts.simulation_mode !== 'replay'" class="muted">AFSIM全局规划每轮读取最新状态，不回带完整战史；独立单位Agent仍保留原生会话，人工命令优先。</p>

      <label class="toggle"><input type="checkbox" v-model="opts.use_rag" :disabled="!!busy" />
        📚 启用史料检索（RAG）</label>
      <p class="muted" v-if="!opts.use_rag">未开启：模型凭自身历史知识推演，<b>数字与时间线不可追溯</b>。</p>
      <p v-else-if="corpusUnavailable" class="muted" role="status">资料索引统计暂不可用。<button class="link" @click="refreshCorpus">重新读取统计</button></p>
      <p class="bad" v-else-if="corpus && corpus.chunks === 0">
        ⚠️ 史料库为空（{{ corpus.dir }}）。本次推演仍由模型自由发挥，<b>没有史料约束</b>。</p>
      <p class="muted" v-else-if="corpus">
        已索引 {{ corpus.files }} 个文件 / {{ corpus.chunks }} 个片段（{{ corpus.chars.toLocaleString() }} 字）
      </p>

      <div class="expander" v-if="opts.use_rag && ragLast">
        <button class="link" @click="ragOpen = !ragOpen">
          📚 最近一次注入（{{ ragLast.injected }}/{{ ragLast.hits.length }} 段）{{ ragOpen ? "▾" : "▸" }}</button>
        <template v-if="ragOpen">
          <p class="muted" v-if="ragLast.note">{{ ragLast.note }}</p>
          <p class="muted" v-if="ragLast.hits.length === 0">查询：<code>{{ ragLast.query.slice(0, 60) }}</code></p>
          <div v-for="(h, i) in ragLast.hits" :key="i" class="hit">
            <b>{{ h.section }}</b> <code>{{ h.source }}</code>
            <p class="muted">{{ h.preview }}</p>
          </div>
          <p class="muted">若这里的内容与战报不符，说明模型没有遵守史料约束，应以史料为准。</p>
        </template>
      </div>

      <div class="expander">
        <label class="toggle"><input type="checkbox" v-model="selftest" :disabled="!!busy" />
          🔧 叠加 1 个示例交战扇区</label>
        <p class="muted">只在地图渲染时临时加一个虚构交战，不写入战局数据，关掉即消失。
          用来区分「渲染失效」和「本回合确实没交战」。</p>
        <p class="muted">渲染器版本：<code>{{ RENDERER_VERSION }}</code> · 交战图形：定向扇区；AI 未给攻击方位时降级为空心虚线环。</p>
      </div>

    </div></template>
    <template #controls>
      <nav class="workspace-app-actions" aria-label="工作台菜单">
        <button @click="openScenarioManager" :disabled="!!busy">想定管理</button>
        <button v-if="!sourceOnly" @click="openSettings">模型配置</button>
        <button @click="openImport" :disabled="!!busy">导入战局</button>
        <button @click="exportJson(true)" :disabled="!hasState()||exporting"
          :title="sourceOnly ? '用于迁移固定史料和阅读进度' : '紧凑保存全部战局和历史，可直接导入恢复'">
          {{ exporting ? '正在导出…' : sourceOnly ? FIXED_ARCHIVE_COMPACT_LABEL : '导出战局' }}
        </button>
        <button @click="exportJson(false)" :disabled="!hasState()||exporting"
          :title="sourceOnly ? '用于外部工具，可能超过导入上限' : '为旧版工具导出展开的JSON，文件较大'">
          {{ sourceOnly ? '展开 JSON（外部工具）' : '兼容导出' }}
        </button>
        <p v-if="sourceOnly" class="archive-export-hint">迁移阅读进度请选紧凑史料存档。展开 JSON 供外部工具使用，可能超过 {{ SESSION_IMPORT_LIMIT_LABEL }} 导入上限。</p>
        <p v-if="sourceOnly && archiveExportNotice" class="archive-export-notice" data-testid="archive-export-notice" role="status">{{ archiveExportNotice }}</p>
      </nav>
      <section v-if="sourceOnly" class="workspace-operations" aria-label="固定史料翻页">
        <p class="muted">{{ turnComplete ? '已读完此版本。仍可预览任意条目、查看出处或导出存档。' : '按封存事件顺序阅读。翻页会保存位置，不改写史料。' }}</p>
        <div class="buttons">
          <button type="button" data-testid="archive-drawer-advance" @click="next" :disabled="advanceDisabled">{{ turnComplete ? '已读完' : '下一史料事件' }}</button>
          <button v-if="showOperationCancel" type="button" class="cancel" @click="cancel" :disabled="cancelDisabled">{{ cancelPending ? '取消中' : '取消当前操作' }}</button>
        </div>
      </section>
      <div v-else class="workspace-operations">
      <label for="turn-instruction">本轮决策意图</label><textarea id="turn-instruction" v-model="turnInstruction" maxlength="4000" rows="3" :disabled="!!busy || !hasState() || strictReplay" :placeholder="strictReplay ? '严格史料重现不接受作战命令；请新建开放推演改变决策。' : '例如：红方先补给再推进；蓝方保卫目标。'"></textarea>
      <p class="muted">{{ strictReplay ? '按审订事件帧推进，日期与钟点保持史料精度；未载数据不补齐。' : '侧栏想定设置在重新初始化时生效；本轮意图仅影响下一轮决策。' }}</p>
      <div class="buttons">
        <button v-if="showOperationCancel && sessionId" class="cancel" @click="cancel" :disabled="cancelDisabled">取消当前操作</button>
        <button class="primary" @click="init" :disabled="!!busy">🚀 初始化沙盘</button>
        <button @click="next" :disabled="advanceDisabled">{{ strictReplay ? '⏩ 下一史料事件' : '⏩ 下一轮推演' }}</button>
        <button @click="review" :disabled="!!busy || desktopBlocked || !hasState()">🧐 呼叫总参谋长复盘</button>
        <button @click="exportJson(true)" :disabled="!hasState()||exporting">{{ exporting ? '正在导出…' : '📦 导出完整战局存档' }}</button>
      </div>
      </div>
    </template>
    <template #status>
      <p v-if="busy" class="workspace-empty">新任务正在处理。以下仍是最近一次已提交的结果，完成校验后才会更新战局。</p>
      <MissionPanel v-if="snap?.war_state?.mission" :mission="snap.war_state.mission" :campaign="snap.war_state.campaign" :plan="snap.war_state.campaign_plan" :lifecycle="snap.war_state.campaign_lifecycle" :readiness="snap.resource_readiness" :session-id="sessionId" :busy="!!busy" :current-time="snap.war_state.current_time" :model-estimated="!!snap.war_state.dsh_execution" @snapshot="importedSession" @busy="setChildBusy($event?'正在装载连续阶段…':'')" />
      <AFSimPanel v-if="snap?.settings?.execution_backend === 'afsim'" :evidence="snap?.afsim" :modeled="!!snap?.war_state?.mission" :host-goals="!!snap?.war_state?.campaign_plan" />
      <p v-if="sourceOnly" class="workspace-empty">当前按固定版本浏览史料事件，仅展示来源记录。</p>
      <p v-else-if="!strictReplay && !snap?.war_state?.mission && snap?.settings?.execution_backend !== 'afsim'" class="workspace-empty">当前为模型叙事推演；目标和结果见战报，未使用AFSIM执行。</p>
    </template>
    <template #map>
      <div class="map-wrap command-workspace" v-if="hasState()">
        <MapView :snap="snap" :selftest="!sourceOnly && selftest" :command-preview="commandPreview" :selected-unit="selectedUnit" :picking="forcePicking?'move':commandPicking" :plot-picking="plotPicking" :plot-preview="plotPreview" @plot-point="plottingPoint" @plot-select="selectPlotting" toolbar-target="#workbench-map-tools"
          @unit-select="selectMapUnit" @map-target="mapCommandTarget" />
        <CommandCenter v-if="snap && !strictReplay" ref="commandCenter" :session-id="sessionId" :snap="snap" :busy="!!busy"
          @preview="commandPreview = $event" @selected="selectedUnit = $event" @picking="commandPicking = $event"
          @busy="setChildBusy" @snapshot="commandSnapshot" @queue-changed="forcePanel?.refresh()" @opened="value => { if (value) workbench?.focusMap(); }" />
        <aside v-if="strictReplay&&selectedUnit&&snap?.war_state" class="replay-unit-inspector" aria-label="史料单位参数"><header><b>史料单位 · 只读</b><button ref="replayInspectorClose" type="button" aria-label="关闭单位资料" @click="selectedUnit=null">×</button></header><UnitInspector :unit="replaySelectedUnit" :symbol-id="replaySelectedSymbol" :world="snap.war_state" :team="selectedUnit.team" :turn="snap.turn_count" read-only /></aside>
      </div>
      <div class="idle" v-else>
        <img :src="'./logo.png'" alt="GenTactix" class="idle-logo" @error="($event.target as HTMLImageElement).style.display='none'" />
        <h3>系统处于最高物理静默状态</h3>
        <p>打开左侧想定与控制完成设置，再从上方推演操作初始化沙盘。</p>
      </div>

    </template>
    <template #analysis="{ visible }"><section class="tab-body" v-if="snap">
        <div v-if="tab === 'summary'">      <div class="strip summary-content" v-if="hasState()">
        <p class="caption" v-if="snap?.branch_origin">开放假设分支 · 来源 {{ snap.branch_origin.session_id }} / T+{{ snap.branch_origin.turn }} · {{ snap.branch_origin.basis }}</p>
        <p class="caption">{{ strictReplay ? '史料未载的部署和逐帧战损为未知，不显示为0或满编。' : engCaption }}</p>
        <p class="caption" v-if="ragMapCaption">{{ ragMapCaption }}</p>
        <p class="caption" v-if="adjCaption">{{ adjCaption }}</p>
        <p class="caption" v-if="sourceOnly">固定史料浏览 · 模型讲解关闭</p>
        <p class="caption" v-else-if="snap?.engine_meta && !snap?.afsim?.model_skipped">
          🔎 {{ snap.engine_meta.label }} · finish_reason <code>{{ snap.engine_meta.finish_reason ?? "未知" }}</code>
          · {{ snap.engine_meta.turns }} 轮 / {{ snap.engine_meta.steps }} 步
          · {{ snap.engine_meta.tokens }} tok · 用时 {{ (snap.engine_meta.elapsed_ms / 1000).toFixed(1) }}s
        </p>
        <p class="warnbox" v-if="snap && snap.adjudication.enabled && violations.length">
          ⚠️ 上回合有 <b>{{ violations.length }}</b> 个单位的位移超出裁决上限：
          {{ violations.map((v) => `${v.name} 实走 ${v.moved_km?.toFixed(1)} km（上限 ${v.allowed_km?.toFixed(1)} km，超 ${v.over_km?.toFixed(1)} km）`).join("；") }}。
          裁决器不修正坐标（硬拉可能把部队拖进河里），只如实记录。
        </p>

        <p class="warnbox" v-if="roster && (roster.recovered.length || roster.structure_missing?.length)">
          🔁 上回合有 <b>{{ roster.recovered.length }}</b> 个单位的返回里凭空消失，已按上一回合快照回填：
          {{ roster.recovered.map((e) => `${e.name}（hp ${e.hp}）`).join("、") || "无" }}。
          <template v-if="roster.structure_missing?.length">结构层面：{{ roster.structure_missing.join("；") }}。</template>
          战局状态是<b>整体替换</b>的，漏返回的单位下一回合连名字都不会出现在 prompt 里 ——
          它永远补不回来，所以这里必须补。若这支部队确实已被歼灭，应写进 eliminated 声明；没有声明的消失一律当作漏返回。
        </p>
        <p class="caption" v-if="roster?.eliminated?.length">
          ☠️ 本回合确认歼灭 <b>{{ roster.eliminated.length }}</b> 个：
          {{ roster.eliminated.map((e) => `${e.name}（${e.why}）`).join("、") }}
        </p>
        <p class="caption" v-if="roster?.suspected?.length">
          ☑️ 这些单位的消失已被回填，但上一回合 hp 已经很低，也可能确实被歼灭：
          {{ roster.suspected.map((e) => `${e.name}（上回合 hp ${e.hp}）`).join("、") }}。
          下一回合若确认歼灭，请让模型写进 eliminated。
        </p>
        <p class="warnbox" v-if="numericFlags.length">
          📉 数值守恒提示：{{ numericFlags.map(flagLine).join("；") }}。
          <b>没有自动改</b> —— 兵力上涨可能是援军抵达或就地整补（合法），也可能是模型漏减（误差）。
          系统不替你判断，只把可疑处摆出来。
        </p>
      </div>
</div>
        <div v-else-if="tab === 'reports'" class="reports">
          <p v-if="!snap.history.length" class="muted">尚无战报。请点击「🚀 初始化沙盘」开始推演。</p>
          <template v-if="currentCommentary && replayArchive">
            <article class="report" data-testid="archive-current-source-report">
              <h4>第 {{currentCommentary.cursor + 1}} 条 · 固定史料</h4>
              <div v-html="mdToHtml(snap.war_state?.situation_report ?? replayArchive.event.event)"></div>
            </article>
            <ArchiveCommentary :entry="currentCommentary.cursor + 1" :text="currentCommentary.explanation" />
          </template>
          <article v-for="(h, i) in currentCommentary ? snap.history.slice(1) : snap.history" :key="i" v-memo="[h]" class="report" v-html="mdToHtml(h)"></article>
        </div>

        <HistoryReplayPanel v-else-if="tab === 'history' && snap.war_state?.history_replay" :data="snap.war_state.history_replay" :timeline="snap.history_timeline" :initial="snap.war_state.historical_initial" :browse-session-id="archiveBrowseSession" :archive-instance="snap.archive_identity?.instance" :requested-cursor="requestedArchiveCursor" :sync-saved-position="confirmSavedArchivePosition" :panel-visible="visible" :commentary="currentCommentary ?? undefined" :origin-return-label="archiveReturnLabel" @request-handled="requestedArchiveCursor=undefined" @unit-select="selectReplayUnit" @preview-open="selectedUnit=null" @preview-closed="archiveEvidenceOrigin=undefined" @return-to-origin="returnToArchiveOrigin" @archive-invalidated="retireArchiveRead" />
        <ForceOrganizationPanel v-else-if="tab === 'forces' && !strictReplay" ref="forcePanel" :session-id="sessionId" :turn="snap.turn_count" :busy="!!busy" :product-mode="snap.settings?.product_mode ?? undefined" :submit-conversion="submitFormation" @changed="forceChanged" @pick-map="pickForceTarget" @unit-select="value=>{workbench?.focusMap();commandCenter?.select(value.team,value.name);}" />
        <HistoricalRosterPanel v-else-if="tab === 'roster'" :battle="snap.adjudication.battle_choice??''"
          :initial="snap.war_state?.historical_initial" :operation-bound="!!snap.war_state?.mission?.definition.historical_calculation"
          :archive="archiveBrowseSession ? replayArchive : undefined" :archive-session-id="archiveBrowseSession"
          :archive-instance="snap.archive_identity?.instance" :panel-visible="visible" @archive-invalidated="retireArchiveRead"
          :archive-phase-id="sourceOnly ? archiveRosterPhase : undefined"
          @open-archive="openArchiveEvidence" @phase-selected="archiveRosterPhase = $event" />
        <BattlefieldPanel v-else-if="tab === 'battlefield'" :view="snap.battlefield" />
        <AirOperationsPanel v-else-if="tab === 'air' && snap.war_state?.air_operations" :data="snap.war_state.air_operations" :availability="snap.aviation_availability" />
        <CombinedArmsPanel v-else-if="tab === 'combined' && snap.war_state" :world="snap.war_state" :sustainment="snap.sustainment" />
        <AdjudicationPanel v-else-if="tab === 'adjudication'" :snap="snap" />
        <CausalPanel v-else-if="tab === 'causal'" :session-id="sessionId" :snap="snap" :busy="busy" @busy="setChildBusy" />

        <div v-else-if="tab === 'review'" class="review">
          <template v-if="snap.review.text">
            <h4>{{ documentaryReader ? '史料复盘 · 模型解读' : '🦅 战局深度复盘' }}</h4>
            <template v-if="documentaryReader">
              <div v-if="snap.review.archive_context && canOpenArchiveContext(snap.review.archive_context)"
                class="chat-archive-context" data-testid="review-archive-context">
                <span>复盘依据第 {{ snap.review.archive_context.cursor + 1 }} 条史料</span>
                <span v-if="snap.review.archive_context.cursor !== snap.turn_count">当前阅读第 {{ snap.turn_count + 1 }} 条</span>
                <button type="button" @click="openReviewArchive($event.currentTarget)">查看复盘所依据的史料</button>
              </div>
              <p v-else class="muted">此记录没有可核对的出处链接，请勿将它当作当前条目的复盘。</p>
            </template>
            <details v-if="snap.review.reasoning"><summary>💡 参谋长的推演思维链 (CoT)</summary>
              <p v-html="mdToHtml(snap.review.reasoning)"></p></details>
            <article v-html="mdToHtml(snap.review.text)"></article>
          </template>
          <p v-else class="muted">尚未复盘。点「呼叫总参谋长复盘」让深度模型通读全部战报。</p>
        </div>

        <div v-else-if="tab === 'chat'" class="chat">
          <div class="chat-log">
            <p v-if="!snap.chat_messages.length" class="muted">沙盘启动后，可在此直接向总参谋长璇玑提问。</p>
            <div v-for="(m, i) in snap.chat_messages" :key="i" v-memo="[m.role, m.content, m.reasoning, m.archive_evidence, m.archive_context, archiveBrowseSession, replayArchive?.dataset_hash]" :class="['msg', m.role]" :data-question-reply="m.role === 'assistant' ? i : undefined">
              <b>{{ m.role === "user" ? "统帅" : "璇玑" }}</b>
              <div class="message-content" v-html="mdToHtml(m.content)"></div>
              <div v-if="m.role === 'assistant' && m.archive_context && canOpenArchiveContext(m.archive_context)"
                class="chat-archive-context" data-testid="chat-archive-context">
                <span>提问时的档案</span>
                <button type="button" data-archive-source-kind="context" :data-archive-source-cursor="m.archive_context.cursor"
                  @click="openQuestionArchive(m.archive_context.cursor, i, 'context', $event.currentTarget)">
                  第 {{ m.archive_context.cursor + 1 }} 条 · {{ replayArchive?.source_snapshot?.events[m.archive_context.cursor]?.date_label }}
                </button>
              </div>
              <details v-if="archiveBrowseSession && m.archive_evidence
                && m.archive_evidence.dataset_hash === replayArchive?.dataset_hash
                && Array.isArray(m.archive_evidence.cursors) && m.archive_evidence.cursors.length"
                class="chat-archive-evidence" data-testid="chat-archive-evidence">
                <summary>本次检索关联的档案条目（{{ m.archive_evidence.cursors.length }}）</summary>
                <ul>
                  <template v-for="cursor in m.archive_evidence.cursors" :key="cursor">
                    <li v-if="replayArchive?.source_snapshot?.events[cursor]">
                      <button type="button" data-archive-source-kind="evidence" :data-archive-source-cursor="cursor"
                        @click="openQuestionArchive(cursor, i, 'evidence', $event.currentTarget)">
                        第 {{ cursor + 1 }} 条 · {{ replayArchive.source_snapshot.events[cursor].date_label }}
                      </button>
                    </li>
                  </template>
                </ul>
              </details>
              <details v-if="m.reasoning"><summary>💡 璇玑思维链 (CoT)</summary>
                <p v-html="mdToHtml(m.reasoning)"></p></details>
            </div>
          </div>
          <div class="chat-input">
            <input ref="documentaryQuestionInput" v-model="chatInput" :aria-label="documentaryReader ? '史料问题' : undefined"
              :placeholder="documentaryReader ? '请说明文书的出处和日期' : '向总参谋长璇玑提问（如：帮我评估当前优势在哪方？）'"
              @keydown.enter="sendChatOnEnter" :disabled="!!busy || !hasState()" />
            <button @click="sendChat" :disabled="!!busy || desktopBlocked || !hasState()">发送</button>
          </div>
        </div>
      <MilitaryPlottingPanel v-if="tab==='plotting'" ref="plottingPanel" :session-id="sessionId" :turn="snap.turn_count" :busy="!!busy" @changed="plottingChanged" @preview="plotPreview=$event" @picking="plottingPick" @reopen="workbench?.openAnalysis('plotting')" @busy="setChildBusy" />
    </section></template>
    <template #feedback>
      <div v-if="plotPicking" class="plot-pick-banner" role="status">军事标图选点 · 已选{{plotPreview[0]?.points.length??0}}点<button @click="plottingPanel?.finish()">完成选点</button><button @click="plottingPanel?.cancelPick()">取消选点 (Esc)</button></div>
      <div v-if="waitingArchiveReceipt" class="workspace-status-message archive-receipt-recovery">
        <span role="status">后台仍在处理翻页。停止等待不会撤回已发出的请求。</span>
        <button type="button" data-testid="archive-receipt-stop" @click="stopWaitingForArchiveReceipt()">停止等待翻页结果</button>
      </div>
      <div v-else-if="archiveReceiptCheck" class="workspace-status-message archive-receipt-recovery" data-testid="archive-receipt-recovery">
        <span role="status">{{ archiveReceiptCheck.refused
          ? '本次没有推进。请先核对已保存位置，不会自动重试翻页。'
          : '暂时无法核对已保存位置，未自动重试翻页。' }}</span>
        <button type="button" data-testid="archive-receipt-check" :disabled="!!busy || desktopBlocked" @click="retryArchiveReceiptCheck">核对保存位置</button>
      </div>
      <div v-if="exporting" class="workspace-status-message archive-export-progress" data-testid="archive-export-progress">
        <span role="status">{{ exportVerifying ? '正在校验备份完整性…' : '正在导出存档…' }}</span>
        <span v-if="exportReceivedMiB > 0" data-testid="archive-export-bytes">已接收 {{ exportReceivedMiB }} MiB</span>
        <button type="button" data-testid="archive-export-cancel" @click="stopArchiveExport(true)">取消导出</button>
      </div>
      <p v-if="exportFeedback" class="workspace-status-message" :class="{error:exportFeedback.failed}"
        :role="exportFeedback.failed ? 'alert' : 'status'" data-testid="archive-export-feedback">{{ exportFeedback.text }}</p>
      <p v-if="documentaryCancelReceiptPending && busy" class="workspace-status-message" role="status" data-testid="documentary-cancel-receipt-pending">
        暂未收到取消回执，仍在等待本次讲解结果。
      </p>
      <p v-if="error" class="workspace-status-message error" role="alert">{{ error }}</p>
      <div v-if="importantNotices.length" class="workspace-important-notices" aria-live="polite">
        <div v-for="(n,i) in importantNotices" :key="i" class="workspace-status-message" :class="{error:n.level==='error'}" role="alert">{{n.message}}</div>
      </div>
      <details v-if="routineNotices.length" class="workspace-notice-summary" data-testid="routine-notices">
        <summary>已记录 {{routineNotices.length}} 条运行提示 · 查看详情</summary>
        <div class="workspace-notice-log"><div v-for="(n,i) in routineNotices" :key="i" class="workspace-status-message">{{n.message}}</div></div>
      </details>
    </template>
  </MapWorkbench>
  </template>
  <ImportSession ref="importDialog" :open-imported="importedSession" @refresh-saved="refreshRecentSessions" />
  <dialog ref="deleteDialog" class="settings-dialog tactical-window delete-dialog" aria-labelledby="delete-title" aria-describedby="delete-scope" @cancel="event => { if (deleting) event.preventDefault(); }">
    <header class="window-heading"><span class="window-index">SAVED BATTLE</span><h2 id="delete-title">删除已保存战局</h2></header>
    <div class="delete-content" v-if="pendingDelete">
      <p class="delete-scenario">{{ pendingDelete.scenario }}</p>
      <p><span v-if="!pendingDelete.archive_identity || pendingDelete.archive_progress">{{ savedProgressLabel(pendingDelete) }} · </span>{{ pendingDelete.session_id }}</p>
      <p id="delete-scope">将删除此战局的本机存档并从列表移除，需要保留时请先打开战局并导出。底层审计轨迹仍保留，其他战局及模型配置不受影响。</p>
      <p v-if="pendingDelete.session_id === sessionId">这是当前打开的战局；删除后将清空当前界面。</p>
      <p v-if="deletePhase === 'delete'" role="status">停止等待不会撤回已发出的删除请求。</p>
      <p v-if="deleteError" class="bad" role="alert" tabindex="-1">{{ deleteError }}</p>
      <p v-if="deleteNotice" data-delete-notice role="status" tabindex="-1">{{ deleteNotice }}</p>
    </div>
    <footer class="window-footer">
      <button autofocus :disabled="deleting" @click="deleteDialog?.close()">{{ deleteUnconfirmed ? '关闭' : '取消' }}</button>
      <button v-if="deleting" data-delete-stop @click="stopDeleteWait">停止等待</button>
      <button v-if="deleteUnconfirmed" :disabled="deleting" @click="checkDeleteResult">{{ deletePhase === 'check' ? '正在核对…' : '核对删除结果' }}</button>
      <button class="danger-action" :disabled="deleting || deleteInvalidated || deleteUnconfirmed" @click="confirmDelete">{{ deletePhase === 'delete' ? '正在删除…' : '确认删除' }}</button>
    </footer>
  </dialog>
  <dialog ref="settingsDialog" class="settings-dialog model-settings-dialog tactical-window" aria-labelledby="settings-title" @close="settingsPanel?.leave()">
    <header class="window-heading"><span class="window-index">RUNTIME</span><h2 id="settings-title">DSH · LLM配置</h2><button @click="settingsDialog?.close()" aria-label="关闭模型配置">×</button></header>
    <LlmSettings v-if="settingsOpened" ref="settingsPanel" embedded :disabled="!!busy" @changed="refreshHealth" @testing="setSettingsTesting" />
    <footer class="window-footer"><span>配置保存在本机 · 密钥不回显</span><button @click="settingsDialog?.close()">完成</button></footer>
  </dialog>
  </div>
</template>
