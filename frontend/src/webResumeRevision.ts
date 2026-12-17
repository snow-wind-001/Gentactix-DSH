import { parseResumeSelection, type ResumeSelection } from './resumeSelection';

export interface ResumeRevision { sequence: number; tie: string }
export interface WebResumeRecord { selection: ResumeSelection | null; revision: ResumeRevision | null }

export function decodeWebResume(raw: unknown): WebResumeRecord | undefined {
  const value = raw as Partial<WebResumeRecord> | null | undefined;
  const revision = value?.revision;
  if (revision && Number.isSafeInteger(revision.sequence) && revision.sequence > 0 &&
      revision.sequence < Number.MAX_SAFE_INTEGER && typeof revision.tie === 'string' && /^[a-f0-9]{16}$/.test(revision.tie)) {
    const selection = parseResumeSelection(value?.selection);
    if (selection !== undefined) return {selection,revision:{sequence:revision.sequence,tie:revision.tie}};
  }
  const selection = parseResumeSelection(raw);
  return selection === undefined ? undefined : {selection, revision:null};
}

export function encodeWebResume(record: WebResumeRecord) {
  return record.revision ? record : record.selection;
}

export function nextResumeRevision(previous?: ResumeRevision | null): ResumeRevision {
  const tie = Array.from(crypto.getRandomValues(new Uint32Array(2)), x => x.toString(16).padStart(8,'0')).join('');
  return {sequence:Math.max(Date.now(), (previous?.sequence ?? 0) + 1), tie};
}

export function compareResumeRevision(a?: ResumeRevision | null, b?: ResumeRevision | null) {
  if (!a || !b) return Number(!!a) - Number(!!b);
  return a.sequence - b.sequence || (a.tie === b.tie ? 0 : a.tie < b.tie ? -1 : 1);
}

export function latestWebResume(first?: WebResumeRecord, second?: WebResumeRecord) {
  if (!first || !second) return first ?? second;
  const order = compareResumeRevision(first.revision, second.revision);
  if (order !== 0) return order > 0 ? first : second;
  // A confirmed clear supersedes the selection at that same revision,
  // but it cannot supersede any more recent explicit choice.
  if (first.revision && first.selection !== null && second.selection === null) return second;
  return first;
}
