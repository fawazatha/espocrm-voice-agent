from backend.server.events import SpeechStopEvent
from backend.server.outbox import Outbox
from backend.server.web_audio import WebMic
from backend.server.web_audio import WebSpeaker

import asyncio
import pytest

pytestmark = pytest.mark.asyncio


class FakeSocket:
    """
    Keeps what the page would have received
    """

    def __init__(self):
        self.received: list[str | bytes] = []

    async def send_text(self, text: str) -> None:
        self.received.append(text)

    async def send_bytes(self, data: bytes) -> None:
        self.received.append(data)


async def odd_pieces():
    for piece in [b"\x01\x02\x03", b"\x04", b"\x05\x06"]:
        yield piece


async def test_a_sample_split_over_two_pieces_is_put_back_together():
    socket = FakeSocket()
    outbox = Outbox(socket)
    playback = await WebSpeaker(outbox).play_stream(odd_pieces(), "talker")
    await playback.pump
    await outbox.flush()
    speech = [
        message[1:]
        for message in socket.received
        if isinstance(message, bytes)
    ]
    assert b"".join(speech) == b"\x01\x02\x03\x04\x05\x06"
    assert all(len(piece) % 2 == 0 for piece in speech)


async def test_a_clip_ends_when_the_page_says_it_was_played():
    speaker = WebSpeaker(Outbox(FakeSocket()))
    playback = await speaker.play(bytes(48000), "talker")
    speaker.clip_played(playback.clip + 1)
    assert speaker.is_playing()
    speaker.clip_played(playback.clip)
    assert not speaker.is_playing()
    assert not playback.interrupted


async def test_a_clip_ends_on_its_own_when_the_page_never_reports():
    speaker = WebSpeaker(Outbox(FakeSocket()))
    playback = await speaker.play(bytes(4800), "talker")
    await asyncio.wait_for(playback.finished(), timeout=2)
    assert not playback.interrupted


async def test_cutting_in_drops_the_speech_still_waiting_to_be_sent():
    socket = FakeSocket()
    outbox = Outbox(socket)
    speaker = WebSpeaker(outbox)
    playback = await speaker.play(bytes(48000), "talker")
    await playback.pump
    assert await speaker.stop()
    await outbox.flush()
    assert playback.interrupted
    assert not any(isinstance(message, bytes) for message in socket.received)
    assert socket.received[-1] == SpeechStopEvent().model_dump_json()


async def test_speech_goes_before_pictures_and_old_pictures_are_dropped():
    socket = FakeSocket()
    outbox = Outbox(socket)
    outbox.send_picture(b"old")
    outbox.send_picture(b"new")
    outbox.send_speech(b"\x00\x00")
    while await outbox.send_next():
        continue

    assert socket.received == [b"\x01\x00\x00", b"\x02new"]


async def test_sound_from_before_the_call_listens_is_dropped():
    """
    A visitor who waited ten seconds for the CRM was answered ten seconds
    late, because the silence of that wait was transcribed first
    """
    heard = []
    mic = WebMic()
    mic.receive(b"waiting")

    async def remember(chunk: bytes) -> None:
        heard.append(chunk)

    mic.hear = remember
    mic._task = asyncio.create_task(mic._read())
    mic.receive(b"talking")
    await asyncio.sleep(0.05)
    mic._task.cancel()
    assert heard == [b"talking"]
