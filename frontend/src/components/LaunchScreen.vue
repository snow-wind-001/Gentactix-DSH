<script setup lang="ts">
import {savedProgressLabel, type SavedSession} from "../savedSession";
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import type { ScenarioSelection, Battle, Health, MissionDefinition, SyntheticConfiguration, HistoricalParameters, WarState, Snapshot, MapPoint, HistoricalArchiveInventory } from '../types';
import { api } from '../api';
import { ARCHIVAL_READ_TIMEOUT } from '../archiveReads';
import { executorUnavailable, modelConfigurationProblem } from '../runtimeAvailability';
import { normalizeStep, stepOptions } from '../timeSteps';
import BackendRevisionNotice from './BackendRevisionNotice.vue';
import MapView from './MapView.vue';
import ScenarioComposer from './ScenarioComposer.vue';
import HistoricalScenarioComposer from './HistoricalScenarioComposer.vue';

import ArchiveObjectiveComparison from './ArchiveObjectiveComparison.vue';
import { productIconUrl } from '../productAssets';
const sourceReviewOpen = ref(false);

const props = defineProps<{ battles: Battle[]; catalogState: 'loading' | 'ready' | 'unavailable'; health: Health | null; healthChecking: boolean; busy: string; error: string; archiveUnavailable?: '' | 'missing' | 'replaced' | 'unreadable'; canResume: boolean; canCancelSession: boolean; startupRestoreErrors?: string[]; startupRestoreReasons?: Record<string,string>; sessionListUnavailable?: boolean; sessionListLoading: boolean; recentSessions: SavedSession[]; openingSaved: boolean; manualOpenFeedback: {message:string; failed:boolean} | null;
  fixedLaunchFeedback?: {kind:'wait'|'check'|'retry'|'failed'|'cancelled';message:string} | null; fixedLaunchOffline?: boolean;
  showDocumentaryLaunchCancel?: boolean; cancellingDocumentaryLaunch?: boolean; sessionStorageUnavailable?: boolean; resumeSelectionUnreadable?: boolean; checkpointIssues?: Record<string,string>; pendingFixedDeletes?: SavedSession[]; remainingSessionRestores?: number }>();
const failedCheckpoints = computed(() => Object.entries(props.checkpointIssues ?? {}));
const emit = defineEmits<{ engage: []; settings: []; import: []; resume: []; reconnect: []; refreshHealth: []; refreshCatalog: []; refreshSessions: []; cancel: []; busy:[label:string]; resumeSession: [session: SavedSession]; cancelManualOpen: []; deleteSession: [session: SavedSession]; start: [value: ScenarioSelection];
  stopFixedLaunch: []; checkFixedLaunch: []; retryFixedLaunch: []; dismissFixedLaunch: []; cancelDocumentaryLaunch: [] }>();
const minimized = ref(false);
const launchMap = ref<HTMLElement|null>(null);
const scenarioHeading = ref<HTMLElement|null>(null);
const fixedReaderButton = ref<HTMLButtonElement|null>(null);
const compactLaunch = ref(false);
const limitedNoticeSpace = ref(false);
const mapCovered = computed(() => compactLaunch.value && !minimized.value);
const mapNoticesCovered = computed(() => limitedNoticeSpace.value && !minimized.value);
let compactLaunchQuery: MediaQueryList | undefined;
let noticeSpaceQuery: MediaQueryList | undefined;
function syncLaunchLayout() {
  compactLaunch.value = compactLaunchQuery?.matches ?? false;
  limitedNoticeSpace.value = noticeSpaceQuery?.matches ?? false;
}
onMounted(() => {
  // Keep this aligned with the launch layout breakpoint in styles.css.
  compactLaunchQuery = window.matchMedia('(max-width: 680px)');
  noticeSpaceQuery = window.matchMedia('(max-width: 1299px)');
  syncLaunchLayout();
  compactLaunchQuery.addEventListener('change', syncLaunchLayout);
  noticeSpaceQuery.addEventListener('change', syncLaunchLayout);
});
onBeforeUnmount(() => {
  compactLaunchQuery?.removeEventListener('change', syncLaunchLayout);
  noticeSpaceQuery?.removeEventListener('change', syncLaunchLayout);
});
watch([mapCovered, mapNoticesCovered], ([covered, noticesCovered]) => {
  const active = document.activeElement;
  if (!launchMap.value?.contains(active)) return;
  if (covered || (noticesCovered && active?.closest('.overview-map-notices'))) scenarioHeading.value?.focus();
}, {flush:'pre'});
const modeTabs = [
  { id: 'catalog', label: '战役资料库' },
  { id: 'assistant', label: '问答生成' },
  { id: 'recent', label: '已保存战局' },
] as const;
const mode = ref<typeof modeTabs[number]['id']>('catalog');
function chooseMode(value: typeof mode.value) {
  emit('engage');
  mode.value = value;
}
function focusSelectedTab() {
  void nextTick(() => document.getElementById('launch-tab-' + mode.value)?.focus());
}
function openSavedList() {
  phase.value = 'select';
  chooseMode('recent');
  focusSelectedTab();
}
function switchTab(event: KeyboardEvent, index: number) {
  const count = modeTabs.length;
  let next: number;
  if (event.key === 'ArrowRight') next = (index + 1) % count;
  else if (event.key === 'ArrowLeft') next = (index + count - 1) % count;
  else if (event.key === 'Home') next = 0;
  else if (event.key === 'End') next = count - 1;
  else return;
  event.preventDefault();
  chooseMode(modeTabs[next].id);
  focusSelectedTab();
}
const query = ref('');
const savedQuery = ref('');
const savedSearch = ref<HTMLInputElement|null>(null);
const savedRows = ref<HTMLElement|null>(null);
const savedRowFocusNotice = ref(false);
const searchText = (value: string) => value.normalize('NFKC').toLowerCase();
const savedTerms = computed(() => searchText(savedQuery.value).trim().split(/\s+/).filter(Boolean));
const visibleSaved = computed(() => {
  const terms = savedTerms.value;
  if (!terms.length) return props.recentSessions;
  return props.recentSessions.filter(session => {
    const text = searchText([session.scenario, session.session_id, session.archive_progress?.version].join(' '));
    return terms.every(term => text.includes(term));
  });
});
const unreadableSavedFiles = computed(() => [
  ...new Set([...(props.startupRestoreErrors ?? []), ...failedCheckpoints.value.map(([filename]) => filename)]),
]);
const matchingUnreadableCount = computed(() => {
  const terms = savedTerms.value;
  if (!terms.length) return 0;
  // Titles and versions are unknown until the checkpoint can be read.
  // The canonical filename still establishes a match by archive number.
  return unreadableSavedFiles.value.filter(filename => {
    if (!/^[a-f0-9]{12}\.json$/i.test(filename)) return false;
    const number = searchText(filename.slice(0,-5));
    return terms.every(term => number.includes(term));
  }).length;
});
function clearSavedSearch() {
  savedQuery.value = '';
  savedRowFocusNotice.value = false;
  savedSearch.value?.focus();
}
const family = ref('all');
function chooseFamily(value: 'all'|'korea') {
  emit('engage');
  family.value = value;
}
const phase = ref<'select' | 'configure'>('select');
function savedRowKey(session: SavedSession) {
  const identity = session.archive_identity;
  return identity ? `${session.session_id}:${identity.instance}:${identity.dataset_hash}` : session.session_id;
}
watch(visibleSaved, () => {
  const previous = document.activeElement;
  if (!(previous instanceof HTMLButtonElement) || !savedRows.value?.contains(previous) ||
      !previous.closest('.saved-battle')) return;
  // Vue may detach a row while reordering it. Distinguish that from reusing
  // the same saved ID for a new registration, which must not inherit focus.
  void nextTick(() => {
    if (document.activeElement !== document.body || document.querySelector('dialog[open]') ||
        phase.value !== 'select' || mode.value !== 'recent' || minimized.value ||
        !savedSearch.value || savedSearch.value.closest('[inert]')) return;
    if (savedRows.value?.contains(previous)) {
      if (!previous.disabled) previous.focus();
    } else {
      savedRowFocusNotice.value = true;
      savedSearch.value.focus();
    }
  });
}, {flush:'pre'});
function focusArchiveStep(expected: typeof phase.value, target: () => HTMLElement|null) {
  void nextTick(() => {
    if (phase.value === expected && !minimized.value && document.activeElement === document.body) target()?.focus();
  });
}
const draft = reactive({ scenario: '', battle: '', time_step: '30分钟', use_rag: true, use_adjudicator: false, simulation_mode: 'open', mission_id: '', execution_backend: 'narrative' as 'narrative' | 'afsim' });
const managedScenario = ref('');
const productMode = ref<'analysis'|'historical'|'synthetic'>('historical');
const historySourceOnly = ref(false);
const launchExecutor = computed<'narrative'|'afsim'|'source'>({
  get: () => productMode.value === 'analysis' && historySourceOnly.value ? 'source' : draft.execution_backend,
  set: value => {
    historySourceOnly.value = value === 'source';
    draft.execution_backend = value === 'source' ? 'narrative' : value;
  },
});
const sourceVersions=ref<HistoricalArchiveInventory['versions']>([]);
const sourceVersion=ref(''),sourceLoading=ref(false),sourceError=ref(''),unavailableSources=ref<string[]>([]);
const sourceVersionSelect=ref<HTMLSelectElement|null>(null), sourceRetryButton=ref<HTMLButtonElement|null>(null);
const preferredSourceVersion=ref('');
const latestRegisteredSourceVersion=ref<string|null|undefined>();
const latestSourceVersion = computed(() => sourceVersions.value[0]?.version);
const latestSourceUnavailable = computed(() => !!latestRegisteredSourceVersion.value
 && latestRegisteredSourceVersion.value !== latestSourceVersion.value);
const sourceNewestLabel = computed(() => latestRegisteredSourceVersion.value === latestSourceVersion.value
 || (!latestRegisteredSourceVersion.value && !unavailableSources.value.length) ? '最新收录' : '最新可读');
const preferredSourceUnavailable = computed(() => !!preferredSourceVersion.value && !!sourceVersion.value
 && !sourceVersions.value.some(v => v.version === preferredSourceVersion.value));
const selectedArchive = computed(() => sourceVersions.value.find(v => v.version === sourceVersion.value));
const sourceNotes = computed(() => selectedArchive.value?.coverage.notes ?? []);
function coverageLabel(complete?: boolean) {
  if (complete === true) return '已完整收录';
  if (complete === false) return '收录不全';
  return '本版未说明';
}
let sourceGeneration=0;
let sourceRequest: AbortController | undefined;
async function loadSourceVersions() {
 const generation=++sourceGeneration;
 sourceRequest?.abort();sourceRequest=undefined;
 sourceVersions.value=[];sourceVersion.value='';sourceError.value='';sourceLoading.value=false;unavailableSources.value=[];
 latestRegisteredSourceVersion.value=undefined;
 if(productMode.value!=='analysis'||!draft.battle)return;
 const request=new AbortController();
 sourceRequest=request;sourceLoading.value=true;
 const timer=setTimeout(()=>request.abort(),ARCHIVAL_READ_TIMEOUT);
 try {
  const r=await api.historicalArchives(draft.battle,request.signal);
  if(generation!==sourceGeneration)return;
  request.signal.throwIfAborted();
  sourceVersions.value=r.versions;
  unavailableSources.value=r.unavailable_versions;
  latestRegisteredSourceVersion.value=r.latest_registered_version;
  sourceVersion.value=r.versions.find(v=>v.version===preferredSourceVersion.value)?.version ?? latestSourceVersion.value ?? '';
  if(!sourceVersion.value)sourceError.value='没有可读的封存史料版本。';
 } catch(e) {
  if(generation===sourceGeneration)sourceError.value=request.signal.aborted
    ? '回溯版本读取超时，请重新读取。' : '回溯版本读取失败：'+String(e);
 } finally {
  clearTimeout(timer);
  if(generation===sourceGeneration){sourceRequest=undefined;sourceLoading.value=false;}
 }
}
async function retrySourceVersions() {
  if(sourceLoading.value||props.busy)return;
  const hadFocus=document.activeElement===sourceRetryButton.value;
  const generation=sourceGeneration+1;
  await loadSourceVersions();
  await nextTick();
  if(hadFocus && generation===sourceGeneration && phase.value==='configure' && document.activeElement===document.body)
    (sourceError.value?sourceRetryButton.value:sourceVersionSelect.value)?.focus();
}
watch([()=>draft.battle,productMode],()=>{preferredSourceVersion.value='';void loadSourceVersions();});
onBeforeUnmount(()=>{sourceGeneration++;sourceRequest?.abort();});
const syntheticBasis=ref<'shared'|'representative'>('shared');
const compatibility=computed(()=>productMode.value==='synthetic'&&syntheticBasis.value==='representative');
const sharedStep=ref(draft.time_step);
watch(()=>draft.time_step,value=>{if(!compatibility.value)sharedStep.value=value;});
const missions=ref<MissionDefinition[]>([]),missionError=ref(''),catalogLoading=ref(false);
async function loadCompatibleMissions(){
 if(catalogLoading.value)return;catalogLoading.value=true;missionError.value='';
 try{missions.value=(await api.missions()).missions;}catch(e){missionError.value='兼容教学模板读取失败：'+String(e);}finally{catalogLoading.value=false;}
}
watch(compatibility,enabled=>{if(enabled&&!missions.value.length)void loadCompatibleMissions();});
const availableMissions=computed(()=>missions.value.filter(m=>m.battle===draft.battle&&m.combined_rules));
const localMission=computed(()=>compatibility.value?availableMissions.value.find(m=>m.id===draft.mission_id):undefined);
const customValid = ref(true);
const customConfiguration = ref<SyntheticConfiguration|null>(null);
const composer = ref<InstanceType<typeof ScenarioComposer>|null>(null);
const historicalComposer=ref<InstanceType<typeof HistoricalScenarioComposer>|null>(null);
const historicalParameters=ref<HistoricalParameters|null>(null),historicalValid=ref(false),historicalAvailable=ref(false),historicalDraftId=ref<string|null>(null);
function activeComposer(){return productMode.value==='synthetic'&&composer.value?composer.value:historicalComposer.value;}
const configurationDraftId = ref<string|null>(null), historicalPreview=ref<WarState|null>(null),syntheticPreview=ref<WarState|null>(null);
const previewWorld=computed(()=>productMode.value==='synthetic'?(syntheticPreview.value??(compatibility.value?null:historicalPreview.value)):historicalPreview.value);
const starting=ref(false);
const launchIssue=ref(''),composerIssue=ref(''),operationDetail=ref(''),elapsedSeconds=ref(0);
let waitingTimer:ReturnType<typeof setInterval>|undefined;
const preparing=computed(()=>starting.value||!!props.busy);
const configurationError=computed(()=>launchExecutor.value==='source'?'':modelConfigurationProblem(props.health));
// The composer already renders its own inline error next to the invalid
// controls. Keep the persistent footer for errors from the launch shell, but
// avoid presenting the same message twice when both surfaces receive it.
const launchFailure=computed(()=>configurationError.value||
  (launchIssue.value&&launchIssue.value!==composerIssue.value?launchIssue.value:'')||
  (!preparing.value?props.error:''));
watch(preparing,value=>{
 if(waitingTimer)clearInterval(waitingTimer);waitingTimer=undefined;
 if(value){const began=Date.now();elapsedSeconds.value=0;waitingTimer=setInterval(()=>{elapsedSeconds.value=Math.floor((Date.now()-began)/1000);},1000);}
});
onBeforeUnmount(()=>{if(waitingTimer)clearInterval(waitingTimer);});
function composerFeedback(message:string){composerIssue.value=message;launchIssue.value=message;}
const mapSelection = ref<{team:string;name:string}|null>(null);
const mapPickLabel = ref<string|null>(null);
function beginMapPick(label?:string) {mapPickLabel.value=label??mapSelection.value?.name??'部队';minimized.value=true;}
function cancelMapPick() {mapPickLabel.value=null;minimized.value=false;}
type ComposerSource = 'historical' | 'synthetic';
const composerBusy = ref<ComposerSource | ''>('');
const cancellingDraft = ref(false);
let composerGeneration = 0;
const stopAfterPreparation = ref(false);
function composerStatus(source:ComposerSource, label:string) {
  if (!label && composerBusy.value !== source) return;
  composerGeneration++;
  if (label && !starting.value) stopAfterPreparation.value = false;
  cancellingDraft.value = false;
  composerBusy.value = label ? source : '';
  if (label) operationDetail.value = label;
  emit('busy',label);
}
async function cancelPreparation() {
  if (!composerBusy.value) return emit('cancel');
  if (cancellingDraft.value) return;
  const current = composerGeneration;
  const owner = composerBusy.value === 'historical' ? historicalComposer.value : composer.value;
  // A completed draft may win the race with cancellation. Still stop the
  // remaining launch steps until the user explicitly starts again.
  if (starting.value) stopAfterPreparation.value = true;
  cancellingDraft.value = true;
  const accepted = await owner?.cancel();
  if (!accepted && current === composerGeneration) cancellingDraft.value = false;
}
const previewSnapshot = computed(() => phase.value === 'configure' && (needsConfiguration.value||needsHistorical.value) && previewWorld.value
  ? {session_id:'scenario-draft-'+draft.mission_id, war_state:previewWorld.value,last_war_state:null} as Snapshot : null);
function placeMap(point:MapPoint) {if(!mapPickLabel.value)return;activeComposer()?.placeSelected(point);cancelMapPick();}
function showScenarioManager(moveFocus = false) {
  emit('engage');
  const shouldFocus = moveFocus || (limitedNoticeSpace.value && minimized.value);
  if (!minimized.value) phase.value = 'select';
  cancelMapPick();
  if (shouldFocus) {
    const trigger = document.activeElement;
    void nextTick(() => {
      if (!minimized.value && !document.querySelector('dialog[open]') &&
          (document.activeElement === trigger || document.activeElement === document.body)) scenarioHeading.value?.focus();
    });
  }
}
defineExpose({ showScenarioManager });
function minimizeScenarioWindow() {
  emit('engage');
  const trigger = document.activeElement;
  minimized.value = true;
  if (limitedNoticeSpace.value) void nextTick(() => {
    const active = document.activeElement;
    if (minimized.value && (active === trigger || active === document.body)) launchMap.value?.querySelector<HTMLElement>('.map-fill')?.focus();
  });
}
watch(productMode, value => {
  draft.simulation_mode = value === 'analysis' ? 'replay' : 'open';
  if (value !== 'analysis') historySourceOnly.value = false;
  customValid.value = true; customConfiguration.value = null;
  configurationDraftId.value=null;syntheticPreview.value=null;mapSelection.value=null;
  if(value==='analysis'){historicalParameters.value=null;historicalValid.value=false;historicalAvailable.value=false;historicalDraftId.value=null;historicalPreview.value=null;}
});
watch([()=>draft.battle,productMode,()=>draft.execution_backend,syntheticBasis,phase,configurationDraftId,historicalDraftId],()=>{launchIssue.value='';composerIssue.value='';mapPickLabel.value=null;if(!starting.value)stopAfterPreparation.value=false;});
function openSourceReader() {
  emit('engage');
  productMode.value = 'analysis';
  launchExecutor.value = 'source';
  phase.value = 'configure';
  focusArchiveStep('configure', () => scenarioHeading.value);
}
function returnToSelection() {
  const fromSourceReader = launchExecutor.value === 'source' && mode.value === 'catalog';
  phase.value = 'select';
  if (fromSourceReader) focusArchiveStep('select', () => fixedReaderButton.value ?? scenarioHeading.value);
}
const afsimBlocker = computed(() => executorUnavailable('afsim', props.health, props.healthChecking));
const engineBlocker = computed(() => executorUnavailable(launchExecutor.value, props.health, props.healthChecking));
const plannerBlocker = computed(() => executorUnavailable('narrative', props.health, props.healthChecking));
const afsimReady = computed(() => !afsimBlocker.value);
const runtimeLabel = computed(() => {
  if (props.healthChecking) return '正在检查运行状态';
  if (!props.health || props.health.status !== 'ok') return '运行状态未知';
  if (modelConfigurationProblem(props.health)) return 'DSH · 模型配置不可用';
  if (props.health.runtime?.connected === true && props.health.runtime.enabled === true) return 'DSH · Native已连接';
  if (props.health.runtime?.enabled === true) return 'DSH · 原生插件待启动';
  if (props.health.runtime?.enabled === false) return 'DSH · JSON兼容模式';
  return 'DSH · 未报告运行模式';
});
const messages = ref<{ role: string; content: string }[]>([]);
const question = ref('');
const planning = ref(false);
const planError = ref('');
const sources = ref<{ source: string; section: string }[]>([]);
const ready = ref(false);
const steps = computed(() => stepOptions(draft.time_step));
watch(() => draft.simulation_mode, value => { if (value === 'replay') {
  draft.use_rag = true; draft.use_adjudicator = false;
} });
const needsConfiguration = computed(() => productMode.value === 'synthetic');
const needsHistorical = computed(() => productMode.value === 'historical'||productMode.value==='synthetic'&&!compatibility.value);
const analysisScenario = computed(() => draft.battle ? `${draft.battle}。严格史料事件重现；未载部署、钟点与逐帧损失保持未知。` : '');
const scenarioText = computed(() => productMode.value === 'analysis' ? analysisScenario.value : draft.scenario);
const launchesArchive = computed(() => launchExecutor.value==='source' || (productMode.value==='analysis' && launchExecutor.value==='narrative'));
const startDisabled = computed(() => !!engineBlocker.value || !!props.busy || !scenarioText.value.trim() ||
  (launchesArchive.value&&!!props.fixedLaunchFeedback&&props.fixedLaunchFeedback.kind!=='failed'&&props.fixedLaunchFeedback.kind!=='cancelled') ||
  (productMode.value==='analysis'&&(sourceLoading.value||!!sourceError.value||!sourceVersion.value)) ||
  (needsHistorical.value&&!historicalAvailable.value) || (compatibility.value&&!localMission.value));
function submitScenario() {
  if (startDisabled.value || (needsConfiguration.value && (!customValid.value || !configurationDraftId.value))) return false;
  if(needsHistorical.value&&(!historicalValid.value||!historicalDraftId.value||!historicalParameters.value))return false;
  emit('start', { ...draft, synthetic_configuration:needsConfiguration.value?customConfiguration.value:null,
    historical_parameters:productMode.value==='historical'?historicalParameters.value:null,
    historical_source_version:productMode.value==='analysis'?(sourceVersion.value||null):null,
    history_source_only:launchExecutor.value === 'source',
    scenario_draft_id:needsConfiguration.value?configurationDraftId.value:historicalDraftId.value,
    product_mode:productMode.value, scenario:scenarioText.value });
  return true;
}
async function start() {
  if (startDisabled.value||starting.value) return;starting.value=true;
  stopAfterPreparation.value=false;
  launchIssue.value='';operationDetail.value='正在准备配置…';
  try{
  if(needsHistorical.value&&(!historicalValid.value||!historicalDraftId.value)){
    if(!historicalComposer.value||!await historicalComposer.value.prepare()){
      await nextTick();if(!launchIssue.value)launchIssue.value='历史配置未通过校验，请检查所选阶段、必需模型和估计参数。';return;
    }
    await nextTick();
  }
  if (!stopAfterPreparation.value && needsConfiguration.value && (!customValid.value || !configurationDraftId.value)) {
    if (!composer.value || !await composer.value.prepare()) {
      await nextTick();if(!launchIssue.value)launchIssue.value='合成配置未通过校验，请检查名称、人员、装备数量和部署位置。';return;
    }
    await nextTick();
  }
  if (stopAfterPreparation.value) {
    launchIssue.value='已停止启动，未创建战局。请核对当前草稿后再决定是否继续。';
    return;
  }
  if(!submitScenario())launchIssue.value='配置尚未就绪，未创建战局。请修正提示后重试。';
  }catch(e){launchIssue.value=e instanceof Error?e.message:String(e);
  }finally{starting.value=false;}
}
watch([()=>draft.battle,productMode,()=>draft.execution_backend,compatibility,missions], () => {
  draft.mission_id=compatibility.value?(availableMissions.value.some(m=>m.id===draft.mission_id)?draft.mission_id:availableMissions.value[0]?.id??''):'';
},{immediate:true});
watch(()=>historicalDraftId.value,()=>{if(!compatibility.value){customConfiguration.value=null;customValid.value=false;configurationDraftId.value=null;syntheticPreview.value=null;mapSelection.value=null;}});
watch(compatibility,enabled=>{if(!enabled)draft.time_step=sharedStep.value;customConfiguration.value=null;customValid.value=false;configurationDraftId.value=null;syntheticPreview.value=null;mapSelection.value=null;});
watch(()=>draft.mission_id,()=>{if(compatibility.value){customConfiguration.value=null;customValid.value=false;configurationDraftId.value=null;syntheticPreview.value=null;mapSelection.value=null;}});
watch(localMission,m=>{if(m){draft.time_step=normalizeStep(m.time_step);draft.use_adjudicator=true;draft.use_rag=true;}});
watch(() => [draft.battle, draft.simulation_mode, draft.execution_backend, draft.mission_id,productMode.value], () => {
  const text = draft.simulation_mode === 'replay'
    ? analysisScenario.value
    : productMode.value==='historical' ? `${draft.battle}。选择有史料依据的阶段和真实部队，缺载数量与部署单独标注估计；允许改变指挥与结果。`
    : compatibility.value ? `${draft.battle}。兼容代表编组合成教学：单位参考有来源，人数、装备、库存和部署为演习估计，不保证与历史战局为同一初态。`
    : productMode.value==='synthetic' ? `${draft.battle}。从同一份已验证具名历史初态派生合成演习，允许修改人数、装备、部署和编组数量；源历史快照保持只读。`
    : draft.mission_id === '__choose__' ? `${draft.battle}。初态和计算范围待选择。`
    : draft.execution_backend === 'afsim'
      ? `${draft.battle}。根据资料生成局部部署，仅验证运动，不计算交战、战损或补给效果；生成内容不自动视为历史实际部署。`
      : `${draft.battle}。按战役开始时的历史态势部署，保留双方兵力、后勤与地形约束。`;
  if (!draft.scenario || draft.scenario === managedScenario.value) draft.scenario = text;
  managedScenario.value = text;
});
const filtered = computed(() => {
  const term = searchText(query.value).trim();
  return props.battles.filter(b => (family.value !== 'korea' || b.name.startsWith('抗美援朝-')) &&
    (!term || [b.name, ...(b.aliases || [])].some(title => searchText(title).includes(term))))
    .sort((a, b) => (a.name.match(/\d{4}\.\d{2}\.\d{2}/)?.[0] || '').localeCompare(b.name.match(/\d{4}\.\d{2}\.\d{2}/)?.[0] || ''));
});
const selected = computed(() => filtered.value.find(battle => battle.name === draft.battle));
function selectBattle(battle: Battle) {
  emit('engage');
  if (draft.battle === battle.name) return;
  managedScenario.value = '';
  Object.assign(draft, { battle: battle.name, scenario: '', mission_id: '', time_step: productMode.value==='historical'?'30分钟':normalizeStep(battle.time_step || '30分钟'), use_rag: true });
}
function shortName(name: string) { return name.replace(/^抗美援朝-/, '').replace(/-\d{4}.*$/, ''); }
function dates(name: string) { return name.match(/\d{4}[.\d至—-]+/)?.[0] || '历史场景'; }
async function ask() {
  if (!question.value.trim() || planning.value || props.busy || plannerBlocker.value) return;
  const submitted = question.value.trim();
  messages.value.push({ role: 'user', content: submitted });
  question.value = ''; planning.value = true; planError.value = '';
  try {
    const data = await api.planScenario(messages.value.slice(-12));
    messages.value.push({ role: 'assistant', content: data.reply });
    ready.value = data.ready; sources.value = data.sources;
    if (data.ready) Object.assign(draft, { scenario: data.scenario, battle: data.battle, time_step: normalizeStep(data.time_step) });
  } catch (e) { planError.value = String(e); messages.value.pop(); question.value = submitted; }
  finally { planning.value = false; }
}
</script>

<template>
  <main class="launch-screen">
    <div ref="launchMap" class="launch-map" :class="{ 'map-behind-scenario': !minimized, 'map-notices-covered': mapNoticesCovered }" :inert="mapCovered"><MapView :snap="previewSnapshot" :selftest="false" :overview="true" :selected-unit="mapSelection" :picking="previewSnapshot && mapPickLabel ? 'move' : null" @unit-select="(team,name) => activeComposer()?.selectUnit(team,name)" @map-target="placeMap" /></div>
    <div v-if="previewSnapshot && minimized" class="draft-map-prompt" role="status">{{mapPickLabel ? '正在设置 '+mapPickLabel+' · 点击地图放置（计算草稿）' : '想定配置已收起；草稿保持不变'}}<button @click="cancelMapPick">返回配置</button></div>
    <header class="command-bar">
      <div class="product-mark"><img :src="productIconUrl" alt=""><div><strong>GenTactix <span>DSH</span></strong><small>历史战役推演工作台</small></div></div>
      <nav aria-label="应用菜单"><button class="active" @click="showScenarioManager()">想定管理</button><button @click="emit('settings')">模型配置</button><button @click="emit('import')" :disabled="!!busy">导入战局</button><button v-if="canResume" :disabled="openingSaved||!!busy" @click="emit('resume')">返回当前战局</button></nav>
      <div class="connection-state"><i :class="{ online: health?.status === 'ok' }"></i>{{ health?.status === 'ok' ? '后端就绪' : healthChecking ? '正在检查后端' : battles.length ? '目录可读 · 运行状态未知' : '后端未连接' }}</div>
    </header>

    <section v-show="!minimized" class="scenario-window tactical-window" :class="{ 'scenario-select-window': phase === 'select' }" aria-labelledby="scenario-title" @input.capture="emit('engage')">
      <div class="window-heading"><span class="window-index">SCENARIO</span><h1 id="scenario-title" ref="scenarioHeading" tabindex="-1">{{ phase === 'select' ? '创建推演想定' : '确认想定参数' }}</h1><span class="window-count">{{ phase === 'select' ? '01 / 02' : '02 / 02' }}</span><button @click="minimizeScenarioWindow" :disabled="!!busy" aria-label="收起想定窗口">×</button></div>
      <p v-if="error && phase === 'select'" class="launch-error" role="alert">{{ error }} <button @click="emit('reconnect')">重新连接</button></p>
      <div v-if="openingSaved" class="launch-feedback">
        <span role="status">正在读取存档…</span>
        <button type="button" data-testid="manual-open-cancel" @click="emit('cancelManualOpen')">取消读取</button>
      </div>
      <p v-else-if="manualOpenFeedback && phase === 'select'" tabindex="-1" data-testid="manual-open-feedback"
        class="launch-feedback" :class="{ 'launch-failure': manualOpenFeedback.failed }"
        :role="manualOpenFeedback.failed ? 'alert' : 'status'">{{ manualOpenFeedback.message }}</p>
      <div v-if="fixedLaunchFeedback" class="launch-feedback" tabindex="-1" data-testid="fixed-launch-feedback"
        :class="{'launch-failure':fixedLaunchFeedback.kind==='failed'}">
        <span :role="fixedLaunchFeedback.kind==='failed' ? 'alert' : 'status'">{{ fixedLaunchFeedback.message }}</span>
        <button v-if="fixedLaunchFeedback.kind==='wait'" type="button" data-testid="fixed-launch-stop" @click="emit('stopFixedLaunch')">停止等待</button>
        <button v-if="showDocumentaryLaunchCancel" type="button" data-testid="documentary-launch-cancel"
          :disabled="fixedLaunchOffline||cancellingDocumentaryLaunch" @click="emit('cancelDocumentaryLaunch')">{{ cancellingDocumentaryLaunch ? '正在请求取消…' : '取消生成' }}</button>
        <button v-if="fixedLaunchFeedback.kind==='check'" type="button" data-testid="fixed-launch-check"
          :disabled="!!busy||fixedLaunchOffline" @click="emit('checkFixedLaunch')">核对打开结果</button>
        <button v-if="fixedLaunchFeedback.kind==='retry'" type="button" data-testid="fixed-launch-retry"
          :disabled="!!busy||fixedLaunchOffline" @click="emit('retryFixedLaunch')">重试打开原档案</button>
        <button v-if="fixedLaunchFeedback.kind==='retry'" type="button" @click="emit('dismissFixedLaunch')">返回配置</button>
      </div>
      <div v-if="archiveUnavailable === 'missing'" class="launch-feedback launch-failure" tabindex="-1" data-testid="archive-no-longer-saved">
        <span role="status">此存档已不存在。可选择其他存档，或重新导入原文件。</span>
        <button type="button" @click="openSavedList">查看已保存战局</button>
      </div>
      <p v-else-if="archiveUnavailable === 'replaced'" class="launch-error" role="status" tabindex="-1" data-testid="archive-was-replaced">同 ID 已换为另一份存档。请核对后重新打开。</p>
      <div v-else-if="archiveUnavailable === 'unreadable'" class="launch-feedback launch-failure archive-resume-unreadable" data-testid="archive-resume-unreadable">
        <span role="status">上次打开的存档暂无法读取。原文件和上次选择均已保留，恢复文件后可重试。</span>
        <button type="button" :disabled="!!busy" @click="emit('reconnect')">重试打开上次存档</button>
        <button type="button" @click="openSavedList">查看已保存战局</button>
      </div>
      <div v-if="resumeSelectionUnreadable && phase === 'select'" class="launch-feedback launch-failure" data-testid="resume-selection-unreadable">
        <span role="status">无法确认上次打开的是哪份存档。请从列表重新选择。</span>
        <button type="button" @click="openSavedList">查看已保存战局</button>
      </div>
      <BackendRevisionNotice :build="health?.build" class="launch-build-notice" />
      <template v-if="phase === 'select'">
        <div class="creation-modes" role="tablist" aria-label="想定创建方式">
          <button v-for="(item, index) in modeTabs" :key="item.id" :id="'launch-tab-' + item.id" role="tab"
            :aria-controls="'launch-panel-' + item.id" :aria-selected="mode === item.id" :tabindex="mode === item.id ? 0 : -1"
            :class="{ active: mode === item.id }" @click="chooseMode(item.id)" @keydown="switchTab($event, index)">{{ item.label }}
            <span v-if="item.id==='catalog'">{{ battles.length }}</span>
            <span v-else-if="item.id==='recent' && !sessionListLoading && !sessionListUnavailable">{{ recentSessions.length }}</span></button>
        </div>
        <div v-show="mode === 'catalog'" id="launch-panel-catalog" class="catalog-body" role="tabpanel" aria-labelledby="launch-tab-catalog">
          <label class="search-field"><span>搜索</span><input v-model="query" placeholder="名称、别名或年代" aria-label="搜索战役"></label>
          <div class="catalog-filter"><button :class="{ active: family === 'all' }" @click="chooseFamily('all')">全部战役</button><button :class="{ active: family === 'korea' }" @click="chooseFamily('korea')">抗美援朝</button><small>{{ filtered.length }} 项</small></div>
          <div class="battle-list" aria-label="可选战役">
            <button v-for="(b, i) in filtered" :key="b.name" class="battle-option" :class="{ selected: selected?.name === b.name }" :aria-pressed="selected?.name === b.name" @click="selectBattle(b)">
              <span class="battle-index">{{ String(i + 1).padStart(2, '0') }}</span><span><strong>{{ shortName(b.name) }}</strong><small>{{ dates(b.name) }} · 建议 {{ b.time_step || '30分钟' }}/回合</small></span><span class="selection-check">{{ selected?.name === b.name ? '已选' : '选择' }}</span>
            </button>
            <p v-if="catalogState === 'unavailable'" class="empty-catalog" role="alert">暂时无法读取战役目录。<button type="button" @click="emit('refreshCatalog')">重试读取战役目录</button></p>
            <p v-if="catalogState === 'loading' && !battles.length" class="empty-catalog" role="status">正在载入战役目录…</p>
            <p v-else-if="catalogState === 'ready' && !filtered.length" class="empty-catalog">{{ battles.length ? '没有匹配的战役。试试其他关键词，或通过问答创建想定。' : '战役目录暂无资料。' }}</p>
          </div>
          <div class="selection-summary"><small>当前选择</small><strong>{{ selected ? shortName(selected.name) : '请选择一场战役' }}</strong><p>史料、裁决参数与场景范围将随战役载入。</p>
            <button v-if="selected" ref="fixedReaderButton" type="button" :disabled="!!busy" @click="openSourceReader">阅读固定史料</button>
          </div>
        </div>
        <div v-show="mode === 'assistant'" id="launch-panel-assistant" class="assistant-body" role="tabpanel" aria-labelledby="launch-tab-assistant">
          <p class="muted">描述战役、时间范围和关注的问题，助手将整理可编辑的想定草案。</p>
          <div class="planning-messages" aria-live="polite">
            <p v-if="!messages.length" class="assistant-placeholder">例如：以1952年上甘岭为背景，重点观察坑道补给与炮兵协同，每15分钟推进一次。</p>
            <article v-for="(m, i) in messages" :key="i" :class="m.role"><small>{{ m.role === 'user' ? '你的需求' : '想定助手' }}</small><p>{{ m.content }}</p></article>
            <p v-if="planning" role="status">正在通过DSH整理想定…</p>
          </div>
          <form @submit.prevent="ask" class="planning-input"><label for="scenario-question">你的想定需求</label><textarea id="scenario-question" v-model="question" rows="3" :disabled="planning || !!busy" placeholder="输入历史背景或希望观察的决策…"></textarea><button :disabled="planning || !!busy || !!plannerBlocker || !question.trim()">发送需求</button></form>
          <p v-if="plannerBlocker" class="muted" role="status">{{plannerBlocker}}</p>
          <p v-if="planError" class="bad" role="alert">{{ planError }}</p>
          <small v-if="sources.length" class="muted">本地参考：{{ sources.map(s => s.section).join('、') }}</small>
          <p v-if="ready" class="draft-ready">想定草案已就绪，可进入下一步编辑确认。</p>
        </div>
        <div v-show="mode === 'recent'" id="launch-panel-recent" class="recent-panel" role="tabpanel" aria-labelledby="launch-tab-recent">
          <div class="saved-filter">
            <label for="saved-library-search">搜索已保存战局</label>
            <div class="saved-filter-controls">
              <input id="saved-library-search" ref="savedSearch" v-model="savedQuery" type="search" placeholder="名称、存档编号或版本"
                @input="savedRowFocusNotice = false">
              <button v-if="savedQuery" type="button" @click="clearSavedSearch">清除存档搜索</button>
            </div>
            <p v-if="savedTerms.length" class="saved-filter-count" role="status">
              <template v-if="visibleSaved.length">已匹配 {{ visibleSaved.length }} 份已核验存档。</template>
              <template v-else-if="!matchingUnreadableCount">
                <template v-if="sessionListLoading || sessionListUnavailable">当前已核验的存档中没有匹配项。</template>
                <template v-else-if="unreadableSavedFiles.length">没有匹配的可读战局。另有 {{ unreadableSavedFiles.length }} 份存档暂无法读取，无法核对是否匹配。</template>
                <template v-else>没有匹配的已保存战局。</template>
              </template>
              <template v-if="matchingUnreadableCount">{{ matchingUnreadableCount }} 份编号匹配的存档暂无法读取。请在列表中查看文件详情。</template>
            </p>
            <p v-if="savedRowFocusNotice" class="saved-filter-count" role="status">刚才聚焦的存档已从当前列表移除或替换。请核对列表后重新选择。</p>
          </div>
          <div ref="savedRows" class="recent-battles">
            <p v-if="sessionListLoading" class="empty-catalog" role="status">{{ remainingSessionRestores
              ? '正在核验其余 ' + remainingSessionRestores + ' 份存档，可打开已列出的档案。' : '正在读取存档列表…' }}</p>
            <p v-else-if="sessionStorageUnavailable" role="alert" data-testid="archive-storage-unavailable">本机存档目录暂不可读。恢复目录后可重试，无需重启。</p>
            <p v-else-if="sessionListUnavailable && remainingSessionRestores" class="empty-catalog" role="alert"
              data-testid="saved-list-incomplete">其余 {{ remainingSessionRestores }} 份存档尚未核验。可以重试读取，或先打开已列出的档案。</p>
            <p v-else-if="sessionListUnavailable" role="alert">暂时无法刷新存档列表。</p>
            <details v-if="startupRestoreErrors?.length" class="empty-catalog">
              <summary>本次启动有 {{ startupRestoreErrors.length }} 份存档未能恢复，原文件已保留</summary>
              <ul><li v-for="filename in startupRestoreErrors" :key="filename"><span>{{ filename }}</span><span v-if="startupRestoreReasons?.[filename]"> · {{ startupRestoreReasons[filename] }}</span></li></ul>
            </details>
            <details v-if="failedCheckpoints.length" class="empty-catalog" data-testid="archive-checkpoint-issues">
              <summary>有 {{ failedCheckpoints.length }} 份存档暂无法读取，原文件未改动</summary>
              <ul><li v-for="[filename, reason] in failedCheckpoints" :key="filename">{{ filename }} · {{ reason }}</li></ul>
            </details>
            <section v-if="pendingFixedDeletes?.length" class="empty-catalog pending-deletions" data-testid="pending-fixed-deletions" aria-label="待核对的删除结果">
              <p>有 {{ pendingFixedDeletes.length }} 项删除结果待核对。核对不会再次删除。</p>
              <ul><li v-for="saved in pendingFixedDeletes" :key="saved.session_id + saved.archive_identity?.instance">
                <button type="button" :disabled="!!busy" :aria-describedby="'pending-delete-' + saved.archive_identity?.instance"
                  @click="emit('deleteSession',saved)">核对 {{ saved.session_id }}</button>
                <span :id="'pending-delete-' + saved.archive_identity?.instance" :title="saved.scenario">{{ saved.scenario }}</span>
              </li></ul>
            </section>
            <p v-if="!savedTerms.length && !recentSessions.length && !startupRestoreErrors?.length && !failedCheckpoints.length && !pendingFixedDeletes?.length && !sessionListLoading && !sessionListUnavailable" class="empty-catalog">暂无已保存战局。可从战役资料库或问答生成开始新的推演。</p>
            <article v-for="s in visibleSaved" :key="savedRowKey(s)" class="saved-battle" :data-session-id="s.session_id">
              <button class="open-battle" :disabled="!!busy" @click="emit('resumeSession', s)"><span><strong>{{ s.scenario }}</strong><small>{{ savedProgressLabel(s) }} · {{ s.session_id }}</small></span><span>打开战局 →</span></button>
              <button class="delete-battle" :disabled="!!busy" :aria-label="`删除战局 ${s.session_id}`" @click="emit('deleteSession', s)">删除</button>
            </article>
          </div>
        </div>
        <footer class="window-footer">
          <span>{{ mode === 'recent' ? '恢复保存的态势、回合与分析记录' : '选定想定后，再配置推演规则' }}</span>
          <button v-if="mode === 'recent'" type="button" :disabled="!!busy" :aria-disabled="sessionListLoading"
            @click="emit('refreshSessions')">{{ sessionListUnavailable ? '重试读取存档' : '刷新存档列表' }}</button>
          <button v-else class="primary" :disabled="!!busy || planning || (mode === 'catalog' ? !selected : !ready)" @click="phase = 'configure'">继续配置 <span>→</span></button>
        </footer>
      </template>
      <template v-else>
        <div class="scenario-form">
          <label for="draft-scenario">{{ productMode === 'analysis' ? '固定史料说明' : '想定与推演目标' }}</label>
          <textarea v-if="productMode === 'analysis'" id="draft-scenario" :value="analysisScenario" rows="3" readonly aria-describedby="analysis-clock-note"></textarea>
          <textarea v-else id="draft-scenario" v-model="draft.scenario" rows="6" :disabled="!!busy"></textarea>
          <p v-if="productMode === 'analysis'" id="analysis-clock-note" class="muted">说明与事件按所选档案生成。回溯按史料条目推进，不使用自定义回合跨度。</p>
          <div class="config-row"><div><label for="draft-battle">关联战役资料</label><select id="draft-battle" v-model="draft.battle" :disabled="!!busy"><option value="">请选择战役资料</option><option v-for="b in battles" :key="b.name" :value="b.name">{{ b.name }}</option></select></div><div v-if="productMode !== 'analysis'"><label for="draft-step">回合跨度</label><select id="draft-step" v-model="draft.time_step" :disabled="!!busy||!!localMission"><option v-for="step in steps" :key="step">{{ step }}</option></select></div></div>
          <label for="draft-executor">执行方式</label>
          <select id="draft-executor" data-testid="execution-backend" v-model="launchExecutor" :disabled="!!busy">
            <option value="narrative">{{productMode==='analysis'?'DSH 史料讲解':'DSH 独立推演（不启动AFSIM）'}}</option>
            <option value="afsim" :disabled="!afsimReady">{{productMode==='analysis'?'AFSIM 史料重现':'DSH 规划 + AFSIM 计算'}}</option>
            <option v-if="productMode==='analysis'" value="source">仅浏览固定史料（无需模型连接）</option>
          </select>
          <p class="muted" data-testid="executor-scope">{{launchExecutor==='source'?'逐条阅读固定版本中的事件、出处与编制参考。无需 DSH 或 AFSIM。':draft.execution_backend==='afsim'?'AFSIM执行运动和已登记的过程计算，DSH负责规划；回溯分析按来源事件推进。':productMode==='analysis'?'不启动AFSIM。DSH讲解当前来源节点；关键事件与次序保持史实，模型解释单独标识。':'不启动AFSIM。由DSH承担推演；程序保留状态、命令、人员装备账校验，过程结果标为模型估计。'}}</p>
          <p v-if="health?.status !== 'ok' && !healthChecking && launchExecutor !== 'source'" class="gap" role="status">{{engineBlocker}}</p>
          <p v-if="health?.status === 'ok' && !healthChecking && launchExecutor !== 'source' && afsimBlocker"
            class="gap" role="status" data-testid="afsim-verification-gap">{{afsimBlocker}}</p>
          <label for="draft-mode">使用类型</label><select id="draft-mode" v-model="productMode" :disabled="!!busy"><option value="analysis" :disabled="!draft.battle">历史战役回溯分析</option><option value="historical">历史战局推演</option><option value="synthetic" :disabled="!draft.battle">合成教学演习</option></select>
          <template v-if="productMode==='analysis'">
            <label for="replay-source-version">回溯史料版本</label>
            <select id="replay-source-version" ref="sourceVersionSelect" v-model="sourceVersion" :disabled="!!busy||sourceLoading"
              @change="preferredSourceVersion=sourceVersion">
              <option v-if="!sourceVersions.length" value="">{{sourceLoading?'正在读取版本…':'无可读版本'}}</option>
              <option v-for="v in sourceVersions" :key="v.version" :value="v.version">
                {{v.version}}{{v.version===latestSourceVersion?' · '+sourceNewestLabel:''}}{{v.default?' · 兼容默认':''}}
              </option>
            </select>
            <p v-if="sourceLoading" role="status" class="muted">正在读取封存史料版本…</p>
            <p v-if="sourceError" role="alert" class="bad">{{sourceError}}</p>
            <p v-if="unavailableSources.length" role="status" class="muted">
              <span>{{unavailableSources.length}} 个封存版本暂不可读。</span>
              <span v-if="latestSourceUnavailable" data-testid="replay-archive-latest-unavailable">
                <span>最新登记版本 {{latestRegisteredSourceVersion}} 暂不可读。</span>
                <span v-if="latestSourceVersion"> 最新可读为 {{latestSourceVersion}}。</span>
              </span>
            </p>
            <button v-if="!sourceLoading && (sourceError || unavailableSources.length)" ref="sourceRetryButton" type="button"
              :disabled="!!busy" @click="retrySourceVersions">重新读取</button>
            <details v-if="unavailableSources.length" data-testid="unavailable-archive-editions">
              <summary>查看不可读的版号</summary>
              <ul><li v-for="edition in unavailableSources" :key="edition">{{edition}}</li></ul>
            </details>
            <p v-if="preferredSourceUnavailable" role="status" class="muted">
              之前选择的 {{preferredSourceVersion}} 暂不可读。继续时将使用上方当前显示的版本。
            </p>
            <p v-if="selectedArchive" class="muted" data-testid="archive-roster-scope" aria-live="polite">
              {{selectedArchive.version}} · {{selectedArchive.coverage.order_of_battle_complete === true
                ? '本版档案声明全战役编制已收录完整。'
                : selectedArchive.coverage.order_of_battle_complete === false
                  ? '全战役编制尚未收录完整。' : '本版未提供全战役编制完整性说明。'}}
              <span data-testid="archive-deployment-strength">初始部署{{coverageLabel(selectedArchive.coverage.opening_deployment_complete)}}，兵力人数{{coverageLabel(selectedArchive.coverage.strength_complete)}}。</span>
            </p>
            <details v-if="selectedArchive" :open="sourceReviewOpen"
              @toggle="sourceReviewOpen = ($event.currentTarget as HTMLDetailsElement).open">
              <summary>查看本版勘误与目标出处</summary>
              <ArchiveObjectiveComparison v-if="sourceReviewOpen" :battle="draft.battle" :version="selectedArchive.version" />
            </details>
            <details v-if="sourceNotes.length"><summary>所选版本覆盖范围</summary><p v-for="note in sourceNotes" :key="note" class="muted">{{note}}</p></details>
          </template>
          <template v-if="needsConfiguration"><label for="draft-synthetic-basis">合成演习基础</label><select id="draft-synthetic-basis" v-model="syntheticBasis" :disabled="!!busy"><option value="shared">同一历史初态（默认）</option><option value="representative">兼容教学模板（代表编组）</option></select></template>
          <p v-if="needsConfiguration&&!compatibility" class="muted" data-testid="shared-initial-note">先生成并验证与历史战局相同的具名初态；默认完整继承，再在下方修改双方人数、装备、库存、部署与编组数量。源历史事实保持只读。</p>
          <template v-if="compatibility"><p class="muted" data-testid="representative-scope">仅用于合成教学的代表编组；人数、装备与部署为演习估计，不保证与历史战局同一初态，不冒充完整历史部署。</p><label for="draft-mission">兼容教学规则</label><select id="draft-mission" v-model="draft.mission_id" :disabled="!!busy||catalogLoading"><option v-for="m in availableMissions" :key="m.id" :value="m.id">{{m.title}}</option></select><p v-if="missionError" class="bad" role="alert">{{missionError}} <button type="button" @click="loadCompatibleMissions" :disabled="catalogLoading">重新读取兼容模板</button></p></template>
          <p v-if="productMode === 'historical'" class="muted" data-testid="initial-capability-note">使用有出处的真实部队与阶段，允许改变决策和历史结果。缺载数值由专用DSH skill生成并说明估计；完整战役覆盖仍以档案为准，不使用教学代表编组。</p>
          <HistoricalScenarioComposer v-if="productMode!=='analysis'" v-show="needsHistorical" ref="historicalComposer" :battle="draft.battle" :purpose="productMode" :time-step="compatibility?sharedStep:draft.time_step" :execution-backend="draft.execution_backend" :native-runtime-enabled="health?.runtime?.enabled === true" :busy="!!busy || !!engineBlocker" @change="historicalParameters=$event" @valid="historicalValid=$event" @available="historicalAvailable=$event" @draft-id="historicalDraftId=$event" @preview="historicalPreview=$event" @selection="mapSelection=$event" @pick-map="beginMapPick" @busy="composerStatus('historical',$event)" @feedback="needsHistorical&&composerFeedback($event)" @status="needsHistorical&&(operationDetail=$event)" />
          <ScenarioComposer v-if="needsConfiguration&&(compatibility?!!localMission:historicalValid&&!!historicalDraftId)" :key="compatibility?'legacy-'+draft.mission_id:historicalDraftId??''" ref="composer" :mission-id="compatibility?draft.mission_id:''" :source-draft-id="compatibility?undefined:historicalDraftId??undefined" :execution-backend="draft.execution_backend" :busy="!!busy || !!engineBlocker" @change="customConfiguration=$event" @valid="customValid=$event" @draft-id="configurationDraftId=$event" @preview="syntheticPreview=$event" @selection="mapSelection=$event" @pick-map="beginMapPick" @busy="composerStatus('synthetic',$event)" @feedback="composerFeedback" />
          <p v-if="!needsHistorical" class="muted">{{ draft.simulation_mode === 'replay' ? '按审订史料逐事件重现，关键节点与顺序必须符合史实。DSH不能改写事件；未载部署、轨迹和逐帧损失保持未知。回溯不接受改写史实的作战命令。' : compatibility ? '兼容模板经DSH skill配置和所选引擎验证后创建；交战、战损与补给按已登记规则执行，演习结果允许偏离历史。' : '过程由DSH生成，允许偏离历史结果。' }}</p>
          <template v-if="productMode !== 'analysis'">
            <label class="rule-option"><input type="checkbox" v-model="draft.use_rag" :disabled="!!busy"><span><strong>本地史料约束</strong><small>检索关联战役资料，并保留来源</small></span></label>
            <label class="rule-option"><input type="checkbox" v-model="draft.use_adjudicator" :disabled="!!busy"><span><strong>确定性几何裁决</strong><small>开放推演裁决机动、接触、补给和包围；史料重现不重新裁决</small></span></label>
          </template>
          <p v-if="launchExecutor !== 'source'" class="muted">当前模型：{{ health?.model || '尚未连接' }} · 生成后进入推演工作台。</p>
        </div>
        <div v-if="preparing && fixedLaunchFeedback?.kind!=='wait'" class="launch-feedback" data-testid="launch-feedback" role="status" aria-live="polite"><span class="waiting-dot" aria-hidden="true"></span><span>{{cancellingDraft ? '正在取消，请等待操作结果。' : operationDetail||busy||'正在准备配置…'}}<small>已等待 {{elapsedSeconds}} 秒 · {{stopAfterPreparation || cancellingDraft ? '不会自动启动' : '结果返回后自动继续'}}</small></span></div>
        <div v-if="launchFailure" class="launch-feedback launch-failure" data-testid="launch-error" role="alert"><span>{{launchFailure}}</span><button v-if="configurationError" type="button" @click="emit('settings')">打开模型配置</button></div>
        <div v-if="!preparing && stopAfterPreparation && !launchFailure" class="history-next-hint" role="status" data-testid="draft-stopped">本次启动已停止，未创建战局。请核对上方草稿状态。</div>
        <div v-else-if="!preparing && !stopAfterPreparation" class="history-next-hint" role="status">{{needsHistorical&&!historicalAvailable?(operationDetail||'请完成上方范围选择，并核对所选历史资料。'):(needsConfiguration&&!configurationDraftId)||(needsHistorical&&!historicalDraftId)?'下一步会生成或重新验证当前配置，完成后创建战局。':productMode==='analysis'?'下一步按来源节点启动回溯分析。':'下一步由所选引擎创建并初始化战局。'}}</div>
        <footer class="window-footer"><button v-if="!busy" @click="returnToSelection">返回选择</button><button v-else-if="fixedLaunchFeedback?.kind!=='wait'" :disabled="cancellingDraft || (!composerBusy && !canCancelSession)" @click="cancelPreparation">{{cancellingDraft ? '取消中…' : composerBusy ? '取消想定操作' : '取消初始化'}}</button><button class="primary" data-testid="launch-start" @click="start" :disabled="startDisabled||starting">{{ busy||starting ? '正在处理…' : (needsConfiguration&&!configurationDraftId)||(needsHistorical&&!historicalDraftId) ? '生成/验证配置并进入 →' : productMode === 'analysis' ? '进入回溯分析' : '创建并进入推演' }}</button></footer>
      </template>
    </section>
    <footer class="launch-status"><span>沈阳理工大学装备工程学院深度学习实验室</span><span role="status" data-testid="launch-runtime-status">{{ runtimeLabel }}</span><button :disabled="healthChecking || !!busy" type="button" @click="emit('refreshHealth')">重新检查运行状态</button><a href="https://github.com/pystrategylab/Gentactix" target="_blank" rel="noopener noreferrer">致谢 pystrategylab / Gentactix</a></footer>
  </main>
</template>

<style scoped>
#scenario-title:focus-visible{outline:2px solid var(--accent);outline-offset:4px;}
.pending-deletions{padding:12px;}
.pending-deletions p{margin:0 0 8px;}
.pending-deletions ul{display:grid;gap:6px;margin:0;padding:0;list-style:none;}
.pending-deletions li{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:8px;}
.pending-deletions li span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.launch-feedback{padding:12px 24px;border-top:1px solid var(--line);background:#102c3e;color:#c5e4ed;font-size:12px;line-height:1.6;flex-shrink:0;display:flex;align-items:center;gap:10px;overflow-wrap:anywhere;max-height:140px;overflow-y:auto;}
.launch-feedback small{display:block;color:var(--muted);font-size:11px;}
.launch-failure{background:#3b2227;color:#ffd0c8;align-items:flex-start;}
.launch-failure>span{flex:1;min-width:0;}.launch-failure button{flex-shrink:0;font-size:11px;}
.waiting-dot{width:7px;height:7px;border-radius:50%;background:#6dd3d0;flex-shrink:0;animation:launch-wait 1.5s ease-in-out infinite;}
.launch-status button{font-size:inherit;padding:2px 8px;min-height:24px;}
.window-footer button[aria-disabled='true']{opacity:.45;cursor:default;}
@keyframes launch-wait{50%{opacity:.35;}}
@media(prefers-reduced-motion:reduce){.waiting-dot{animation:none;}}
.history-next-hint {padding:10px 24px;border-top:1px solid var(--line);color:var(--muted);font-size:12px;flex-shrink:0;}
@media(max-width:600px){.history-next-hint{padding:9px 14px;}.launch-feedback{padding:10px 14px;}.launch-failure{flex-wrap:wrap;}.archive-resume-unreadable>span{flex-basis:100%;}}
.draft-map-prompt {position:absolute;top:80px;left:50%;transform:translateX(-50%);z-index:900;max-width:85vw;padding:12px 16px;background:#102a3a;color:#c8dfe8;border:1px solid #416779;border-radius:8px;font-size:12px;display:flex;align-items:center;gap:12px;}.draft-map-prompt button{white-space:nowrap;}
</style>
