from datetime import datetime
from typing import Annotated

from typer import Option
from typer import Typer

from backend.config.constants import LOGS_DIR
from backend.espocrm.session import EspoSession
from backend.utils.log_setup import setup_logging
from backend.utils.log_setup import stage
from backend.voice.audio import PLAYBACK_RATE
from backend.voice.call import build_call
from backend.voice.call import load_call_phrases
from backend.voice.call_summary import log_summary
from backend.voice.hearing.listen import Listener
from backend.voice.hearing.mic_source import MicSource
from backend.voice.speaking.speaker import Speaker

import asyncio
import logging

LOGGER = logging.getLogger("cli")

app = Typer(add_completion=False)


async def run_call(eager_threshold: float, headed: bool) -> None:
    log_file = LOGS_DIR / f"voice-{datetime.now():%Y%m%d-%H%M%S}.log"
    setup_logging(log_file=log_file)
    session = EspoSession(headless=not headed)
    mic = MicSource(record_path=log_file.with_suffix(".wav"))

    with stage(1, 4, "CACHE PHRASES", LOGGER):
        phrases = load_call_phrases()

    with stage(2, 4, "BROWSER", LOGGER):
        await session.start()

    call = build_call(
        session=session,
        mic=mic,
        speaker=Speaker(PLAYBACK_RATE),
        phrases=phrases,
    )

    with stage(3, 4, "WARM UP", LOGGER):
        await call.warm_up()

    with stage(4, 4, "TALK", LOGGER):
        LOGGER.info("[Talk] speak to the agent. Ctrl+C ends the call.")
        call.start()
        await Listener(call.tracker, mic, eager_threshold).run(handle_sigint=True)

    log_summary(call.voice)
    await call.close()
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
