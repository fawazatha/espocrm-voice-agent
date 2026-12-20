from dotenv import load_dotenv

from backend.config.constants import PROJECT_ROOT

import os

load_dotenv(PROJECT_ROOT / ".env")

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
DEEPGRAM_API_KEY = os.environ["DEEPGRAM_API_KEY"]
ELEVENLABS_API_KEY = os.environ["ELEVENLABS_API_KEY"]

# Rachel, a built-in voice, unless another is set
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID") or "21m00Tcm4TlvDq8ikWAM"
