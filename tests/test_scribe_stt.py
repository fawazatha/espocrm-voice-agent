from functools import partial
from types import SimpleNamespace

from src.voice import scribe_stt
from src.voice.constants import TURN_EVENTS
from src.voice.scribe_stt import ScribeSTTService
from src.voice.scribe_stt import only_thinking

import asyncio
import pytest
import pytest_asyncio
import time

pytestmark = pytest.mark.asyncio


class TurnLog:
    def __init__(self):
        self.events: list[str] = []

    async def record(self, event: str, service, transcript: str | None = None) -> None:
        name = event.removeprefix("on_")
        self.events.append(name if transcript is None else f"{name}: {transcript}")


@pytest.fixture
def log() -> TurnLog:
    return TurnLog()


@pytest.fixture
def mic() -> SimpleNamespace:
    return SimpleNamespace(last_speech_at=None)


@pytest_asyncio.fixture
async def scribe(log: TurnLog, mic: SimpleNamespace) -> ScribeSTTService:
    service = ScribeSTTService(eager_threshold=0.3, mic=mic)
    for event in TURN_EVENTS:
        service.add_event_handler(event, partial(log.record, event))

    return service


async def receive(service: ScribeSTTService, messages: list[tuple[str, str]]) -> None:
    for kind, text in messages:
        await service._process_response({"message_type": kind, "text": text})


async def test_turn_that_resumes_is_reported_like_a_call_expects(scribe: ScribeSTTService, log: TurnLog):
    """
    The messages Scribe sent in a recorded call, where "plan" turned out to
    be the start of "platform"
    """
    await receive(
        scribe,
        [
            ("partial_transcript", "Can you"),
            ("partial_transcript", "Can you explain about this plan?"),
            ("eager_end_of_turn", "Can you explain about this plan?"),
            ("partial_transcript", "Can you explain about this platf"),
            ("turn_resumed", "Can you explain about this platf"),
            ("partial_transcript", "Can you explain about this platform?"),
            ("eager_end_of_turn", "Can you explain about this platform?"),
            ("committed_transcript", "Can you explain about this platform?"),
            ("committed_transcript", ""),
        ],
    )
    assert log.events == [
        "start_of_turn: Can you",
        "update: Can you",
        "update: Can you explain about this plan?",
        "eager_end_of_turn: Can you explain about this plan?",
        "update: Can you explain about this platf",
        "turn_resumed",
        "update: Can you explain about this platform?",
        "eager_end_of_turn: Can you explain about this platform?",
        "end_of_turn: Can you explain about this platform?",
    ]


async def test_thinking_sounds_do_not_start_a_turn(scribe: ScribeSTTService, log: TurnLog):
    """
    "Hmm" while the agent talks must not cut it off
    """
    await receive(
        scribe,
        [
            ("partial_transcript", "Hmm."),
            ("eager_end_of_turn", "Hmm."),
            ("committed_transcript", "Hmm."),
        ],
    )
    assert log.events == []


async def test_sentence_that_starts_with_a_thinking_sound_is_kept_whole(scribe: ScribeSTTService, log: TurnLog):
    await receive(
        scribe,
        [
            ("partial_transcript", "Hmm."),
            ("partial_transcript", "Hmm. Save it"),
            ("committed_transcript", "Hmm. Save it."),
        ],
    )
    assert log.events[0] == "start_of_turn: Hmm. Save it"
    assert log.events[-1] == "end_of_turn: Hmm. Save it."


@pytest.mark.parametrize("ending", ["", "Hmm."])
async def test_turn_that_came_to_nothing_still_ends(scribe: ScribeSTTService, log: TurnLog, ending: str):
    await receive(
        scribe,
        [
            ("partial_transcript", "NX"),
            ("committed_transcript", ending),
        ],
    )
    assert log.events[-1] == "end_of_turn: "


@pytest.mark.parametrize(
    ("transcript", "thinking"),
    [
        ("Hmm...", True),
        ("Uh, um.", True),
        ("Mm-hmm.", False),
        ("Uh-huh.", False),
        ("Yep.", False),
        ("Um, no.", False),
    ],
)
async def test_a_spoken_yes_is_not_a_thinking_sound(transcript: str, thinking: bool):
    assert only_thinking(transcript) == thinking


async def finish_a_turn(scribe: ScribeSTTService, mic: SimpleNamespace, log: TurnLog) -> None:
    """
    The caller's last sound comes some time before Scribe ends the turn
    """
    mic.last_speech_at = time.perf_counter() - 0.9
    await receive(
        scribe,
        [
            ("partial_transcript", "You can save a contact for me, huh?"),
            ("committed_transcript", "You can save a contact for me, huh?"),
        ],
    )
    log.events.clear()


async def test_word_made_up_in_the_silence_is_ignored(scribe: ScribeSTTService, log: TurnLog, mic: SimpleNamespace):
    """
    In a call, "Huh." was made up after a question and never ended, so the
    agent kept its answer back for 8 seconds
    """
    await finish_a_turn(scribe, mic, log)
    await receive(
        scribe,
        [
            ("partial_transcript", "Huh."),
            ("eager_end_of_turn", "Huh."),
        ],
    )
    assert log.events == []

    mic.last_speech_at = time.perf_counter()
    await receive(
        scribe,
        [
            ("partial_transcript", "What do you"),
            ("turn_resumed", "What do you"),
            ("committed_transcript", "What do you need?"),
        ],
    )
    assert log.events[0] == "start_of_turn: What do you"
    assert log.events[-1] == "end_of_turn: What do you need?"


async def test_made_up_yes_is_not_an_answer(scribe: ScribeSTTService, log: TurnLog, mic: SimpleNamespace):
    """
    Even one that Scribe does end must not confirm a save
    """
    await finish_a_turn(scribe, mic, log)
    await receive(
        scribe,
        [
            ("partial_transcript", "Yeah."),
            ("committed_transcript", "Yeah."),
        ],
    )
    assert log.events == []


async def test_caller_who_goes_straight_on_is_heard(scribe: ScribeSTTService, log: TurnLog, mic: SimpleNamespace):
    await finish_a_turn(scribe, mic, log)
    mic.last_speech_at = time.perf_counter()
    await receive(
        scribe,
        [
            ("partial_transcript", "No."),
            ("committed_transcript", "No."),
        ],
    )
    assert log.events[-1] == "end_of_turn: No."


async def test_turn_scribe_leaves_open_is_closed(
    scribe: ScribeSTTService,
    log: TurnLog,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(scribe_stt, "STUCK_TURN_SECONDS", 0.1)
    await receive(scribe, [("partial_transcript", "Save it")])
    async for _frame in scribe.run_stt(b""):
        assert log.events[-1] != "end_of_turn: Save it"

    await asyncio.sleep(0.15)
    async for _frame in scribe.run_stt(b""):
        assert log.events[-1] == "end_of_turn: Save it"
