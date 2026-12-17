import type { HistoricalInitialSnapshot, HistoryReplay } from './types';

export function historicalMeasurementDocuments(initial?: HistoricalInitialSnapshot | null, replay?: HistoryReplay) {
  const bindings = initial?.definition.archive_measurement_figures;
  const events = replay?.source_snapshot?.events;
  const result = new Map<string, { documentId: string; cursor: number }>();
  if (!bindings || !events || !replay) return result;

  const eventCursors = new Map(events.flatMap((event, cursor) =>
    event.archive_entry_id ? [[event.archive_entry_id, cursor] as const] : []));
  const figureDocuments = new Map(replay.figures.flatMap(figure =>
    figure.id && figure.archive_entry_id ? [[figure.id, figure.archive_entry_id] as const] : []));
  for (const [measurement, reference] of Object.entries(bindings)) {
    const documentId = reference.document_id;
    const cursor = eventCursors.get(documentId);
    if (cursor !== undefined && figureDocuments.get(measurement) === documentId) {
      result.set(measurement, { documentId, cursor });
    }
  }
  return result;
}
