from backend.agent.state import AgentState
from backend.agent.tools.context import ToolContext
from backend.agent.tools.registry import run_tool
from backend.agent.tools.save_report import report_outcome
from backend.espocrm.contact_form import GUIDE_LINES
from backend.espocrm.contact_form import save
from backend.espocrm.session import EspoSession
from tests.names import unique_last_name

import pytest
import pytest_asyncio
import time

pytestmark = [
    pytest.mark.live,
    pytest.mark.asyncio,
]

DIALOG = ".modal.in"


@pytest_asyncio.fixture(scope="module")
async def context():
    # Human pace clicks into each field, which is what the dialog blocked
    session = EspoSession(headless=True, human_pace=True)
    await session.start()
    yield ToolContext(session=session, state=AgentState())
    await session.close()


async def test_changing_a_field_closes_the_duplicate_warning(context: ToolContext):
    """
    In a live call the caller answered EspoCRM's duplicate warning with a
    new email. The warning dialog blocked the click, the step timed out
    after 10 s, and the form had to be rebuilt.
    """
    last_name = unique_last_name()
    names = {
        "first_name": "Probe",
        "last_name": last_name,
    }
    first = await run_tool(context, "update_contact", empty_fields() | names)
    assert not first.is_error, first.result
    assert (await save(context.session)).status == "saved"

    await run_tool(context, "update_contact", empty_fields() | names)
    report_outcome(context, await save(context.session))
    assert context.state.pending_duplicate is not None
    assert await context.session.page.locator(DIALOG).count() == 1

    started = time.perf_counter()
    changed = await run_tool(context, "update_contact", empty_fields() | {"email": f"{last_name.lower()}2@example.com"})
    seconds = time.perf_counter() - started

    assert not changed.is_error, changed.result
    assert seconds < 9, f"took {seconds:.1f}s"
    assert context.state.pending_duplicate is None
    assert await context.session.page.locator(DIALOG).count() == 0
    assert f"{last_name.lower()}2@example.com" in changed.result


def empty_fields() -> dict:
    return {
        name: None
        for name in [
            "first_name",
            "last_name",
            "email",
            "phone",
            "street",
            "city",
            "state",
            "postal_code",
            "country",
            "description",
            "birthday",
        ]
    }


async def test_saved_contact_is_corrected_in_place(context: ToolContext):
    """
    "Oh wait, the email was wrong" right after a save must change that
    record, not create a second contact
    """
    context.state.start_next_contact()
    last_name = unique_last_name()
    email = f"{last_name.lower()}@example.com"
    fixed_email = f"{last_name.lower()}.fixed@example.com"
    await run_tool(context, "update_contact", empty_fields() | {"first_name": "Probe", "last_name": last_name, "email": email})
    await run_tool(context, "request_confirmation", {})
    context.state.user_turn += 1
    first_save = await run_tool(context, "save_contact", {})
    assert '"status":"saved"' in first_save.result, first_save.result
    record_id = context.state.saved_records[-1].record_id
    saved_count = len(context.state.saved_records)

    reopened = await run_tool(context, "reopen_saved_contact", {"record_id": None})
    assert not reopened.is_error, reopened.result
    assert context.state.draft.values["email"] == email

    await run_tool(context, "update_contact", empty_fields() | {"email": fixed_email})
    # A changed contact still needs the user's yes before it is saved
    blocked = await run_tool(context, "save_contact", {})
    assert '"status":"blocked"' in blocked.result

    confirmation = await run_tool(context, "request_confirmation", {})
    assert fixed_email in confirmation.result
    assert last_name in confirmation.result
    context.state.user_turn += 1
    second_save = await run_tool(context, "save_contact", {})

    assert '"status":"saved"' in second_save.result, second_save.result
    assert context.state.saved_records[-1].record_id == record_id
    assert context.state.saved_records[-1].values["email"] == fixed_email
    assert len(context.state.saved_records) == saved_count
    assert context.state.editing_record is None


async def test_only_contacts_saved_on_this_call_can_be_reopened(context: ToolContext):
    context.state.start_next_contact()
    refused = await run_tool(context, "reopen_saved_contact", {"record_id": "someone-elses-record"})
    assert "Only contacts saved on this call" in refused.result
    assert context.state.editing_record is None


async def test_discarding_a_correction_keeps_the_saved_record(context: ToolContext):
    context.state.start_next_contact()
    saved = context.state.saved_records[-1]
    await run_tool(context, "reopen_saved_contact", {"record_id": saved.record_id})
    await run_tool(context, "update_contact", empty_fields() | {"phone": "+15550100"})

    discarded = await run_tool(context, "discard_contact", {})

    assert not discarded.is_error, discarded.result
    assert "/edit/" not in context.session.page.url
    assert context.state.editing_record is None
    # The next new contact starts on a clean form, not on the old record
    fresh = await run_tool(context, "update_contact", empty_fields() | {"last_name": unique_last_name()})
    assert "#Contact/create" in context.session.page.url
    assert "+15550100" not in fresh.result


class SilentNarrator:
    async def say(self, line: str) -> bool:
        return True


async def test_opening_the_form_reports_the_steps_said(context: ToolContext):
    """
    The agent's reply comes after the steps were said aloud, so it must be
    told about them or it repeats them
    """
    await run_tool(context, "discard_contact", {})
    context.session.narrator = SilentNarrator().say
    try:
        opened = await run_tool(context, "open_contact_form", {})
        again = await run_tool(context, "open_contact_form", {})

    finally:
        context.session.narrator = None

    assert not opened.is_error, opened.result
    assert "already_said_to_caller" in opened.result
    assert all(line in opened.result for line in GUIDE_LINES)
    assert "#Contact/create" in context.session.page.url
    # Already open, so nothing is said and nothing is reported
    assert "already_said_to_caller" not in again.result


async def test_leaving_the_form_keeps_what_the_user_said(context: ToolContext):
    """
    "Go back to the home page" mid-contact must not lose the details, and
    coming back must show them all again
    """
    await run_tool(context, "discard_contact", {})
    last_name = unique_last_name()
    await run_tool(context, "update_contact", empty_fields() | {"first_name": "Probe", "last_name": last_name})

    left = await run_tool(context, "go_to_page", {"page": "Home"})

    assert not left.is_error, left.result
    assert "/create" not in context.session.page.url
    assert last_name in left.result
    assert await context.session.page.locator(DIALOG).count() == 0

    back = await run_tool(context, "update_contact", empty_fields() | {"email": f"{last_name.lower()}@example.com"})

    assert "#Contact/create" in context.session.page.url
    assert '"first_name":"Probe"' in back.result
    assert last_name in back.result
    assert f"{last_name.lower()}@example.com" in back.result


async def test_only_menu_pages_can_be_opened(context: ToolContext):
    refused = await run_tool(context, "go_to_page", {"page": "Admin"})
    assert refused.is_error
