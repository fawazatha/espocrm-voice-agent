from backend.agent.state import form_differences
from backend.agent.tools.context import form_is_open
from backend.agent.tools.context import NoInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.save_report import report_outcome
from backend.agent.tools.save_report import SaveReport
from backend.espocrm.contact_form import read_form
from backend.espocrm.contact_form import save

import logging

LOGGER = logging.getLogger(__name__)


def save_blocked_because(context: ToolContext) -> str | None:
    """
    Save is the one step that cannot be undone, so the code, not the model,
    decides whether the user has approved exactly what is on the form
    """
    state = context.state
    if not form_is_open(context):
        return "No contact form is open."

    if state.confirmation is None:
        return "The user has not been asked to confirm. Call request_confirmation first."

    if state.user_turn <= state.confirmation.user_turn:
        return "The user has not answered the confirmation question yet."

    if state.confirmation.draft != state.draft:
        return "The details changed after the user confirmed. Call request_confirmation again."

    return None


async def save_contact(context: ToolContext, _: NoInput) -> SaveReport:
    reason = save_blocked_because(context)
    if reason is None:
        form = await read_form(context.session)
        differences = form_differences(context.state.draft, form)
        if differences:
            reason = f"The form does not show what the user approved in: {', '.join(differences)}."

    if reason is not None:
        LOGGER.info("[Tools] save blocked: %s", reason)
        return SaveReport(
            status="blocked",
            blocked_because=reason,
        )

    outcome = await save(context.session)
    return report_outcome(context, outcome)


SAVE_CONTACT = ToolSpec(
    description=(
        "Save the contact. Refused unless the user said yes to the details from "
        "request_confirmation and nothing changed since."
    ),
    input_model=NoInput,
    handler=save_contact,
)
