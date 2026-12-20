from types import SimpleNamespace

from backend.agent.crm_worker import TurnResult
from backend.agent.state import AgentState
from backend.agent.state import Confirmation
from backend.agent.state import ContactDraft
from backend.agent.talker import TalkerReply
from backend.agent.tools.registry import TOOLS
from backend.voice.constants import SAVED_UNHEARD_NOTE
from backend.voice.constants import STEP_NAMES
from backend.voice.speaking.speech_buffer import SpeechBuffer
from backend.voice.voice_loop import CrmJob
from backend.voice.voice_loop import TalkerAnswer
from backend.voice.voice_loop import VoiceLoop

import asyncio
import pytest
import time

pytestmark = pytest.mark.asyncio

SAMPLE_RATE = 24000
STEP_LINE = "I'll open Contacts from the menu on the left."
# Four seconds of silence, standing in for the recorded step line
STEP_AUDIO = bytes(SAMPLE_RATE * 2 * 4)


async def no_audio():
    for chunk in []:
        yield chunk


async def nothing_left() -> None:
    return


class FakeSpeaker:
    """
    Plays each line for a set time without a sound device. A line can be
    set to be cut off, as when the caller talks over it.
    """

    def __init__(self, line_seconds: float, heard_seconds: float | None):
        self.line_seconds = line_seconds
        self.heard_seconds = heard_seconds
        self.current = None
        self.last_audio_end = time.perf_counter()
        self.playing = False

    def is_playing(self) -> bool:
        return self.playing

    async def wait_until_quiet(self) -> None:
        return

    async def stop(self) -> bool:
        return False

    async def play(self, pcm: bytes, label: str):
        started_at = time.perf_counter()
        self.playing = True
        await asyncio.sleep(self.line_seconds)
        self.playing = False
        cut_off = self.heard_seconds is not None
        return SimpleNamespace(
            pump=asyncio.create_task(nothing_left()),
            finished=nothing_left,
            started_at=started_at,
            interrupted=cut_off,
            stopped_at=started_at + self.heard_seconds if cut_off else None,
        )

    async def play_stream(self, chunks, label: str):
        async for _chunk in chunks:
            continue

        return await self.play(b"", label)


class FakeTalkerLoop(VoiceLoop):
    """
    The real turn handling with the talker's answer made up, so these
    run without a microphone, a speaker or any paid call
    """
    browser_words: list[str] = []

    async def answer(self, words: str) -> TalkerAnswer:
        await asyncio.sleep(0.3)
        return TalkerAnswer(
            reply=TalkerReply(
                needs_browser=words in self.browser_words,
                speech=f"answer to: {words}",
            ),
            seconds=0.3,
        )

    def speech_for(self, text: str) -> SpeechBuffer:
        self.fetched.append(text)
        return SpeechBuffer(no_audio)


def make_voice(
    browser_words: list[str] | None = None,
    line_seconds: float = 0.0,
    heard_seconds: float | None = None,
) -> FakeTalkerLoop:
    tracker = SimpleNamespace(
        user_speaking=False,
        mic=SimpleNamespace(last_speech_at=None),
    )
    voice = FakeTalkerLoop(
        tracker,
        speaker=FakeSpeaker(line_seconds, heard_seconds),
        phrases={STEP_LINE: STEP_AUDIO},
        tts_client=None,
        voice_id="",
        sample_rate=SAMPLE_RATE,
    )
    voice.browser_words = browser_words or []
    voice.fetched = []
    voice.crm_worker = FakeCrmWorker(voice)
    return voice


def answered(voice: FakeTalkerLoop) -> list[str]:
    return [
        turn.transcript
        for turn in voice.turns
    ]


async def test_words_before_any_reply_get_one_answer():
    voice = make_voice(line_seconds=1.0)

    voice.on_final("Can you explain about this platform?")
    await asyncio.sleep(0.1)
    voice.on_final("first.")
    # Comes while the reply plays, so it is a turn of its own
    await asyncio.sleep(0.8)
    voice.on_final("And what can you do?")
    await asyncio.sleep(2.5)

    assert answered(voice) == [
        "Can you explain about this platform? first.",
        "And what can you do?",
    ]
    assert not voice.busy


@pytest.mark.parametrize(
    ("heard_seconds", "second_answer"),
    [
        (0.8, "Can you explain this platform? first."),
        (4.0, "first."),
    ],
)
async def test_only_an_early_cut_in_rejoins_the_sentence(heard_seconds: float, second_answer: str):
    """
    Cut off at once, the agent had answered half a sentence. Cut off later,
    the caller heard enough for the next words to be a turn of their own.
    """
    voice = make_voice(heard_seconds=heard_seconds)

    voice.on_final("Can you explain this platform?")
    await asyncio.sleep(0.8)
    voice.on_final("first.")
    await asyncio.sleep(0.8)

    assert answered(voice)[-1] == second_answer


async def test_reply_waits_for_a_caller_who_goes_on_talking():
    voice = make_voice()

    voice.on_final("What do you think?")
    await asyncio.sleep(0.2)
    voice.tracker.user_speaking = True
    await asyncio.sleep(1.0)
    voice.tracker.user_speaking = False
    voice.on_final("Should we fill those")
    await asyncio.sleep(1.0)

    assert answered(voice) == ["What do you think? Should we fill those"]


async def test_browser_request_is_not_joined_with_later_words():
    """
    Its browser work has started by then and cannot be taken back
    """
    voice = make_voice(browser_words=["Her name is Mia."])

    voice.on_final("Her name is Mia.")
    await asyncio.sleep(0.2)
    voice.tracker.user_speaking = True
    await asyncio.sleep(1.0)
    voice.tracker.user_speaking = False
    voice.on_final("What else do you need?")
    await asyncio.sleep(1.0)

    assert answered(voice) == ["Her name is Mia.", "What else do you need?"]


async def test_step_line_heard_in_full_is_reported_as_said():
    voice = make_voice()

    assert await voice.narrate(STEP_LINE)
    assert voice.notes.transcript == [f"Agent: {STEP_LINE}"]
    # Each step is explained once per call
    assert not await voice.narrate(STEP_LINE)


async def test_step_line_cut_off_is_not_reported_as_said():
    """
    The CRM worker is told which steps the caller heard, so a line talked over
    after its first words must not count as one of them
    """
    voice = make_voice(heard_seconds=1.0)

    assert not await voice.narrate(STEP_LINE)
    assert len(voice.notes.transcript) == 1
    assert "menu on the left" not in voice.notes.transcript[0]


async def test_step_line_is_skipped_while_the_caller_talks():
    voice = make_voice()
    voice.tracker.user_speaking = True

    assert not await voice.narrate(STEP_LINE)
    assert voice.notes.transcript == []


class FakeCrmWorker:
    """
    Browser work that goes on until the voice loop has a new request, as
    the real tools do between steps
    """

    def __init__(self, voice: VoiceLoop):
        self.voice = voice
        self.texts: list[str] = []
        self.busy_with: list[str | None] = []
        self.saves: str | None = None
        self.context = SimpleNamespace(
            state=AgentState(user_turn=1),
            session=SimpleNamespace(save_clicked=False),
        )

    async def run_turn(self, text: str) -> TurnResult:
        self.texts.append(text)
        if self.saves is not None:
            self.context.state.saved_records.append(self.saves)
            self.saves = None

        for _ in range(20):
            await asyncio.sleep(0.1)
            if self.voice.has_new_request():
                return TurnResult(reply="", stopped=True)

        self.busy_with.append(self.voice.notes.crm_task)
        return TurnResult(reply="done")


async def test_new_request_stops_the_work_and_is_done_next():
    voice = make_voice(browser_words=["Add a contact.", "Go back to the home page."], line_seconds=0.5)
    voice.crm_worker = FakeCrmWorker(voice)
    working = asyncio.create_task(voice.work())
    try:
        voice.on_final("Add a contact.")
        await asyncio.sleep(1.2)
        started = time.perf_counter()
        voice.on_final("Go back to the home page.")
        while len(voice.crm_worker.texts) < 2:
            await asyncio.sleep(0.02)

        # The talker's 0.3 s, then the next check between steps
        assert time.perf_counter() - started < 0.8
        assert voice.crm_worker.texts[1].endswith("Go back to the home page.")
        assert "stopped" in voice.crm_worker.texts[1]

        await asyncio.sleep(2.5)
        # The quick replies are told what is being worked on throughout
        assert voice.crm_worker.busy_with == ["Go back to the home page."]
        assert not voice.busy

    finally:
        working.cancel()


async def test_new_request_does_not_wait_behind_an_old_report():
    """
    In a simulated call a correction sat for ten seconds, because the report
    on the work before it was still waiting for a quiet moment
    """
    voice = make_voice(browser_words=["Add a contact.", "Go back to the home page."], line_seconds=2.0)
    working = asyncio.create_task(voice.work())
    try:
        voice.on_final("Add a contact.")
        await asyncio.sleep(2.0)
        # The work ends at 2.3 s, while the caller is talking
        voice.tracker.user_speaking = True
        await asyncio.sleep(0.5)
        voice.tracker.user_speaking = False
        voice.on_final("Go back to the home page.")
        # The quick reply is out after 0.3 s and goes on playing for two more
        await asyncio.sleep(0.8)

        assert len(voice.crm_worker.texts) == 2
        assert voice.crm_worker.texts[1].endswith("Go back to the home page.")

    finally:
        working.cancel()


async def test_save_the_caller_was_not_told_about_is_passed_on():
    """
    In a simulated call "wait, hold on" came just after the click. The
    report was dropped, and the agent asked what to change without saying
    the contact was already saved.
    """
    voice = make_voice(browser_words=["Yes.", "Wait, hold on."])
    voice.crm_worker = FakeCrmWorker(voice)
    voice.crm_worker.saves = "Priya"
    working = asyncio.create_task(voice.work())
    try:
        voice.on_final("Yes.")
        await asyncio.sleep(1.0)
        voice.on_final("Wait, hold on.")
        while len(voice.crm_worker.texts) < 2:
            await asyncio.sleep(0.02)

        assert SAVED_UNHEARD_NOTE not in voice.crm_worker.texts[0]
        assert SAVED_UNHEARD_NOTE in voice.crm_worker.texts[1]

    finally:
        working.cancel()


async def test_save_report_cut_off_before_a_word_is_passed_on():
    voice = make_voice(heard_seconds=0.0)
    voice.crm_worker = FakeCrmWorker(voice)
    voice.crm_worker.saves = "Priya"
    await voice.run_job(CrmJob(words="Yes.", said="Saving it now."))

    assert voice._crm_note is not None
    assert SAVED_UNHEARD_NOTE in voice._crm_note


async def test_a_spelled_name_reaches_the_browser_as_one_word():
    """
    Spelled with a pause, which Flux hears as two turns
    """
    voice = make_voice(browser_words=["It's spelled w o l k o w."])
    voice.on_final("It's spelled w o l.")
    voice.on_final("k o w.")
    await asyncio.sleep(0.8)

    job = voice._jobs.get_nowait()
    assert job.words == "It's spelled Wolkow."
    assert voice.notes.transcript[0] == "Caller: It's spelled Wolkow."


async def test_speech_is_fetched_only_for_a_reply_that_is_used():
    """
    Every fetched reply costs voice credits, heard or not
    """
    voice = make_voice()
    voice.on_early("Can you")
    await asyncio.sleep(0.5)
    voice.on_early("Can you help me?")
    await asyncio.sleep(0.5)
    assert voice.fetched == []

    voice.on_final("Can you help me?")
    await asyncio.sleep(0.2)
    assert voice.fetched == ["answer to: Can you help me?"]


async def test_click_holds_for_a_voice_not_yet_recognized():
    """
    The mic hears a voice most of a second before the first word is
    recognized, and a save must not slip through in between
    """
    voice = make_voice(browser_words=["Wait."])
    voice.tracker.mic.last_speech_at = time.perf_counter()
    holding = asyncio.create_task(voice.wait_until_understood())
    await asyncio.sleep(0.8)
    assert not holding.done()

    voice.on_final("Wait.")
    assert await asyncio.wait_for(holding, timeout=1.5)
    assert voice.has_new_request()


async def test_constant_noise_does_not_block_the_click():
    voice = make_voice()
    holding = asyncio.create_task(voice.wait_until_understood())
    for _ in range(35):
        voice.tracker.mic.last_speech_at = time.perf_counter()
        await asyncio.sleep(0.1)

    assert holding.done()
    assert holding.result()


async def test_question_during_the_work_does_not_stop_it():
    voice = make_voice(browser_words=["Add a contact."])
    voice.crm_worker = FakeCrmWorker(voice)
    working = asyncio.create_task(voice.work())
    try:
        voice.on_final("Add a contact.")
        await asyncio.sleep(1.0)
        voice.on_final("Is the email required?")
        await asyncio.sleep(3.0)

        assert len(voice.crm_worker.texts) == 1
        assert voice.crm_worker.busy_with == ["Add a contact."]

    finally:
        working.cancel()


@pytest.mark.parametrize(
    ("words", "read_back_turn", "save_clicked", "stops"),
    [
        ("Wait, is that the right email?", 1, False, True),
        # Not a question, so the talker's own decision stands
        ("Thank you.", 1, False, False),
        # Too late to stop, so the talker's honest answer is enough
        ("Wait, is that the right email?", 1, True, False),
        # The read-back is still being made, and nothing is about to be saved
        ("Is the email required?", 2, False, False),
    ],
)
async def test_question_before_the_click_stops_the_save(words: str, read_back_turn: int, save_clicked: bool, stops: bool):
    voice = make_voice()
    context = voice.crm_worker.context
    context.state.user_turn = 2
    context.state.confirmation = Confirmation(draft=ContactDraft(), user_turn=read_back_turn)
    context.session.save_clicked = save_clicked
    voice.notes.crm_task = "Yes."
    voice.on_final(words)
    await asyncio.sleep(0.6)

    assert voice.has_new_request() == stops


async def test_click_holds_until_the_caller_is_understood():
    voice = make_voice(browser_words=["Go back."])
    assert await voice.wait_until_understood()

    voice.tracker.user_speaking = True
    holding = asyncio.create_task(voice.wait_until_understood())
    await asyncio.sleep(0.5)
    assert not holding.done()

    voice.tracker.user_speaking = False
    voice.on_final("Go back.")
    await asyncio.sleep(0.15)
    assert not holding.done()

    assert await asyncio.wait_for(holding, timeout=1.0)
    assert voice.has_new_request()


async def test_click_is_not_held_by_the_reply_to_its_own_request():
    """
    The browser starts while "Sure, one moment" is still being said
    """
    voice = make_voice(browser_words=["Add a contact."], line_seconds=2.0)
    voice.on_final("Add a contact.")
    await asyncio.sleep(0.6)
    assert voice.speaker.is_playing()

    started = time.perf_counter()
    assert await voice.wait_until_understood()
    assert time.perf_counter() - started < 0.1


async def test_step_line_gives_way_to_a_new_request():
    voice = make_voice(browser_words=["Go back."], line_seconds=2.0)
    voice.on_final("Go back.")
    await asyncio.sleep(0.5)

    started = time.perf_counter()
    assert not await voice.narrate(STEP_LINE)
    assert time.perf_counter() - started < 0.5


async def test_every_tool_has_a_step_name():
    """
    Without one, the talker cannot say what is happening while that
    tool runs
    """
    assert set(STEP_NAMES) == set(TOOLS)
