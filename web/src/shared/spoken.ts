// Where the clip being played has got to.
export interface SpeechProgress {
  playedSeconds: number;
  receivedSeconds: number;
  isAllReceived: boolean;
}

// The voice's usual pace, used until the whole clip has arrived and its length is known.
const CHARACTERS_PER_SECOND = 15;

/**
 * How many words of a line have been said so far, so the text appears as it is spoken.
 */
export function wordsSaid(words: string[], progress: SpeechProgress): number {
  const guessedSeconds = words.join(" ").length / CHARACTERS_PER_SECOND;
  const totalSeconds = progress.isAllReceived
    ? progress.receivedSeconds
    : Math.max(progress.receivedSeconds, guessedSeconds);
  if (progress.playedSeconds <= 0) {
    return 0;
  }

  if (progress.isAllReceived && progress.playedSeconds >= totalSeconds) {
    return words.length;
  }

  // The word being said right now is shown too.
  return Math.min(words.length, Math.floor((progress.playedSeconds / totalSeconds) * words.length) + 1);
}
