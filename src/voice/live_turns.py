from collections.abc import Callable
from dataclasses import dataclass

from src.voice.mic_source import AudioSource
from src.voice.speaker import Speaker
from src.voice.spoken_text import normalized

import logging
import sys
import time

LOGGER = logging.getLogger(__name__)

OPENING_LINE = "Hi, I can help you create a contact in EspoCRM. What would you like to do?"


@dataclass
class LiveTurnTracker:
    """
    Follows the caller's turns as Flux hears them. Work may start on the first
    sign that a turn is over, and is dropped if the caller keeps talking.
    """
    mic: AudioSource
    speaker: Speaker
    # The words of the last end-of-turn signal, as Flux often repeats it
    signaled: str | None = None
    # Handed each finished turn, for the agent to act on
    on_final: Callable[[str], None] | None = None
    # Handed each early end of turn, for work that is safe to start on words
    # that may still change
    on_early: Callable[[str], None] | None = None
    # Handed the words so far while the caller talks, for a live caption
    on_hearing: Callable[[str], None] | None = None
    # True from the start of the caller's turn until its end, so the agent
    # never starts talking over them
    user_speaking: bool = False

    def since_speech(self) -> float | None:
        if self.mic.last_speech_at is None:
            return None

        return (time.perf_counter() - self.mic.last_speech_at) * 1000

    async def on_start_of_turn(self, service, transcript: str) -> None:
        self.user_speaking = True
        # Talking over the agent cuts it off at once
        if await self.speaker.stop():
            sys.stdout.write("\n")
            LOGGER.info("[Live] you talked over the agent, playback stopped")

        self.signaled = None

    async def on_update(self, service, transcript: str) -> None:
        if self.on_hearing is not None:
            self.on_hearing(transcript)

        # A live caption, not a log line, so it rewrites itself in place
        sys.stdout.write(f"\r  hearing: {transcript[-90:]:<90}")
        sys.stdout.flush()

    async def on_turn_resumed(self, service) -> None:
        self.user_speaking = True
        self.signaled = None
        sys.stdout.write("\n")
        LOGGER.info("[Live] you kept talking, early decision dropped")

    async def on_eager_end_of_turn(self, service, transcript: str) -> None:
        self.signal(transcript, "early")
        if self.on_early is not None and transcript.strip():
            self.on_early(transcript.strip())

    async def on_end_of_turn(self, service, transcript: str) -> None:
        self.user_speaking = False
        if not transcript.strip():
            # A noise first taken for a word, so there is nothing to answer
            return

        self.signal(transcript, "final")
        # Only the final signal reaches the agent, because its tools change the
        # page and an early signal can still be withdrawn
        if self.on_final is not None:
            self.on_final(transcript.strip())

    def signal(self, transcript: str, kind: str) -> None:
        words = normalized(transcript)
        if words == self.signaled:
            return

        self.signaled = words
        quiet_ms = self.since_speech()
        sys.stdout.write("\n")
        LOGGER.info(
            "[Live] %s end of turn %s ms after you went quiet: %r",
            kind,
            f"{quiet_ms:.0f}" if quiet_ms is not None else "?",
            transcript,
        )
