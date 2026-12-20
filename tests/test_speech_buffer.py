from functools import partial

from httpx import ConnectError

from backend.voice.speaking import speech_buffer
from backend.voice.speaking.speech_buffer import SpeechBuffer

import asyncio
import pytest

pytestmark = pytest.mark.asyncio

APOLOGY = b"apology"


class FakeVoice:
    """
    Plays back a script of what each synthesis request does, so every way
    the voice service can fail is tried without the network
    """

    def __init__(self, attempts: list[str]):
        self.attempts = attempts
        self.calls = 0

    async def stream(self):
        behaviour = self.attempts[self.calls]
        self.calls += 1
        if behaviour == "error":
            raise ConnectError("voice service down")

        if behaviour == "stall":
            await asyncio.sleep(60)

        yield b"part one "
        if behaviour == "error_midway":
            raise ConnectError("connection dropped")

        yield b"part two"


async def played(buffer: SpeechBuffer) -> bytes:
    return b"".join([chunk async for chunk in buffer.chunks()])


@pytest.fixture(autouse=True)
def short_deadline(monkeypatch):
    monkeypatch.setattr(speech_buffer, "FIRST_AUDIO_SECONDS", 0.2)


async def test_working_voice_plays_once():
    voice = FakeVoice(["ok"])
    audio = await played(SpeechBuffer(partial(FakeVoice.stream, voice), fallback=APOLOGY))
    assert audio == b"part one part two"
    assert voice.calls == 1


async def test_one_failure_is_retried():
    voice = FakeVoice(["error", "ok"])
    audio = await played(SpeechBuffer(partial(FakeVoice.stream, voice), fallback=APOLOGY))
    assert audio == b"part one part two"
    assert voice.calls == 2


async def test_stuck_request_is_retried_quickly():
    voice = FakeVoice(["stall", "ok"])
    audio = await asyncio.wait_for(
        played(SpeechBuffer(partial(FakeVoice.stream, voice), fallback=APOLOGY)),
        timeout=2,
    )
    assert audio == b"part one part two"


async def test_apology_plays_when_the_voice_stays_down():
    voice = FakeVoice(["error", "stall"])
    buffer = SpeechBuffer(partial(FakeVoice.stream, voice), fallback=APOLOGY)
    assert await played(buffer) == APOLOGY
    assert buffer.used_fallback


async def test_reply_cut_midway_is_not_started_again():
    """
    Starting over would make the caller hear the first part twice
    """
    voice = FakeVoice(["error_midway", "ok"])
    audio = await played(SpeechBuffer(partial(FakeVoice.stream, voice), fallback=APOLOGY))
    assert audio == b"part one "
    assert voice.calls == 1
