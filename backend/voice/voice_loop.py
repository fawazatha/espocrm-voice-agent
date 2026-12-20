from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field
from functools import partial

from httpx import AsyncClient

from backend.agent.crm_worker import CrmWorker
from backend.agent.crm_worker import TurnResult
from backend.agent.talker import CallNotes
from backend.agent.talker import render_notes
from backend.agent.talker import Talker
from backend.agent.talker import TalkerReply
from backend.utils.tasks import spawn
from backend.voice.constants import ALREADY_SAID_NOTE
from backend.voice.constants import CUT_OFF_MARK
from backend.voice.constants import HEARD_PART_NOTE
from backend.voice.constants import MAX_FILLERS_PER_JOB
from backend.voice.constants import MAX_SOUND_HOLD_SECONDS
from backend.voice.constants import MAX_WAIT_FOR_CALLER_SECONDS
from backend.voice.constants import MEANWHILE_NOTE
from backend.voice.constants import NARRATION_WAIT_SECONDS
from backend.voice.constants import NOT_HEARD_NOTE
from backend.voice.constants import PLAYER_GRACE_SECONDS
from backend.voice.constants import REJOIN_SECONDS
from backend.voice.constants import REPLY_STREAM_TIMEOUT_SECONDS
from backend.voice.constants import SAVED_UNHEARD_NOTE
from backend.voice.constants import SILENCE_LIMIT_SECONDS
from backend.voice.constants import SOUND_SETTLE_SECONDS
from backend.voice.constants import SPEECH_FAILED_LINE
from backend.voice.constants import STEP_HOLD_SECONDS
from backend.voice.constants import STEP_NAMES
from backend.voice.constants import STOPPED_NOTE
from backend.voice.constants import STUCK_CHECK_SECONDS
from backend.voice.constants import STUCK_WARNING_SECONDS
from backend.voice.constants import WATCH_INTERVAL_SECONDS
from backend.voice.constants import WHOLE_SENTENCE_NOTE
from backend.voice.hearing.live_turns import LiveTurnTracker
from backend.voice.hearing.transcripts import continued
from backend.voice.hearing.transcripts import normalized
from backend.voice.hearing.transcripts import with_spelled_words
from backend.voice.speaking.elevenlabs import stream_speech
from backend.voice.speaking.phrases import OPENING_LINE
from backend.voice.speaking.progress_lines import progress_phrase
from backend.voice.speaking.speaker import Playback
from backend.voice.speaking.speaker import Speaker
from backend.voice.speaking.speech_buffer import SpeechBuffer
from backend.voice.speaking.spoken_text import spoken_form

import asyncio
import logging
import re
import time

LOGGER = logging.getLogger(__name__)


def heard_part(reply: str, heard_seconds: float, audio_seconds: float) -> str:
    """
    Speech runs at a steady pace, so the share of the audio that played is
    close to the share of the words that were heard
    """
    if audio_seconds <= 0:
        return ""

    words = reply.split()
    share = min(1.0, max(0.0, heard_seconds / audio_seconds))
    return " ".join(words[:int(len(words) * share)]).rstrip(",.")


def details_were_heard(reply: str, heard: str) -> bool:
    """
    A read-back ends with a short question ("Shall I save it?"), and callers
    answer it by talking over it. Cut off there, every detail was heard and
    the caller's answer counts. Cut off earlier, something was missed.
    """
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    if len(sentences) < 2 or not sentences[-1].endswith("?"):
        return False

    detail_words = len(reply.split()) - len(sentences[-1].split())
    return len(heard.split()) >= detail_words


@dataclass
class VoiceTurn:
    transcript: str
    quiet_at: float
    final_at: float
    talker_seconds: float = 0.0
    # Set once its reply starts going out. Until then, more words from the
    # caller are joined to this turn instead of getting a separate answer.
    committed: bool = False
    superseded: bool = False
    # Set when its reply's audio starts. A quick reply that has not started
    # can still be dropped for a joined answer, as nothing was heard.
    speaking: bool = False
    needs_browser: bool = False
    speech_at: float | None = None
    heard: bool = False
    played_seconds: float = 0.0

    @property
    def words(self) -> str:
        """
        What the models and the page are given. The transcript itself stays as
        it was heard, because a name being spelled may go on in the next turn.
        """
        return with_spelled_words(self.transcript)

    def ms_after_quiet(self, moment: float | None) -> float | None:
        if moment is None:
            return None

        return (moment - self.quiet_at) * 1000


@dataclass
class CrmJob:
    words: str
    said: str
    notes: list[str] = field(default_factory=list)


@dataclass
class TalkerAnswer:
    """
    The talker's reply, often worked out before the caller's turn has
    formally ended. Its speech is fetched only once the turn has, because
    more than a quarter of the characters paid for on a recorded call were
    in replies the caller talked past.
    """
    reply: TalkerReply
    seconds: float


@dataclass
class Spoken:
    text: str
    heard: bool
    started_at: float | None
    played_seconds: float = 0.0


class VoiceLoop:
    """
    Two models on one call. The talker answers every turn within about
    a second and hands anything that changes the form to the CRM worker, which
    works the browser and reports back when the caller is not talking.
    """

    def __init__(
        self,
        tracker: LiveTurnTracker,
        speaker: Speaker,
        phrases: dict[str, bytes],
        tts_client: AsyncClient,
        voice_id: str,
        sample_rate: int,
    ):
        self.tracker = tracker
        self.speaker = speaker
        self.phrases = phrases
        self.tts_client = tts_client
        self.voice_id = voice_id
        self.sample_rate = sample_rate
        self.talker: Talker | None = None
        self.crm_worker: CrmWorker | None = None
        self.notes = CallNotes()
        self.turns: list[VoiceTurn] = []
        self.crm_runs: list[TurnResult] = []
        self.current_tool: str | None = None
        # Told each line as it is said, by whom, and whether it was cut off
        self.on_line: Callable[[str, str, bool], None] | None = None
        self._background: set[asyncio.Task] = set()
        self._speculative: dict[str, asyncio.Task] = {}
        self._turn_lock = asyncio.Lock()
        self._speech_lock = asyncio.Lock()
        self._jobs: asyncio.Queue[CrmJob] = asyncio.Queue()
        self._since_report: list[str] = []
        self._narrated: set[str] = set()
        self._crm_note: str | None = None
        self._latest_turn: VoiceTurn | None = None
        # Turns heard but not yet answered by the talker. The CRM worker's
        # report waits for these, so the caller always hears the quick reply first.
        self._talker_pending = 0
        self.step = "idle"
        self.step_since = time.perf_counter()

    @property
    def busy(self) -> bool:
        """
        True while any turn is unanswered or the browser work is running,
        so a caller knows the agent still has something to say
        """
        return (
            self._talker_pending > 0
            or not self._jobs.empty()
            or self.notes.crm_task is not None
        )

    def start(self, talker: Talker, crm_worker: CrmWorker) -> None:
        self.talker = talker
        self.crm_worker = crm_worker
        self.tracker.on_final = self.on_final
        self.tracker.on_early = self.on_early
        session = crm_worker.context.session
        session.narrator = self.narrate
        session.has_new_request = self.has_new_request
        session.wait_until_understood = self.wait_until_understood
        spawn(self._background, self.work())
        spawn(self._background, self.watch_for_stuck_turns())
        spawn(self._background, self.greet())

    def stop(self) -> None:
        for task in list(self._background):
            task.cancel()

    def show_line(self, speaker: str, text: str, cut_off: bool = False) -> None:
        """
        An agent line is shown as it starts to be said, and shown again with
        only the heard part when it is cut off, so the record is what the
        caller really heard
        """
        print(f"{speaker:5} > {text}", flush=True)
        if self.on_line is not None:
            self.on_line(speaker, text, cut_off)

    async def greet(self) -> None:
        self.show_line("agent", OPENING_LINE)
        playback = await self.speaker.play(self.phrases[OPENING_LINE], "greeting")
        await playback.finished()
        self.note_recorded_line(OPENING_LINE, playback)

    def note_recorded_line(self, line: str, playback: Playback) -> bool:
        """
        Notes as much of a recorded line as the caller heard, and returns
        whether that was all of it
        """
        if not playback.interrupted:
            self.notes.add("Agent", line)
            return True

        played_seconds = max(0.0, (playback.stopped_at or playback.started_at) - playback.started_at)
        audio_seconds = len(self.phrases[line]) / (self.sample_rate * 2)
        heard = f"{heard_part(line, played_seconds, audio_seconds)}{CUT_OFF_MARK}"
        self.notes.add("Agent", heard)
        self.show_line("agent", heard, cut_off=True)
        return False

    def on_tool_change(self, name: str | None) -> None:
        self.current_tool = name
        self.notes.crm_step = STEP_NAMES.get(name) if name else None

    def set_step(self, step: str) -> None:
        self.step = step
        self.step_since = time.perf_counter()
        LOGGER.debug("[Voice] step: %s", step)

    async def watch_for_stuck_turns(self) -> None:
        warned_for = None
        while True:
            await asyncio.sleep(STUCK_CHECK_SECONDS)
            stuck_for = time.perf_counter() - self.step_since
            if self.step != "idle" and stuck_for > STUCK_WARNING_SECONDS and warned_for != self.step_since:
                warned_for = self.step_since
                LOGGER.warning("[Voice] stuck %.0fs on step: %s", stuck_for, self.step)

    def notes_text(self) -> str:
        self.notes.save_clicked = self.crm_worker.context.session.save_clicked
        return render_notes(self.notes, self.crm_worker.context.state)

    def on_early(self, transcript: str) -> None:
        """
        The talker has no side effects, so it can start on words that
        may still change. Its answer is used only if the final words match.
        """
        key = normalized(transcript)
        if key in self._speculative:
            return

        # Answers to earlier, shorter versions of these words are out of date
        self.discard_speculative()
        self._speculative[key] = spawn(
            self._background,
            self.answer(transcript),
        )

    def discard_speculative(self, keep: asyncio.Task | None = None) -> None:
        for task in self._speculative.values():
            if task is not keep:
                task.cancel()

        self._speculative.clear()

    async def narrate(self, line: str) -> bool:
        """
        Says a browser step as it happens, from a recording so it starts at
        once. Each step is explained once per call, and a step that would
        have to wait for the caller is skipped rather than holding up the
        browser. Returns whether the caller heard all of it, so a step they
        talked over is never counted as explained.
        """
        if line in self._narrated or line not in self.phrases:
            return False

        if not await self.wait_to_narrate():
            LOGGER.info("[Voice] step not said, you were talking or asked for something new: %r", line)
            return False

        await self.take_turn_to_speak("narration")
        try:
            self.show_line("agent", line)
            playback = await self.speaker.play(self.phrases[line], "narration")
            await playback.finished()

        finally:
            self._speech_lock.release()

        if not self.note_recorded_line(line, playback):
            return False

        self._narrated.add(line)
        return True

    async def wait_to_narrate(self) -> bool:
        """
        A step line follows the quick reply the caller is hearing, however
        long that takes. Only the caller talking counts against the wait,
        because then the line would be out of date by the time it was said.
        A new request makes it out of date at once.
        """
        caller_talked = 0.0
        while not self.clear_for_report():
            if self.has_new_request():
                return False

            if self.tracker.user_speaking:
                caller_talked += WATCH_INTERVAL_SECONDS
                if caller_talked >= NARRATION_WAIT_SECONDS:
                    return False

            await asyncio.sleep(WATCH_INTERVAL_SECONDS)

        return True

    def has_new_request(self) -> bool:
        """
        Only words that give the browser something to do are queued, so a
        question or a thank you lets the running work go on
        """
        return not self._jobs.empty()

    def words_not_understood(self) -> bool:
        """
        True from the caller's first word until the talker has said
        what the turn asks for
        """
        turn = self._latest_turn
        undecided = turn is not None and not turn.committed and not turn.superseded
        return self.tracker.user_speaking or undecided

    def may_be_speaking(self) -> bool:
        last_sound = self.tracker.mic.last_speech_at
        return last_sound is not None and time.perf_counter() - last_sound < SOUND_SETTLE_SECONDS

    async def wait_until_understood(self) -> bool:
        """
        Holds for words being said or worked out, and for a sound on the mic
        that may turn out to be a word. Returns False when words are still
        not understood by the end.
        """
        words_waited = 0.0
        sound_waited = 0.0
        while not self.has_new_request():
            if self.words_not_understood():
                if words_waited >= STEP_HOLD_SECONDS:
                    return False

                words_waited += WATCH_INTERVAL_SECONDS

            elif self.may_be_speaking() and sound_waited < MAX_SOUND_HOLD_SECONDS:
                sound_waited += WATCH_INTERVAL_SECONDS

            else:
                return True

            await asyncio.sleep(WATCH_INTERVAL_SECONDS)

        return True

    def speech_for(self, text: str) -> SpeechBuffer:
        return SpeechBuffer(
            partial(
                stream_speech,
                self.tts_client,
                spoken_form(text),
                self.voice_id,
                self.sample_rate,
            ),
            fallback=self.phrases.get(SPEECH_FAILED_LINE, b""),
        )

    async def answer(self, words: str) -> TalkerAnswer:
        reply, seconds = await self.talker.respond(with_spelled_words(words), self.notes_text())
        return TalkerAnswer(reply=reply, seconds=seconds)

    async def on_typed(self, text: str) -> None:
        """
        Typed words cut the agent off as spoken ones do
        """
        await self.speaker.stop()
        self.on_final(text, typed=True)

    def on_final(self, transcript: str, typed: bool = False) -> None:
        now = time.perf_counter()
        self._talker_pending += 1
        previous = self._latest_turn
        if previous is not None and not previous.superseded and self.not_yet_answered(previous):
            # Flux ended the turn at a pause, and the rest of the sentence
            # ("... first.") came before any reply went out. One answer to the
            # whole sentence makes sense, two answers to its halves do not.
            previous.superseded = True
            transcript = continued(previous.transcript, transcript)
            LOGGER.info("[Voice] joined with your previous words, which had no reply yet: %r", transcript)

        elif previous is not None and self.cut_in_early(previous):
            # The agent started answering at a thinking pause and the caller
            # went on, the way a person stops and says "sorry, go on"
            transcript = continued(previous.transcript, transcript)
            self.notes.transcript.append(WHOLE_SENTENCE_NOTE)
            LOGGER.info("[Voice] you went on right after the agent started, answering the whole sentence: %r", transcript)

        turn = VoiceTurn(
            transcript=transcript,
            quiet_at=now if typed else self.tracker.mic.last_speech_at or now,
            final_at=now,
        )
        self._latest_turn = turn
        spawn(self._background, self.handle_turn(turn))

    def not_yet_answered(self, turn: VoiceTurn) -> bool:
        """
        Nothing of its reply has been heard, and nothing it asked for can
        have started in the browser, so it can still be answered as part of
        the caller's next words
        """
        if not turn.committed:
            return True

        return not turn.needs_browser and not turn.speaking

    def cut_in_early(self, turn: VoiceTurn) -> bool:
        """
        A quick reply that the caller cut off within its first moments. Only
        one that handed nothing to the browser, since browser work already
        started on the first half cannot be taken back.
        """
        return (
            turn.committed
            and not turn.heard
            and not turn.needs_browser
            and turn.speech_at is not None
            and turn.played_seconds <= REJOIN_SECONDS
        )

    async def handle_turn(self, turn: VoiceTurn) -> None:
        try:
            async with self._turn_lock:
                await self.answer_turn(turn)

        except Exception:
            # One broken turn must not end the call, and the traceback shows what broke
            LOGGER.exception("[Voice] turn failed: %r", turn.transcript)

        finally:
            self._talker_pending -= 1

    async def answer_turn(self, turn: VoiceTurn) -> None:
        if turn.superseded:
            return

        key = normalized(turn.transcript)
        talker_task = self._speculative.get(key)
        reused = talker_task is not None
        if talker_task is None:
            talker_task = spawn(
                self._background,
                self.answer(turn.transcript),
            )

        self.discard_speculative(keep=talker_task)
        self.set_step("talker answering")
        answer = await talker_task
        turn.talker_seconds = answer.seconds
        if turn.superseded:
            # Its words are part of a newer turn, which gets the answer
            return

        LOGGER.info("[Voice] talker reply %s", "reused from the early signal" if reused else "made on the final words")
        await self.act_on(turn, answer.reply)

    async def act_on(self, turn: VoiceTurn, reply: TalkerReply) -> None:
        turn.committed = True
        self.show_line("you", turn.words)
        self.notes.add("Caller", turn.words)
        if self.questions_the_save(turn) and not reply.needs_browser:
            LOGGER.info("[Voice] you asked something before the click on Save, so it waits for a new yes")
            reply.needs_browser = True

        turn.needs_browser = reply.needs_browser
        if reply.needs_browser:
            # Queued before speaking, so the browser work starts at once
            self.notes.crm_task = turn.words
            self._jobs.put_nowait(
                CrmJob(
                    words=turn.words,
                    said=reply.speech,
                    notes=self.take_since_report(),
                )
            )

        else:
            self._since_report.append(f'the caller said "{turn.words}" and was told "{reply.speech}"')

        self.set_step("speaking the talker's reply")
        spoken = await self.say(reply.speech, "talker", turn)
        if turn.superseded:
            # The caller went on before the reply started, and the newer turn
            # answers both, so this turn leaves no trace in the call notes
            self.forget_unanswered(turn, reply)
            LOGGER.info("[Voice] you were still talking, so the reply was not said: %r", reply.speech)
            self.set_step("idle")
            return

        turn.speech_at = spoken.started_at
        turn.heard = spoken.heard
        turn.played_seconds = spoken.played_seconds
        self.notes.add("Agent", spoken.text)
        self.turns.append(turn)
        self.set_step("idle")
        LOGGER.info(
            "[Voice] after you went quiet: turn ended %.0f ms | first words %s | talker %.2fs | browser %s | heard %s",
            turn.ms_after_quiet(turn.final_at),
            f"{turn.ms_after_quiet(turn.speech_at):.0f} ms" if turn.speech_at else "none",
            turn.talker_seconds,
            "yes" if turn.needs_browser else "no",
            "all" if turn.heard else "cut off",
        )

    def questions_the_save(self, turn: VoiceTurn) -> bool:
        """
        A save cannot be undone, so a question asked between the yes and the
        click always stops it. Asking for one more yes costs little, and the
        talker has let "Wait, is that the right email?" go by.
        """
        context = self.crm_worker.context
        return (
            "?" in turn.words
            and self.notes.crm_task is not None
            and context.state.read_back_answered()
            and not context.session.save_clicked
        )

    def forget_unanswered(self, turn: VoiceTurn, reply: TalkerReply) -> None:
        caller_line = f"Caller: {turn.words}"
        if caller_line in self.notes.transcript:
            self.notes.transcript.reverse()
            self.notes.transcript.remove(caller_line)
            self.notes.transcript.reverse()

        event = f'the caller said "{turn.words}" and was told "{reply.speech}"'
        if event in self._since_report:
            self._since_report.remove(event)

    def take_since_report(self) -> list[str]:
        if not self._since_report:
            return []

        events = "; ".join(self._since_report)
        self._since_report = []
        return [MEANWHILE_NOTE.format(events=events)]

    async def work(self) -> None:
        while True:
            job = await self._jobs.get()
            while not self._jobs.empty():
                later = self._jobs.get_nowait()
                job = CrmJob(
                    words=f"{job.words} {later.words}",
                    said=later.said,
                    notes=job.notes + later.notes,
                )

            # Set again here, because the work before this one cleared it
            self.notes.crm_task = job.words
            try:
                await self.run_job(job)

            except Exception:
                LOGGER.exception("[Voice] browser work failed: %r", job.words)

            finally:
                self.notes.crm_task = None
                self.notes.crm_step = None
                self.current_tool = None

    async def run_job(self, job: CrmJob) -> None:
        # Taken now, not when the job was queued, because the work before it
        # may only just have found out that its reply was not heard
        last_reply_note = [self._crm_note] if self._crm_note else []
        self._crm_note = None
        text = " ".join(
            [
                *last_reply_note,
                *job.notes,
                ALREADY_SAID_NOTE.format(said=job.said),
                job.words,
            ]
        )
        state = self.crm_worker.context.state
        saved_before = list(state.saved_records)
        filler = spawn(self._background, self.fill_silence())
        try:
            result = await self.crm_worker.run_turn(text)

        finally:
            filler.cancel()

        self.crm_runs.append(result)
        # A save cannot be undone, so it is never left out, even when the
        # rest of an unheard report no longer matters
        saved_note = f" {SAVED_UNHEARD_NOTE}" if state.saved_records != saved_before else ""
        if result.stopped:
            LOGGER.info("[Voice] browser work stopped for your new request")
            self._crm_note = f"{STOPPED_NOTE}{saved_note}"
            self.mark_read_back_unheard()
            return

        # Newer words end the wait at once, because they make the report out of date
        while not self.clear_for_report() and self._jobs.empty():
            await asyncio.sleep(WATCH_INTERVAL_SECONDS)

        if not self._jobs.empty():
            self._crm_note = f"{NOT_HEARD_NOTE}{saved_note}"
            self.mark_read_back_unheard()
            return

        self.notes.crm_task = None
        self.notes.crm_step = None
        spoken = await self.say(result.reply, "crm worker")
        self.notes.add("Agent", spoken.text)
        if not spoken.heard:
            heard = spoken.text.removesuffix(CUT_OFF_MARK)
            if heard:
                self._crm_note = HEARD_PART_NOTE.format(heard=heard)

            else:
                self._crm_note = f"{NOT_HEARD_NOTE}{saved_note}"

            if details_were_heard(result.reply, heard):
                LOGGER.info("[Voice] you cut in during the closing question, after every detail, so your answer counts")

            else:
                self.mark_read_back_unheard()

    def mark_read_back_unheard(self) -> None:
        """
        A read-back the caller never heard cannot be confirmed, so the
        pending confirmation is dropped and save asks again
        """
        state = self.crm_worker.context.state
        if state.confirmation is not None and state.confirmation.user_turn == state.user_turn:
            state.confirmation = None
            LOGGER.info("[Voice] read-back not heard in full, confirmation cancelled")

    async def fill_silence(self) -> None:
        said_for: set[str] = set()
        fillers = 0
        while fillers < MAX_FILLERS_PER_JOB:
            await asyncio.sleep(WATCH_INTERVAL_SECONDS)
            if self.speaker.is_playing() or self.tracker.user_speaking or self._talker_pending:
                continue

            caller_quiet_at = self.tracker.mic.last_speech_at or 0.0
            quiet_since = max(self.speaker.last_audio_end, caller_quiet_at)
            if time.perf_counter() - quiet_since < SILENCE_LIMIT_SECONDS:
                continue

            phrase = progress_phrase(
                self.current_tool,
                said_for,
                fillers,
                len(self.crm_runs),
            )
            await self.speaker.play(self.phrases[phrase], "filler")
            fillers += 1
            LOGGER.info("[Voice] said %r while the browser work runs", phrase)

    def clear_for_report(self) -> bool:
        """
        The CRM worker's report goes out only when the caller is quiet, every
        quick reply has been said, and nothing else is playing
        """
        return not (
            self.tracker.user_speaking
            or self._talker_pending
            or self.speaker.is_playing()
        )

    async def wait_until_clear(self) -> None:
        while not self.clear_for_report():
            await asyncio.sleep(WATCH_INTERVAL_SECONDS)

    async def take_turn_to_speak(self, label: str) -> None:
        """
        Returns holding the speech lock. The report waits for its moment
        without the lock, because a quick reply that needs the lock is one
        of the things it waits for, and holding it there deadlocks the call.
        The talker's reply goes out at once and only cuts off a progress line.
        """
        while True:
            if label != "talker":
                await self.wait_until_clear()

            await self._speech_lock.acquire()
            if label == "talker" or self.clear_for_report():
                break

            self._speech_lock.release()

        if label == "talker":
            if self.speaker.current is not None and self.speaker.current.label == "filler":
                await self.speaker.stop()

            await self.speaker.wait_until_quiet()

    async def wait_for_caller(self, turn: VoiceTurn) -> None:
        waited = 0.0
        while self.tracker.user_speaking and not turn.superseded and waited < MAX_WAIT_FOR_CALLER_SECONDS:
            await asyncio.sleep(WATCH_INTERVAL_SECONDS)
            waited += WATCH_INTERVAL_SECONDS

    async def say(
        self,
        text: str,
        label: str,
        turn: VoiceTurn | None = None,
    ) -> Spoken:
        buffer = self.speech_for(text)
        self.set_step(f"waiting to speak the {label} reply")
        await self.take_turn_to_speak(label)
        if turn is not None:
            await self.wait_for_caller(turn)
            if turn.superseded:
                self._speech_lock.release()
                buffer.cancel()
                return Spoken(text="", heard=False, started_at=None)

            turn.speaking = True

        try:
            self.set_step(f"speaking the {label} reply")
            self.show_line("agent", text)
            playback = await self.speaker.play_stream(buffer.chunks(), label)
            await asyncio.wait({playback.pump}, timeout=REPLY_STREAM_TIMEOUT_SECONDS)
            audio_seconds = buffer.total_bytes / (self.sample_rate * 2)
            player = asyncio.create_task(playback.finished())
            await asyncio.wait({player}, timeout=audio_seconds + PLAYER_GRACE_SECONDS)
            if not player.done():
                LOGGER.warning("[Voice] %s player did not finish %.1fs of audio, stopping it", label, audio_seconds)
                await self.speaker.stop()

        finally:
            self._speech_lock.release()

        started_at = max(playback.started_at, buffer.first_audio_at or playback.started_at)
        if not playback.interrupted:
            return Spoken(text=text, heard=True, started_at=started_at)

        played_seconds = max(0.0, (playback.stopped_at or started_at) - started_at)
        heard = heard_part(text, played_seconds, audio_seconds)
        LOGGER.info("[Voice] you cut in, heard: %r", heard)
        self.show_line("agent", f"{heard}{CUT_OFF_MARK}", cut_off=True)
        return Spoken(
            text=f"{heard}{CUT_OFF_MARK}",
            heard=False,
            started_at=started_at,
            played_seconds=played_seconds,
        )
