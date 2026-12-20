from hashlib import sha1

from backend.config.constants import SAMPLES_DIR
from backend.config.constants import TTS_MODEL
from backend.voice.speaking.elevenlabs import synthesize

import logging

LOGGER = logging.getLogger(__name__)

OPENING_LINE = "Hi, I can help you create a contact in EspoCRM. What would you like to do?"


def load_phrase_audio(
    client,
    voice_id: str,
    sample_rate: int,
    phrases: list[str],
) -> dict[str, bytes]:
    """
    Fixed phrases are synthesized once and kept on disk, so playing one
    costs no network call at the moment it is needed
    """
    cache_dir = SAMPLES_DIR / "phrases"
    cache_dir.mkdir(parents=True, exist_ok=True)
    audio = {}
    for phrase in sorted(set(phrases)):
        # The model is part of the key, so changing it re-records every
        # phrase instead of mixing two different-sounding voices
        key = sha1(f"{TTS_MODEL}|{voice_id}|{sample_rate}|{phrase}".encode()).hexdigest()[:16]
        path = cache_dir / f"{key}.pcm"
        if not path.exists():
            pcm = synthesize(
                client,
                text=phrase,
                voice_id=voice_id,
                output_format=f"pcm_{sample_rate}",
            )
            if pcm is None:
                raise RuntimeError(f"Could not synthesize {phrase!r} with voice {voice_id}")

            path.write_bytes(pcm)

        audio[phrase] = path.read_bytes()

    LOGGER.info("[Phrases] %d phrases ready in voice %s, model %s", len(audio), voice_id, TTS_MODEL)
    return audio
