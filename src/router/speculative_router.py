from dataclasses import dataclass
from dataclasses import field

from src.router.turn_router import TurnDecision
from src.router.turn_router import classify_turn
from src.utils.tasks import spawn

import asyncio
import logging
import time

LOGGER = logging.getLogger(__name__)


def normalized(transcript: str | None) -> str:
    """
    The punctuation of a sentence can change while it is still being said,
    so transcripts are compared on their words only
    """
    if transcript is None:
        return ""

    words = "".join(
        character.lower()
        for character in transcript
        if character.isalnum() or character.isspace()
    )
    return " ".join(words.split())


@dataclass
class RoutedTurn:
    decision: TurnDecision | None
    # Seconds the caller waited on Jev after the end-of-turn signal.
    # Zero when the answer was already worked out while they were talking.
    waited: float
    cache_hit: bool


@dataclass
class SpeculativeRouter:
    """
    Asks Jev about the in-progress transcript while the user is still
    talking, so the answer for the final words is usually ready the moment
    Flux decides the turn is over. One request runs at a time, always on the
    newest words, which keeps the call count to a few per turn.
    """
    classifier: object
    last_bot_line: str | None = None
    decisions: dict[str, TurnDecision | None] = field(default_factory=dict)
    pending: dict[str, asyncio.Task] = field(default_factory=dict)
    # Holds every call until it ends, since pending is cleared on each new turn
    running: set[asyncio.Task] = field(default_factory=set)
    latest_partial: str | None = None
    calls: int = 0
    turn_id: int = 0

    def new_turn(self, last_bot_line: str | None) -> None:
        self.turn_id += 1
        self.last_bot_line = last_bot_line
        self.decisions.clear()
        self.pending.clear()
        self.latest_partial = None

    def _launch(self, transcript: str) -> asyncio.Task:
        key = normalized(transcript)
        task = spawn(
            self.running,
            self._classify(key, transcript, self.last_bot_line, self.turn_id),
        )
        self.pending[key] = task
        self.calls += 1
        return task

    async def _classify(
        self,
        key: str,
        transcript: str,
        last_bot_line: str | None,
        turn_id: int,
    ) -> TurnDecision | None:
        decision = await classify_turn(
            self.classifier,
            user_text=transcript,
            last_bot_line=last_bot_line,
        )
        # A call from an earlier turn judged other words in another context,
        # so its answer is returned to its own caller but never cached
        if turn_id != self.turn_id:
            return decision

        self.decisions[key] = decision
        self.pending.pop(key, None)
        # The user may have said more while this call ran, so the newest
        # words get their own call as soon as this one is free
        if self.latest_partial is not None and normalized(self.latest_partial) not in self.decisions:
            self.on_partial(self.latest_partial)

        return decision

    def on_partial(self, transcript: str) -> None:
        self.latest_partial = transcript
        key = normalized(transcript)
        if not key or key in self.decisions or key in self.pending:
            return

        if self.pending:
            return

        self._launch(transcript)

    async def decide(self, transcript: str) -> RoutedTurn:
        started = time.perf_counter()
        key = normalized(transcript)
        if key in self.decisions:
            return RoutedTurn(
                decision=self.decisions[key],
                waited=0.0,
                cache_hit=True,
            )

        task = self.pending.get(key) or self._launch(transcript)
        decision = await task
        return RoutedTurn(
            decision=decision,
            waited=time.perf_counter() - started,
            cache_hit=False,
        )
