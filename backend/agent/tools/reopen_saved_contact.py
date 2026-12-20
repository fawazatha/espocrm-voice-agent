from pydantic import Field

from backend.agent.state import ContactDraft
from backend.agent.tools.context import StrictInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.form_report import FormReport
from backend.agent.tools.form_report import report_form
from backend.espocrm.contact_form import open_saved_contact
from backend.espocrm.models import SavedRecord

import logging

LOGGER = logging.getLogger(__name__)


class ReopenInput(StrictInput):
    record_id: str | None = Field(
        description="The record_id save_contact reported for the contact to fix. Null for the one saved last."
    )


class ReopenReport(FormReport):
    blocked_because: str | None = None


def find_saved(context: ToolContext, record_id: str | None) -> SavedRecord | None:
    """
    Only contacts saved on this call can be reopened, so a correction can
    never change a record that belongs to someone else
    """
    saved = context.state.saved_records
    if record_id is None:
        return saved[-1] if saved else None

    return next(
        (
            record
            for record in saved
            if record.record_id == record_id
        ),
        None,
    )


async def reopen_saved_contact(context: ToolContext, choice: ReopenInput) -> ReopenReport:
    state = context.state
    record = find_saved(context, choice.record_id)
    if record is None:
        return ReopenReport(
            form_open=False,
            shown_on_form={},
            blocked_because="Only contacts saved on this call can be changed, and none matches.",
        )

    if state.editing_record is not None and state.editing_record.record_id == record.record_id:
        report = await report_form(context)
        return ReopenReport(**report.model_dump())

    if state.editing_record is not None or state.draft.filled() or state.draft.account:
        return ReopenReport(
            form_open=state.form_open,
            shown_on_form={},
            blocked_because="Another contact is in progress. Save or discard it first.",
        )

    form = await open_saved_contact(context.session, record.record_id)
    # The draft starts as the record itself, so the read-back and the save
    # check cover the whole contact, not only the fields being fixed
    state.draft = ContactDraft(
        values=form.values,
        account=form.accounts[0] if form.accounts else "",
    )
    state.editing_record = record
    state.form_open = True
    state.confirmation = None
    LOGGER.info("[Tools] reopened %s to correct it", record.values["name"])
    report = await report_form(context)
    return ReopenReport(**report.model_dump())


REOPEN_SAVED_CONTACT = ToolSpec(
    description=(
        "Open a contact saved earlier on this call so the user can correct it. "
        "Then use update_contact, request_confirmation and save_contact as for a new contact; "
        "saving updates the same record."
    ),
    input_model=ReopenInput,
    handler=reopen_saved_contact,
)
