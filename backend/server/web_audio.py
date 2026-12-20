from collections.abc import AsyncIterator
from dataclasses import dataclass
from dataclasses import field

from pipecat.frames.frames import CancelFrame
from pipecat.frames.frames import EndFrame
from pipecat.frames.frames import Frame
from pipecat.frames.frames import StartFrame
from pipecat.processors.frame_processor import FrameDirection

from backend.server.constants import PLAYED_GRACE_SECONDS
from backend.server.constants import SPEECH_PIECE_BYTES
from backend.server.events import SpeechEndEvent
from backend.server.events import SpeechStartEvent
from backend.server.events import SpeechStopEvent
from backend.server.outbox import Outbox
from backend.utils.tasks import spawn
from backend.voice.audio import BYTES_PER_SAMPLE
from backend.voice.audio import PLAYBACK_RATE
from backend.voice.hearing.mic_source import AudioSource
from backend.voice.speaking.speaker import Speaker

import asyncio
import logging
import time

LOGGER = logging.getLogger(__name__)


class WebMic(AudioSource):
    """
    The visitor's microphone, as 16 kHz mono PCM sent by the page
    """

    def __init__(self):
        super().__init__()
        self._chunks: asyncio.Queue[bytes] = asyncio.Queue()
        self._task = None

    def receive(self, chunk: bytes) -> None:
        """
        Sound from before the call was listening is dropped. Passed on, it
        would be transcribed first, and the agent would answer that much late.
        """
        if self._task is not None:
            self._chunks.put_nowait(chunk)

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, (EndFrame, CancelFrame)):
            await self._stop()

        await self.push_frame(frame, direction)
        if isinstance(frame, StartFrame) and self._task is None:
            self._task = self.create_task(self._read(), "web_mic_reader")

    async def _read(self):
        while True:
            await self.hear(await self._chunks.get())

    async def _stop(self):
        if self._task is not None:
            await self.cancel_task(self._task)
            self._task = None

    async def cleanup(self):
        await self._stop()
        await super().cleanup()


@dataclass
class WebPlayback:
    """
    One clip on the visitor's speaker, with the same fields the voice loop
    reads from a clip played on this machine
    """
    label: str
    clip: int
    started_at: float
    pump: asyncio.Task | None = None
    interrupted: bool = False
    stopped_at: float | None = None
    done: asyncio.Event = field(default_factory=asyncio.Event)

    def is_playing(self) -> bool:
        return not self.done.is_set()

    async def finished(self) -> None:
        await self.done.wait()


async def pieces(pcm: bytes) -> AsyncIterator[bytes]:
    for start in range(0, len(pcm), SPEECH_PIECE_BYTES):
        yield pcm[start:start + SPEECH_PIECE_BYTES]


class WebSpeaker(Speaker):
    """
    Plays on the visitor's speaker. The page says when a clip has finished,
    since only it knows how long the audio waited on the way.
    """

    def __init__(self, outbox: Outbox):
        super().__init__(PLAYBACK_RATE)
        self._outbox = outbox
        self._clips = 0

    async def play(self, pcm: bytes, label: str = "clip") -> WebPlayback:
        return await self.play_stream(pieces(pcm), label)

    async def play_stream(self, chunks: AsyncIterator[bytes], label: str) -> WebPlayback:
        await self.stop()
        self._clips += 1
        playback = WebPlayback(
            label=label,
            clip=self._clips,
            started_at=time.perf_counter(),
        )
        self.current = playback
        playback.pump = spawn(
            self._background,
            self.send_clip(playback, chunks),
        )
        spawn(self._background, self.mark_end(playback))
        return playback

    async def send_clip(self, playback: WebPlayback, chunks: AsyncIterator[bytes]) -> None:
        self._outbox.send(SpeechStartEvent(clip=playback.clip))
        first_sent_at = None
        sent_bytes = 0
        rest = b""
        async for chunk in chunks:
            # A chunk can end halfway through a sample
            data = rest + chunk
            whole = len(data) - len(data) % BYTES_PER_SAMPLE
            rest = data[whole:]
            if first_sent_at is None:
                first_sent_at = time.perf_counter()

            self._outbox.send_speech(data[:whole])
            sent_bytes += whole

        self._outbox.send(SpeechEndEvent(clip=playback.clip))
        ends_at = (first_sent_at or time.perf_counter()) + sent_bytes / (PLAYBACK_RATE * BYTES_PER_SAMPLE)
        spawn(
            self._background,
            self.end_without_report(playback, ends_at + PLAYED_GRACE_SECONDS),
        )

    async def end_without_report(self, playback: WebPlayback, latest: float) -> None:
        try:
            await asyncio.wait_for(
                playback.finished(),
                timeout=max(0.0, latest - time.perf_counter()),
            )

        except TimeoutError:
            LOGGER.debug("[Speaker] no report that %s finished, going on", playback.label)
            playback.done.set()

    def clip_played(self, clip: int) -> None:
        if self.current is not None and self.current.clip == clip:
            self.current.done.set()

    async def stop(self) -> bool:
        playback = self.current
        if playback is None or not playback.is_playing():
            return False

        playback.interrupted = True
        playback.stopped_at = time.perf_counter()
        playback.pump.cancel()
        self._outbox.drop_speech()
        self._outbox.send(SpeechStopEvent())
        playback.done.set()
        self.last_audio_end = time.perf_counter()
        LOGGER.debug("[Speaker] stopped %s", playback.label)
        return True
