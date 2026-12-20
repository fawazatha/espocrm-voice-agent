from collections.abc import Awaitable
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel
from pydantic import ConfigDict

from backend.agent.state import AgentState
from backend.espocrm.session import EspoSession

CREATE_ROUTE_MARK = "#Contact/create"
EDIT_ROUTE_MARK = "#Contact/edit/{record_id}"


@dataclass
class ToolContext:
    session: EspoSession
    state: AgentState


class StrictInput(BaseModel):
    # additionalProperties false, which strict tool schemas require
    model_config = ConfigDict(extra="forbid")


class NoInput(StrictInput):
    pass


@dataclass
class ToolSpec:
    description: str
    input_model: type[StrictInput]
    handler: Callable[[ToolContext, StrictInput], Awaitable[BaseModel]]


def form_route_mark(state: AgentState) -> str:
    if state.editing_record is not None:
        return EDIT_ROUTE_MARK.format(record_id=state.editing_record.record_id)

    return CREATE_ROUTE_MARK


def form_is_open(context: ToolContext) -> bool:
    return context.state.form_open and form_route_mark(context.state) in context.session.page.url
