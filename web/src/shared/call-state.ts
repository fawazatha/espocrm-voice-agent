import { cardEntries } from "./call-log.ts";
import type { LogEntry } from "./call-log.ts";
import type {
  CardLineData,
  ConversationLine,
  EndReason,
  SavedContact,
  ServerEvent,
} from "./events.ts";

export interface SavedCard {
  contact: SavedContact;
  lines: CardLineData[];
  savedAt: number;
}

export interface TimedLine extends ConversationLine {
  at: number;
}

export interface CallState {
  phase: "start" | "opening" | "live" | "ended";
  startedAt: number | null;
  endedAt: number | null;
  lines: TimedLine[];
  // The number of the agent's line while it is being said.
  lineBeingSaid: number | null;
  // Everything done in the CRM, in order.
  crmEntries: LogEntry[];
  hearing: string;
  step: string | null;
  cardLines: CardLineData[];
  // Set while the card on screen is a saved record.
  isCardSaved: boolean;
  // The last record saved in this call. It stays when the next contact is begun.
  lastSaved: SavedCard | null;
  endReason: EndReason | null;
}

export type CallAction =
  | { type: "begin" }
  | { type: "leave" }
  | { type: "said" }
  | { type: "server"; event: ServerEvent; at: number };

export const NO_CALL: CallState = {
  phase: "start",
  startedAt: null,
  endedAt: null,
  lines: [],
  lineBeingSaid: null,
  crmEntries: [],
  hearing: "",
  step: null,
  cardLines: [],
  isCardSaved: false,
  lastSaved: null,
  endReason: null,
};

function withLine(lines: TimedLine[], line: TimedLine): TimedLine[] {
  const isReplacement = lines.some((earlier) => earlier.number === line.number);
  if (!isReplacement) {
    return [...lines, line];
  }

  return lines.map((earlier) =>
    earlier.number === line.number ? { ...line, at: earlier.at } : earlier,
  );
}

/**
 * The whole call in the order it happened, what was said and what was done.
 */
export function callLog(state: CallState): LogEntry[] {
  const said = state.lines.map(({ at, speaker, text }) => ({ at, kind: speaker, text }));
  return [...said, ...state.crmEntries].sort((first, second) => first.at - second.at);
}

function afterServerEvent(state: CallState, event: ServerEvent, at: number): CallState {
  switch (event.type) {
    case "status":
      return {
        ...state,
        phase: event.status,
        startedAt: event.status === "live" ? at : null,
      };

    case "hearing":
      return { ...state, hearing: event.text };

    case "line": {
      const { number, speaker, text, cut_off } = event;
      return {
        ...state,
        lines: withLine(state.lines, { number, speaker, text, cut_off, at }),
        lineBeingSaid: speaker === "agent" && !cut_off ? number : null,
        hearing: speaker === "caller" ? "" : state.hearing,
      };
    }

    case "step":
      return {
        ...state,
        step: event.text,
        crmEntries: event.text
          ? [...state.crmEntries, { at, kind: "step", text: event.text }]
          : state.crmEntries,
      };

    case "card": {
      const isSameRecord = event.saved?.url === state.lastSaved?.contact.url;
      const lastSaved = event.saved
        ? {
            contact: event.saved,
            lines: event.lines,
            savedAt: isSameRecord && state.isCardSaved ? state.lastSaved!.savedAt : at,
          }
        : state.lastSaved;
      return {
        ...state,
        cardLines: event.lines,
        isCardSaved: event.saved !== null,
        lastSaved,
        crmEntries: [
          ...state.crmEntries,
          ...cardEntries(
            {
              lines: state.cardLines,
              saved: state.isCardSaved ? (state.lastSaved?.contact ?? null) : null,
            },
            event,
            at,
          ),
        ],
      };
    }

    case "ended":
      // The connection also closes after the server has said why the call ended.
      return state.phase === "ended"
        ? state
        : {
            ...state,
            phase: "ended",
            endedAt: at,
            lineBeingSaid: null,
            step: null,
            hearing: "",
            endReason: event.reason,
          };

    default:
      return state;
  }
}

export function callReducer(state: CallState, action: CallAction): CallState {
  switch (action.type) {
    case "begin":
      return { ...NO_CALL, phase: "opening" };

    case "leave":
      return NO_CALL;

    case "said":
      return { ...state, lineBeingSaid: null };

    case "server":
      return afterServerEvent(state, action.event, action.at);
  }
}
