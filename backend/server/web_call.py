from fastapi import WebSocket
from pydantic import ValidationError

from backend.espocrm.session import EspoSession
from backend.server.card import make_card
from backend.server.constants import EAGER_THRESHOLD
from backend.server.constants import END_TIMEOUT_SECONDS
from backend.server.constants import MAX_AUDIO_MESSAGE_BYTES
from backend.server.constants import MAX_CALL_SECONDS
from backend.server.constants import STATE_CHECK_SECONDS
from backend.server.crm_view import CrmView
from backend.server.events import EndMessage
from backend.server.events import HearingEvent
from backend.server.events import LineEvent
from backend.server.events import PAGE_MESSAGE
from backend.server.events import PlayedMessage
from backend.server.events import StatusEvent
from backend.server.events import StepEvent
from backend.server.events import TypedMessage
from backend.server.outbox import Outbox
from backend.server.web_audio import WebMic
from backend.server.web_audio import WebSpeaker
from backend.utils.tasks import spawn
from backend.voice.call import build_call
from backend.voice.call_summary import log_summary
from backend.voice.hearing.listen import Listener

import asyncio
import logging

LOGGER = logging.getLogger(__name__)


class WebCall:
    """
    One visitor's call. The voice loop is the same one the terminal uses.
    This only carries sound, pictures and events to the page and back.
    """

    def __init__(
        self,
        socket: WebSocket,
        outbox: Outbox,
        session: EspoSession,
        phrases: dict[str, bytes],
    ):
        self._socket = socket
        self._outbox = outbox
        self._session = session
        self._mic = WebMic()
        self._speaker = WebSpeaker(outbox)
        self._call = build_call(
            session=session,
            mic=self._mic,
            speaker=self._speaker,
            phrases=phrases,
        )
        self._view = CrmView(session, outbox.send_picture)
        self._background: set[asyncio.Task] = set()
        self._lines = 0
        self._last_line: LineEvent | None = None

    def show_line(self, speaker: str, text: str, cut_off: bool) -> None:
        """
        A line that was cut off replaces itself with what was heard, and a
        caller's sentence that went on replaces its first half
        """
        who = "agent" if speaker == "agent" else "caller"
        last = self._last_line
        same_speaker = last is not None and last.speaker == who
        goes_on = who == "caller" and same_speaker and text.startswith(last.text)
        if not (goes_on or (cut_off and same_speaker)):
            self._lines += 1

        self._last_line = LineEvent(
            number=self._lines,
            speaker=who,
            text=text,
            cut_off=cut_off,
        )
        self._outbox.send(self._last_line)

    def show_hearing(self, text: str) -> None:
        self._outbox.send(HearingEvent(text=text))

    async def watch_state(self) -> None:
        """
        The card and the current step are read from the call's own state, so
        the page cannot show something the call does not know
        """
        last_card = None
        last_step = None
        while True:
            card = make_card(self._call.crm_worker.context.state, self._session.shown)
            if card != last_card:
                self._outbox.send(card)
                last_card = card

            step = self._call.voice.notes.crm_step
            if step != last_step:
                self._outbox.send(StepEvent(text=step))
                last_step = step

            await asyncio.sleep(STATE_CHECK_SECONDS)

    async def receive(self) -> str:
        """
        Returns once the visitor ends the call or closes the page
        """
        while True:
            message = await self._socket.receive()
            if message["type"] == "websocket.disconnect":
                return "caller"

            chunk = message.get("bytes")
            if chunk is not None:
                if len(chunk) <= MAX_AUDIO_MESSAGE_BYTES and len(chunk) % 2 == 0:
                    self._mic.receive(chunk)

                continue

            try:
                page_message = PAGE_MESSAGE.validate_json(message["text"])

            except ValidationError as error:
                LOGGER.warning("[Web] message not understood: %s", error.errors(include_input=False))
                continue

            if isinstance(page_message, EndMessage):
                return "caller"

            if isinstance(page_message, PlayedMessage):
                self._speaker.clip_played(page_message.clip)

            if isinstance(page_message, TypedMessage) and page_message.text.strip():
                await self._call.voice.on_typed(page_message.text.strip())

    async def run(self, microphone: bool, picture_width: int) -> str:
        """
        Returns why the call ended
        """
        self._call.voice.on_line = self.show_line
        self._call.tracker.on_hearing = self.show_hearing
        listener = Listener(self._call.tracker, self._mic, EAGER_THRESHOLD) if microphone else None
        listening = None
        try:
            await self._view.start(picture_width)
            self._outbox.send(StatusEvent(status="live"))
            self._call.start()
            # The greeting covers this, and the visitor hears it at once
            spawn(self._background, self._call.warm_up())
            spawn(self._background, self.watch_state())
            receiving = spawn(self._background, self.receive())
            waiting_for = {receiving}
            if listener is not None:
                listening = spawn(self._background, listener.run(handle_sigint=False))
                waiting_for.add(listening)

            finished, _ = await asyncio.wait(
                waiting_for,
                timeout=MAX_CALL_SECONDS,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not finished:
                return "time_limit"

            if receiving in finished:
                return receiving.result()

            LOGGER.error("[Web] listening stopped during the call: %r", listening.exception())
            return "error"

        finally:
            await self.close(listener, listening)

    async def close(self, listener: Listener | None, listening: asyncio.Task | None) -> None:
        if listening is not None and not listening.done():
            await listener.end()
            await asyncio.wait({listening}, timeout=END_TIMEOUT_SECONDS)

        self._view.stop()
        for task in list(self._background):
            task.cancel()

        log_summary(self._call.voice)
        await self._call.close()
