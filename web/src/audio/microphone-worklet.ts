import { CHUNK_SAMPLES, Downsampler, MICROPHONE_RATE, toPcm } from "../shared/sound.ts";

// TypeScript has no types for the audio thread.
declare const sampleRate: number;
declare function registerProcessor(name: string, processor: unknown): void;
declare class AudioWorkletProcessor {
  readonly port: MessagePort;
}

class MicrophoneProcessor extends AudioWorkletProcessor {
  private readonly downsampler = new Downsampler(sampleRate, MICROPHONE_RATE);
  private waiting: number[] = [];

  process(inputs: Float32Array[][]): boolean {
    const channel = inputs[0]?.[0];
    if (channel) {
      this.waiting.push(...this.downsampler.push(channel));
    }

    while (this.waiting.length >= CHUNK_SAMPLES) {
      const pcm = toPcm(this.waiting.splice(0, CHUNK_SAMPLES));
      this.port.postMessage(pcm.buffer, [pcm.buffer]);
    }

    return true;
  }
}

registerProcessor("microphone", MicrophoneProcessor);
