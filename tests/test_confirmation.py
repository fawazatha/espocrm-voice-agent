from types import SimpleNamespace

from backend.agent.crm_worker import CrmWorker
from backend.agent.state import AgentState
from backend.agent.state import Confirmation
from backend.agent.tools.context import ToolContext
from backend.agent.tools.save_contact import save_blocked_because

import pytest

pytestmark = pytest.mark.asyncio


class TalkingAgent(CrmWorker):
    """
    Answers every turn with words only, in place of the paid model
    """

    async def ask_model(self, messages: list[dict], max_tokens: int = 0):
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text="Okay, I'm waiting.")],
            usage=SimpleNamespace(
                input_tokens=0,
                output_tokens=0,
                cache_read_input_tokens=0,
                cache_creation_input_tokens=0,
            ),
        )


def agent_after_read_back() -> TalkingAgent:
    """
    The details were just read back in turn 1, with the form open
    """
    state = AgentState(form_open=True, user_turn=1)
    state.draft.values["last_name"] = "Ramaswamy"
    state.confirmation = Confirmation(
        draft=state.draft.model_copy(deep=True),
        user_turn=1,
    )
    session = SimpleNamespace(page=SimpleNamespace(url="https://demo.us.espocrm.com/#Contact/create"))
    return TalkingAgent(None, ToolContext(session=session, state=state))


async def test_a_yes_to_the_read_back_may_save():
    agent = agent_after_read_back()
    agent.context.state.user_turn += 1
    assert save_blocked_because(agent.context) is None


async def test_save_asks_again_after_the_caller_said_wait():
    agent = agent_after_read_back()
    await agent.run_turn("Wait, hold on.")
    agent.context.state.user_turn += 1
    assert "request_confirmation" in save_blocked_because(agent.context)


async def test_a_stopped_yes_followed_by_another_yes_may_save():
    agent = agent_after_read_back()
    # The first yes was stopped partway, so it only counted the turn
    agent.context.state.user_turn += 1
    agent.context.state.user_turn += 1
    assert save_blocked_because(agent.context) is None


async def test_a_read_back_made_in_this_turn_is_kept():
    agent = agent_after_read_back()
    agent.context.state.confirmation.user_turn = 2
    await agent.run_turn("Please save it.")
    assert agent.context.state.confirmation is not None
