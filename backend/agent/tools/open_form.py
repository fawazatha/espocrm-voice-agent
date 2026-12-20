from backend.agent.state import form_differences
from backend.agent.tools.context import form_is_open
from backend.agent.tools.context import ToolContext
from backend.espocrm.contact_form import clear_account_search
from backend.espocrm.contact_form import fill_fields
from backend.espocrm.contact_form import find_accounts
from backend.espocrm.contact_form import open_new_contact_form
from backend.espocrm.contact_form import open_saved_contact
from backend.espocrm.contact_form import read_form
from backend.espocrm.contact_form import resolve_duplicate
from backend.espocrm.contact_form import select_account
from backend.espocrm.contact_form import unlink_accounts
from backend.espocrm.models import FormState

import logging

LOGGER = logging.getLogger(__name__)


async def link_draft_account(context: ToolContext, name: str) -> list[str]:
    """
    Links the account only on an exact (case-blind) name match, because a
    near match would quietly attach the contact to the wrong company
    """
    session = context.session
    matches = await find_accounts(session, name)
    exact = [
        match
        for match in matches
        if match.casefold() == name.casefold()
    ]
    if not exact:
        await clear_account_search(session)
        return matches

    form = await read_form(session)
    if form.accounts and form.accounts != exact[:1]:
        await unlink_accounts(session)
        # The removal closed the suggestion list, so it is opened again
        await find_accounts(session, name)

    await select_account(session, exact[0])
    context.state.draft.account = exact[0]
    return matches


async def close_duplicate_warning(context: ToolContext) -> None:
    """
    A caller who answers EspoCRM's duplicate warning by changing a detail
    has chosen to go back and edit. The warning dialog blocks every click
    on the form, so it is closed with its own Cancel button first, and the
    earlier confirmation no longer covers the changed contact.
    """
    if context.state.pending_duplicate is None:
        return

    await resolve_duplicate(context.session, create_anyway=False)
    context.state.pending_duplicate = None
    context.state.confirmation = None
    LOGGER.info("[Tools] closed the duplicate warning to edit the contact")


async def ensure_form(context: ToolContext) -> bool:
    """
    Opens a form when none is open, for example after a save or after the
    demo logged us out, and types the whole draft back in, so nothing the
    user already said is lost. A form left half filled is finished the same
    way. Returns True when it typed the draft in.
    """
    await close_duplicate_warning(context)
    if form_is_open(context):
        if not context.state.form_behind:
            return False

        await catch_up_form(context, await read_form(context.session))
        return True

    if context.state.editing_record is not None:
        await restore_edit(context)
        return True

    await open_new_contact_form(context.session)
    context.state.form_open = True
    filled = context.state.draft.filled()
    if filled:
        await fill_fields(context.session, filled)

    if context.state.draft.account:
        await link_draft_account(context, context.state.draft.account)

    context.state.form_behind = False
    LOGGER.info("[Tools] opened a new form and restored %d drafted fields", len(filled))
    return True


async def catch_up_form(context: ToolContext, form: FormState) -> None:
    """
    Types in only what the form does not show yet, so fields that are
    already right are left alone
    """
    state = context.state
    differences = form_differences(state.draft, form)
    missing = {
        name: state.draft.values[name]
        for name in differences
        if name != "account"
    }
    if missing:
        await fill_fields(context.session, missing)

    if "account" in differences and state.draft.account:
        await link_draft_account(context, state.draft.account)

    state.form_behind = False
    LOGGER.info("[Tools] typed in %d fields the form did not show yet", len(missing))


async def restore_edit(context: ToolContext) -> None:
    """
    A correction to a saved contact was interrupted, for example by a failed
    browser step. Its edit page is opened again and only the fields the
    user changed are typed back in, since the rest are already saved.
    """
    state = context.state
    form = await open_saved_contact(context.session, state.editing_record.record_id)
    state.form_open = True
    await catch_up_form(context, form)
