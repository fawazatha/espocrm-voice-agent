from typing import Literal

from pydantic import BaseModel
from pydantic import Field

from backend.agent.tools.context import StrictInput
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.espocrm.contact_form import open_menu_page

MenuPage = Literal[
    "Home",
    "Accounts",
    "Contacts",
    "Leads",
    "Opportunities",
    "Emails",
    "Calendar",
    "Meetings",
    "Calls",
    "Tasks",
    "Cases",
    "Knowledge Base",
    "Documents",
]


class PageInput(StrictInput):
    page: MenuPage = Field(description="The page from the CRM's main menu.")


class PageReport(BaseModel):
    page: str
    url: str
    unsaved_details_kept: dict[str, str] = Field(
        description="Details given for the unsaved contact. They are typed back in when its form is opened again."
    )


async def go_to_page(context: ToolContext, choice: PageInput) -> PageReport:
    state = context.state
    url = await open_menu_page(context.session, choice.page)
    # Leaving cancels the form on screen, but the draft is kept, so going
    # back to the contact types it all in again. Anything confirmed before
    # is asked again, since the caller has been elsewhere.
    state.form_open = False
    state.confirmation = None
    state.pending_duplicate = None
    return PageReport(
        page=choice.page,
        url=url,
        unsaved_details_kept=state.draft.filled(),
    )


GO_TO_PAGE = ToolSpec(
    description=(
        "Go to a page from the CRM's main menu, such as back to Home, or to Accounts to look at them. "
        "Only to show a page: contacts are still the only thing you create or change. Leaving an "
        "unsaved contact keeps its details, and they are typed back in when its form opens again."
    ),
    input_model=PageInput,
    handler=go_to_page,
)
