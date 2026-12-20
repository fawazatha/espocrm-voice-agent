from pydantic import BaseModel
from pydantic import Field

from backend.agent.tools.context import StrictInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.form_report import FormReport
from backend.agent.tools.form_report import report_form
from backend.agent.tools.open_form import ensure_form
from backend.agent.tools.open_form import link_draft_account


class AccountInput(StrictInput):
    name: str = Field(description="The company name as the user said it.")


class AccountReport(BaseModel):
    linked: str | None = Field(description="The account now linked, or null when no account matched exactly.")
    similar_accounts: list[str] = Field(default_factory=list)
    form: FormReport


async def link_account(context: ToolContext, account: AccountInput) -> AccountReport:
    await ensure_form(context)
    matches = await link_draft_account(context, account.name)
    draft_account = context.state.draft.account
    linked = draft_account if draft_account.casefold() == account.name.casefold() else None
    return AccountReport(
        linked=linked,
        similar_accounts=[] if linked else matches,
        form=await report_form(context),
    )


LINK_ACCOUNT = ToolSpec(
    description=(
        "Link the contact to an existing company account. Links only on an exact name match, "
        "otherwise returns similar account names to offer the user."
    ),
    input_model=AccountInput,
    handler=link_account,
)
