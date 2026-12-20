from pydantic import BaseModel
from pydantic import Field

from backend.agent.state import form_differences
from backend.agent.state import missing_required
from backend.agent.tools.context import form_is_open
from backend.agent.tools.context import ToolContext
from backend.espocrm.contact_form import read_form


class FormReport(BaseModel):
    form_open: bool
    shown_on_form: dict[str, str] = Field(description="Every filled field, as read from the page.")
    linked_account: str = ""
    page_errors: list[str] = Field(default_factory=list)
    differs_from_request: list[str] = Field(
        default_factory=list,
        description="Fields where the page does not show what the user asked for.",
    )
    still_required: list[str] = Field(default_factory=list)


async def report_form(context: ToolContext) -> FormReport:
    if not form_is_open(context):
        return FormReport(
            form_open=False,
            shown_on_form={},
            still_required=missing_required(context.state.draft),
        )

    form = await read_form(context.session)
    return FormReport(
        form_open=True,
        shown_on_form={
            name: value
            for name, value in form.values.items()
            if value
        },
        linked_account=form.accounts[0] if form.accounts else "",
        page_errors=form.errors,
        differs_from_request=form_differences(context.state.draft, form),
        still_required=missing_required(context.state.draft),
    )
