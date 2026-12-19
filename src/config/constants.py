from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOGS_DIR = PROJECT_ROOT / "logs"
SAMPLES_DIR = PROJECT_ROOT / "samples"

OPENROUTER_BASE_URL = "https://openrouter.ai/api"

# OpenRouter's names for the Claude models, checked with real tool calls.
# Haiku also works the browser: on 2026-12-19 it passed the agent tests as
# Sonnet 5.5 does, a little faster and for a twentieth of the price. Going back
# to "anthropic/claude-sonnet-5.5" also needs its settings in backend.py.
BACKEND_MODEL = "anthropic/claude-haiku-5.5"
FRONTEND_MODEL = "anthropic/claude-haiku-5.5"

# Chosen for privacy: Deepgram can be told not to keep the caller's audio, and
# ElevenLabs allows that only for enterprise accounts. The version is named
# because the plain "flux-general-en" still means 1.0, which misheard far more.
FLUX_MODEL = "flux-general-en-v1.5"

# The alternative, in src/voice/scribe_stt.py. On two recorded calls
# (2026-12-19) it got more words right than Flux 1.5, such as "do" and "yep",
# but ended turns 0.1 to 0.6 s later.
SCRIBE_MODEL = "scribe_v3_live"

# The v4 voice made for live talk. It starts speaking 0.6 s sooner than the
# full eleven_v4 (200 ms against 800 ms to first audio, measured 2026-12-19),
# for what ElevenLabs calls slightly lower audio quality.
TTS_MODEL = "eleven_v4_turbo"
