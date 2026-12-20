from pydantic import Field

from backend.agent.tools.context import StrictInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.save_report import report_outcome
from backend.agent.tools.save_report import SaveReport
from backend.espocrm.contact_form import resolve_duplicate


class DuplicateDecisionInput(StrictInput):
    create_anyway: bool = Field(
        description="True only when the user said to create a new contact even though a similar one exists."
    )


async def decide_duplicate(context: ToolContext, decision: DuplicateDecisionInput) -> SaveReport:
    state = context.state
    if state.pending_duplicate is None:
        return SaveReport(
            status="blocked",
            blocked_because="No duplicate warning is open.",
        )

    # Creating a second record needs the user's own answer to the warning
    if decision.create_anyway and state.user_turn <= state.pending_duplicate.user_turn:
        return SaveReport(
            status="blocked",
            blocked_because="Tell the user about the similar contact and wait for their answer first.",
        )

    outcome = await resolve_duplicate(context.session, decision.create_anyway)
    state.pending_duplicate = None
    if outcome.status == "cancelled":
        # The user may want to change something before trying again
        state.confirmation = None

    return report_outcome(context, outcome)


DECIDE_DUPLICATE = ToolSpec(
    description="Answer EspoCRM's warning that a similar contact already exists, with the user's decision.",
    input_model=DuplicateDecisionInput,
    handler=decide_duplicate,
)
