import { fromPcm, loudness } from "@/shared/sound.ts";

export type MicrophoneProblem = "blocked" | "missing" | "unavailable";

export class MicrophoneError extends Error {
  readonly problem: MicrophoneProblem;

  constructor(problem: MicrophoneProblem) {
    super(problem);
    this.problem = problem;
  }
}

function problemFrom(error: unknown): MicrophoneProblem {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError") {
    return "blocked";
  }

  return name === "NotFoundError" ? "missing" : "unavailable";
}

async function openStream(): Promise<MediaStream> {
  // Browsers leave this out on pages that are not served over https.
  if (!navigator.mediaDevices) {
    throw new MicrophoneError("unavailable");
  }

  try {
    return await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        // Without this the agent hears itself through laptop speakers and stops talking.
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
  } catch (error) {
    throw new MicrophoneError(problemFrom(error));
  }
}

export class Microphone {
  private readonly stream: MediaStream;
  private readonly nodes: AudioNode[];
  private currentLevel = 0;

  private constructor(stream: MediaStream, nodes: AudioNode[]) {
    this.stream = stream;
    this.nodes = nodes;
  }

  static async open(
    context: AudioContext,
    onChunk: (chunk: ArrayBuffer) => void,
  ): Promise<Microphone> {
    const stream = await openStream();
    await context.audioWorklet.addModule("/microphone.js");
    const source = context.createMediaStreamSource(stream);
    const processor = new AudioWorkletNode(context, "microphone", { numberOfOutputs: 0 });
    const microphone = new Microphone(stream, [source, processor]);
    processor.port.onmessage = (message: MessageEvent<ArrayBuffer>) => {
      microphone.currentLevel = loudness(fromPcm(new Int16Array(message.data)));
      onChunk(message.data);
    };
    source.connect(processor);
    return microphone;
  }

  level(): number {
    return this.currentLevel;
  }

  // A muted track still sends silence, which keeps the speech service connected.
  setMuted(isMuted: boolean): void {
    for (const track of this.stream.getAudioTracks()) {
      track.enabled = !isMuted;
    }
  }

  close(): void {
    for (const track of this.stream.getTracks()) {
      track.stop();
    }

    for (const node of this.nodes) {
      node.disconnect();
    }
  }
}
