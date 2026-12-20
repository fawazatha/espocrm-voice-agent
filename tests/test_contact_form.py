from backend.espocrm.contact_form import discard_open_form
from backend.espocrm.contact_form import fill_fields
from backend.espocrm.contact_form import find_accounts
from backend.espocrm.contact_form import GUIDE_LINES
from backend.espocrm.contact_form import open_new_contact_form
from backend.espocrm.contact_form import read_form
from backend.espocrm.contact_form import resolve_duplicate
from backend.espocrm.contact_form import save
from backend.espocrm.contact_form import select_account
from backend.espocrm.session import EspoSession
from tests.names import unique_last_name

import pytest
import pytest_asyncio

ACCOUNTS_URL = "https://demo.us.espocrm.com/#Account"
ACCOUNT_NAMES = "table tbody tr td[data-name='name'] a"

pytestmark = [
    pytest.mark.live,
    pytest.mark.asyncio,
]


@pytest_asyncio.fixture(scope="module")
async def session():
    espo = EspoSession(headless=True)
    await espo.start()
    yield espo
    await espo.close()


async def test_new_form_starts_empty(session):
    state = await open_new_contact_form(session)

    assert all(
        value == ""
        for value in state.values.values()
    )
    assert state.accounts == []


async def test_correction_changes_only_that_field(session):
    await open_new_contact_form(session)
    await fill_fields(
        session,
        {
            "first_name": "John",
            "last_name": "Smith",
            "email": "john.smith@example.com",
        },
    )

    state = await fill_fields(session, {"first_name": "Jon"})

    assert state.values["first_name"] == "Jon"
    assert state.values["last_name"] == "Smith"
    assert state.values["email"] == "john.smith@example.com"


async def test_missing_last_name_is_reported_not_saved(session):
    await open_new_contact_form(session)
    await fill_fields(session, {"first_name": "Nolast"})

    outcome = await save(session)

    assert outcome.status == "invalid"
    assert any(
        "Last Name is required" in error
        for error in outcome.errors
    )
    assert "/create" in session.page.url


async def any_account_name(session) -> str:
    """
    The public demo is reset from time to time and its companies change,
    so the test searches for one that exists right now
    """
    # An open form would stop the navigation with a "leave the form?" dialog
    await discard_open_form(session)
    await session.page.goto(ACCOUNTS_URL)
    first = session.page.locator(ACCOUNT_NAMES).first
    await first.wait_for()
    return await first.inner_text()


async def test_account_can_be_found_and_selected(session):
    name = await any_account_name(session)
    await open_new_contact_form(session)

    matches = await find_accounts(session, name[:4])
    assert name in matches

    state = await select_account(session, matches[0])
    assert state.accounts == [matches[0]]


async def test_save_reads_back_then_duplicate_is_caught(session):
    last_name = unique_last_name()
    email = f"{last_name.lower()}@example.com"
    await open_new_contact_form(session)
    await fill_fields(
        session,
        {
            "first_name": "Probe",
            "last_name": last_name,
            "email": email,
        },
    )
    form = await read_form(session)
    assert form.values["last_name"] == last_name

    outcome = await save(session)

    assert outcome.status == "saved"
    assert "#Contact/view/" in outcome.record.url
    assert outcome.record.values["accounts"] == ""
    assert outcome.record.values["name"] == f"Probe {last_name}"
    assert outcome.record.values["email"] == email

    # Same person again: EspoCRM must warn, and cancelling must save nothing
    await open_new_contact_form(session)
    await fill_fields(
        session,
        {
            "first_name": "Probe",
            "last_name": last_name,
        },
    )
    duplicate = await save(session)

    assert duplicate.status == "duplicate"
    assert any(
        match.name == f"Probe {last_name}"
        for match in duplicate.duplicates
    )

    cancelled = await resolve_duplicate(session, create_anyway=False)
    assert cancelled.status == "cancelled"
    assert await session.page.locator(".modal.in").count() == 0


class RecordingNarrator:
    """
    Notes each line with the page that was showing as it was said, so the
    test can tell whether speech came before the click it describes
    """

    def __init__(self, session):
        self.session = session
        self.said: list[tuple[str, str]] = []

    async def say(self, line: str) -> bool:
        self.said.append((line, self.session.page.url))
        return True


async def test_form_is_opened_through_the_menu_with_each_step_said(session):
    await discard_open_form(session)
    await session.page.goto("https://demo.us.espocrm.com/#Home")
    narrator = RecordingNarrator(session)
    session.narrator = narrator.say
    try:
        state = await open_new_contact_form(session)

    finally:
        session.narrator = None

    assert [line for line, _ in narrator.said] == GUIDE_LINES
    # Each line is said before its click lands
    assert "#Contact" not in narrator.said[0][1]
    assert narrator.said[1][1].endswith("#Contact")
    assert "#Contact/create" in session.page.url
    assert not any(state.values.values())
    assert session.take_said() == GUIDE_LINES
    assert session.take_said() == []
