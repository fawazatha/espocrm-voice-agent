# Latency: speech-to-text + Jev router

Jev and the commands named here were removed on 2026-12-19, and calls now use Flux 1.5 instead of 1.0. The results are kept for reference.

Measured 2026-12-18 with `uv run python -m src.cli_latency --rounds 2 --eager-threshold <value>`.
Each run plays the same 7-turn create-contact conversation twice (two caller voices, 14 turns),
streamed into Deepgram Flux at real-time pace through a Pipecat pipeline.
Every time is measured from the moment the caller stops speaking.

| Flux early end-of-turn threshold | Flux signal p50 / p95 | Jev p50 / p95 | Opener audio starts p50 / p95 | Router mistakes | Early end-of-turn withdrawn |
|---|---|---|---|---|---|
| **0.3** | **361 / 1496 ms** | 263 / 324 ms | **876 / 1161 ms** | 0 / 14 | 6 |
| 0.4 | 523 / 1603 ms | 264 / 289 ms | 995 / 1216 ms | 0 / 14 | 5 |
| 0.5 (Pipecat default) | 510 / 1732 ms | 260 / 756 ms | 1444 / 1888 ms* | 0 / 14 | 1 |

\* That run's text-to-speech probe was slow (about 630 ms instead of about 210 ms), which inflates the opener column.

"Opener audio starts" = Flux signal + Jev + first audio from ElevenLabs Flash v2.5 over HTTP (median of 5 probes).
The cut-off sentence ("Her email is sarah dot chen at") is excluded on purpose: the router correctly
called it `short`, so no opener plays and the agent waits for the rest. That is where the 1.5 s p95 Flux
figure comes from.

## Findings

1. **Threshold 0.3 is the best setting.** It fires about 150 ms sooner than 0.5. Six early signals were
   withdrawn, but a withdrawal only costs one extra Jev call (about $0.00001), because the router discards
   decisions about words the user kept adding to.
2. **The router must be speculative too.** In the first run, Flux fired after "Wait." and the router
   judged that word alone as `cancel`. Decisions are now tied to a generation number and dropped when Flux
   withdraws or the final words differ.
3. **Jev from this machine is about 260 ms**, mostly network. OpenRouter's 60 ms figure is server-side only.
4. **Router accuracy was 42 of 42** across the three runs (same 7 sentences, two voices). That is a small
   test set of clean synthesized speech. A real microphone with background noise will do worse.

## Next cuts, largest first

| Change | Expected saving |
|---|---|
| Pre-synthesize the fixed openers at startup and play the cached audio | about 210 ms (TTS leaves the critical path) |
| Run Jev on Flux's interim transcripts, so a decision for the same words is often ready when the early signal fires | most of the 260 ms |
| Both together | opener audio at about Flux signal time, p50 about 400 ms |

## After both cuts (2026-12-18)

`uv run python -m src.cli latency --rounds 2 [--no-speculate]`, threshold 0.3, openers pre-synthesized in both runs.

| Setup | Caller waits on Jev p50 / p95 | Opener starts p50 / p95 | Jev calls (14 turns) |
|---|---|---|---|
| Before either cut (TTS per opener, Jev after the turn) | 263 / 324 ms | 876 / 1161 ms | 14 |
| Cached openers, Jev after the turn | 255 / 405 ms | 678 / 846 ms | 19 |
| **Cached openers + Jev while talking** | **148 / 250 ms** | **556 / 836 ms** | 73 |

- Cached openers removed the text-to-speech call from every turn, about 200 ms.
- Running Jev while the caller talks saved about 110 ms more at the median and cut Jev's slowest wait from 405 to 250 ms.
  The full saving was smaller than hoped: Flux usually delivers the last words with the end-of-turn signal itself,
  so a fully finished answer was waiting in only 2 of 14 turns. In the rest, the caller waits only for the
  remainder of a call that was already running.
- About 5 Jev calls per turn instead of 1. At $0.042 per million input tokens this costs nothing worth counting.
- Router accuracy stayed at 14 of 14.
