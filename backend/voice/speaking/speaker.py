from collections.abc import AsyncIterator
from dataclasses import dataclass

from backend.utils.tasks import spawn

import asyncio
import logging
import time

LOGGER = logging.getLogger(__name__)

STOP_GRACE_SECONDS = 0.3


async def feed(process, pcm: bytes) -> None:
    try:
        process.stdin.write(pcm)
        await process.stdin.drain()
        process.stdin.close()

    except (BrokenPipeError, ConnectionResetError):
        # The clip was cut off by stop(), so the rest is not wanted
        return


async def feed_stream(process, chunks: AsyncIterator[bytes]) -> None:
    try:
        async for chunk in chunks:
            process.stdin.write(chunk)
            await process.stdin.drain()

        process.stdin.close()

    except (BrokenPipeError, ConnectionResetError):
        # The reply was cut off by stop(), so the rest is not wanted
        return


async def end_process(process: asyncio.subprocess.Process) -> None:
    """
    pw-play ignores SIGTERM until it has been sent some audio, and a caller
    often cuts in before the first audio arrives. Waiting on it then hangs
    the speaker for good, so it is killed when it does not end quickly.
    """
    try:
        process.terminate()
        await asyncio.wait_for(process.wait(), timeout=STOP_GRACE_SECONDS)

    except ProcessLookupError:
        # It ended on its own between the check and the signal
        return

    except TimeoutError:
        LOGGER.debug("[Speaker] player ignored terminate, killing it")
        process.kill()
        await process.wait()


@dataclass
class Playback:
    """
    One clip on the speaker. interrupted tells the caller whether the user
    heard all of it, which decides whether a question in it was asked.
    """
    label: str
    process: asyncio.subprocess.Process
    started_at: float
    pump: asyncio.Task | None = None
    interrupted: bool = False
    stopped_at: float | None = None

    def is_playing(self) -> bool:
        return self.process.returncode is None

    async def finished(self) -> None:
        await self.process.wait()


class Speaker:
    """
    Plays raw PCM through PipeWire for the command-line tests. Only one
    clip plays at a time, and stop() cuts it off when the user talks over it.
    """

    def __init__(self, sample_rate: int):
        self._sample_rate = sample_rate
        self.current: Playback | None = None
        self._background: set[asyncio.Task] = set()
        # When the speaker last went quiet, so silence can be measured
        self.last_audio_end = time.perf_counter()

    def is_playing(self) -> bool:
        return self.current is not None and self.current.is_playing()

    def player_command(self) -> list[str]:
        """
        A method so a test can swap in a silent player that keeps real time
        """
        return [
            "pw-play",
            "--raw",
            "--rate",
            str(self._sample_rate),
            "--channels",
            "1",
            "--format",
            "s16",
            "-",
        ]

    async def spawn(self, label: str) -> Playback:
        await self.stop()
        process = await asyncio.create_subprocess_exec(
            *self.player_command(),
            stdin=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        playback = Playback(
            label=label,
            process=process,
            started_at=time.perf_counter(),
        )
        self.current = playback
        spawn(self._background, self.mark_end(playback))
        return playback

    async def mark_end(self, playback: Playback) -> None:
        await playback.finished()
        if self.current is playback:
            self.last_audio_end = time.perf_counter()

    async def play(self, pcm: bytes, label: str = "clip") -> Playback:
        playback = await self.spawn(label)
        # Fed from a task because the pipe fills faster than audio plays,
        # and the caller must not wait for the clip to finish
        playback.pump = asyncio.create_task(feed(playback.process, pcm))
        return playback

    async def play_stream(self, chunks: AsyncIterator[bytes], label: str) -> Playback:
        playback = await self.spawn(label)
        playback.pump = asyncio.create_task(feed_stream(playback.process, chunks))
        return playback

    async def wait_until_quiet(self) -> None:
        while self.is_playing():
            await self.current.finished()

    async def stop(self) -> bool:
        playback = self.current
        if playback is None or not playback.is_playing():
            return False

        playback.interrupted = True
        playback.stopped_at = time.perf_counter()
        if playback.pump is not None:
            playback.pump.cancel()

        await end_process(playback.process)
        self.last_audio_end = time.perf_counter()
        LOGGER.debug("[Speaker] stopped %s", playback.label)
        return True
