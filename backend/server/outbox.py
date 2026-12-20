from collections import deque

from fastapi import WebSocket

from backend.server.constants import PICTURE_MARK
from backend.server.constants import SPEECH_MARK
from backend.server.events import ServerEvent

import asyncio


class Outbox:
    """
    One connection carries events, speech and pictures. Events and speech
    keep their order and go first. Only the newest picture is kept, so a slow
    connection gets fewer pictures instead of late speech.
    """

    def __init__(self, socket: WebSocket):
        self._socket = socket
        self._messages: deque[str | bytes] = deque()
        self._picture: bytes | None = None
        self._waiting = asyncio.Event()

    def send(self, event: ServerEvent) -> None:
        self._messages.append(event.model_dump_json())
        self._waiting.set()

    def send_speech(self, pcm: bytes) -> None:
        self._messages.append(SPEECH_MARK + pcm)
        self._waiting.set()

    def send_picture(self, jpeg: bytes) -> None:
        self._picture = PICTURE_MARK + jpeg
        self._waiting.set()

    def drop_speech(self) -> None:
        """
        Speech that was cut off is not worth sending any more
        """
        self._messages = deque(
            message
            for message in self._messages
            if isinstance(message, str)
        )

    async def send_next(self) -> bool:
        if self._messages:
            message = self._messages.popleft()
            if isinstance(message, str):
                await self._socket.send_text(message)

            else:
                await self._socket.send_bytes(message)

            return True

        if self._picture is not None:
            picture, self._picture = self._picture, None
            await self._socket.send_bytes(picture)
            return True

        return False

    async def flush(self) -> None:
        while self._messages:
            await self.send_next()

    async def run(self) -> None:
        while True:
            await self._waiting.wait()
            self._waiting.clear()
            while await self.send_next():
                continue
