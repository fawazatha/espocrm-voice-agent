import { fromPcm, loudness, SPEECH_RATE } from "@/shared/sound.ts";
import type { SpeechProgress } from "@/shared/spoken.ts";

// Room for a late piece to arrive before the one playing runs out.
const HEAD_START_SECONDS = 0.06;

/**
 * Plays one clip at a time as its pieces arrive, and says when it has really finished.
 */
export class SpeechPlayer {
  private readonly context: AudioContext;
  private readonly onPlayed: (clip: number) => void;
  private readonly meter: AnalyserNode;
  private readonly meterSamples: Float32Array<ArrayBuffer>;
  private readonly playing = new Set<AudioBufferSourceNode>();
  private clip: number | null = null;
  private isAllSent = false;
  private startedAt: number | null = null;
  private nextStart = 0;

  constructor(context: AudioContext, onPlayed: (clip: number) => void) {
    this.context = context;
    this.onPlayed = onPlayed;
    this.meter = context.createAnalyser();
    this.meter.fftSize = 512;
    this.meterSamples = new Float32Array(this.meter.fftSize);
    this.meter.connect(context.destination);
  }

  start(clip: number): void {
    this.stop();
    this.reset();
    this.clip = clip;
  }

  // Called when a new line is about to be said, so it does not take over the last clip's progress.
  reset(): void {
    this.startedAt = null;
    this.nextStart = 0;
    this.isAllSent = false;
  }

  push(pcm: Int16Array): void {
    if (this.clip === null || pcm.length === 0) {
      return;
    }

    const buffer = this.context.createBuffer(1, pcm.length, SPEECH_RATE);
    buffer.copyToChannel(fromPcm(pcm), 0);
    const source = this.context.createBufferSource();
    source.buffer = buffer;
    source.connect(this.meter);
    source.onended = () => {
      this.playing.delete(source);
      this.reportIfPlayed();
    };
    const startAt = Math.max(this.nextStart, this.context.currentTime + HEAD_START_SECONDS);
    source.start(startAt);
    this.startedAt ??= startAt;
    this.nextStart = startAt + buffer.duration;
    this.playing.add(source);
  }

  end(clip: number): void {
    if (clip === this.clip) {
      this.isAllSent = true;
      this.reportIfPlayed();
    }
  }

  stop(): void {
    this.clip = null;
    for (const source of this.playing) {
      source.onended = null;
      source.stop();
    }

    this.playing.clear();
  }

  progress(): SpeechProgress {
    const startedAt = this.startedAt ?? this.context.currentTime;
    return {
      playedSeconds: Math.max(0, this.context.currentTime - startedAt),
      receivedSeconds: Math.max(0, this.nextStart - startedAt),
      isAllReceived: this.isAllSent,
    };
  }

  level(): number {
    this.meter.getFloatTimeDomainData(this.meterSamples);
    return loudness(this.meterSamples);
  }

  private reportIfPlayed(): void {
    if (this.clip !== null && this.isAllSent && this.playing.size === 0) {
      const clip = this.clip;
      this.clip = null;
      this.onPlayed(clip);
    }
  }
}
