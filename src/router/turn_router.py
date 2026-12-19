from dataclasses import dataclass
from pipecat.classifiers.base_classifier import ChoiceQuestion
from pipecat.classifiers.base_classifier import ClassifierError
from pipecat.classifiers.typesafe.jev.classifier import JevClassifier
from pipecat.classifiers.typesafe.jev.client import JevClient
from pipecat.turns.user_stop.classifier_user_turn_stop_strategy import TURN_COMPLETION_QUESTION

from src.config.constants import JEV_MODEL
from src.config.constants import OPENROUTER_BASE_URL
from src.config.env import OPENROUTER_API_KEY

import asyncio
import logging
import time

LOGGER = logging.getLogger(__name__)

# Past this the router is skipped for the turn, so a slow Jev call never
# delays the reply that would have come anyway
ROUTER_TIMEOUT_SECONDS = 0.8
# Looser than the per-turn cap so the first TLS handshake at warm-up can
# finish. classify_turn enforces the real limit.
CLIENT_TIMEOUT_SECONDS = 3.0

TURN_KIND_QUESTION = ChoiceQuestion(
    instructions=(
        "A user is talking to a voice assistant that creates a contact in a CRM. "
        "Which kind of turn is the user's last message?"
    ),
    options={
        "start_task": "asks to create or add a contact, or to be guided through it",
        "give_details": "gives contact details such as a name, email, phone, title or company",
        "correction": "changes or fixes a detail that was already given or filled in",
        "question": "asks what the assistant is doing, did, or how something works",
        "confirm": "agrees to go ahead, for example to save",
        "cancel": "asks to stop, cancel or discard",
        "other": None,
    },
)


@dataclass
class TurnDecision:
    completion: str
    completion_probability: float
    kind: str
    kind_probability: float
    seconds: float


def make_classifier() -> JevClassifier:
    client = JevClient(
        api_key=OPENROUTER_API_KEY,
        base_url=OPENROUTER_BASE_URL,
        model=JEV_MODEL,
        timeout=CLIENT_TIMEOUT_SECONDS,
        # A retry after backoff would arrive too late to be spoken anyway
        max_retries=0,
    )
    return JevClassifier(client=client)


def conversation_state(user_text: str, last_bot_line: str | None) -> list[dict]:
    state = []
    if last_bot_line:
        state.append(
            {
                "role": "assistant",
                "content": last_bot_line,
            }
        )

    state.append(
        {
            "role": "user",
            "content": user_text,
        }
    )
    return state


async def classify_turn(
    classifier: JevClassifier,
    user_text: str,
    last_bot_line: str | None,
) -> TurnDecision | None:
    """
    Both questions go in one Jev request, so the router costs one round trip.
    Returns None on failure or timeout, which means the turn goes on
    without a judgement.
    """
    started = time.perf_counter()
    try:
        results = await asyncio.wait_for(
            classifier.ask(
                conversation_state(user_text, last_bot_line),
                {
                    "completion": TURN_COMPLETION_QUESTION,
                    "kind": TURN_KIND_QUESTION,
                },
            ),
            timeout=ROUTER_TIMEOUT_SECONDS,
        )

    except (ClassifierError, asyncio.TimeoutError) as error:
        LOGGER.warning("[Router] skipped for %r: %r", user_text, error)
        return None

    completion = results["completion"]
    kind = results["kind"]
    return TurnDecision(
        completion=completion.choice,
        completion_probability=completion.confidence,
        kind=kind.choice,
        kind_probability=kind.confidence,
        seconds=time.perf_counter() - started,
    )
