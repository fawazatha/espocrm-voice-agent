# Jot: Engineering & Design Governance (`.agents/`)

Jot is a voice agent that creates contacts in the EspoCRM demo while the caller watches. Python in `backend/` runs the call (Pipecat, Playwright, Claude through OpenRouter). The web page in `web/` is where people talk to it and see the CRM live. "Jot" is a working name.

Before editing UI, adding features, or refactoring modules in this repository, read and follow every document under `.agents/`:

1. **Foundations & Primitive Boundary:** [`.agents/FOUNDATIONS.md`](.agents/FOUNDATIONS.md)
2. **Code Standards & Architecture Rules:** [`.agents/rules/code-standards.md`](.agents/rules/code-standards.md)
3. **Brand Identity:** [`.agents/skills/brand-guidelines/SKILL.md`](.agents/skills/brand-guidelines/SKILL.md)

Python work needs only the second. Anything a person sees or reads needs all three.

## Non-Negotiable Rules

- **Never show more than is true.** A detail is in ink only after it was read back from the CRM form, and "Saved" appears only with a real record behind it. The page shows what the server reports and never guesses ahead.
- **Nothing is saved without a yes.** The read-back, the caller's yes and the last check before the click stay in place in every change. A yes counts only as the answer to the latest read-back.
- **The caller can always interrupt.** New work stops between browser steps, never halfway through a click.
- **Foundations first.** Type, colour, spacing and reusable controls live in `web/src/foundations/`. Feature views compose from them and never write raw Tailwind type, colours or hex values.
- **Callers' audio is not kept.** `mip_opt_out=True` stays on every Deepgram connection, and the hosted page records no audio. It does keep a text log, and the start screen says so.
- **Keys stay on the server.** The page talks only to our own server. Never commit `.env` or print a key.
- **Prompts hold general rules.** Do not add a prompt rule built around one logged call. Fix the cause in code, or measure first.
- **Package managers:** `uv` for Python, `pnpm` for `web/`.

## Commands

| Need | Command |
| :--- | :--- |
| Talk to it from the terminal | `uv run python -m backend.cli` |
| All Python tests (about 5 minutes, uses the live demo and paid models) | `uv run pytest tests` |
| Free tests, with no CRM and no paid models | `uv run pytest -m "not llm and not live"` |
| Build the web page (from `web/`, after `pnpm install`) | `pnpm build` |
| Serve the web page at http://localhost:8000 | `uv run uvicorn backend.server.app:app` |
| Build the container that Railway runs | `docker build -t jot-local .` |
| Type check and test the web code (from `web/`) | `pnpm typecheck && pnpm test` |
| Whole calls through the page, keeping a picture of each screen | `WEB_SCREENSHOTS=some/folder uv run pytest tests/test_web_call.py` |

There is no Vite. `web/build.mjs` runs esbuild and the Tailwind command line tool, and the Python server serves `web/dist/`.

## Where to look

- How the EspoCRM pages behave, with selectors: [`docs/ESPOCRM_MAP.md`](docs/ESPOCRM_MAP.md)
- The original plan, older than the current code in places: [`docs/PLAN.md`](docs/PLAN.md)
