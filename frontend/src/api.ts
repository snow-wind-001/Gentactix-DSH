import type {SavedSession} from "./savedSession";
import type {ResumeSelection} from './resumeSelection';
import type {DocumentaryLaunch, FixedLaunch} from './fixedLaunchTicket';
import type {FixedImportTicket} from './fixedImportTicket';
import type {FixedDeleteTicket} from './fixedDeleteTicket';
import { SESSION_EXPORT_DIGEST_HEADER, SESSION_EXPORT_IDENTITY_HEADER, validateArchiveDownload,
  verifyArchiveDownloadIdentity } from './sessionTransfer';
import type { Battle, CausalAnalysis, CounterfactualResult, Health, Snapshot, LlmConfig, MissionDefinition, RuntimeProgress,
  CommandView, CommandRevision, OrderDraft, MapPoint, CommandProposal, UnitDecision, ImportPreview, FixedArchiveIdentity } from "./types";

export interface DesktopBackendStatus {
  phase: 'ready' | 'offline' | 'restarting';
  reason: '' | 'exited' | 'start_failed' | 'start_timeout' | 'occupied' | 'stopping';
  canRestart: boolean;
}
declare global {
  interface Window { gentactix?: {
    backendUrl: string;
    desktopChrome?: boolean;
    windowAction?: (action: string) => Promise<boolean | void>;
    backendStatus?: () => Promise<DesktopBackendStatus | null>;
    restartBackend?: () => Promise<DesktopBackendStatus | null>;
    readResumeId?: () => Promise<ResumeSelection | null | undefined | 'unreadable'>;
    writeResumeId?: (selection: ResumeSelection | null) => Promise<boolean>;
    clearResumeIfSelected?: (selection: ResumeSelection) => Promise<boolean>;
    readPendingFixedLaunch?: () => Promise<FixedLaunch | null>;
    writePendingFixedLaunch?: (ticket: FixedLaunch) => Promise<boolean>;
    clearPendingFixedLaunch?: (launchId: string) => Promise<boolean>;
    readPendingDocumentaryLaunch?: () => Promise<DocumentaryLaunch | null>;
    writePendingDocumentaryLaunch?: (ticket: DocumentaryLaunch) => Promise<boolean>;
    clearPendingDocumentaryLaunch?: (launchId: string) => Promise<boolean>;
    readPendingDocumentaryAnnotation?: (key: string) => Promise<string | null>;
    writePendingDocumentaryAnnotation?: (key: string, requestId: string) => Promise<boolean>;
    clearPendingDocumentaryAnnotation?: (key: string, requestId: string) => Promise<boolean>;
    readPendingFixedImport?: () => Promise<FixedImportTicket | null>;
    writePendingFixedImport?: (ticket: FixedImportTicket) => Promise<boolean>;
    clearPendingFixedImport?: (sessionId: string, requestId: string) => Promise<boolean>;
    readPendingFixedDeletes?: () => Promise<FixedDeleteTicket[]>;
    writePendingFixedDelete?: (ticket: FixedDeleteTicket) => Promise<boolean>;
    clearPendingFixedDelete?: (ticket: FixedDeleteTicket) => Promise<boolean>;
    onBackendState?: (callback: (status: DesktopBackendStatus) => void) => () => void;
    onMenuAction?: (callback: (action: 'open-llm-settings' | 'new-scenario') => void) => () => void;
  } }
}

// Packaged Electron sets an explicit loopback endpoint through preload.  A
// static/browser build may be served on an isolated QA port, so allow an
// explicit `?backend=http://127.0.0.1:<port>` override without changing the
// packaged default or exposing provider credentials in the URL.
const queryBackend = new URLSearchParams(window.location.search).get('backend');
function localBackendOverride(value: string | null): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    if (!['http:', 'https:'].includes(url.protocol) || !['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname)) return null;
    return url.origin;
  } catch { return null; }
}
const workbenchOrigin = window.document?.querySelector('meta[name="gentactix-api"][content="same-origin"]')
  ? window.location.origin : null;
const BASE = (window.gentactix?.backendUrl ?? workbenchOrigin ?? localBackendOverride(queryBackend) ?? "http://127.0.0.1:8700").replace(/\/$/, '');
export { BASE as resumeBackendAddress };

export class ApiError extends Error {
  constructor(public readonly status: number, detail: string, public readonly configurationId?:string,
    public readonly assemblyProgress?:import('./types').HistoricalAssemblyProgress,
    public readonly code?:string, public readonly sessionId?:string|null,
    public readonly launchId?:string|null, public readonly deleteRequestId?:string|null,
    public readonly importRequestId?:string|null) { super(detail); this.name = 'ApiError'; }
}

function responseError(status: number, text: string): ApiError {
  let detail = text,configurationId:string|undefined,assemblyProgress:import('./types').HistoricalAssemblyProgress|undefined,code:string|undefined;
  let sessionId: string | null | undefined;
  let launchId: string | null | undefined;
  let deleteRequestId: string | null | undefined;
  let importRequestId: string | null | undefined;
  try {
    const raw=JSON.parse(text).detail??text;
    detail=typeof raw==='object'&&typeof raw?.message==='string'?raw.message:String(raw);
    if (typeof raw?.code === 'string') code = raw.code;
    if (raw && typeof raw === 'object' && Object.prototype.hasOwnProperty.call(raw,'session_id'))
      sessionId = typeof raw.session_id === 'string' && /^[a-f0-9]{12}$/.test(raw.session_id) ? raw.session_id : null;
    if (raw && typeof raw === 'object' && Object.prototype.hasOwnProperty.call(raw,'launch_id'))
      launchId = typeof raw.launch_id === 'string' && /^[a-f0-9]{32}$/.test(raw.launch_id) ? raw.launch_id : null;
    if (raw && typeof raw === 'object' && Object.prototype.hasOwnProperty.call(raw,'delete_request_id'))
      deleteRequestId = typeof raw.delete_request_id === 'string' && /^[a-f0-9]{32}$/.test(raw.delete_request_id) ? raw.delete_request_id : null;
    if (raw && typeof raw === 'object' && Object.prototype.hasOwnProperty.call(raw,'import_request_id'))
      importRequestId = typeof raw.import_request_id === 'string' && /^[a-f0-9]{32}$/.test(raw.import_request_id) ? raw.import_request_id : null;
    if(typeof raw?.configuration_id==='string'&&/^[a-f0-9]{32}$/.test(raw.configuration_id))configurationId=raw.configuration_id;
    if(typeof raw?.assembly_id==='string'&&/^[a-f0-9]{32}$/.test(raw.assembly_id)&&raw.assembly_progress?.id===raw.assembly_id)assemblyProgress=raw.assembly_progress;
  } catch { /* 保留原文 */ }
  return new ApiError(status, detail, configurationId,assemblyProgress,code,sessionId,launchId,deleteRequestId,importRequestId);
}

async function requestText(method: string, path: string, payload?: unknown, signal?: AbortSignal, cache?: RequestCache,
  headers?: Record<string,string>): Promise<string> {
  const res = await fetch(BASE + path, {
    method,
    headers: { "Content-Type": "application/json", ...headers },
    body: payload === undefined ? undefined : JSON.stringify(payload),
    signal,
    cache,
  });
  const text = await res.text();
  if (!res.ok) throw responseError(res.status, text);
  return text;
}

async function request<T>(method: string, path: string, payload?: unknown, signal?: AbortSignal, cache?: RequestCache,
  headers?: Record<string,string>): Promise<T> {
  return JSON.parse(await requestText(method,path,payload,signal,cache,headers)) as T;
}

async function readDesktopExport(body: ReadableStream<Uint8Array>, signal?: AbortSignal,
  onBytes?: (received: number) => void) {
  // Electron can abort blob() while consuming a streamed response even when
  // the original network body is readable. Assemble the completed bytes
  // after reading that body directly, before hashing or handing it to save.
  const reader = body.getReader();
  const parts: BlobPart[] = [];
  let received = 0;
  try {
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      signal?.throwIfAborted();
      // Fetch streams supply ordinary, non-shared buffers.
      parts.push(value as Uint8Array<ArrayBuffer>);
      received += value.byteLength;
      onBytes?.(received);
    }
    signal?.throwIfAborted();
    return new Blob(parts,{type:'application/json'});
  } finally {
    reader.releaseLock();
  }
}

async function exportFile(sid:string, compact=true, signal?:AbortSignal,
  onBytes?:(received:number) => void,
  archive?:{instance?:string;datasetHash:string},
  onBodyComplete?:() => void):Promise<{blob:Blob;filename:string}> {
  const query = new URLSearchParams();
  if (compact) query.set('compact', 'true');
  if (archive?.instance) query.set('expected_archive_instance', archive.instance);
  if (archive) query.set('expected_dataset_hash', archive.datasetHash);
  const response=await fetch(`${BASE}/api/sessions/${sid}/export${query.size ? '?' + query : ''}`,
    {signal, ...(archive ? {cache:'no-store'} : {})});
  if (!response.ok) throw responseError(response.status, await response.text());
  if (response.headers.get('content-type')?.split(';')[0].trim().toLowerCase() !== 'application/json') {
    void response.body?.cancel().catch(() => {});
    throw new Error('服务器没有返回 JSON 存档。');
  }
  let identityVerified: boolean;
  try { identityVerified = verifyArchiveDownloadIdentity(response.headers.get(SESSION_EXPORT_IDENTITY_HEADER), sid, archive); }
  catch (reason) {
    void response.body?.cancel().catch(() => {});
    throw reason;
  }
  onBytes?.(0);
  let blob: Blob;
  try {
    if (window.gentactix?.backendUrl && response.body) {
      blob = await readDesktopExport(response.body,signal,onBytes);
    } else {
      let received = 0;
      const tracked = response.body && onBytes ? response.body.pipeThrough(new TransformStream<Uint8Array, Uint8Array>({
        transform(chunk, controller) {
          received += chunk.byteLength;
          onBytes(received);
          controller.enqueue(chunk);
        },
      }), {signal}) : null;
      blob = tracked ? await new Response(tracked, {headers:{'Content-Type':'application/json'}}).blob() : await response.blob();
    }
  } catch (error) {
    // Some engines report a severed response as an AbortError even though the
    // user did not cancel and the caller's idle timer has not fired.
    signal?.throwIfAborted();
    throw new Error('下载中断，未保存文件。请重试。', {cause:error});
  }
  signal?.throwIfAborted();
  onBodyComplete?.();
  await validateArchiveDownload(blob, sid, response.headers.get(SESSION_EXPORT_DIGEST_HEADER), signal,
    identityVerified, archive?.datasetHash);
  const disposition=response.headers.get('Content-Disposition')??'';
  const encoded=/filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const ascii=/filename="([^"]+)"/i.exec(disposition);
  let filename=ascii?.[1]??`GenTactix_${sid}.json`;
  if(encoded){try{filename=decodeURIComponent(encoded[1]);}catch{/* Use ASCII fallback. */}}
  return {blob,filename};
}

function archivalQuery(digest: string, instance?: string) {
  return new URLSearchParams({dataset_hash:digest, ...(instance ? {expected_archive_instance:instance} : {})});
}

type DocumentaryAnnotationBinding = {turn: number; archive?: FixedArchiveIdentity | null};

function documentaryAnnotationFields(binding?: DocumentaryAnnotationBinding) {
  if (!binding) return {};
  return {expected_turn: binding.turn, ...(binding.archive ? {
    expected_archive_instance: binding.archive.instance, expected_dataset_hash: binding.archive.dataset_hash,
  } : {})};
}

type ProgressResponse = {session_id?: string; active:boolean; progress:RuntimeProgress; operation_id?:string|null;
  archive_identity?:FixedArchiveIdentity|null; archive_delete_pending?:boolean;
  completed_operation?:Omit<import('./types').RuntimeOperation,'outcome'>|null;
  failed_operation?:Omit<import('./types').RuntimeOperation,'outcome'>|null;
  last_operation?:import('./types').RuntimeOperation|null};
async function readSessionProgress(sid: string, signal?: AbortSignal, checkDeletion = false) {
  const response = await request<ProgressResponse>('GET',`/api/sessions/${sid}/progress${checkDeletion ? '?check=deletion' : ''}`,
    undefined,signal,'no-store');
  if (typeof response?.active !== 'boolean' || (response.session_id !== undefined && response.session_id !== sid))
    throw new Error('后台状态与当前档案不一致。');
  return response;
}

export const api = {
  archivalPosition: (id: string, digest: string, signal?: AbortSignal, instance?: string) =>
    request<{ readonly: boolean; session_id: string; dataset_hash: string; committed_cursor: number;
      archive_identity?: FixedArchiveIdentity | null }>('GET',
      `/api/sessions/${id}/history-position?${archivalQuery(digest,instance)}`, undefined, signal, 'no-store'),
  archivalReviewSources: (id: string, digest: string, signal?: AbortSignal, instance?: string) =>
    request<import('./types').ArchivalReviewSourceIndex>('GET',
      `/api/sessions/${id}/history-review-sources?${archivalQuery(digest,instance)}`, undefined, signal, 'no-store'),
  archivalParentReviews: (id: string, digest: string, signal?: AbortSignal, instance?: string) =>
    request<import('./types').ArchivalParentReviewIndex>('GET',
      `/api/sessions/${id}/history-parent-reviews?${archivalQuery(digest,instance)}`, undefined, signal, 'no-store'),
  archivalEvent: (id: string, cursor: number, digest: string, signal?: AbortSignal, instance?: string) =>
    request<import('./types').ArchivalEventPreview>('GET',
      `/api/sessions/${id}/history-events/${cursor}?${archivalQuery(digest,instance)}`, undefined, signal, 'no-store'),
  objectiveBranch:(sid:string,world_version:string)=>request<Snapshot>('POST',`/api/sessions/${sid}/objective-branch`,{world_version}),
  phaseCandidates:(sid:string)=>request<import('./types').PhaseCandidates>('GET',`/api/sessions/${sid}/phase-continuation`),
  previewPhase:(sid:string,draft_id:string,world_version:string)=>request<{handoff:{carried:{name:string;current:number;casualties:number}[];entered:{name:string}[];exited:{name:string}[]};start:string;units:number;organization_revision:number;command_revision:number;command_handoff:{carried:{command_id:string}[];blocked:{command_id:string;reason:string}[];terminated:{command_id:string;reason:string}[];exited_members:{group_id:string;leaf_key:string}[];initial_command?:import('./types').InitialCommandHandoff}}> ('POST',`/api/sessions/${sid}/phase-continuation/preview`,{draft_id,world_version}),
  continuePhase:(sid:string,draft_id:string,world_version:string,revisions?:{organization_revision:number;command_revision:number})=>request<Snapshot>('POST',`/api/sessions/${sid}/phase-continuation`,{draft_id,world_version,...revisions}),
  historicalInitial:(battle:string,signal?:AbortSignal,version?:string)=>request<import('./types').HistoricalInitialPreview>(
    'GET',`/api/historical-initial?battle=${encodeURIComponent(battle)}${version?'&version='+encodeURIComponent(version):''}`,undefined,signal),
  historicalArchives: (battle: string, signal?: AbortSignal) => request<import('./types').HistoricalArchiveInventory>(
    'GET', `/api/history-archives?battle=${encodeURIComponent(battle)}`, undefined, signal),
  historicalArchiveComparison: (battle: string, boundVersion: string, window?: {id:string;version:string}, signal?: AbortSignal) =>
    request<import('./types').HistoricalArchiveComparison>('GET',
      '/api/history-archives/comparison?' + new URLSearchParams({
        battle, bound_version:boundVersion, ...(window ? {window_id:window.id, window_version:window.version} : {}),
      }).toString(), undefined, signal),
  historicalWindowEntry: (number:number, window:{id:string;version:string}, source:{version:string;hash:string}, signal?:AbortSignal) =>
    request<import('./types').HistoricalWindowEntry>('GET',
      `/api/history-archives/window-entry/${number}?` + new URLSearchParams({window_id:window.id,
        window_version:window.version,source_version:source.version,source_pack_hash:source.hash}).toString(), undefined, signal),
  historicalWindowSharedDocument: (number:number, documentId:string, window:{id:string;version:string},
    source:{version:string;hash:string}, signal?:AbortSignal) =>
    request<import('./types').HistoricalWindowEntry & {document_id:string}>('GET',
      `/api/history-archives/window-shared-document/${number}?` + new URLSearchParams({window_id:window.id,
        window_version:window.version,source_version:source.version,source_pack_hash:source.hash,
        document_id:documentId}).toString(), undefined, signal),
  historicalScenarioBasis:(battle:string,phase?:string,signal?:AbortSignal,version?:string,termination_mode?:'objectives'|'deadline',force_scope:'phase'|'campaign'='phase',campaign_window_id?:string,campaign_window_version?:string)=>request<import('./types').HistoricalScenarioBasis>(
    'GET',`/api/historical-scenarios/basis?battle=${encodeURIComponent(battle)}${phase?'&phase_id='+encodeURIComponent(phase):''}${version?'&version='+encodeURIComponent(version):''}${termination_mode?'&termination_mode='+termination_mode:''}&force_scope=${force_scope}${campaign_window_id?'&campaign_window_id='+encodeURIComponent(campaign_window_id):''}${campaign_window_version?'&campaign_window_version='+encodeURIComponent(campaign_window_version):''}`,undefined,signal),
  buildHistoricalScenario:(battle:string,phase_id:string,instruction:string,operation_id:string,execution_backend:string,time_step:string,required_models:string[]=[],version?:string,termination_mode:'objectives'|'deadline'='objectives',force_scope:'phase'|'campaign'='phase',campaign_window_id?:string,campaign_window_version?:string,fixed_parameters:import('./types').HistoricalFixedInput[]=[])=>
    request<import('./types').HistoricalScenarioDraft>('POST','/api/historical-scenarios/build',{battle,phase_id,instruction,operation_id,execution_backend,time_step,required_models,version,termination_mode,force_scope,campaign_window_id,campaign_window_version,fixed_parameters}),
  validateHistoricalScenario:(parameters:import('./types').HistoricalParameters,parent_draft_id:string,operation_id:string,execution_backend:string,required_models:string[]=[],fixed_parameters?:import('./types').HistoricalFixedInput[])=>
    request<import('./types').HistoricalScenarioDraft>('POST','/api/historical-scenarios/validate',{parameters,parent_draft_id,operation_id,execution_backend,required_models,fixed_parameters}),
  retryHistoricalLoad:(configuration_id:string,operation_id:string)=>request<import('./types').HistoricalScenarioDraft>(
    'POST','/api/historical-scenarios/retry-load',{configuration_id,operation_id}),
  resumeHistoricalScenario:(assembly_id:string,operation_id:string,rebuild_failed_session=false)=>request<import('./types').HistoricalScenarioDraft>(
    'POST','/api/historical-scenarios/resume',{assembly_id,operation_id,...(rebuild_failed_session?{rebuild_failed_session:true}:{})}),
  readFailedHistoricalRevision:(id:string)=>request<import('./types').HistoricalConfigurationRevision>(
    'GET',`/api/historical-scenarios/assemblies/${id}/revision`),
  readHistoricalScenario:(id:string)=>request<import('./types').HistoricalScenarioDraft>('GET',`/api/historical-scenarios/drafts/${id}`),
  deriveHistoricalScenario:(base_draft_id:string,operation_id:string,execution_backend:string)=>
    request<import('./types').ScenarioBasis & {draft:import('./types').ScenarioDraft}>('POST','/api/scenarios/from-historical',{base_draft_id,operation_id,execution_backend}),
  plottingCatalog:()=>request<{version:string;symbols:import('./militarySymbols').MilitarySymbol[];reference:{independent_examples:number}}>('GET','/api/plotting/catalog'),
  plotting:(sid:string)=>request<import('./types').PlottingView>('GET',`/api/sessions/${sid}/plotting`),
  savePlotting:(sid:string,value:Pick<import('./types').PlottingView,'revision'|'turn'|'world_version'|'items'|'unit_symbols'>)=>request<import('./types').PlottingView>('PUT',`/api/sessions/${sid}/plotting`,value),
  proposePlotting:(sid:string,value:{revision:number;turn:number;world_version:string;text:string;points:MapPoint[]})=>request<import('./types').PlotProposal>('POST',`/api/sessions/${sid}/plotting/propose`,value),
  plottingReferences:(query:string)=>request<{total:number;items:{id:string;name_zh:string;source_pdf_page:number;source_figure:string}[]}>('GET',`/api/plotting/reference?query=${encodeURIComponent(query)}`),
  plottingReferenceSvg:(id:string)=>requestText('GET',`/api/plotting/reference/${encodeURIComponent(id)}.svg`),
  health: (signal?: AbortSignal) => request<Health>("GET", "/api/health", undefined, signal),
  llmConfig: (signal?:AbortSignal) => request<LlmConfig>('GET', '/api/llm/config', undefined, signal, 'no-store'),
  saveLlmConfig: (value: { base_url: string; model: string; api_key: string | null; max_tokens: number; context_window: number; timeout_seconds: number; clear_api_key?: boolean; role_policies?: LlmConfig['role_policies']; max_steps?: number; max_tool_calls?: number; expected_configuration_revision?: string },
    signal?:AbortSignal) => request<LlmConfig>('PUT', '/api/llm/config', value, signal),
  testLlm: (signal?:AbortSignal, revision?:string) =>
    request<{ ok: boolean; model: string; model_catalog_status?: 'listed' | 'unavailable' | 'not_applicable'; configuration_revision?: string }>(
      'POST', '/api/llm/test', revision ? {expected_configuration_revision:revision} : undefined, signal),
  planScenario: (messages: { role: string; content: string }[]) => request<{ reply: string; ready: boolean; scenario: string; battle: string; time_step: string; sources: { source: string; section: string }[] }>('POST', '/api/scenarios/plan', { messages }),
  missions: () => request<{ missions: MissionDefinition[] }>("GET", "/api/missions"),
  syntheticConfiguration: (id: string) => request<import('./types').SyntheticConfiguration>('GET', `/api/missions/${encodeURIComponent(id)}/configuration`),
  scenarioBasis: (id: string) => request<import('./types').ScenarioBasis>('GET', `/api/scenarios/basis/${encodeURIComponent(id)}`),
  buildScenario: (mission_id:string,instruction:string,operation_id:string,execution_backend:'afsim'|'narrative'='afsim',historical_draft_id?:string) => request<import('./types').ScenarioDraft>('POST','/api/scenarios/build',{mission_id,instruction,operation_id,execution_backend,historical_draft_id}),
  validateScenario: (mission_id:string,configuration:import('./types').SyntheticConfiguration,parent_draft_id:string,operation_id:string,execution_backend:'afsim'|'narrative'='afsim') => request<import('./types').ScenarioDraft>('POST','/api/scenarios/validate',{mission_id,configuration,parent_draft_id,operation_id,execution_backend}),
  cancelScenario: (operation_id:string) => request<{ok:boolean}>('POST',`/api/scenarios/operations/${operation_id}/cancel`),
  scenarioProgress: (operation_id:string,signal?:AbortSignal) => request<{active:boolean;cancel_requested:boolean;progress:import('./types').RuntimeProgress|null}>('GET',`/api/scenarios/operations/${operation_id}/progress`,undefined,signal),
  battles: (signal?: AbortSignal) => request<{ battles: Battle[] }>("GET", "/api/battles", undefined, signal),
  corpus: (signal?: AbortSignal) => request<{ files: number; chunks: number; chars: number; dir: string }>("GET", "/api/corpus", undefined, signal),
  sessions: (signal?: AbortSignal) => request<{ startup_restore_errors?: string[]; startup_restore_reasons?: Record<string,string>;
    checkpoint_issues?: Record<string,string>; remaining_restore_count?: number; sessions: (SavedSession & {initialized: boolean})[] }>(
      'GET', '/api/sessions', undefined, signal, 'no-store', {'X-GenTactix-Session-List':'incremental'}),
  previewImport: (payload: Record<string, unknown>, signal?: AbortSignal) =>
    request<ImportPreview>('POST', '/api/sessions/import/preview', payload, signal),
  importSession: (payload: Record<string, unknown>, signal?: AbortSignal) =>
    request<{ session_id: string; turn_count: number; archive_identity?: FixedArchiveIdentity; import_request_id?:string }>(
      'POST', '/api/sessions/import', payload, signal),
  importReceipt: (sid: string, id: string, signal?: AbortSignal) =>
    request<{session_id:string;request_id:string;state:'ready'|'pending'|'missing';
      receipt?:{session_id:string;turn_count:number;archive_identity?:FixedArchiveIdentity;import_request_id?:string}}>(
      'GET', `/api/sessions/import/receipts/${sid}/${id}`, undefined, signal, 'no-store'),
  openImportedSession: (sid: string, archive: FixedArchiveIdentity | undefined, signal?: AbortSignal) =>
    request<Snapshot>('GET', `/api/sessions/${sid}${archive ? '?' + new URLSearchParams({
      expected_archive_instance: archive.instance, expected_dataset_hash: archive.dataset_hash,
    }) : ''}`, undefined, signal, 'no-store'),
  checkArchiveAdvance: (sid: string, archive: FixedArchiveIdentity | undefined, signal?: AbortSignal) =>
    request<Snapshot>('GET', `/api/sessions/${sid}?${new URLSearchParams({check:'advance',...(archive ? {
      expected_archive_instance:archive.instance,expected_dataset_hash:archive.dataset_hash,
    } : {})})}`, undefined, signal, 'no-store'),
  deleteSession: (sid: string, archive?: SavedSession['archive_identity'], signal?: AbortSignal, requestId?: string) =>
    request<{ok: boolean; session_id: string; audit_retained: boolean; delete_request_id?: string;
      deleted_archive_identity?: FixedArchiveIdentity}>('DELETE',
      `/api/sessions/${sid}${archive ? '?' + new URLSearchParams({
        expected_archive_instance: archive.instance, expected_dataset_hash: archive.dataset_hash,
        ...(requestId ? {delete_request_id:requestId} : {}),
      }) : ''}`, undefined, signal),
  checkSessionDeletion: (sid: string, signal: AbortSignal) => readSessionProgress(sid,signal,true),
  openNewFixedArchive: (selection: {launch_id:string; battle:string; source_version:string|null}, signal: AbortSignal) =>
    request<Snapshot>('POST', '/api/sessions/fixed-launch', selection, signal),
  fixedArchiveLaunchStatus: (id: string, signal: AbortSignal) =>
    request<{launch_id:string;state:'pending'|'missing'|'ready';snapshot?:Snapshot}>(
      'GET', `/api/sessions/fixed-launch/${id}`, undefined, signal, 'no-store'),
  openNewDocumentaryArchive: (ticket: DocumentaryLaunch, signal: AbortSignal) =>
    request<Snapshot>('POST', '/api/sessions/documentary-launch', {
      ...ticket.documentary, launch_id:ticket.launch_id, battle:ticket.battle, historical_source_version:ticket.source_version,
      product_mode:'analysis',simulation_mode:'replay',execution_backend:'narrative',history_source_only:false,
    }, signal),
  documentaryArchiveLaunchStatus: (id: string, signal: AbortSignal) =>
    request<{launch_id:string;state:'pending'|'missing'|'ready';operation_id?:string;snapshot?:Snapshot}>(
      'GET', `/api/sessions/documentary-launch/${id}`, undefined, signal, 'no-store'),
  cancelDocumentaryArchiveLaunch: (id: string, operationId: string, signal: AbortSignal) =>
    request<{ok:boolean;accepted:boolean;note:string}>(
      'POST', `/api/sessions/documentary-launch/${id}/cancel`, {operation_id:operationId}, signal),
  createSession: (opts: {
    scenario: string; time_step: string; use_adjudicator: boolean;
    battle: string | null; use_rag: boolean; use_live_intel: boolean;
    use_agent_tools: boolean;
    persist_roles?: boolean;
    agent_mode?: string; simulation_mode?: string; mission_id?: string | null;
    execution_backend?: 'narrative' | 'afsim';
    synthetic_configuration?: import('./types').SyntheticConfiguration | null;
    scenario_draft_id?: string | null;
    product_mode?: 'analysis'|'historical'|'synthetic';
    historical_source_version?:string|null;
    history_source_only?: boolean;
    historical_initial_version?:string|null;
    historical_parameters?: Record<string,unknown> | null;
  }, signal?: AbortSignal) => request<{ session_id: string }>("POST", "/api/sessions", opts, signal),
  init: (sid: string, signal?: AbortSignal) => request<Snapshot>("POST", `/api/sessions/${sid}/init`, undefined, signal),
  next: (sid: string, instruction = "", batch?: CommandRevision & { batch_id: string }) => request<Snapshot>("POST", `/api/sessions/${sid}/next`, { instruction, ...batch }),
  nextHistory: (sid: string, expected_turn: number, signal?: AbortSignal, archive?: FixedArchiveIdentity | null,
    requestId?: string) =>
    request<Snapshot>('POST', `/api/sessions/${sid}/next`, { expected_turn, archive_advance_request_id:requestId, ...(archive ? {
      expected_archive_instance: archive.instance, expected_dataset_hash: archive.dataset_hash,
    } : {}) }, signal),
  nextFixedArchive: (sid: string, expected_turn: number, datasetHash: string, requestId: string,
    instance?: string, signal?: AbortSignal) =>
    request<Snapshot & {archive_advance_request_id?:string}>('POST', `/api/sessions/${sid}/next`, {
      expected_turn, expected_dataset_hash: datasetHash, expected_archive_instance: instance,
      archive_advance_request_id:requestId,
    }, signal, 'no-store'),
  forces:(sid:string)=>request<import('./types').ForceView>('GET',`/api/sessions/${sid}/force-organization`),
  previewFormation:(sid:string,value:import('./types').FormationConversionRequest&{offset?:number;limit?:number;view_version?:string})=>request<import('./types').FormationConversionPreview>('POST',`/api/sessions/${sid}/force-organization/conversion-preview`,value),
  commitFormation:(sid:string,value:import('./types').FormationConversionCommit)=>request<import('./types').FormationConversionResponse>('POST',`/api/sessions/${sid}/force-organization/conversion-commit`,value),
  detachForces:(sid:string,value:import('./types').ForceRevision&{unit_ids:string[];label:string;assumption:string;parent_id?:string|null})=>request<import('./types').ForceView>('POST',`/api/sessions/${sid}/force-organization/detach`,value),
  mergeForces:(sid:string,value:import('./types').ForceRevision&{group_ids:string[];label:string;assumption:string})=>request<import('./types').ForceView>('POST',`/api/sessions/${sid}/force-organization/merge`,value),
  wrapForces:(sid:string,value:import('./types').ForceRevision&{group_ids:string[];label:string;assumption:string})=>request<import('./types').ForceView>('POST',`/api/sessions/${sid}/force-organization/wrap`,value),
  reparentForces:(sid:string,value:import('./types').ForceRevision&{group_id:string;parent_id:string|null;assumption:string})=>request<import('./types').ForceView>('POST',`/api/sessions/${sid}/force-organization/reparent`,value),
  forceOrder:(sid:string,value:import('./types').ForceRevision&{group_id:string;order:Record<string,unknown>})=>request<import('./types').ForceView>('POST',`/api/sessions/${sid}/force-organization/orders`,value),
  previewForceTask:(sid:string,value:import('./types').ForceRevision&{group_id:string;task:import('./types').ForceTask;replace_existing:boolean;execution?:import('./types').ForceTaskExecutionDefinition|null})=>request<import('./types').ForceTaskPreview>('POST',`/api/sessions/${sid}/force-organization/task-preview`,value),
  commitForceTask:(sid:string,value:import('./types').ForceRevision&{group_id:string;task:import('./types').ForceTask;replace_existing:boolean;preview_hash:string;execution?:import('./types').ForceTaskExecutionDefinition|null})=>request<import('./types').ForceView>('POST',`/api/sessions/${sid}/force-organization/tasks`,value),
  forceTasks:<T=import('./types').ForceTaskExecutionRow>(sid:string,args:Record<string,string|number>={})=>request<import('./types').ForceTaskPage<T>>('GET',`/api/sessions/${sid}/force-organization/tasks?`+new URLSearchParams(Object.entries(args).map(([k,v])=>[k,String(v)]))),
  cancelForceTask:(sid:string,value:import('./types').ForceRevision&{task_id:string})=>request<import('./types').ForceView>('POST',`/api/sessions/${sid}/force-organization/cancel-task`,value),
  campaignObjectives:(sid:string,args:Record<string,string|number>={})=>request<{nodes:(import('./types').CampaignGoalNode&{state:{status:string}})[];next_args:Record<string,string|number>|null}>('GET',`/api/sessions/${sid}/campaign-objectives?`+new URLSearchParams(Object.entries(args).map(([k,v])=>[k,String(v)]))),
  commands: (sid: string) => request<CommandView>('GET', `/api/sessions/${sid}/commands`),
  saveCommands: (sid: string, value: CommandRevision & { orders: OrderDraft[]; control_team: string; director: boolean; no_fire: boolean; intent: string; unit_agents: string[]; reset_agents?: string[]; proposal_id?: string }) => request<CommandView>('PUT', `/api/sessions/${sid}/commands`, value),
  cancelCommand: (sid: string, id: string, value: CommandRevision) => request<CommandView>('DELETE', `/api/sessions/${sid}/commands/${id}`, value),
  resolveCommands: (sid: string, value: CommandRevision & { text: string; selected_units: string[]; map_target: MapPoint | null }) => request<CommandProposal>('POST', `/api/sessions/${sid}/commands/resolve`, value),
  unitDecisions: (sid: string, id: string, offset = 0, turn?: number) => request<{ total: number; items: UnitDecision[] }>('GET', `/api/sessions/${sid}/unit-decisions?unit_id=${encodeURIComponent(id)}&offset=${offset}&limit=25${turn === undefined ? '' : `&start_turn=${turn}&end_turn=${turn}`}`),
  openBranch: (sid: string, revision: CommandRevision) => request<Snapshot>('POST', `/api/sessions/${sid}/commands/open-branch`, revision),
  compareCommands: (sid: string, value: CommandRevision & { turn: number; orders: OrderDraft[] }) => request<CounterfactualResult>('POST', `/api/sessions/${sid}/commands/compare`, value),
  review: (sid: string, binding?: DocumentaryAnnotationBinding, reviewRequestId?: string, signal?: AbortSignal) =>
    request<Snapshot>("POST", `/api/sessions/${sid}/review`, binding ? {
      ...documentaryAnnotationFields(binding), ...(reviewRequestId ? {review_request_id:reviewRequestId} : {}),
    } : undefined, signal),
  chat: (sid: string, message: string, binding?: DocumentaryAnnotationBinding, questionRequestId?: string, signal?: AbortSignal) =>
    request<Snapshot>("POST", `/api/sessions/${sid}/chat`, { message,
      ...documentaryAnnotationFields(binding), ...(questionRequestId ? {question_request_id:questionRequestId} : {}) },signal),
  get: (sid: string, signal?:AbortSignal) => request<Snapshot>("GET", `/api/sessions/${sid}`,undefined,signal),
  cancel: (sid: string, operation_id: string) =>
    request<{ ok: boolean; accepted?: boolean; note: string }>("POST", `/api/sessions/${sid}/cancel`, { operation_id }),
  progress: (sid: string, signal?: AbortSignal) => readSessionProgress(sid,signal),
  analysis: (sid: string) => request<CausalAnalysis>("GET", `/api/sessions/${sid}/analysis`),
  explain: (sid: string, explain = true) => request<CausalAnalysis>("POST", `/api/sessions/${sid}/analysis`, { explain }),
  counterfactual: (sid: string, payload: { turn: number; mode: string; undo?: { team: string; name: string }[]; instruction?: string; samples?: number; orders?: Record<string, unknown>[] }) =>
    request<CounterfactualResult>("POST", `/api/sessions/${sid}/counterfactual`, payload),
  trace: (sid: string, turn: number) => request<{ persistence: { session_id: string; status: string; found_events?: number; expected_events?: number }[] }>("GET", `/api/sessions/${sid}/traces/${turn}`),
  exportFile,
  exportUrl: (sid: string,compact=false) => `${BASE}/api/sessions/${sid}/export${compact?'?compact=true':''}`,
  exportSession: (sid: string) => request<Record<string, unknown>>('GET', `/api/sessions/${sid}/export`),
  exportSessionText: (sid: string,compact=false) => requestText('GET', `/api/sessions/${sid}/export${compact?'?compact=true':''}`),
};
