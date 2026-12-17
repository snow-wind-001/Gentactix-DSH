import { archiveReceiptFallback } from './archiveReceiptFallback';

export interface FixedLaunch {
  launch_id: string;
  battle: string;
  source_version: string | null;
}

export interface DocumentaryLaunch extends FixedLaunch {
  documentary: {scenario:string;time_step:string;use_rag:boolean;use_adjudicator:boolean;
    use_agent_tools:boolean;use_live_intel:boolean;persist_roles:boolean;agent_mode:string};
}

export type ArchiveLaunchTicket = FixedLaunch | DocumentaryLaunch;

export function parseFixedLaunch(value: unknown): FixedLaunch | undefined {
  if (typeof value !== 'object' || value === null || Object.keys(value).length !== 3) return;
  const {launch_id, battle, source_version} = value as Partial<FixedLaunch>;
  if (typeof launch_id !== 'string' || !/^[a-f0-9]{32}$/.test(launch_id) ||
      typeof battle !== 'string' || !battle.trim() || battle.length > 400 ||
      (source_version !== null && (typeof source_version !== 'string' ||
        !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/.test(source_version)))) return;
  return {launch_id,battle,source_version};
}

const key = (backend: string) => 'gentactix-fixed-launch:' + backend;

export function readPendingFixedLaunch(storage: Storage, backend: string) {
  const raw = storage.getItem(key(backend));
  return raw === null ? undefined : parseFixedLaunch(JSON.parse(raw));
}

export function savePendingFixedLaunch(storage: Storage, backend: string, ticket: FixedLaunch) {
  storage.setItem(key(backend),JSON.stringify(ticket));
}

export function clearPendingFixedLaunch(storage: Storage, backend: string, expected: string) {
  if (readPendingFixedLaunch(storage,backend)?.launch_id === expected) storage.removeItem(key(backend));
}

const documentaryKey = (backend: string) => 'gentactix-documentary-launch:' + backend;

export function parseDocumentaryLaunch(input: unknown): DocumentaryLaunch | undefined {
  const value = input as Partial<DocumentaryLaunch> | null;
  if (!value || typeof value !== 'object' || Object.keys(value).length !== 4 ||
      !['launch_id','battle','source_version','documentary'].every(key=>Object.hasOwn(value,key))) return;
  const base = parseFixedLaunch({launch_id:value.launch_id,battle:value.battle,source_version:value.source_version});
  const options = value.documentary;
  const flags = ['use_rag','use_adjudicator','use_agent_tools','use_live_intel','persist_roles'] as const;
  if (!base || !options || typeof options!=='object' || Object.keys(options).length!==8 ||
      !Object.hasOwn(options,'scenario') || typeof options.scenario!=='string' || !options.scenario.trim() || options.scenario.length>16000 ||
      !Object.hasOwn(options,'time_step') || typeof options.time_step!=='string' || !options.time_step.trim() || options.time_step.length>32 ||
      !Object.hasOwn(options,'agent_mode') || !['json','native'].includes(options.agent_mode) ||
      flags.some(name=>!Object.hasOwn(options,name) || typeof options[name]!=='boolean')) return;
  return {...base, documentary:options};
}

export function readPendingDocumentaryLaunch(storage: Storage, backend: string) {
  const raw = storage.getItem(documentaryKey(backend));
  return raw === null ? undefined : parseDocumentaryLaunch(JSON.parse(raw));
}

export function savePendingDocumentaryLaunch(storage: Storage, backend: string, ticket: DocumentaryLaunch) {
  storage.setItem(documentaryKey(backend), JSON.stringify(ticket));
}

export function clearPendingDocumentaryLaunch(storage: Storage, backend: string, expected: string) {
  if (readPendingDocumentaryLaunch(storage,backend)?.launch_id === expected) storage.removeItem(documentaryKey(backend));
}

export const {read:readPendingArchiveLaunchFallback,save:savePendingArchiveLaunchFallback,
  clear:clearPendingArchiveLaunchFallback} = archiveReceiptFallback<ArchiveLaunchTicket>('open',{
  parse: value => parseDocumentaryLaunch(value) ?? parseFixedLaunch(value), identity: ticket => ticket.launch_id,
});
