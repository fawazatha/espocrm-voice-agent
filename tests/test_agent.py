from backend.agent.crm_worker import CrmWorker
from backend.agent.crm_worker import make_client
from backend.agent.state import AgentState
from backend.agent.tools.context import ToolContext
from backend.espocrm.contact_form import CREATE_CONTACT_LINE
from backend.espocrm.contact_form import read_form
from backend.espocrm.session import EspoSession
from backend.voice.hearing.transcripts import with_spelled_words
from tests.names import unique_last_name
from tests.test_stopping import Caller

import logging
import pytest
import pytest_asyncio

LOGGER = logging.getLogger(__name__)

pytestmark = [
    pytest.mark.live,
    pytest.mark.llm,
    pytest.mark.asyncio,
]


@pytest_asyncio.fixture(scope="module")
async def session():
    espo = EspoSession(headless=True)
    await espo.start()
    yield espo
    await espo.close()


@pytest_asyncio.fixture(scope="module")
async def client():
    anthropic_client = make_client()
    yield anthropic_client
    await anthropic_client.close()


def new_agent(client, session) -> CrmWorker:
    return CrmWorker(
        client,
        ToolContext(
            session=session,
            state=AgentState(),
        ),
    )


async def say(agent: CrmWorker, text: str) -> str:
    turn = await agent.run_turn(text)
    LOGGER.info("you: %s | agent: %s", text, turn.reply)
    return turn.reply


async def test_correction_before_save_reaches_the_record(client, session):
    agent = new_agent(client, session)
    last_name = unique_last_name()

    await say(agent, f"Add a new contact, John {last_name}, email john dot {last_name} at example dot com.")
    await say(agent, "Wait, sorry, the first name is Jon. J O N, no h.")
    await say(agent, "That's everything, save it.")
    assert agent.context.state.saved_records == []

    await say(agent, "Yes.")

    [record] = agent.context.state.saved_records
    assert record.values["name"] == f"Jon {last_name}"
    # Email addresses are case-blind, and the agent keeps the case it heard
    assert record.values["email"].lower() == f"john.{last_name.lower()}@example.com"


async def test_save_waits_for_yes_and_duplicate_is_asked(client, session):
    agent = new_agent(client, session)
    last_name = unique_last_name()

    await say(agent, f"Add Anna {last_name} and save it right away.")
    # Asking to save in the same breath is not a yes to the read-back
    assert agent.context.state.saved_records == []
    assert agent.context.state.draft.values["last_name"] == last_name

    await say(agent, "Yes, correct.")
    assert len(agent.context.state.saved_records) == 1

    await say(agent, f"Now add another contact, Anna {last_name}. That's all, save it.")
    await say(agent, "Yes.")
    assert agent.context.state.pending_duplicate is not None

    await say(agent, "Oh, then no, don't create it.")
    assert agent.context.state.pending_duplicate is None
    assert len(agent.context.state.saved_records) == 1


async def test_missing_last_name_is_asked_for(client, session):
    agent = new_agent(client, session)

    reply = await say(agent, "Add a contact named Maria. That's it, save it.")

    assert agent.context.state.saved_records == []
    assert agent.context.state.draft.values["first_name"] == "Maria"
    # The words vary from run to run, the question about the missing name must not
    assert any(
        phrase in reply.lower()
        for phrase in ["last name", "surname", "family name"]
    ), reply

    await say(agent, "Never mind, cancel it.")
    assert not agent.context.state.form_open
    assert agent.context.state.draft.filled() == {}


# The name first heard, then how it was spelled out, as Flux wrote it. Each
# one is close to a better-known name that the model is tempted to write.
SPELLED_NAMES = [
    ("Chen", "c h a n", "Chan"),
    ("Falkov", "w o l k o w", "Wolkow"),
    ("Smith", "s m y t h e", "Smythe"),
    ("Johnson", "j o n s e n", "Jonsen"),
]


@pytest.mark.parametrize(("heard", "letters", "last_name"), SPELLED_NAMES)
async def test_spelled_name_is_typed_letter_for_letter(client, session, heard: str, letters: str, last_name: str):
    """
    A name spelled out after it was misheard must win over the similar
    names said before it
    """
    agent = new_agent(client, session)

    await say(agent, f"Her name is Sarah {heard}.")
    await say(agent, with_spelled_words(f"Actually, her last name is spelled {letters}."))
    assert agent.context.state.draft.values["last_name"] == last_name

    await say(agent, "Cancel this one.")


async def test_email_spelled_unlike_the_name_is_asked_about(client, session):
    """
    In a recorded call the name was corrected and the address kept the
    misheard spelling
    """
    agent = new_agent(client, session)

    await say(agent, "Her name is Marina Falkov.")
    reply = await say(agent, "Her email is marina dot folkoff at example dot com.")
    assert "?" in reply, reply

    await say(agent, with_spelled_words("It's w o l k o w, in both."))
    values = agent.context.state.draft.values
    assert values["last_name"] == "Wolkow"
    assert values["email"].lower() == "marina.wolkow@example.com"

    await say(agent, "Cancel this one.")


async def test_question_mid_task_does_not_invent_or_save(client, session):
    agent = new_agent(client, session)
    last_name = unique_last_name()

    await say(agent, f"Add Peter {last_name}.")
    reply = await say(agent, "Hold on, what email did I give you for him?")

    assert agent.context.state.draft.values["email"] == ""
    assert "@" not in reply
    assert agent.context.state.saved_records == []

    await say(agent, "Okay, cancel this one.")
    assert not agent.context.state.form_open


@pytest.fixture
def caller(session):
    caller = Caller()
    session.narrator = caller.narrate
    session.has_new_request = caller.has_new_request
    session.wait_until_understood = caller.wait_until_understood
    yield caller
    session.narrator = None
    session.has_new_request = None
    session.wait_until_understood = None


STOPPED = "(The caller said this while you were still working, so the work stopped there. They have not been told how far it got.)"


async def test_go_back_while_the_form_is_opening(client, session, caller):
    agent = new_agent(client, session)
    caller.redirect_at_line = CREATE_CONTACT_LINE

    opening = await agent.run_turn("Can you show me how to create a contact?")
    assert opening.stopped
    assert opening.reply == ""
    assert "/create" not in session.page.url

    caller.moves_on()
    reply = await say(agent, f"{STOPPED} Actually, go back to the home page.")

    assert "#Contact" not in session.page.url, reply
    assert reply


async def test_question_while_the_form_is_opening_does_not_end_it(client, session, caller):
    """
    The quick model should let the work go on. When it stops it anyway, the
    caller still gets the form they asked for.
    """
    agent = new_agent(client, session)
    caller.redirect_at_line = CREATE_CONTACT_LINE
    opening = await agent.run_turn("Can you show me how to create a contact?")
    assert opening.stopped

    caller.moves_on()
    reply = await say(agent, f"{STOPPED} Wait, what are you doing right now?")

    assert agent.context.state.form_open, reply
    assert "/create" in session.page.url


async def test_question_during_a_save_needs_a_new_yes(client, session, caller):
    agent = new_agent(client, session)
    last_name = unique_last_name()
    await say(agent, f"Add a new contact, John {last_name}, email john at example dot com. That's all, save it.")
    caller.checks_until_redirect = 1
    saving = await agent.run_turn("Yes.")
    assert saving.stopped

    caller.moves_on()
    reply = await say(agent, f"{STOPPED} Wait, is that the right email?")

    assert agent.context.state.saved_records == [], reply


async def test_details_added_while_typing_all_reach_the_form(client, session, caller):
    """
    New details are the most common thing said during the work, and none
    of either turn may be lost
    """
    agent = new_agent(client, session)
    last_name = unique_last_name()
    # The tool's start, two clicks on the way to the form, then one field
    caller.checks_until_redirect = 4

    filling = await agent.run_turn(f"Add Priya {last_name}, email priya dot {last_name} at example dot com, she lives in Austin.")
    assert filling.stopped

    caller.moves_on()
    await say(agent, f"{STOPPED} And her phone number is plus one five one two, five five five, zero one four seven.")

    form = await read_form(session)
    assert form.values["first_name"] == "Priya"
    assert form.values["last_name"] == last_name
    assert form.values["email"].lower() == f"priya.{last_name.lower()}@example.com"
    assert form.values["city"] == "Austin"
    assert form.values["phone"]


async def test_wait_right_after_yes_stops_the_save(client, session, caller):
    agent = new_agent(client, session)
    last_name = unique_last_name()
    await say(agent, f"Add a new contact, John {last_name}. That's all, save it.")
    assert agent.context.state.confirmation is not None

    # Passes as the tool starts, then "wait" is understood before the click
    caller.checks_until_redirect = 1
    saving = await agent.run_turn("Yes.")
    assert saving.stopped
    assert agent.context.state.saved_records == []

    caller.moves_on()
    reply = await say(agent, f"{STOPPED} Wait, hold on.")
    assert agent.context.state.saved_records == [], reply

    await say(agent, "The first name is Jon, J O N.")
    assert agent.context.state.saved_records == []
    assert (await read_form(session)).values["first_name"] == "Jon"
    await say(agent, "That's it, save it.")
    await say(agent, "Yes.")

    [record] = agent.context.state.saved_records
    assert record.values["name"] == f"Jon {last_name}"
