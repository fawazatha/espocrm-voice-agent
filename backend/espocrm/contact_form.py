from playwright.async_api import Locator
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from backend.espocrm.models import CONTACT_FIELDS
from backend.espocrm.models import DATE_FIELDS
from backend.espocrm.models import DuplicateMatch
from backend.espocrm.models import FIELD_SELECTORS
from backend.espocrm.models import FormState
from backend.espocrm.models import SavedRecord
from backend.espocrm.models import SaveOutcome
from backend.espocrm.session import EspoSession
from backend.espocrm.session import StoppedByCaller

import asyncio
import logging
import re

LOGGER = logging.getLogger(__name__)

CONTACTS_MENU = '#navbar a.nav-link[href="#Contact"]'
CREATE_CONTACT_BUTTON = '.page-header a[data-name="create"]'
CONTACT_LIST_SCRIPT = "() => location.hash === '#Contact'"
MENU_LINK = "#navbar a.nav-link"
PAGE_SHOWN_SCRIPT = """
(href) => href === '#' ? ['', '#', '#Home'].includes(location.hash) : location.hash === href
"""
CREATE_FORM_SCRIPT = "() => location.hash.includes('/create')"

# Said as each step happens, so the caller learns the way to the form while
# watching it. Fixed lines play from disk the moment the step starts.
OPEN_CONTACTS_LINE = "I'll open Contacts from the menu on the left."
CREATE_CONTACT_LINE = "Then I'll click Create Contact."
GUIDE_LINES = [
    OPEN_CONTACTS_LINE,
    CREATE_CONTACT_LINE,
]
EDIT_ROUTE = "#Contact/edit/{record_id}"
SAVE_BUTTON = 'button[data-action="save"]'
CANCEL_BUTTON = 'button[data-action="cancel"]'
OPEN_DIALOG = ".modal.in"
ACCOUNT_INPUT = '.cell[data-name="accounts"] input.main-element'
ACCOUNT_SUGGESTION = ".autocomplete-suggestions .autocomplete-suggestion"
# The suggestion list only reacts to keystrokes, and misses some typed faster
ACCOUNT_TYPING_DELAY_MS = 60
ACCOUNT_SUGGESTION_TIMEOUT_MS = 2500
ACCOUNT_REMOVE_BUTTON = '.cell[data-name="accounts"] .link-container a[data-action="clearLink"]'

BLUR_SCRIPT = "(element) => element.blur()"
BLUR_ACTIVE_SCRIPT = "() => document.activeElement?.blur()"

FORM_CLOSED_SCRIPT = "() => !location.hash.includes('/create') && !location.hash.includes('/edit/')"

EDIT_LOADED_SCRIPT = """
(selector) => (document.querySelector(selector)?.value ?? '') !== ''
"""

# Save can end three ways, and EspoCRM shows each one differently, so the
# page itself is polled until one of them is visible
# The demo usually answers a save within a second, and once took more than
# ten. Giving up then leaves the caller not knowing whether it was saved.
SAVE_TIMEOUT_MS = 30_000

SAVE_RESULT_SCRIPT = """
() => {
    if (location.hash.includes('/view/')) return 'saved';
    if (document.querySelector('.modal.in')) return 'duplicate';
    if (document.querySelector('.has-error')) return 'invalid';
    return null;
}
"""

ERRORS_SCRIPT = """
() => [...document.querySelectorAll('.popover, .tooltip')]
    .map((element) => element.innerText.trim())
    .filter(Boolean)
"""

DUPLICATES_SCRIPT = """
() => [...document.querySelectorAll('.modal.in table tbody tr, .modal.in table tr')]
    .map((row) => [...row.querySelectorAll('td')].map((cell) => cell.innerText.trim()))
    .filter((cells) => cells.length >= 1)
"""

RECORD_SCRIPT = """
() => Object.fromEntries(
    [...document.querySelectorAll('.record .cell[data-name]')].map((cell) => [
        cell.dataset.name,
        cell.querySelector('.field')?.innerText.trim() ?? '',
    ])
)
"""

ACCOUNTS_SCRIPT = """
() => [...document.querySelectorAll('.cell[data-name="accounts"] .link-container .link-item-name')]
    .map((element) => element.innerText.trim())
    .filter(Boolean)
"""

# What a saved record's view calls each field, for reading it back
RECORD_FIELD_NAMES = {
    "name": "name",
    "email": "emailAddress",
    "phone": "phoneNumber",
    "accounts": "accounts",
    "address": "address",
    "description": "description",
    "birthday": "birthday",
}


def unknown_fields(fields: dict[str, str]) -> list[str]:
    return [
        name
        for name in fields
        if name not in FIELD_SELECTORS
    ]


class StaleFormError(RuntimeError):
    pass


async def discard_open_form(session: EspoSession) -> None:
    """
    EspoCRM keeps an unsaved form open and asks "leave the form?" before any
    navigation, so a new form only starts empty once the old one is closed
    through its own buttons. The draft lives in agent state, so nothing the
    user said is lost.
    """
    page = session.page
    dialog = page.locator(OPEN_DIALOG)
    if await dialog.count():
        leave_button = dialog.locator('button[data-name="confirm"]')
        cancel_button = dialog.locator('button[data-name="cancel"]')
        if await leave_button.count():
            await leave_button.click()

        else:
            await cancel_button.click()

        await page.wait_for_selector(OPEN_DIALOG, state="detached")
        LOGGER.info("[Form] closed a dialog left open by an earlier step")

    cancel = page.locator(CANCEL_BUTTON)
    if form_route_open(page.url) and await cancel.count():
        await cancel.click()
        await page.wait_for_function(FORM_CLOSED_SCRIPT)
        LOGGER.info("[Form] discarded an unsaved form")


def form_route_open(url: str) -> bool:
    return "/create" in url or "/edit/" in url


async def open_saved_contact(session: EspoSession, record_id: str) -> FormState:
    """
    A saved contact is corrected on its own edit page, which has the same
    fields as the new-contact form, so the same fill and save steps work
    there and EspoCRM updates the record instead of creating a second one
    """
    await session.ensure_logged_in()
    await discard_open_form(session)
    await session.open(EDIT_ROUTE.format(record_id=record_id))
    # The fields appear before the record's values are written into them,
    # and every saved contact has a last name
    await session.page.wait_for_function(EDIT_LOADED_SCRIPT, arg=FIELD_SELECTORS["last_name"])
    state = await read_form(session)
    LOGGER.info("[Form] saved contact %s open for editing", record_id)
    return state


async def click_while_saying(session: EspoSession, target: Locator, line: str) -> None:
    """
    The cursor moves to the control while the step is said and clicks as
    the sentence ends, the way a person showing someone would do it. A
    caller who talks over the line is heard out before the click.
    """
    saying = asyncio.create_task(session.narrate(line))
    await target.wait_for()
    await session.highlight(target)
    await saying
    await session.hold_for_caller()
    await target.click()


async def open_menu_page(session: EspoSession, label: str) -> str:
    """
    Goes where the user asked through the main menu, as they would. An open
    form is cancelled first, which keeps EspoCRM from asking whether to
    leave it. Returns the page's address.
    """
    await session.ensure_logged_in()
    await discard_open_form(session)
    exact_label = re.compile(f"^\\s*{re.escape(label)}\\s*$")
    link = session.page.locator(MENU_LINK).filter(has_text=exact_label).filter(visible=True).first
    href = await link.get_attribute("href")
    await session.highlight(link)
    await link.click()
    await session.page.wait_for_function(PAGE_SHOWN_SCRIPT, arg=href)
    LOGGER.info("[Menu] opened %s", label)
    return session.page.url


async def open_new_contact_form(session: EspoSession) -> FormState:
    """
    Refuses to hand back a form that still holds values, because saving it
    would create a contact with details from an earlier task
    """
    await session.ensure_logged_in()
    await discard_open_form(session)
    await click_while_saying(session, session.page.locator(CONTACTS_MENU), OPEN_CONTACTS_LINE)
    await session.page.wait_for_function(CONTACT_LIST_SCRIPT)
    await click_while_saying(session, session.page.locator(CREATE_CONTACT_BUTTON), CREATE_CONTACT_LINE)
    await session.page.wait_for_function(CREATE_FORM_SCRIPT)
    await session.page.wait_for_selector(FIELD_SELECTORS["last_name"])
    state = await read_form(session)
    leftovers = [
        name
        for name, value in state.values.items()
        if value
    ]
    if leftovers or state.accounts:
        raise StaleFormError(
            f"New contact form is not empty: {', '.join(leftovers + ['accounts'] * bool(state.accounts))}"
        )

    LOGGER.info("[Form] new contact form open and empty")
    return state


async def fill_fields(session: EspoSession, fields: dict[str, str]) -> FormState:
    """
    Only the fields named are touched, so a correction to one field cannot
    disturb the others the user already approved
    """
    unknown = unknown_fields(fields)
    if unknown:
        raise ValueError(f"Unknown contact fields: {', '.join(unknown)}")

    for name, value in fields.items():
        session.stop_if_redirected()
        locator = session.page.locator(FIELD_SELECTORS[name])
        await session.highlight(locator)
        if session.human_pace and value:
            await locator.click()
            await locator.fill("")
            await locator.press_sequentially(value, delay=session.typing_delay_ms)

        else:
            await locator.fill(value)

        # EspoCRM validates and formats some fields (email, phone) on blur
        await locator.press("Tab")
        if name in DATE_FIELDS:
            # The date picker stays open while the next field has focus.
            # Escape would close it but also cancels the form, so focus is
            # taken off the page's fields instead.
            await session.page.locator(FIELD_SELECTORS[name]).evaluate(BLUR_SCRIPT)
            await session.page.evaluate(BLUR_ACTIVE_SCRIPT)

        if session.shown is not None:
            session.shown.values[name] = await locator.input_value()

        await asyncio.sleep(session.field_pause_seconds)

    state = await read_form(session)
    LOGGER.info("[Form] filled %s", ", ".join(fields))
    return state


async def read_form(session: EspoSession) -> FormState:
    values = {}
    for name in CONTACT_FIELDS:
        values[name] = await session.page.locator(FIELD_SELECTORS[name]).input_value()

    session.shown = FormState(
        values=values,
        accounts=await session.page.evaluate(ACCOUNTS_SCRIPT),
        errors=await session.page.evaluate(ERRORS_SCRIPT),
    )
    return session.shown.model_copy(deep=True)


async def find_accounts(session: EspoSession, query: str) -> list[str]:
    account_input = session.page.locator(ACCOUNT_INPUT)
    await session.highlight(account_input)
    await account_input.fill("")
    # Typed key by key because the suggestion list only reacts to keystrokes
    await account_input.press_sequentially(query, delay=ACCOUNT_TYPING_DELAY_MS)
    try:
        await session.page.wait_for_selector(ACCOUNT_SUGGESTION, timeout=ACCOUNT_SUGGESTION_TIMEOUT_MS)

    except PlaywrightTimeoutError:
        LOGGER.info("[Accounts] no account matches %r", query)
        return []

    suggestions = await session.page.locator(ACCOUNT_SUGGESTION).all_inner_texts()
    names = [
        suggestion.strip()
        for suggestion in suggestions
        if suggestion.strip()
    ]
    LOGGER.info("[Accounts] %d matches for %r", len(names), query)
    return names


async def select_account(session: EspoSession, name: str) -> FormState:
    """
    Expects find_accounts to have opened the suggestion list. Picks the
    suggestion whose text is exactly the name, so a near match is never chosen.
    """
    suggestion = session.page.locator(ACCOUNT_SUGGESTION).filter(has_text=name).first
    await session.highlight(suggestion)
    await suggestion.click()
    state = await read_form(session)
    LOGGER.info("[Accounts] selected %r, form shows %s", name, state.accounts)
    return state


async def read_errors(session: EspoSession) -> list[str]:
    return await session.page.evaluate(ERRORS_SCRIPT)


async def read_duplicates(session: EspoSession) -> list[DuplicateMatch]:
    rows = await session.page.evaluate(DUPLICATES_SCRIPT)
    return [
        DuplicateMatch(
            name=row[0],
            account=row[1] if len(row) > 1 else "",
            email=row[2] if len(row) > 2 else "",
        )
        for row in rows
    ]


async def wait_for_save_result(session: EspoSession) -> str:
    handle = await session.page.wait_for_function(SAVE_RESULT_SCRIPT, timeout=SAVE_TIMEOUT_MS)
    return await handle.json_value()


async def click_to_save(session: EspoSession, button: Locator) -> None:
    """
    A save cannot be taken back, so the cursor rests on the button for a
    moment and the caller is checked as the last thing before the click.
    Words that are still not understood by then count as a stop.
    """
    await session.highlight(button)
    await asyncio.sleep(session.save_pause_seconds)
    if not await session.hold_for_caller():
        raise StoppedByCaller

    LOGGER.info("[Save] clicking Save")
    session.save_clicked = True
    await button.click()


async def save(session: EspoSession) -> SaveOutcome:
    try:
        await click_to_save(session, session.page.locator(SAVE_BUTTON))
        return await read_save_outcome(session)

    finally:
        session.save_clicked = False


async def read_save_outcome(session: EspoSession) -> SaveOutcome:
    status = await wait_for_save_result(session)
    if status == "saved":
        record = await read_record(session)
        LOGGER.info("[Save] saved %s", record.url)
        return SaveOutcome(status="saved", record=record)

    if status == "duplicate":
        duplicates = await read_duplicates(session)
        LOGGER.info("[Save] EspoCRM warns of %d possible duplicates", len(duplicates))
        return SaveOutcome(status="duplicate", duplicates=duplicates)

    errors = await read_errors(session)
    LOGGER.info("[Save] form not valid: %s", errors)
    return SaveOutcome(status="invalid", errors=errors)


async def resolve_duplicate(session: EspoSession, create_anyway: bool) -> SaveOutcome:
    """
    The duplicate dialog blocks every other click and survives navigation,
    so it is always closed through one of its own two buttons
    """
    button_name = "save" if create_anyway else "cancel"
    button = session.page.locator(f'{OPEN_DIALOG} button[data-name="{button_name}"]')
    if not create_anyway:
        await session.highlight(button)
        await button.click()
        await session.page.wait_for_selector(OPEN_DIALOG, state="detached")
        LOGGER.info("[Save] duplicate dialog dismissed, nothing saved")
        return SaveOutcome(status="cancelled")

    try:
        await click_to_save(session, button)
        status = await wait_for_save_result(session)
        if status != "saved":
            return SaveOutcome(status=status, errors=await read_errors(session))

        record = await read_record(session)
        LOGGER.info("[Save] saved despite possible duplicate: %s", record.url)
        return SaveOutcome(status="saved", record=record)

    finally:
        session.save_clicked = False


# Last name is required, so a saved record always has a name. An empty one
# means the view is still rendering and reading now would report blanks.
RECORD_READY_SCRIPT = """
() => location.hash.includes('/view/')
    && (document.querySelector('.record .cell[data-name="name"] .field')?.innerText.trim() ?? '') !== ''
"""


async def read_record(session: EspoSession) -> SavedRecord:
    await session.page.wait_for_function(RECORD_READY_SCRIPT, timeout=SAVE_TIMEOUT_MS)
    url = session.page.url
    fields = await session.page.evaluate(RECORD_SCRIPT)
    # The view writes "None" for some empty fields and leaves others out,
    # and both mean empty. Reading it aloud as a value would be wrong.
    values = {
        name: "" if fields.get(cell_name, "") == "None" else fields.get(cell_name, "")
        for name, cell_name in RECORD_FIELD_NAMES.items()
    }
    return SavedRecord(
        url=url,
        record_id=url.rsplit("/", 1)[-1],
        values=values,
    )


async def cancel_form(session: EspoSession) -> None:
    button = session.page.locator(CANCEL_BUTTON)
    await session.highlight(button)
    await button.click()
    LOGGER.info("[Form] create form cancelled")


async def clear_account_search(session: EspoSession) -> None:
    """
    A search that matched nothing leaves its text in the picker, so it is
    cleared before the form is saved or searched again
    """
    account_input = session.page.locator(ACCOUNT_INPUT)
    await account_input.fill("")
    # Escape would close the list, but on this form it also means Cancel and
    # opens the "leave the form?" dialog, so focus is simply taken away
    await account_input.evaluate(BLUR_SCRIPT)


async def unlink_accounts(session: EspoSession) -> None:
    """
    The accounts field holds several links, so switching to another account
    removes the old one first, or the contact would end up in both
    """
    remove_buttons = session.page.locator(ACCOUNT_REMOVE_BUTTON)
    while await remove_buttons.count():
        await remove_buttons.first.click()

    LOGGER.info("[Accounts] removed linked accounts")
