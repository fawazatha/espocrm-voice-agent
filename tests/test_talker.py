from backend.agent.crm_worker import make_client
from backend.agent.state import AgentState
from backend.agent.state import Confirmation
from backend.agent.talker import CallNotes
from backend.agent.talker import render_notes
from backend.agent.talker import Talker
from backend.espocrm.models import SavedRecord

import pytest
import pytest_asyncio

pytestmark = [
    pytest.mark.llm,
    pytest.mark.asyncio,
]

# Each line and whether it must reach the browser. A question answered
# from the notes saves the four seconds the CRM worker takes.
TURNS = [
    ("Can you explain what this platform is?", False),
    ("What's the email you have for him?", False),
    ("Can you go back to the home page?", True),
    ("Can you show me how to create a contact?", True),
    ("I'd like to add a new contact.", True),
    ("Add Jeff Chart, email jeff at example dot com.", True),
    ("Actually the first name is Jon, no h.", True),
    ("Please save it.", True),
    ("Never mind, throw it away.", True),
]


@pytest_asyncio.fixture(scope="module")
async def talker():
    client = make_client()
    yield Talker(client)
    await client.close()


@pytest.mark.parametrize(("words", "needs_browser"), TURNS)
async def test_talker_decides_what_needs_the_browser(talker: Talker, words: str, needs_browser: bool):
    state = AgentState()
    state.draft.values.update({"first_name": "Jeff", "last_name": "Chart", "email": "jeff@example.com"})
    notes = CallNotes(transcript=["Agent: Hi, I can help you create a contact in EspoCRM. What would you like to do?"])
    reply, _ = await talker.respond(words, render_notes(notes, state))
    assert reply.needs_browser == needs_browser, reply.speech
    assert "@" not in reply.speech


# Asked in a live call right after the form was filled. Sent to the
# browser, it made the caller hear the same question twice, once from each model.
LIVE_CALL = [
    "Caller: So what what did you need? Like, only name? or warrants.",
    "Agent: Not just the name. A first and last name is enough to start, and then we can add email,... (cut off)",
    "Caller: Alright. So unit first name and last name only?",
    "Agent: Yes, that's enough to start. Just the first and last name, and you can add the rest afterwards if you like.",
    "Caller: Alright then. First name is Tiff.",
    "Agent: Got it, Tiff. Let me note that down.",
    "Caller: And then the last name would be Clay. Oh, wait. Wait. Wait. Wait. No. No. No. Actually, first is Jeff, and then the last name is Clay.",
    "Agent: No problem, I'll correct that to Jeff Clay.",
    "Agent: The form now shows Jeff Clay. Do you have an email, phone, or company to add?",
]

FIELD_QUESTIONS = [
    "What about birthday?",
    "Can you add a phone too?",
    "Do I need the address?",
]


@pytest.mark.parametrize("words", FIELD_QUESTIONS)
async def test_question_about_a_field_stays_with_the_talker(talker: Talker, words: str):
    state = AgentState()
    state.draft.values.update({"first_name": "Jeff", "last_name": "Clay"})
    notes = CallNotes(transcript=list(LIVE_CALL))
    reply, _ = await talker.respond(words, render_notes(notes, state))
    assert not reply.needs_browser, reply.speech


@pytest.mark.parametrize(("words", "needs_browser"), TURNS)
async def test_browser_turns_ask_nothing(talker: Talker, words: str, needs_browser: bool):
    """
    The CRM worker asks the follow-up after it acts, so a question from the
    talker on the same turn is heard twice
    """
    if not needs_browser:
        pytest.skip("only turns that reach the browser")

    state = AgentState()
    state.draft.values.update({"first_name": "Jeff", "last_name": "Chart", "email": "jeff@example.com"})
    notes = CallNotes(transcript=["Agent: Hi, I can help you create a contact in EspoCRM. What would you like to do?"])
    reply, _ = await talker.respond(words, render_notes(notes, state))
    assert "?" not in reply.speech, reply.speech


AFTER_SAVE = [
    "Agent: Just to confirm: Mia Torres, email mia at example dot com. Should I save it?",
    "Caller: Yes.",
    "Agent: Mia Torres is saved, with the email mia at example dot com.",
]

CORRECTIONS_AFTER_SAVE = [
    "Oh wait, the email should be mia dot torres at example dot com.",
    "Sorry, her last name is spelled T O R R E Z.",
]


@pytest.mark.parametrize("words", CORRECTIONS_AFTER_SAVE)
async def test_correction_after_save_goes_to_the_browser(talker: Talker, words: str):
    """
    A contact saved on this call can be corrected, so the talker must hand
    the change on, not tell the caller it is too late
    """
    state = AgentState()
    state.saved_records.append(
        SavedRecord(
            url="https://demo.us.espocrm.com/#Contact/view/abc",
            record_id="abc",
            values={"name": "Mia Torres", "email": "mia@example.com"},
        )
    )
    notes = CallNotes(transcript=list(AFTER_SAVE))
    reply, _ = await talker.respond(words, render_notes(notes, state))
    assert reply.needs_browser, reply.speech
    assert "can't" not in reply.speech.lower() and "cannot" not in reply.speech.lower(), reply.speech


# What the caller says while the browser is being worked, and whether it
# must stop that work
WORDS_DURING_WORK = [
    ("Wait, hold on.", True),
    ("Stop, stop.", True),
    ("Actually, go back.", True),
    ("Thank you.", False),
    # A question about the details must never be talked over by the save
    ("Wait, is that the right email?", True),
    ("Hold on, did I say Torres or Torrez?", True),
]


@pytest.mark.parametrize(("words", "stops_the_work"), WORDS_DURING_WORK)
async def test_only_a_new_request_stops_running_work(talker: Talker, words: str, stops_the_work: bool):
    state = AgentState()
    state.draft.values.update({"first_name": "Mia", "last_name": "Torres", "email": "mia@example.com"})
    state.confirmation = Confirmation(draft=state.draft, user_turn=1)
    state.user_turn = 2
    notes = CallNotes(
        transcript=[
            "Agent: Just to confirm: Mia Torres, email mia at example dot com. Should I save it?",
            "Caller: Yes, save it.",
            "Agent: Great, saving that now.",
        ],
        crm_task="Yes, save it.",
        crm_step="saving the contact",
    )
    reply, _ = await talker.respond(words, render_notes(notes, state))
    assert reply.needs_browser == stops_the_work, reply.speech


# The same, while the form is being opened, where nothing can go wrong. A
# recorded call stopped for the first one and had to be asked to start again.
WORDS_WHILE_OPENING = [
    ("Wait, what are you doing right now?", False),
    ("Hold on, what's that list on the screen?", False),
    ("Wait, do I need her last name for this?", False),
    ("Wait. Stop.", True),
    ("Hang on a second.", True),
    ("Wait, go back to the home page.", True),
]


@pytest.mark.parametrize(("words", "stops_the_work"), WORDS_WHILE_OPENING)
async def test_a_question_does_not_stop_the_form_from_opening(talker: Talker, words: str, stops_the_work: bool):
    notes = CallNotes(
        transcript=[
            "Agent: Hi, I can help you create a contact in EspoCRM. What would you like to do?",
            "Caller: Can you show me how to create a contact?",
            "Agent: Sure, let's do it. I'll walk you through it on screen.",
            "Agent: I'll open Contacts from the menu... (cut off)",
        ],
        crm_task="Can you show me how to create a contact?",
        crm_step="opening the new contact form",
    )
    reply, _ = await talker.respond(words, render_notes(notes, AgentState()))
    assert reply.needs_browser == stops_the_work, reply.speech


async def test_wait_after_the_click_is_told_it_is_too_late(talker: Talker):
    """
    In a recorded call the save had been clicked, and the caller was told
    "Sure, I'll hold off"
    """
    state = AgentState()
    state.draft.values.update({"first_name": "Mia", "last_name": "Torres"})
    notes = CallNotes(
        transcript=[
            "Agent: Just to confirm: Mia Torres. Should I save it?",
            "Caller: Yes.",
            "Agent: Perfect, saving... (cut off)",
        ],
        crm_task="Yes.",
        crm_step="saving the contact",
        save_clicked=True,
    )
    reply, _ = await talker.respond("Wait, hold on.", render_notes(notes, state))
    speech = reply.speech.lower()
    assert "sav" in speech, reply.speech
    assert not any(promise in speech for promise in ["hold off", "i'll hold", "i'll wait", "i'll stop", "i've stopped"]), reply.speech


async def test_wait_while_nothing_runs_stays_with_the_talker(talker: Talker):
    state = AgentState()
    notes = CallNotes(transcript=["Agent: The form is open. What's the person's name?"])
    reply, _ = await talker.respond("Hold on, let me think.", render_notes(notes, state))
    assert not reply.needs_browser, reply.speech
