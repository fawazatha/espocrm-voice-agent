from backend.agent.tools.context import NoInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.form_report import FormReport
from backend.agent.tools.form_report import report_form


async def read_contact_form(context: ToolContext, _: NoInput) -> FormReport:
    return await report_form(context)


READ_CONTACT_FORM = ToolSpec(
    description="Read what the form shows right now.",
    input_model=NoInput,
    handler=read_contact_form,
)
