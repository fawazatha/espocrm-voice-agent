from pydantic import BaseModel
from pydantic import Field

from src.agent.state import Confirmation
from src.agent.state import form_differences
from src.agent.state import missing_required
from src.agent.tools.context import NoInput
from src.agent.tools.context import ToolContext
from src.agent.tools.context import ToolSpec
from src.agent.tools.open_form import ensure_form
from src.espocrm.contact_form import read_form


class ConfirmationReport(BaseModel):
    ready: bool
    blocked_because: str | None = None
    details_to_read_back: dict[str, str] = Field(default_factory=dict)
    account_to_read_back: str = ""


async def request_confirmation(context: ToolContext, _: NoInput) -> ConfirmationReport:
    """
    Records exactly what the user is asked to approve, so save_contact can
    tell a yes to these details from a yes to details that changed since
    """
    state = context.state
    missing = missing_required(state.draft)
    if missing:
        return ConfirmationReport(
            ready=False,
            blocked_because=f"Still required: {', '.join(missing)}.",
        )

    await ensure_form(context)
    form = await read_form(context.session)
    differences = form_differences(state.draft, form)
    if differences:
        return ConfirmationReport(
            ready=False,
            blocked_because=f"The form does not show what the user asked for in: {', '.join(differences)}.",
        )

    state.confirmation = Confirmation(
        draft=state.draft.model_copy(deep=True),
        user_turn=state.user_turn,
    )
    return ConfirmationReport(
        ready=True,
        details_to_read_back=state.draft.filled(),
        account_to_read_back=state.draft.account,
    )


REQUEST_CONFIRMATION = ToolSpec(
    description=(
        "Check the form matches what the user asked for and return the details to read back "
        "before asking the user whether to save."
    ),
    input_model=NoInput,
    handler=request_confirmation,
)
