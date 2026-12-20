from datetime import date

from pydantic import Field

from backend.agent.tools.context import StrictInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.email_spelling import email_spelling_question
from backend.agent.tools.form_report import FormReport
from backend.agent.tools.form_report import report_form
from backend.agent.tools.open_form import ensure_form
from backend.espocrm.contact_form import fill_fields
from backend.espocrm.models import DATE_FORMAT


# The question about the email's spelling is asked when one of these changes
SPELLING_FIELDS = {"first_name", "last_name", "email"}


class UpdateReport(FormReport):
    ask_caller: str = ""


class ContactFieldsInput(StrictInput):
    # A field that is left out stays as it is. Haiku leaves out the ones the
    # caller did not mention, and refusing that cost a retry each time.
    first_name: str | None = Field(default=None, description="Given name.")
    last_name: str | None = Field(default=None, description="Family name. The only field EspoCRM requires.")
    email: str | None = Field(default=None, description="A full email address, written the way it is typed, not the way it is spoken.")
    phone: str | None = Field(default=None, description="Phone number as digits, with a leading + and country code when given.")
    street: str | None = None
    city: str | None = None
    state: str | None = Field(default=None, description="State or province.")
    postal_code: str | None = None
    country: str | None = None
    description: str | None = Field(default=None, description="Free-text notes about the contact.")
    birthday: date | None = Field(default=None, description="Date of birth. The form has its own field for it.")


def form_value(value: str | date) -> str:
    """
    Dates arrive as real dates, so day and month can never be swapped, and
    are written the way the demo's date field reads them
    """
    if isinstance(value, date):
        return value.strftime(DATE_FORMAT)

    return value.strip()


async def update_contact(context: ToolContext, fields: ContactFieldsInput) -> UpdateReport:
    changes = {
        name: form_value(value)
        for name, value in fields.model_dump().items()
        if value is not None
    }
    context.state.draft.values.update(changes)
    restored = await ensure_form(context)
    if changes and not restored:
        await fill_fields(context.session, changes)

    report = await report_form(context)
    question = ""
    if SPELLING_FIELDS & changes.keys():
        question = email_spelling_question(context.state.draft.values)

    return UpdateReport(
        **report.model_dump(),
        ask_caller=question,
    )


UPDATE_CONTACT = ToolSpec(
    description=(
        "Write contact details into the open contact form, opening a new one if none is open. "
        "Give only the fields the user just stated or corrected. Null leaves a field unchanged, "
        "an empty string clears it."
    ),
    input_model=ContactFieldsInput,
    handler=update_contact,
)
