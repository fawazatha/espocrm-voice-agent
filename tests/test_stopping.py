from backend.agent.state import AgentState
from backend.agent.tools.context import ToolContext
from backend.agent.tools.registry import run_tool
from backend.espocrm.contact_form import CREATE_CONTACT_LINE
from backend.espocrm.contact_form import GUIDE_LINES
from backend.espocrm.contact_form import read_form
from backend.espocrm.session import EspoSession
from backend.espocrm.session import HUMAN_SAVE_PAUSE_SECONDS
from tests.names import unique_last_name
from tests.test_tools import empty_fields

import asyncio
import pytest
import pytest_asyncio

pytestmark = [
    pytest.mark.live,
    pytest.mark.asyncio,
]


class Caller:
    """
    Stands in for the voice loop: says when the caller has asked for
    something new, and whether what they are saying is understood yet
    """

    def __init__(self):
        self.redirected = False
        self.understood = True
        self.redirect_at_line: str | None = None
        self.checks_until_redirect: int | None = None
        self.lines: list[str] = []

    async def narrate(self, line: str) -> bool:
        self.lines.append(line)
        if line == self.redirect_at_line:
            self.redirected = True
            return False

        return True

    def has_new_request(self) -> bool:
        if self.checks_until_redirect is not None:
            self.checks_until_redirect -= 1
            if self.checks_until_redirect < 0:
                self.redirected = True

        return self.redirected

    async def wait_until_understood(self) -> bool:
        return self.understood

    def moves_on(self) -> None:
        """
        The new request is now the one being worked on
        """
        self.redirected = False
        self.redirect_at_line = None
        self.checks_until_redirect = None


@pytest_asyncio.fixture(scope="module")
async def session():
    espo = EspoSession(headless=True, human_pace=False)
    await espo.start()
    yield espo
    await espo.close()


@pytest.fixture
def caller(session: EspoSession) -> Caller:
    caller = Caller()
    session.narrator = caller.narrate
    session.has_new_request = caller.has_new_request
    session.wait_until_understood = caller.wait_until_understood
    return caller


@pytest_asyncio.fixture
async def context(session: EspoSession, caller: Caller) -> ToolContext:
    context = ToolContext(session=session, state=AgentState())
    await run_tool(context, "go_to_page", {"page": "Home"})
    return context


async def test_opening_the_form_stops_before_the_next_click(context: ToolContext, caller: Caller):
    """
    "Go back" while the form is being opened must not open it first
    """
    caller.redirect_at_line = CREATE_CONTACT_LINE

    opened = await run_tool(context, "open_contact_form", {})

    assert opened.stopped
    assert not opened.is_error
    assert context.session.page.url.endswith("#Contact")
    # The caller heard the first step, not the one they talked over
    assert GUIDE_LINES[0] in opened.result
    assert GUIDE_LINES[1] not in opened.result

    caller.moves_on()
    home = await run_tool(context, "go_to_page", {"page": "Home"})
    assert not home.is_error, home.result
    assert "#Contact" not in context.session.page.url


async def test_fields_left_when_typing_stopped_are_typed_next_time(context: ToolContext, caller: Caller):
    """
    "And her phone is..." while the first details are being typed must not
    lose the ones that were not typed yet
    """
    await run_tool(context, "open_contact_form", {})
    last_name = unique_last_name()
    # One check as the tool starts and one before each field
    caller.checks_until_redirect = 3
    details = {
        "first_name": "Probe",
        "last_name": last_name,
        "email": f"{last_name.lower()}@example.com",
        "city": "Austin",
    }
    stopped = await run_tool(context, "update_contact", empty_fields() | details)

    assert stopped.stopped
    form = await read_form(context.session)
    assert form.values["last_name"] == last_name
    assert form.values["city"] == ""

    caller.moves_on()
    resumed = await run_tool(context, "update_contact", empty_fields() | {"country": "USA"})

    assert not resumed.stopped
    form = await read_form(context.session)
    for name, value in (details | {"country": "USA"}).items():
        assert form.values[name] == value


async def test_save_does_not_happen_once_the_caller_says_something_new(context: ToolContext, caller: Caller):
    await ready_to_save(context)
    # Passes the check as the tool starts, then the caller says "wait"
    caller.checks_until_redirect = 1

    saved = await run_tool(context, "save_contact", {})

    assert saved.stopped
    assert context.state.saved_records == []
    assert "#Contact/create" in context.session.page.url


async def test_save_does_not_happen_over_a_caller_who_is_still_talking(context: ToolContext, caller: Caller):
    await ready_to_save(context)
    caller.understood = False

    saved = await run_tool(context, "save_contact", {})

    assert saved.stopped
    assert context.state.saved_records == []
    assert "#Contact/create" in context.session.page.url


async def test_caller_who_starts_talking_as_the_cursor_moves_stops_the_save(context: ToolContext, caller: Caller):
    """
    In a simulated call, "wait" began while the cursor was on its way to
    Save, after the caller had been checked, and the contact was saved
    """
    await ready_to_save(context)
    context.session.cursor_seconds = 0.4
    try:
        saving = asyncio.create_task(run_tool(context, "save_contact", {}))
        await asyncio.sleep(0.25)
        caller.redirected = True
        saved = await saving

    finally:
        context.session.cursor_seconds = 0.0

    assert saved.stopped
    assert context.state.saved_records == []


async def test_wait_half_a_second_later_still_stops_the_save(context: ToolContext, caller: Caller):
    """
    In a recorded call "wait" came 0.4 s after the cursor reached Save, and
    the click had gone. The cursor now rests there for a second.
    """
    await ready_to_save(context)
    context.session.save_pause_seconds = HUMAN_SAVE_PAUSE_SECONDS
    try:
        saving = asyncio.create_task(run_tool(context, "save_contact", {}))
        await asyncio.sleep(0.5)
        assert not context.session.save_clicked
        caller.redirected = True
        saved = await saving

    finally:
        context.session.save_pause_seconds = 0.0

    assert saved.stopped
    assert context.state.saved_records == []
    assert not context.session.save_clicked


async def test_a_clicked_save_is_known_until_its_result(context: ToolContext, caller: Caller):
    await ready_to_save(context)
    saving = asyncio.create_task(run_tool(context, "save_contact", {}))
    seen = False
    while not saving.done():
        seen = seen or context.session.save_clicked
        await asyncio.sleep(0.01)

    assert seen
    assert not context.session.save_clicked
    assert len(context.state.saved_records) == 1


async def answer_late(route) -> None:
    await asyncio.sleep(11)
    await route.continue_()


async def test_a_slow_save_is_waited_for(context: ToolContext, caller: Caller):
    await ready_to_save(context)
    await context.session.page.route("**/api/v1/Contact", answer_late)
    try:
        saved = await run_tool(context, "save_contact", {})

    finally:
        await context.session.page.unroute("**/api/v1/Contact")

    assert '"status":"saved"' in saved.result, saved.result


async def test_save_goes_ahead_when_nothing_new_is_asked(context: ToolContext, caller: Caller):
    await ready_to_save(context)

    saved = await run_tool(context, "save_contact", {})

    assert '"status":"saved"' in saved.result
    assert len(context.state.saved_records) == 1


async def ready_to_save(context: ToolContext) -> None:
    await run_tool(
        context,
        "update_contact",
        empty_fields() | {"first_name": "Probe", "last_name": unique_last_name()},
    )
    confirmation = await run_tool(context, "request_confirmation", {})
    assert '"ready":true' in confirmation.result, confirmation.result
    context.state.user_turn += 1
