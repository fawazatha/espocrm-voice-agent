# Voice agent for EspoCRM — "Create a contact"

Jev was removed on 2026-12-19. It held 32 turns as unfinished, and in 23 of them no more words came.

Design plan. We build it one phase at a time; each phase has an exit test.

This is the first plan, kept for its reasons. The code has moved on since: sound and pictures go over one WebSocket instead of WebRTC, and there are no openers.

## 1. What the reviewers will do (the spec)

1. **Talk to it.** Ask to be guided through creating a contact, and watch the CRM move while the agent speaks.
2. **Complete the task.** Give the details, then open the saved record themselves.
3. **Interrupt it.** Correct a name before Save, or ask a question partway through.
   They check: did it understand the change, ask when something was unclear, and describe accurately what it did?

Our own non-negotiable: **the user never sits through more than about 1 second of silence after they finish speaking.**

## 2. Design principles

| # | Principle | What it means in code |
|---|---|---|
| P1 | **The draft is the source of truth** | `ContactDraft` lives in server state. Corrections change the draft, and the browser is made to match it. We never treat the screen as memory. |
| P2 | **Verify, never assume** | Every browser tool reads the page back and returns what it *observed*. Success is reported only from observed values. |
| P3 | **Save is a gated commit** | `save_contact` refuses unless (a) the user confirmed, (b) no correction is pending, and (c) form values == draft values. |
| P4 | **Something is always said** | Instant opener (Jev, ~0.1 s) → fast talker (Haiku) → reassurance while slow work runs. Silence is a bug. |
| P5 | **Small, atomic actions** | Each browser tool finishes in under ~1 s and is never killed halfway. A correction takes effect at the next action boundary. |
| P6 | **Everything is traced** | Every heard / classified / said / tool / observed / latency event goes to one event bus, which feeds the on-screen log and a JSONL file. |
| P7 | **Every external call has a timeout and a fallback** | No single slow provider can stall the conversation. |

## 3. Architecture

```
 Browser (reviewer)                          Server (Python, one process)
 ┌──────────────────────────┐   WebRTC audio  ┌──────────────────────────────────────────────┐
 │ mic / speaker            │◄──────────────►│ Pipecat pipeline (one per session)            │
 │ live captions            │                 │                                              │
 │ live view of the CRM     │◄── websocket ───│  Deepgram Flux STT (eager end-of-turn,       │
 │ action log + latencies   │    events +     │                     keyterms)                │
 └──────────────────────────┘    screencast   │        │                                     │
                                              │  Jev #1: is the turn finished?               │
                                              │  Jev #2: what kind of turn? ─► opener → TTS  │
                                              │        │                   └► save lock      │
                                              │  FRONTEND  Haiku 5.5, thinking off           │
                                              │   (talks; hedged request; delegates)         │
                                              │        │ delegate / progress / corrections   │
                                              │  BACKEND   Sonnet 5.5, between_tools         │
                                              │   (plans + calls browser tools)              │
                                              │        │                                     │
                                              │  Browser tools ─► Playwright Chromium ─────► EspoCRM demo
                                              │        │                                     │
                                              │  ElevenLabs Flash v2.5 TTS (word timestamps) │
                                              └──────────────────────────────────────────────┘
       All LLM + Jev calls → OpenRouter (Anthropic Messages API at https://openrouter.ai/api)
```

### Why this shape
- **Two LLMs** (Pipecat `LLMWithBackend`): the user only ever waits on the fast frontend. Sonnet's slow tail (99th percentile 3–8 s on OpenRouter) is hidden behind "Sure, on it" plus reassurance lines.
- **Jev in front of both**: 0.06 s median and under 0.4 s at the 99th percentile, so the first sound and the decision to block Save never wait on an LLM.
- **Claude via OpenRouter's Anthropic-style endpoint**, not Pipecat's `OpenRouterLLMService`: that service has no thinking or effort controls, and it rewrites `developer` messages as `user`, which would break `LLMWithBackend`.
- **Server-side Playwright plus a live view**: the reviewers just open a link. No extension, nothing to install.

## 4. Components

| Module | Responsibility |
|---|---|
| `server.py` | FastAPI: serves the UI, handles the WebRTC offer (`SmallWebRTCTransport`), and runs a websocket for events + screencast. One session per visitor. |
| `bot.py` | Builds the Pipecat pipeline for a session and wires every component together. |
| `config.py` | Env vars, model IDs, timeouts, Jev thresholds, all in one place. |
| `llm/openrouter.py` | `AsyncAnthropic(base_url="https://openrouter.ai/api")` clients, plus the **hedged frontend**: if no first token in ~1 s, fire a second request and take whichever arrives first. |
| `turn/router.py` | Jev questions: turn complete? turn kind (`new_details / correction / question / confirm_save / cancel / other`). Emits the opener and sets or clears the save lock. |
| `agent/state.py` | `SessionState`: `ContactDraft` (each field: value, source utterance, status `pending/filled/verified`), `save_lock`, `confirmed`, `saved_record_url`. |
| `agent/prompts/` | `frontend.md` (short, cacheable, voice style rules) and `backend.md` (the workflow, tool rules, honesty rules). |
| `browser/session.py` | Playwright lifecycle, demo login, re-login when the session expires, CDP screencast to the UI, element highlight overlay. |
| `browser/espocrm.py` | **Page objects**: the only place that knows selectors. Each action highlights, acts, then reads back. |
| `browser/tools.py` | Backend tools (strict JSON schemas) that wrap `espocrm.py` and update `SessionState`. |
| `telemetry/events.py` | Event bus → UI websocket + `logs/<session>.jsonl`. Per-turn latency breakdown. |
| `web/` | Single page: mic button, captions, live view, action log, latency badge per turn. |
| `tests/` | Page-object tests against the live demo, plus text-driven conversation scenarios. |

### Backend tools (first version)

| Tool | What it does | Returns |
|---|---|---|
| `open_new_contact_form()` | Contacts → Create | observed form fields |
| `set_fields(fields)` | Fill or replace the given fields only | observed value per field |
| `find_accounts(query)` | Search accounts | candidates (name, id) to choose or ask about |
| `select_account(id)` | Choose an account in the link field | observed account |
| `read_form()` | Read the whole form back | values + validation errors |
| `save_contact()` | Gated by P3 | the saved record's URL + values read from the record page |
| `cancel()` | Discard the form | observed page |

The backend never gets a raw "click this selector" tool. A small tool set means fewer wrong choices and faster decisions.

## 5. Interruption and correction (the graded part)

```
User: "...actually it's Jon, no H"   (while the agent is filling the form or about to save)
 t+0.00  Flux: barge-in → TTS stops; Pipecat trims history to the words actually spoken
 t+0.10  Jev: kind = correction (p=0.93) → save_lock = ON, opener "Got it, fixing that."
 t+0.5–1 Haiku: delegates the correction to the backend
 t+1–3   Sonnet: set_fields({firstName:"Jon"}) → read back "Jon" → draft updated
 t+…     Agent: "Changed first name to Jon. Everything else the same. Save now?"
         save_lock clears only once the draft matches the form and the user confirms again
```

- **Unclear correction** ("change the name" — first or last?) → the agent asks instead of guessing.
- **Question mid-task** ("what are you doing?") → answered from `SessionState` and the backend's progress. No new delegation.
- **"What did you do?" after Save** → answered from the values read off the saved record page, never from what we intended to save.

## 6. Latency budget (time from the user finishing speaking to the first sound)

| Stage | Target |
|---|---|
| End-of-turn (Flux eager + Jev) | 150–300 ms |
| Jev turn kind | ~60–100 ms |
| Opener TTS first audio (Flash v2.5) | ~100 ms |
| **First sound** | **≈ 0.4–0.5 s** |
| Haiku first token (hedged) | 0.4–1.0 s, hard cap ~1.2 s |
| Backend action + verify | 1–5 s, covered by speech |

Every turn logs each stage, so the README can show our real 50th and 95th percentile numbers.

## 7. Failure handling

| Failure | Response |
|---|---|
| Frontend LLM slow | Hedge at 1 s. An opener is already playing. |
| Backend LLM slow | Reassurance line after ~3 s ("Still filling in the email…"). |
| Jev error or timeout (0.5 s) | Skip the opener; turn detection falls back to Smart Turn / Flux. Never blocks. |
| Selector not found / page changed | Tool returns the error + observed page. The agent says so honestly and retries once after re-reading. |
| EspoCRM session expired | `session.py` logs back in and restores the draft into a fresh form. |
| Save failed (validation, e.g. missing last name) | Read the error off the page, then ask the user for the missing value. |
| Duplicate contact | Ask: "There's already a Sarah Chen at Acme. Update her or create a new one?" (stretch) |
| STT disconnect | Reconnect; show a "reconnecting" state in the UI. |

## 8. Build phases (each ends with a test)

| Phase | Build | Exit test |
|---|---|---|
| **0. Map the CRM** | Log into the demo, record selectors for the Create Contact form, required fields, the account picker, the saved-record URL | A Playwright script creates a contact and reads it back |
| **1. Browser layer** | `session.py`, `espocrm.py`, `tools.py`, highlight overlay | pytest: create, correct a field, save, verify — all pass on the live demo |
| **2. Text agent** | Sonnet backend via OpenRouter + tools, driven by typed text | Scripted chats pass: happy path, correction before save, missing last name, out-of-order details |
| **3. Voice loop** | Pipecat + Flux + Flash v2.5 + Haiku alone, latency logging, minimal web page | Talk to it in the browser; measured first-sound latency |
| **4. Two-model agent** | `LLMWithBackend` (Haiku front, Sonnet back), WaitReassurance | Create a contact entirely by voice |
| **5. Jev router** | Turn completion, turn kind, openers, save lock | "Correct the name before Save" passes 10 of 10 tries |
| **6. Robustness** | Hedging, timeouts, re-login, error paths from §7 | Fault-injection tests (forced delays and errors) never produce more than 1.5 s of silence |
| **7. UI** | Live view, captions, action log, latency badges | A reviewer can follow every step without explanation |
| **8. Ship** | Deploy, README (choices, measurements, known limits) | Run the reviewers' three tests on the deployed link |

## 9. Keys and setup

`.env` (never committed):
```
OPENROUTER_API_KEY=   # Haiku, Sonnet, Jev
DEEPGRAM_API_KEY=     # Flux STT
ELEVENLABS_API_KEY=   # Flash v2.5 TTS
ELEVENLABS_VOICE_ID=  # pick one in phase 3 (list: GET https://api.elevenlabs.io/v2/voices)
```

## 10. Open decisions

- **Hosting** for the reviewers' link (phase 8): a small VPS or a container host. Needs Chromium + WebRTC.
- **EspoCRM instance:** the shared demo (what the reviewers expect, but other people's data is in it) vs. a personal demo (clean, but the reviewers need its URL).
