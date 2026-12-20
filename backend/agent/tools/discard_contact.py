from backend.agent.tools.context import NoInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.form_report import FormReport
from backend.espocrm.contact_form import discard_open_form


async def discard_contact(context: ToolContext, _: NoInput) -> FormReport:
    await discard_open_form(context.session)
    context.state.start_next_contact()
    return FormReport(
        form_open=False,
        shown_on_form={},
    )


DISCARD_CONTACT = ToolSpec(
    description="Throw away the unsaved contact, when the user wants to stop or start over.",
    input_model=NoInput,
    handler=discard_contact,
)
