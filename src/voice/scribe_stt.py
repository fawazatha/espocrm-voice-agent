from collections.abc import AsyncGenerator
from urllib.parse import urlencode

from pipecat.frames.frames import Frame
from pipecat.services.elevenlabs.stt import CommitStrategy
from pipecat.services.elevenlabs.stt import ElevenLabsRealtimeSTTService
from websockets.protocol import State

from src.config.constants import SCRIBE_MODEL
from src.config.env import ELEVENLABS_API_KEY
from src.voice.constants import END_OF_TURN_THRESHOLD
from src.voice.constants import KEYTERMS
from src.voice.constants import MADE_UP_WINDOW_SECONDS
from src.voice.constants import SOUND_MARGIN_SECONDS
from src.voice.constants import STUCK_TURN_SECONDS
from src.voice.constants import THINKING_SOUNDS
from src.voice.constants import TURN_EVENTS
from src.voice.mic_source import MicSource

import logging
import time

LOGGER = logging.getLogger(__name__)

SCRIBE_HOST = "api.elevenlabs.io"
SCRIBE_PATH = "/v1/speech-to-text/realtime"


def scribe_url(model: str, sample_rate: int, eager_threshold: float, keyterms: list[str]) -> str:
    params = {
        "model_id": model,
        "audio_format": f"pcm_{sample_rate}",
        "language_code": "en",
        "commit_strategy": "turn_prediction",
        "end_of_turn_threshold": END_OF_TURN_THRESHOLD,
        "eager_end_of_turn_threshold": eager_threshold,
        "keyterms": keyterms,
    }
    return f"wss://{SCRIBE_HOST}{SCRIBE_PATH}?{urlencode(params, doseq=True)}"


def only_thinking(transcript: str) -> bool:
    """
    Scribe writes down "Hmm" and "Uh" as words. On their own they are a
    caller listening or thinking, so they must not cut the agent off or be
    answered. "Mm-hmm" is a yes and is not one of them.
    """
    words = [
        word.strip(".,!?-…").lower()
        for word in transcript.split()
    ]
    return all(
        word in THINKING_SOUNDS
        for word in words
        if word
    )


class ScribeSTTService(ElevenLabsRealtimeSTTService):
    """
    Pipecat connects to Scribe but knows nothing of the turns Scribe v3 Live
    predicts. This asks for them and reports them as turn events, the start
    of a turn included, which Scribe only shows as the first words heard.
    """

    def __init__(self, eager_threshold: float, mic: MicSource):
        # Pipecat only sends its own commits under MANUAL, and here the
        # model decides when a turn is over
        super().__init__(
            api_key=ELEVENLABS_API_KEY,
            commit_strategy=CommitStrategy.VAD,
            settings=ElevenLabsRealtimeSTTService.Settings(
                model=SCRIBE_MODEL,
                keyterms=KEYTERMS,
            ),
        )
        self._eager_threshold = eager_threshold
        self._mic = mic
        self._in_turn = False
        self._last_words = ""
        self._turn_ended_at: float | None = None
        self._last_message_at = 0.0
        for event in TURN_EVENTS:
            # In order, because a short answer can start and end a turn in
            # the same moment
            self._register_event_handler(event, sync=True)

    async def _connect_websocket(self) -> None:
        if self._websocket and self._websocket.state is State.OPEN:
            return

        # A dropped connection forgets the turn it was in the middle of, so
        # what was heard of it is handed on rather than lost
        await self.end_turn(self._last_words)
        url = scribe_url(SCRIBE_MODEL, self.send_sample_rate, self._eager_threshold, KEYTERMS)
        try:
            self._websocket = await self._websocket_connect(
                url,
                additional_headers={"xi-api-key": ELEVENLABS_API_KEY},
            )

        except Exception as error:
            # Pipecat's receive loop retries the connection, so a failed
            # attempt is reported and not raised
            self._websocket = None
            LOGGER.warning("[Scribe] could not connect: %r", error)
            await self.push_error(error_msg=f"Unable to connect to Scribe: {error}", exception=error)
            return

        await self._call_event_handler("on_connected")

    async def run_stt(self, audio: bytes) -> AsyncGenerator[Frame | None, None]:
        # Audio arrives all through the call, so it also serves as the clock
        # for a turn that Scribe has stopped saying anything about
        if self._in_turn and time.perf_counter() - self._last_message_at > STUCK_TURN_SECONDS:
            LOGGER.info("[Scribe] closed a turn it left open: %r", self._last_words)
            await self.end_turn(self._last_words)

        async for frame in super().run_stt(audio):
            yield frame

    async def _process_response(self, data: dict) -> None:
        self._last_message_at = time.perf_counter()
        kind = data.get("message_type")
        transcript = (data.get("text") or "").strip()
        if kind == "partial_transcript":
            await self.hear(transcript)

        elif kind == "eager_end_of_turn":
            await self.hear(transcript)
            if self._in_turn:
                await self._call_event_handler("on_eager_end_of_turn", transcript)

        elif kind == "turn_resumed":
            if self._in_turn:
                await self._call_event_handler("on_turn_resumed")

        elif kind == "committed_transcript":
            await self.hear(transcript)
            await self.end_turn(transcript)

        elif "error" in data:
            LOGGER.warning("[Scribe] %s: %s", kind, data["error"])
            await super()._process_response(data)

    def made_up(self) -> bool:
        """
        True for words that follow a turn at once without any sound on the
        mic. Only for a moment after a turn, so a caller too quiet for the
        mic's threshold is still heard the rest of the time.
        """
        if self._turn_ended_at is None or time.perf_counter() - self._turn_ended_at > MADE_UP_WINDOW_SECONDS:
            return False

        last_sound = self._mic.last_speech_at
        return last_sound is None or last_sound < self._turn_ended_at - SOUND_MARGIN_SECONDS

    async def hear(self, transcript: str) -> None:
        if not transcript:
            return

        if not self._in_turn:
            if only_thinking(transcript):
                return

            if self.made_up():
                LOGGER.info("[Scribe] ignored %r, nothing was heard on the mic", transcript)
                return

            self._in_turn = True
            await self._call_event_handler("on_start_of_turn", transcript)

        if transcript != self._last_words:
            self._last_words = transcript
            await self._call_event_handler("on_update", transcript)

    async def end_turn(self, transcript: str) -> None:
        """
        A turn that came to nothing, such as a noise first taken for a word,
        still has to end, or the agent would wait for the caller forever
        """
        if not self._in_turn:
            return

        self._in_turn = False
        self._last_words = ""
        self._turn_ended_at = time.perf_counter()
        heard = "" if only_thinking(transcript) else transcript
        await self._call_event_handler("on_end_of_turn", heard)


def make_stt(eager_threshold: float, mic: MicSource) -> ScribeSTTService:
    return ScribeSTTService(eager_threshold, mic)
