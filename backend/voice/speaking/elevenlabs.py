from collections.abc import AsyncIterator

from httpx import AsyncClient
from httpx import Client

from backend.config.constants import TTS_MODEL
from backend.config.env import ELEVENLABS_API_KEY

import logging

LOGGER = logging.getLogger(__name__)

API_URL = "https://api.elevenlabs.io"
# Fetching a whole clip, as the phrase cache does, takes longer than
# waiting between chunks of a stream
CLIP_TIMEOUT_SECONDS = 30
STREAM_TIMEOUT_SECONDS = 15


def make_client() -> Client:
    return Client(
        base_url=API_URL,
        headers={"xi-api-key": ELEVENLABS_API_KEY},
        timeout=CLIP_TIMEOUT_SECONDS,
    )


def make_async_client() -> AsyncClient:
    return AsyncClient(
        base_url=API_URL,
        headers={"xi-api-key": ELEVENLABS_API_KEY},
        timeout=STREAM_TIMEOUT_SECONDS,
    )


async def stream_speech(
    client: AsyncClient,
    text: str,
    voice_id: str,
    sample_rate: int,
) -> AsyncIterator[bytes]:
    """
    Yields audio as ElevenLabs makes it, so playback starts on the first
    chunk instead of after the whole reply is synthesized
    """
    async with client.stream(
        "POST",
        f"/v1/text-to-speech/{voice_id}/stream",
        params={"output_format": f"pcm_{sample_rate}"},
        json={
            "text": text,
            "model_id": TTS_MODEL,
        },
    ) as response:
        response.raise_for_status()
        async for chunk in response.aiter_bytes():
            yield chunk


def synthesize(
    client: Client,
    text: str,
    voice_id: str,
    output_format: str,
) -> bytes | None:
    """
    Returns None for a voice the account cannot use, so the caller can say
    which voice it was
    """
    response = client.post(
        f"/v1/text-to-speech/{voice_id}",
        params={"output_format": output_format},
        json={
            "text": text,
            "model_id": TTS_MODEL,
        },
    )
    if response.status_code in (400, 404):
        LOGGER.warning(
            "[Synthesize] voice %s unavailable: HTTP %d",
            voice_id,
            response.status_code,
        )
        return None

    response.raise_for_status()
    return response.content
