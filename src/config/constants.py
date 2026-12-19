from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOGS_DIR = PROJECT_ROOT / "logs"
SAMPLES_DIR = PROJECT_ROOT / "samples"

OPENROUTER_BASE_URL = "https://openrouter.ai/api"

# OpenRouter's names for the Claude models, checked with real tool calls
BACKEND_MODEL = "anthropic/claude-sonnet-5.5"
FRONTEND_MODEL = "anthropic/claude-haiku-5.5"

# Pipecat's default "jev-1.13.0" is rejected by OpenRouter with HTTP 400
JEV_MODEL = "typesafe/jev-1.13"

# Chosen for privacy: Deepgram can be told not to keep the caller's audio, and
# ElevenLabs allows that only for enterprise accounts. The version is named
# because the plain "flux-general-en" still means 1.0, which misheard far more.
FLUX_MODEL = "flux-general-en-v1.5"

# The alternative, in src/voice/scribe_stt.py. On two recorded calls
# (2026-12-19) it got more words right than Flux 1.5, such as "do" and "yep",
# but ended turns 0.1 to 0.6 s later.
SCRIBE_MODEL = "scribe_v3_live"

# The most natural-sounding model. It starts about 0.6 s later than
# eleven_flash_v2_5 (760 ms against 162 ms to first audio), which was chosen
# for the sound.
TTS_MODEL = "eleven_v4"
