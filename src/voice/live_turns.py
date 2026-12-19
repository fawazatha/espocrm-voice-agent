from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field

from src.router.speculative_router import SpeculativeRouter
from src.router.speculative_router import normalized
from src.router.turn_router import TurnDecision
from src.voice.mic_source import MicSource
from src.utils.tasks import spawn
from src.voice.speaker import Speaker

import asyncio
import logging
import sys
import time

LOGGER = logging.getLogger(__name__)

# What the agent would have just said, so Jev judges the turn in context
OPENING_LINE = "Hi, I can help you create a contact in EspoCRM. What would you like to do?"


@dataclass
class LiveTurn:
    signal_ms: float | None = None
    signal_kind: str | None = None
    transcript: str | None = None
    decision: TurnDecision | None = None
    decision_ms: float | None = None
    cache_hit: bool = False
    generation: int = 0


@dataclass
class LiveTurnTracker:
    """
    Jev works on the words while the user talks, the decision is taken on the first end-of-turn signal,
    and it is dropped if the user keeps talking
    """
    router: SpeculativeRouter
    mic: MicSource
    speaker: Speaker
    turns: list[LiveTurn] = field(default_factory=list)
    # What the agent said last, so Jev judges each turn as a reply to it
    last_bot_line: str = OPENING_LINE
    # Handed each finished turn, for the agent to act on
    on_final: Callable[[str], None] | None = None
    # Handed each early end of turn, for work that is safe to start on words
    # that may still change
    on_early: Callable[[str], None] | None = None
    # True from the start of the caller's turn until its end, so the agent
    # never starts talking over them
    user_speaking: bool = False
    background: set[asyncio.Task] = field(default_factory=set)

    def since_speech(self) -> float | None:
        if self.mic.last_speech_at is None:
            return None

        return (time.perf_counter() - self.mic.last_speech_at) * 1000

    def current(self) -> LiveTurn:
        if not self.turns:
            self.start_turn()

        return self.turns[-1]

    def start_turn(self) -> None:
        self.turns.append(LiveTurn())
        self.router.new_turn(self.last_bot_line)

    async def on_start_of_turn(self, service, transcript: str) -> None:
        self.user_speaking = True
        # Talking over the agent cuts it off at once
        if await self.speaker.stop():
            sys.stdout.write("\n")
            LOGGER.info("[Live] you talked over the agent, playback stopped")

        self.start_turn()

    async def on_update(self, service, transcript: str) -> None:
        self.router.on_partial(transcript)
        # A live caption, not a log line, so it rewrites itself in place
        sys.stdout.write(f"\r  hearing: {transcript[-90:]:<90}")
        sys.stdout.flush()

    async def on_turn_resumed(self, service) -> None:
        self.user_speaking = True
        turn = self.current()
        turn.generation += 1
        turn.decision = None
        turn.signal_ms = None
        turn.transcript = None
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
        turn = self.current()
        if turn.transcript is not None and normalized(turn.transcript) == normalized(transcript):
            return

        turn.generation += 1
        turn.signal_ms = self.since_speech()
        turn.signal_kind = kind
        turn.transcript = transcript
        sys.stdout.write("\n")
        LOGGER.info(
            "[Live] %s end of turn %s ms after you went quiet: %r",
            kind,
            f"{turn.signal_ms:.0f}" if turn.signal_ms is not None else "?",
            transcript,
        )
        spawn(
            self.background,
            self.route(turn, transcript, turn.generation),
        )

    async def route(self, turn: LiveTurn, transcript: str, generation: int) -> None:
        routed = await self.router.decide(transcript)
        decision = routed.decision
        if generation != turn.generation or decision is None:
            return

        turn.decision = decision
        turn.decision_ms = self.since_speech()
        turn.cache_hit = routed.cache_hit
        LOGGER.info(
            "[Live] Jev %s -> %s (%.2f), %s (%.2f) | %s ms after you went quiet",
            "ready before you finished" if routed.cache_hit else f"waited {routed.waited * 1000:.0f} ms",
            decision.completion,
            decision.completion_probability,
            decision.kind,
            decision.kind_probability,
            f"{turn.decision_ms:.0f}" if turn.decision_ms is not None else "?",
        )
