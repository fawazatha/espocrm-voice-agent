import type { MicrophoneProblem } from "@/audio/microphone";
import { BRAND_NAME } from "@/shared/brand.ts";

export const START_COPY = {
  title: "Create a CRM contact by voice",
  intro: `${BRAND_NAME} fills in EspoCRM while you talk. Watch each step, interrupt or correct it at any time, and confirm before anything is saved.`,
  talk: "Start talking",
  type: "Start without a microphone",
  disclosure: `${BRAND_NAME} is an AI agent. Deepgram transcribes your speech and is set not to keep the audio. ElevenLabs generates the voice. A text log of each call is kept for troubleshooting.`,
  hintsTitle: "Things to try",
  hints: [
    "Correct a name before saving",
    "Ask a question partway through",
    'Say "wait" just after confirming',
  ],
};

export const MICROPHONE_COPY: Record<MicrophoneProblem, string> = {
  blocked: "The microphone is blocked. Please allow it in your browser, or start without a microphone.",
  missing: "No microphone was found. Please connect one, or start without a microphone.",
  unavailable: "The microphone could not be opened. Please close other apps that use it, or start without a microphone.",
};
