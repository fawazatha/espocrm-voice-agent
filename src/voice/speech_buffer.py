from collections.abc import AsyncIterator
from collections.abc import Callable

from httpx import HTTPError

import asyncio
import logging
import time

LOGGER = logging.getLogger(__name__)

# The voice normally starts within a second. Waiting longer than this for
# the first audio means the request is stuck, and the caller hears silence.
FIRST_AUDIO_SECONDS = 4.0
SPEECH_ATTEMPTS = 2


class SpeechBuffer:
    """
    Starts fetching a reply's audio at once and holds it, so synthesis runs
    while a progress line is still playing. A failed or stuck
    request is tried once more, and when that fails too, a recorded apology
    plays instead, so the caller never sits in silence.
    """

    def __init__(self, open_stream: Callable[[], AsyncIterator[bytes]], fallback: bytes = b""):
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._open_stream = open_stream
        self._fallback = fallback
        self.first_audio_at: float | None = None
        self.total_bytes = 0
        self.used_fallback = False
        self._task = asyncio.create_task(self.fill())

    def add(self, chunk: bytes) -> None:
        if self.first_audio_at is None:
            self.first_audio_at = time.perf_counter()

        self.total_bytes += len(chunk)
        self._queue.put_nowait(chunk)

    async def fetch(self) -> None:
        stream = self._open_stream()
        try:
            first = await asyncio.wait_for(anext(stream), FIRST_AUDIO_SECONDS)
            self.add(first)
            async for chunk in stream:
                self.add(chunk)

        except StopAsyncIteration:
            LOGGER.warning("[Speech] synthesis returned no audio")

        finally:
            await stream.aclose()

    async def fill(self) -> None:
        try:
            for attempt in range(1, SPEECH_ATTEMPTS + 1):
                try:
                    await self.fetch()
                    return

                except (HTTPError, TimeoutError) as error:
                    LOGGER.warning("[Speech] synthesis attempt %d failed: %r", attempt, error)
                    if self.total_bytes:
                        # Part of the reply was already queued, and starting
                        # over would make the caller hear it twice
                        return

            if self._fallback:
                LOGGER.warning("[Speech] voice unavailable, playing the recorded apology")
                self.used_fallback = True
                self.add(self._fallback)

        finally:
            self._queue.put_nowait(None)

    async def chunks(self) -> AsyncIterator[bytes]:
        while True:
            chunk = await self._queue.get()
            if chunk is None:
                return

            yield chunk

    def cancel(self) -> None:
        self._task.cancel()
