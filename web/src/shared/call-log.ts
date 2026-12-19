import type { CardLineData, SavedContact } from "./events.ts";

export interface LogEntry {
  at: number;
  kind: "caller" | "agent" | "step" | "detail" | "saved";
  text: string;
}

interface Card {
  lines: CardLineData[];
  saved: SavedContact | null;
}

/**
 * What a new card says has happened in the CRM since the last one. Only ink counts, since pencil
 * has not reached the form.
 */
export function cardEntries(before: Card, after: Card, at: number): LogEntry[] {
  if (after.saved) {
    return after.saved.url === before.saved?.url
      ? []
      : [{ at, kind: "saved", text: `${after.saved.name} saved to EspoCRM` }];
  }

  if (after.lines.length === 0) {
    const hadUnsaved = before.lines.length > 0 && before.saved === null;
    return hadUnsaved ? [{ at, kind: "detail", text: "Unsaved contact cleared" }] : [];
  }

  const entries: LogEntry[] = [];
  for (const line of after.lines) {
    const earlier = before.saved ? undefined : before.lines.find(({ name }) => name === line.name);
    const isNew = earlier?.state !== "ink" || earlier.value !== line.value;
    if (line.state !== "ink" || !isNew) {
      continue;
    }

    const oldValue = earlier?.state === "ink" ? earlier.value : earlier?.old_value;
    entries.push({
      at,
      kind: "detail",
      text: oldValue
        ? `${line.label} changed from ${oldValue} to ${line.value}`
        : `${line.label} entered: ${line.value}`,
    });
  }

  return entries;
}
