from collections.abc import Callable
from pathlib import Path

from anthropic import APIError
from anthropic import AsyncAnthropic
from pydantic import BaseModel
from pydantic import Field

from backend.agent.plain_words import plain_words
from backend.agent.tools.context import ToolContext
from backend.agent.tools.registry import run_tool
from backend.agent.tools.registry import tool_definitions
from backend.agent.tools.registry import ToolRun
from backend.config.constants import CRM_WORKER_MODEL
from backend.config.constants import OPENROUTER_BASE_URL
from backend.config.env import OPENROUTER_API_KEY

import logging
import time

LOGGER = logging.getLogger(__name__)

SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "crm_worker.md").read_text()

MAX_MODEL_CALLS_PER_TURN = 8
MAX_TOKENS = 2048
REQUEST_TIMEOUT_SECONDS = 30.0
MAX_RETRIES = 1
# The warm-up only opens the connection and the prompt cache, so its reply can be a word
WARM_UP_MAX_TOKENS = 16

# Brief thinking before it acts. Without it Haiku once split a last name in
# two. Sonnet 5.5 used {"type": "between_tools"} at medium effort, which
# Haiku does not accept. OpenRouter passes these fields through unchanged.
REQUEST_EXTRAS = {
    "thinking": {"type": "adaptive"},
    "output_config": {"effort": "low"},
}

LOST_CONNECTION_REPLY = "Sorry, I lost my connection for a moment. Could you say that again?"
TOO_MANY_STEPS_REPLY = "Sorry, that is taking me too long. Could you tell me again what you need?"
REFUSAL_REPLY = "Sorry, I can't help with that one."


class TurnResult(BaseModel):
    reply: str
    tool_runs: list[ToolRun] = Field(default_factory=list)
    model_seconds: list[float] = Field(default_factory=list)
    seconds: float = 0.0
    # The caller asked for something new, so there is no reply. What was and
    # was not done reaches the model together with the new words.
    stopped: bool = False


def make_client() -> AsyncAnthropic:
    return AsyncAnthropic(
        base_url=OPENROUTER_BASE_URL,
        auth_token=OPENROUTER_API_KEY,
        api_key=None,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )


def spoken_text(content: list) -> str:
    return " ".join(
        block.text.strip()
        for block in content
        if block.type == "text" and block.text.strip()
    )


class CrmWorker:
    """
    Runs one user turn at a time through Claude and the browser tools.
    Only the text of the turn's last answer reaches the user. Text written
    before a tool call ran is the model's plan, and saying it aloud would
    report results that do not exist yet.
    """
    def __init__(
        self,
        client: AsyncAnthropic,
        context: ToolContext,
        on_tool_change: Callable[[str | None], None] | None = None,
    ):
        self._client = client
        self.context = context
        self.messages: list[dict] = []
        self._tools = tool_definitions()
        # Told each tool's name as it starts, and None once it ends, so the
        # voice only ever names a step that is running
        self._on_tool_change = on_tool_change

    async def ask_model(self, messages: list[dict], max_tokens: int = MAX_TOKENS):
        return await self._client.messages.create(
            model=CRM_WORKER_MODEL,
            max_tokens=max_tokens,
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            tools=self._tools,
            messages=messages,
            extra_body=REQUEST_EXTRAS,
        )

    async def warm_up(self) -> float:
        """
        The first call pays for the connection and for writing the prompt
        cache, so it is made before the user speaks. Kept out of the history.
        """
        started = time.perf_counter()
        await self.ask_model(
            [{"role": "user", "content": "Connection check. Reply with one word."}],
            max_tokens=WARM_UP_MAX_TOKENS,
        )
        return time.perf_counter() - started

    def add_user_text(self, user_text: str) -> None:
        """
        A turn that was stopped ends on its tool results, and the caller's
        new words join them in the same message
        """
        last = self.messages[-1] if self.messages else None
        if last is not None and last["role"] == "user" and isinstance(last["content"], list):
            last["content"].append({"type": "text", "text": user_text})
            return

        self.messages.append({"role": "user", "content": user_text})

    def let_old_confirmation_lapse(self) -> None:
        """
        A read-back is approved by the caller's answer to it, not by
        something said later. A caller who answered "yes", then "wait", and
        asks to save after that is asked again. A turn that was stopped does
        not count as the answer, so "yes, yes please" still saves.
        """
        state = self.context.state
        if state.read_back_answered():
            state.confirmation = None
            LOGGER.info("[Agent] the last read-back was not followed by a save, so it no longer counts")

    async def run_turn(self, user_text: str) -> TurnResult:
        started = time.perf_counter()
        self.context.state.user_turn += 1
        self.add_user_text(user_text)
        result = TurnResult(reply="")

        for _ in range(MAX_MODEL_CALLS_PER_TURN):
            call_started = time.perf_counter()
            try:
                response = await self.ask_model(self.messages)

            except APIError as error:
                LOGGER.warning("[Agent] model call failed: %s", error)
                result.reply = LOST_CONNECTION_REPLY
                break

            result.model_seconds.append(time.perf_counter() - call_started)
            usage = response.usage
            # Cached input costs a twentieth of fresh input, so a miss here is the first place to look for cost
            LOGGER.info(
                "[Agent] tokens: %d fresh in, %d cached in, %d cache written, %d out",
                usage.input_tokens,
                usage.cache_read_input_tokens or 0,
                usage.cache_creation_input_tokens or 0,
                usage.output_tokens,
            )
            # Sent back unchanged, thinking blocks included, as the API requires
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "refusal":
                LOGGER.warning("[Agent] model refused the turn")
                result.reply = REFUSAL_REPLY
                break

            if response.stop_reason != "tool_use":
                result.reply = plain_words(spoken_text(response.content))
                break

            planned = spoken_text(response.content)
            if planned:
                LOGGER.debug("[Agent] not spoken, written before tools ran: %s", planned)

            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue

                # One browser page, so tools run one after another in order
                if self._on_tool_change is not None:
                    self._on_tool_change(block.name)

                tool_run = await run_tool(self.context, block.name, block.input)
                if self._on_tool_change is not None:
                    self._on_tool_change(None)

                result.tool_runs.append(tool_run)
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": tool_run.result,
                        "is_error": tool_run.is_error,
                    }
                )

            self.messages.append({"role": "user", "content": tool_results})
            if self.context.session.redirected():
                # A reply to the old words would be thrown away, so it is not asked for
                LOGGER.info("[Agent] stopped for the caller's new words")
                result.stopped = True
                break

        else:
            LOGGER.warning("[Agent] turn hit %d model calls", MAX_MODEL_CALLS_PER_TURN)
            result.reply = TOO_MANY_STEPS_REPLY

        if not result.stopped:
            self.let_old_confirmation_lapse()

        result.seconds = time.perf_counter() - started
        LOGGER.info(
            "[Agent] turn %d: %d model calls (%s), %d tools, %.2fs",
            self.context.state.user_turn,
            len(result.model_seconds),
            ", ".join(
                f"{seconds:.2f}s"
                for seconds in result.model_seconds
            ),
            len(result.tool_runs),
            result.seconds,
        )
        if result.reply:
            LOGGER.info("[Agent] reply: %s", result.reply)

        return result
