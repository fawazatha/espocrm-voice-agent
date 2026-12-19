from datetime import datetime
from typing import Annotated

from typer import Option
from typer import Typer

from src.agent.backend import BackendAgent
from src.agent.backend import make_client as make_agent_client
from src.agent.frontend import FrontAgent
from src.agent.state import AgentState
from src.agent.tools.context import ToolContext
from src.config.constants import LOGS_DIR
from src.config.env import ELEVENLABS_VOICE_ID
from src.elevenlabs.api import make_async_client
from src.elevenlabs.api import make_client
from src.espocrm.contact_form import GUIDE_LINES
from src.espocrm.session import EspoSession
from src.router.speculative_router import SpeculativeRouter
from src.router.turn_router import make_classifier
from src.utils.log_setup import setup_logging
from src.utils.log_setup import stage
from src.voice.constants import SPEECH_FAILED_LINE
from src.voice.listen import listen
from src.voice.listen import warm_up_router
from src.voice.live_turns import LiveTurnTracker
from src.voice.live_turns import OPENING_LINE
from src.voice.mic_source import MicSource
from src.voice.phrases import load_phrase_audio
from src.voice.progress_lines import FILLER_PHRASES
from src.voice.speaker import Speaker
from src.voice.voice_loop import VoiceLoop

import asyncio
import logging
import math

LOGGER = logging.getLogger("cli")

PLAYBACK_RATE = 24000

app = Typer(add_completion=False)


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = math.ceil(fraction * len(ordered)) - 1
    return ordered[max(0, position)]


def log_summary(voice: VoiceLoop) -> None:
    turns = voice.turns
    first_words = [
        turn.ms_after_quiet(turn.speech_at)
        for turn in turns
        if turn.speech_at is not None
    ]
    front_seconds = [
        turn.front_seconds
        for turn in turns
    ]
    saved = voice.backend.context.state.saved_records
    LOGGER.info(
        "RUN SUMMARY\n    turns %d | handed to the browser %d | cut off %d | saved %s",
        len(turns),
        sum(turn.needs_browser for turn in turns),
        sum(not turn.heard for turn in turns),
        ", ".join(
            f"{record.values['name']} {record.url}"
            for record in saved
        ) or "nothing",
    )
    if first_words:
        LOGGER.info(
            "    first words after you went quiet: p50 %.0f | max %.0f ms",
            percentile(first_words, 0.5),
            max(first_words),
        )

    if front_seconds:
        LOGGER.info(
            "    front model: p50 %.2f | max %.2f s",
            percentile(front_seconds, 0.5),
            max(front_seconds),
        )

    if voice.backend_runs:
        LOGGER.info(
            "    browser work: %d runs, p50 %.1f | max %.1f s",
            len(voice.backend_runs),
            percentile([run.seconds for run in voice.backend_runs], 0.5),
            max(run.seconds for run in voice.backend_runs),
        )


async def run_call(eager_threshold: float, headed: bool) -> None:
    log_file = LOGS_DIR / f"voice-{datetime.now():%Y%m%d-%H%M%S}.log"
    setup_logging(log_file=log_file)
    classifier = make_classifier()
    session = EspoSession(headless=not headed)
    agent_client = make_agent_client()
    tts_client = make_async_client()

    with stage(1, 4, "CACHE PHRASES", LOGGER):
        eleven = make_client()
        phrases = load_phrase_audio(
            eleven,
            ELEVENLABS_VOICE_ID,
            PLAYBACK_RATE,
            [*FILLER_PHRASES, *GUIDE_LINES, OPENING_LINE, SPEECH_FAILED_LINE],
        )
        eleven.close()

    with stage(2, 4, "BROWSER", LOGGER):
        await session.start()

    mic = MicSource(record_path=log_file.with_suffix(".wav"))
    speaker = Speaker(PLAYBACK_RATE)
    tracker = LiveTurnTracker(
        router=SpeculativeRouter(classifier=classifier),
        mic=mic,
        speaker=speaker,
    )
    voice = VoiceLoop(
        tracker=tracker,
        speaker=speaker,
        phrases=phrases,
        tts_client=tts_client,
        voice_id=ELEVENLABS_VOICE_ID,
        sample_rate=PLAYBACK_RATE,
    )
    agent = BackendAgent(
        agent_client,
        ToolContext(session=session, state=AgentState()),
        on_tool_change=voice.on_tool_change,
    )

    with stage(3, 4, "WARM UP", LOGGER):
        await warm_up_router(classifier)
        seconds = await agent.warm_up()
        LOGGER.info("[Warm up] Jev and Claude connections open (Claude %.2fs)", seconds)

    with stage(4, 4, "TALK", LOGGER):
        LOGGER.info("[Talk] speak to the agent. Ctrl+C ends the call.")
        voice.start(FrontAgent(agent_client), agent)
        await listen(tracker, mic, eager_threshold)
        voice.stop()

    await speaker.stop()
    log_summary(voice)
    await classifier.client.close()
    await agent_client.close()
    await tts_client.aclose()
    await session.close()
    LOGGER.info("[Talk] full log: %s", log_file)


@app.command()
def main(
    eager_threshold: Annotated[
        float,
        Option(
            help="Flux's early end-of-turn threshold. Lower fires sooner but is withdrawn more often.",
            min=0.3,
            max=0.9,
        ),
    ] = 0.3,
    headed: Annotated[bool, Option(help="Show the browser window. --no-headed runs it hidden.")] = True,
) -> None:
    """
    Talk to the contact agent through the microphone while it works the EspoCRM demo.
    """
    asyncio.run(run_call(eager_threshold, headed))


if __name__ == "__main__":
    app()
