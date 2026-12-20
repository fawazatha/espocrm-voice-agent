# EspoCRM voice agent

Talk to it, and it creates a contact in [EspoCRM's public demo](https://demo.us.espocrm.com/) while you watch. It opens the form, types what you say, reads it back and saves only after you say yes. You can interrupt or correct it at any point.

The agent is called Jot on the page.

## What to try

1. Ask "Can you show me how to create a contact?" and watch it go through the steps.
2. Give a name and an email, in any order.
3. While it works, ask "What are you doing right now?"
4. Correct something: "Her last name is spelled W O L K O W."
5. Say "That's everything, please save it." It reads the details back first.
6. Say "Yes", or say "Yes" and then "Wait, hold on."
7. After the call, open the saved record from the summary.

## Run it

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node with [pnpm](https://pnpm.io/), and keys for OpenRouter, Deepgram and ElevenLabs. Put the keys in a `.env` file:

```
OPENROUTER_API_KEY=
DEEPGRAM_API_KEY=
ELEVENLABS_API_KEY=
```

Then:

```
uv sync
uv run playwright install chromium
cd web && pnpm install && pnpm build && cd ..
uv run uvicorn backend.server.app:app
```

Open http://localhost:8000. Without a microphone, choose "Start without a microphone" and type.

## How it works

```
your voice ─► Deepgram Flux ─► talker (Haiku 5.5) ─► ElevenLabs ─► your speaker
                                   │
                                   ▼ only when the CRM has to change
                              CRM worker (Haiku 5.5) ─► Playwright ─► EspoCRM
                                                                        │
                              live picture of the page ◄────────────────┘
```

**Two agents share each call.** The talker answers every turn. The CRM worker fills in the form in the background. That is why you can ask a question while it is typing and get an answer straight away.

**The CRM is driven through its real pages.** A browser on the server clicks and types as a person would, and its picture is streamed to you. After every step the agent reads the page again, and reports what the page shows, not what it meant to do.

**Code guards the save, not the model.** The save button is clicked only if:

- the details were read back and you heard them,
- you said yes after that,
- nothing has changed since, and the form still matches,
- you are not talking, and did not ask a question or say "wait".

| Folder | What is in it |
|---|---|
| `backend/voice/` | The conversation: turns, interruptions, when to speak |
| `backend/agent/` | The two agents, their prompts, and one file per tool |
| `backend/espocrm/` | The only code that knows EspoCRM's pages |
| `backend/server/` | The web server and the live picture |
| `web/` | The page, in React and TypeScript |

## Choices, and why

| Choice | Reason |
|---|---|
| Haiku for both agents | It passed repeated tests of corrections, interruptions and duplicates on the real CRM. It costs a twentieth of Sonnet per token and answered slightly faster. |
| Deepgram Flux for hearing | It signals early that you have probably finished, so the answer can start sooner. It can also be told not to keep your audio, and it is. |
| No separate model to judge whether you have finished | I built one and removed it. In 23 of the 32 times it made the agent wait, the caller had already finished. |
| A one second pause before the save click | In a recorded call, "wait" came just after the click. A second is cheap next to a save nobody wanted. |

**Speed.** In a recorded call with 22 replies, the first words came a median of 1.7 seconds after the caller stopped talking. About 0.4 s of that is noticing the end of the turn, 1.15 s is the model and 0.2 s is the voice.

## Mistakes it made, and what caused them

| What happened | Cause | Fix |
|---|---|---|
| "W O L K O W" was saved as Volkow | Speech recognition was right. The model wrote a spelling it knew better. | Code joins the letters into one word before the model sees them. |
| It said "Sure, I'll hold off" while the contact was being saved | The talker did not know the save button had already been clicked. | It is told, and says the save can no longer be stopped. |
| "Wait, what are you doing?" cancelled the work | "Wait" was treated as a request to stop. | A question lets the work go on, except just before a save, where it always stops it. |
| A correction took ten seconds to reach the form | The worker was waiting for a quiet moment to give a report that was already out of date. | New words end that wait at once. |

## Where it falls short

- It only creates contacts and corrects those saved on the same call. It can show other pages but not change anything there.
- Unusual names are often misheard the first time. Spelling them out usually fixes it.
- It handles one call at a time, for ten minutes at most.
- It speaks and understands English only.
- The demo is shared and sometimes slow. Opening the form takes around ten seconds, partly because each step is explained aloud.

## Tests

```
uv run pytest -m "not llm and not live"    # free, no network
uv run pytest -m "not llm"                 # also drives the real CRM demo
uv run pytest                              # also calls the paid models
cd web && pnpm typecheck && pnpm test
```
