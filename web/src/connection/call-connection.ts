import { PICTURE_MARK, SPEECH_MARK } from "@/shared/events.ts";
import type { PageMessage, ServerEvent } from "@/shared/events.ts";

type StartMessage = Extract<PageMessage, { type: "start" }>;

export interface CallHandlers {
  onEvent: (event: ServerEvent) => void;
  onSpeech: (pcm: Int16Array) => void;
  onPicture: (picture: Blob) => void;
}

export class CallConnection {
  private readonly socket: WebSocket;

  constructor(start: StartMessage, handlers: CallHandlers) {
    const scheme = window.location.protocol === "https:" ? "wss" : "ws";
    this.socket = new WebSocket(`${scheme}://${window.location.host}/call`);
    this.socket.binaryType = "arraybuffer";
    this.socket.onopen = () => this.send(start);
    this.socket.onmessage = (message: MessageEvent<string | ArrayBuffer>) =>
      this.receive(message.data, handlers);
    // The server says why a call ended before it closes. Without that, the line dropped.
    this.socket.onclose = () => handlers.onEvent({ type: "ended", reason: "connection_lost" });
  }

  send(message: PageMessage): void {
    if (this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    }
  }

  sendAudio(chunk: ArrayBuffer): void {
    if (this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(chunk);
    }
  }

  close(): void {
    this.socket.onclose = null;
    this.socket.onmessage = null;
    this.socket.close();
  }

  private receive(data: string | ArrayBuffer, handlers: CallHandlers): void {
    if (typeof data === "string") {
      handlers.onEvent(JSON.parse(data) as ServerEvent);
      return;
    }

    const mark = new Uint8Array(data, 0, 1)[0];
    const body = data.slice(1);
    if (mark === SPEECH_MARK) {
      handlers.onSpeech(new Int16Array(body));
    } else if (mark === PICTURE_MARK) {
      handlers.onPicture(new Blob([body], { type: "image/jpeg" }));
    }
  }
}

/**
 * Pictures come many times a second, so they go straight to the canvas and not through React.
 */
export class PictureFeed {
  private latest: Blob | null = null;
  private listener: ((picture: Blob) => void) | null = null;

  show(picture: Blob): void {
    this.latest = picture;
    this.listener?.(picture);
  }

  readonly subscribe = (listener: (picture: Blob) => void): (() => void) => {
    this.listener = listener;
    if (this.latest) {
      listener(this.latest);
    }

    return () => {
      this.listener = null;
    };
  };
}
