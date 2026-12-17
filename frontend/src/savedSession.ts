import type { FixedArchiveIdentity } from './types';

export interface SavedSession {
  session_id: string;
  turn_count: number;
  scenario: string;
  archive_identity?: FixedArchiveIdentity | null;
  archive_progress?: {entry?: number; total?: number; version?: string; directory_sync_unconfirmed?: boolean};
}

export function savedProgressLabel(session: SavedSession): string {
  const progress = session.archive_progress;
  if (!progress) return `已推进 ${session.turn_count} 回合`;
  const position = progress.entry && progress.total
    ? `史料第 ${progress.entry} / ${progress.total} 条` : '史料阅读进度未登记';
  return progress.version ? `${position} · 档案 ${progress.version}` : position;
}
