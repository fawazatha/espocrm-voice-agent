from playwright.async_api import Error as PlaywrightError
from pydantic import BaseModel
from pydantic import ValidationError

from backend.agent.tools.context import form_is_open
from backend.agent.tools.context import ToolContext
from backend.agent.tools.context import ToolSpec
from backend.agent.tools.decide_duplicate import DECIDE_DUPLICATE
from backend.agent.tools.discard_contact import DISCARD_CONTACT
from backend.agent.tools.go_to_page import GO_TO_PAGE
from backend.agent.tools.link_account import LINK_ACCOUNT
from backend.agent.tools.open_contact_form import OPEN_CONTACT_FORM
from backend.agent.tools.read_contact_form import READ_CONTACT_FORM
from backend.agent.tools.reopen_saved_contact import REOPEN_SAVED_CONTACT
from backend.agent.tools.request_confirmation import REQUEST_CONFIRMATION
from backend.agent.tools.save_contact import SAVE_CONTACT
from backend.agent.tools.update_contact import UPDATE_CONTACT
from backend.espocrm.contact_form import StaleFormError
from backend.espocrm.session import StoppedByCaller

import json
import logging
import time

LOGGER = logging.getLogger(__name__)

TOOLS: dict[str, ToolSpec] = {
    "open_contact_form": OPEN_CONTACT_FORM,
    "update_contact": UPDATE_CONTACT,
    "link_account": LINK_ACCOUNT,
    "read_contact_form": READ_CONTACT_FORM,
    "request_confirmation": REQUEST_CONFIRMATION,
    "save_contact": SAVE_CONTACT,
    "decide_duplicate": DECIDE_DUPLICATE,
    "discard_contact": DISCARD_CONTACT,
    "reopen_saved_contact": REOPEN_SAVED_CONTACT,
    "go_to_page": GO_TO_PAGE,
}


class StoppedReport(BaseModel):
    """
    What a tool returns when the caller asked for something new before it
    was finished
    """
    stopped_because: str
    form_open: bool
    details_kept: dict[str, str]


class ToolRun(BaseModel):
    name: str
    arguments: dict
    result: str
    is_error: bool
    stopped: bool = False
    seconds: float


def tool_definitions() -> list[dict]:
    """
    Each schema comes from the tool's Pydantic input model, so the prompt
    never has to describe argument or result formats
    """
    return [
        {
            "name": name,
            "description": spec.description,
            "input_schema": spec.input_model.model_json_schema(),
            "strict": True,
        }
        for name, spec in TOOLS.items()
    ]


def result_text(result: BaseModel, said: list[str]) -> str:
    """
    Steps said aloud while the tool ran are added to its result, so the
    agent's reply follows on from them instead of saying them again
    """
    if not said:
        return result.model_dump_json()

    data = json.loads(result.model_dump_json())
    data["already_said_to_caller"] = said
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


async def run_tool(context: ToolContext, name: str, arguments: dict) -> ToolRun:
    """
    The boundary between the model and the browser. A failure here goes back
    to the model as an error it can explain or retry, never as a crash.
    """
    started = time.perf_counter()
    spec = TOOLS[name]
    
    # Only lines said during this tool belong in its result
    context.session.take_said()
    is_error = False
    stopped = False
    try:
        context.session.stop_if_redirected()
        parsed = spec.input_model.model_validate(arguments)
        result = await spec.handler(context, parsed)
        text = result_text(result, context.session.take_said())

    except StoppedByCaller:
        # An open form may have been left half filled, and the next step on
        # it types in the rest
        context.state.form_behind = form_is_open(context)
        stopped = True
        report = StoppedReport(
            stopped_because="The caller started saying something new, so this was not finished.",
            form_open=context.state.form_behind,
            details_kept=context.state.draft.filled(),
        )
        text = result_text(report, context.session.take_said())

    except ValidationError as error:
        text = f"Invalid arguments: {error}"
        is_error = True

    except (PlaywrightError, StaleFormError) as error:
        # The page is in an unknown state, so the next step opens a fresh
        # form and types the draft back in
        context.state.form_open = False
        text = f"The browser step failed: {str(error).splitlines()[0]}"
        is_error = True

    seconds = time.perf_counter() - started
    if is_error:
        LOGGER.warning("[Tools] %s failed in %.2fs: %s", name, seconds, text)

    else:
        LOGGER.info("[Tools] %s %s -> %s (%.2fs)", name, arguments, text, seconds)

    return ToolRun(
        name=name,
        arguments=arguments,
        result=text,
        is_error=is_error,
        stopped=stopped,
        seconds=seconds,
    )
