export const SESSION_IMPORT_LIMIT_LABEL = '64 MiB';
export const SESSION_IMPORT_MAX_BYTES = 64 * 1024 * 1024;
export const FIXED_ARCHIVE_COMPACT_LABEL = '导出紧凑史料存档';
export const SESSION_EXPORT_IDLE_MS = 60000;
export const SESSION_EXPORT_DIGEST_HEADER = 'X-GenTactix-Archive-Sha256';
export const SESSION_EXPORT_IDENTITY_HEADER = 'X-GenTactix-Archive-Identity';

const archiveIdentityMismatch = '导出响应与当前档案不一致，文件未保存。请重试。';
const exportIdentityPattern = /^([a-f0-9]{12})(?::([a-f0-9]{32}):([a-f0-9]{64}))?$/;
export function verifyArchiveDownloadIdentity(header: string | null, sid: string,
  expected?: {instance?: string; datasetHash: string}): boolean {
  if (header === null) return false; // Older backends require body identity validation.
  const match = exportIdentityPattern.exec(header);
  if (!match || match[1] !== sid || (expected && (match[3] !== expected.datasetHash ||
      (expected.instance && match[2] !== expected.instance)))) throw new Error(archiveIdentityMismatch);
  return true;
}

async function hasPortableArchiveEnvelope(blob: Blob): Promise<boolean> {
  if (!blob.size) return false;
  const [header, tail] = await Promise.all([blob.slice(0, 512).text(), blob.slice(-512).text()]);
  return /^\s*\{\s*"format"\s*:\s*"gentactix-session-v[12]"\s*,/.test(header) && tail.trimEnd().endsWith('}');
}

function jsonObject(value: unknown): value is Record<string,unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

const sha256Hex = /^[a-f0-9]{64}$/;

export async function validateArchiveDownload(blob: Blob, sid: string, checksum: string | null, signal?: AbortSignal,
  identityVerified = false, expectedDatasetHash?: string) {
  const invalid = '服务器没有返回可识别的便携存档。';
  const mismatch = '导出存档完整性校验失败，文件未保存。请重试。';
  if (!await hasPortableArchiveEnvelope(blob)) throw new Error(invalid);
  signal?.throwIfAborted();
  if (checksum !== null && !sha256Hex.test(checksum)) throw new Error(mismatch);
  if (checksum !== null && globalThis.crypto?.subtle) {
    const bytes = await blob.arrayBuffer();
    signal?.throwIfAborted();
    const digest = await crypto.subtle.digest('SHA-256', bytes);
    signal?.throwIfAborted();
    const hex = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2,'0')).join('');
    if (hex !== checksum) throw new Error(mismatch);
    if (identityVerified) return;
  }

  // A digest checks the received bytes against their declared hash,
  // not the selected record. Legacy responses need a body identity check.
  // Renderers without SubtleCrypto also still validate the complete JSON.
  const raw = await blob.text();
  signal?.throwIfAborted();
  let value: unknown;
  try { value = JSON.parse(raw); } catch { throw new Error(invalid); }
  if (!jsonObject(value) || !jsonObject(value.session) ||
      !jsonObject(value.session.war_state) || !Array.isArray(value.session.history) ||
      typeof value.session.time_step !== 'string' || !value.session.time_step) throw new Error(invalid);
  const replay = value.session.war_state.history_replay;
  if (value.session.id !== sid || (expectedDatasetHash && (!jsonObject(replay) || replay.dataset_hash !== expectedDatasetHash)))
    throw new Error(archiveIdentityMismatch);
  if (value.format === 'gentactix-session-v1') return;
  if (value.format !== 'gentactix-session-v2' || !jsonObject(value.definitions) ||
      !Array.isArray(value.definition_refs) || typeof value.session_digest !== 'string' ||
      !sha256Hex.test(value.session_digest) || typeof value.expanded_bytes !== 'number' ||
      !Number.isSafeInteger(value.expanded_bytes) || value.expanded_bytes <= 0) throw new Error(invalid);
}

export function archiveExportLimitNotice(bytes: number, compact: boolean): string {
  if (bytes <= SESSION_IMPORT_MAX_BYTES) return '';
  const limit = `此文件超过 ${SESSION_IMPORT_LIMIT_LABEL}，本软件不能直接导入。`;
  return compact ? limit : `${limit}迁移阅读进度请改用「${FIXED_ARCHIVE_COMPACT_LABEL}」。`;
}
