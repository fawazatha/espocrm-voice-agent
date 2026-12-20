// The server's side of these is backend/server/events.py.

export interface CardLineData {
  name: string;
  label: string;
  value: string;
  state: "pencil" | "ink";
  old_value: string | null;
}

export interface SavedContact {
  name: string;
  url: string;
}

export interface ConversationLine {
  number: number;
  speaker: "caller" | "agent";
  text: string;
  cut_off: boolean;
}

export type EndReason =
  | "caller"
  | "time_limit"
  | "busy"
  | "crm_unavailable"
  | "error"
  | "connection_lost";

export type ServerEvent =
  | { type: "status"; status: "opening" | "live" }
  | { type: "hearing"; text: string }
  | ({ type: "line" } & ConversationLine)
  | { type: "step"; text: string | null }
  | { type: "card"; lines: CardLineData[]; saved: SavedContact | null }
  | { type: "speech_start"; clip: number }
  | { type: "speech_end"; clip: number }
  | { type: "speech_stop" }
  | { type: "ended"; reason: EndReason };

export type PageMessage =
  | { type: "start"; microphone: boolean; picture_width: number }
  | { type: "typed"; text: string }
  | { type: "played"; clip: number }
  | { type: "end" };

// The first byte of every binary message.
export const SPEECH_MARK = 1;
export const PICTURE_MARK = 2;
