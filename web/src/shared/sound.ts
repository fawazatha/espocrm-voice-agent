// Deepgram gets 16 kHz audio in 20 ms chunks.
export const MICROPHONE_RATE = 16000;
export const CHUNK_SAMPLES = 320;
export const SPEECH_RATE = 24000;

const LARGEST_SAMPLE = 32767;

export function toPcm(samples: ArrayLike<number>): Int16Array<ArrayBuffer> {
  const pcm = new Int16Array(samples.length);
  for (let index = 0; index < samples.length; index += 1) {
    const sample = Math.max(-1, Math.min(1, samples[index] ?? 0));
    pcm[index] = Math.round(sample * LARGEST_SAMPLE);
  }

  return pcm;
}

export function fromPcm(pcm: Int16Array): Float32Array<ArrayBuffer> {
  const samples = new Float32Array(pcm.length);
  pcm.forEach((sample, index) => {
    samples[index] = sample / LARGEST_SAMPLE;
  });

  return samples;
}

export function loudness(samples: Float32Array): number {
  let total = 0;
  for (const sample of samples) {
    total += sample * sample;
  }

  return samples.length > 0 ? Math.sqrt(total / samples.length) : 0;
}

/**
 * Sound cards run at 44.1 or 48 kHz, and Firefox cannot open a microphone at any other rate.
 * Each output sample is the average of the input it covers. State is kept between blocks,
 * because a block rarely ends exactly where an output sample does.
 */
export class Downsampler {
  private readonly inputPerOutput: number;
  private sum = 0;
  private covered = 0;

  constructor(inputRate: number, outputRate: number) {
    this.inputPerOutput = inputRate / outputRate;
  }

  push(input: Float32Array): number[] {
    const output: number[] = [];
    for (const sample of input) {
      let remaining = 1;
      while (this.covered + remaining >= this.inputPerOutput) {
        const taken = this.inputPerOutput - this.covered;
        output.push((this.sum + sample * taken) / this.inputPerOutput);
        this.sum = 0;
        this.covered = 0;
        remaining -= taken;
      }

      this.sum += sample * remaining;
      this.covered += remaining;
    }

    return output;
  }
}
