from dataclasses import dataclass
from dataclasses import field
from pathlib import Path

from anthropic import APIError
from anthropic import AsyncAnthropic
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from backend.agent.plain_words import plain_words
from backend.agent.state import AgentState
from backend.config.constants import TALKER_MODEL
from backend.espocrm.models import SavedRecord

import logging
import re
import time

LOGGER = logging.getLogger(__name__)

SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "talker.md").read_text()

MAX_TOKENS = 200
# Only a safety net. The length is asked for in the reply schema, so a cut
# here means the model ignored it, and the full text is logged.
MAX_SPOKEN_WORDS = 40
RECENT_LINES = 12

# Haiku 5.5 with thinking off is the fastest setting, and a forced tool call
# keeps it from narrating its decision before answering
REQUEST_EXTRAS = {
    "thinking": {"type": "disabled"},
}

# Said when the talker fails. The words go to the CRM worker, which can
# both answer questions and work the form, so this only buys it time.
FALLBACK_SPEECH = "One moment."

FIELD_NAMES = {
    "first_name": "first name",
    "last_name": "last name",
    "email": "email",
    "phone": "phone",
    "street": "street",
    "city": "city",
    "state": "state",
    "postal_code": "postal code",
    "country": "country",
    "description": "notes",
    "birthday": "birthday",
}


def trimmed(speech: str) -> str:
    """
    Haiku writes long explanations even when told not to, and a long reply
    gets talked over, so whole sentences are kept only while they fit
    """
    sentences = re.split(r"(?<=[.!?])\s+", speech.strip())
    kept = [sentences[0]]
    for sentence in sentences[1:]:
        if len(" ".join([*kept, sentence]).split()) > MAX_SPOKEN_WORDS:
            break

        kept.append(sentence)

    return " ".join(kept)


class TalkerReply(BaseModel):
    """
    The talker's whole answer for one turn, as a forced tool call, so
    what to say and whether the browser is needed always come together
    """
    model_config = ConfigDict(extra="forbid")

    needs_browser: bool = Field(
        description=(
            "True when the caller's words give your colleague something to do right now: a request "
            "to go to a page, to start a contact or to be shown how to create one, a value to put on the contact, a "
            "change, a removal, a company to link, a request to save, a request to throw the "
            "contact away, or, while the colleague is busy, a request to stop or wait, but not a question about the work. Always true for a request to save, even "
            "when something still seems open, because the colleague checks the contact before "
            "saving and asks about it. False when a field is only named without its value, such "
            "as \"what about the birthday\" or \"can you add a phone\": ask for the value "
            "yourself, and it goes to the colleague once the caller gives it."
        )
    )
    speech: str = Field(
        description=(
            "What to say out loud to the caller right now: one or two short sentences, "
            "under 25 words in all, complete in itself. For an explanation or example, "
            "give the single most useful point and let the caller ask for more. "
            "When needs_browser is true, only a few words of acknowledgement: never the "
            "contact's details and never a question, because the read-back before a save "
            "and any follow-up come from the colleague."
        )
    )


RESPOND_TOOL = {
    "name": "respond",
    "description": "Give the reply for this turn.",
    "input_schema": TalkerReply.model_json_schema(),
    "strict": True,
}


@dataclass
class CallNotes:
    """
    Everything the talker knows about the call. It is rebuilt every
    turn from the agent state and the transcript, so the fast model never
    works from a stale memory of its own.
    """
    transcript: list[str] = field(default_factory=list)
    crm_task: str | None = None
    crm_step: str | None = None
    # Save has been clicked and its result is not known yet
    save_clicked: bool = False

    def add(self, speaker: str, text: str) -> None:
        self.transcript.append(f"{speaker}: {text}")


def describe_contact(state: AgentState) -> str:
    filled = state.draft.filled()
    parts = [
        f"{FIELD_NAMES[name]} {value}"
        for name, value in filled.items()
    ]
    if state.draft.account:
        parts.append(f"company {state.draft.account}")

    return ", ".join(parts) if parts else "nothing yet"


def describe_record(record: SavedRecord) -> str:
    details = [
        f"{name} {value}"
        for name, value in record.values.items()
        if value and name != "name"
    ]
    return f"{record.values['name']} ({', '.join(details) if details else 'nothing but the name'})"


def recent_openings(notes: CallNotes) -> list[str]:
    """
    The first word of each of the agent's last few lines. Starting every
    reply the same way is what makes a voice agent sound scripted.
    """
    agent_lines = [
        line.removeprefix("Agent: ")
        for line in notes.transcript
        if line.startswith("Agent: ")
    ]
    return [
        f'"{line.split()[0].strip(",.!")}"'
        for line in agent_lines[-3:]
        if line.split()
    ]


def render_notes(notes: CallNotes, state: AgentState) -> str:
    lines = [
        f"Taken down for the contact: {describe_contact(state)}.",
        f"Waiting for the caller to confirm saving: {'yes' if state.confirmation else 'no'}.",
    ]
    if state.editing_record is not None:
        lines.append(f"Correcting {state.editing_record.values['name']}, who was saved earlier on this call.")

    if notes.crm_task:
        step = f", currently {notes.crm_step}" if notes.crm_step else ""
        lines.append(
            f'Your colleague is busy with the caller\'s words "{notes.crm_task}"{step}. '
            "How the contact looks after that is not known yet, so do not say what it will be."
        )

    else:
        lines.append("Your colleague is free.")

    if notes.save_clicked:
        lines.append(
            "Save has already been clicked, so this save can no longer be stopped. If the caller wants to wait "
            "or change something, tell them it is already saving and that you can correct it right after."
        )

    elif notes.crm_task and state.read_back_answered():
        lines.append(
            "The contact is about to be saved, which cannot be undone, but it can still be stopped. Any question or "
            "doubt about it is a request to stop: set needs_browser, and do not say it is saving or saved."
        )

    if state.saved_records:
        saved = "; ".join(
            describe_record(record)
            for record in state.saved_records
        )
        lines.append(f"Saved on this call: {saved}.")

    openings = recent_openings(notes)
    if openings:
        lines.append(
            f"Your recent replies began with: {', '.join(openings)}. "
            "Begin this one differently, or go straight to the point."
        )

    recent = notes.transcript[-RECENT_LINES:]
    lines.append("Recent conversation:")
    lines.extend(recent if recent else ["(nothing yet)"])
    return "\n".join(lines)


class Talker:
    def __init__(self, client: AsyncAnthropic):
        self._client = client

    async def respond(self, words: str, notes_text: str) -> tuple[TalkerReply, float]:
        started = time.perf_counter()
        try:
            response = await self._client.messages.create(
                model=TALKER_MODEL,
                max_tokens=MAX_TOKENS,
                system=SYSTEM_PROMPT,
                tools=[RESPOND_TOOL],
                tool_choice={"type": "tool", "name": "respond"},
                messages=[
                    {
                        "role": "user",
                        "content": f"<call_notes>\n{notes_text}\n</call_notes>\n\nThe caller just said: {words}",
                    }
                ],
                extra_body=REQUEST_EXTRAS,
            )

        except APIError as error:
            # The caller still needs to hear something, and the words go to
            # the CRM worker, which can handle anything the talker could
            LOGGER.warning("[Talker] model call failed: %s", error)
            return TalkerReply(needs_browser=True, speech=FALLBACK_SPEECH), time.perf_counter() - started

        tool_use = next(
            block
            for block in response.content
            if block.type == "tool_use"
        )
        reply = TalkerReply.model_validate(tool_use.input)
        speech = plain_words(trimmed(reply.speech))
        if speech != reply.speech:
            LOGGER.info("[Talker] reply tidied from: %s", reply.speech)
            reply.speech = speech

        seconds = time.perf_counter() - started
        LOGGER.info(
            "[Talker] %.2fs, browser %s: %s",
            seconds,
            "yes" if reply.needs_browser else "no",
            reply.speech,
        )
        return reply, seconds
