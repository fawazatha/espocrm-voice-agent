from backend.agent.tools.context import NoInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.form_report import FormReport
from backend.agent.tools.form_report import report_form
from backend.agent.tools.open_form import ensure_form


async def open_contact_form(context: ToolContext, _: NoInput) -> FormReport:
    await ensure_form(context)
    return await report_form(context)


OPEN_CONTACT_FORM = ToolSpec(
    description=(
        "Open the new-contact form the way a user would, through the Contacts menu, saying each "
        "step as it happens. Use it when the user wants to start a contact or to be shown how, "
        "before any details are given. update_contact opens the form by itself when details come first."
    ),
    input_model=NoInput,
    handler=open_contact_form,
)
