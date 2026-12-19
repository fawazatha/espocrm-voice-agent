from pipecat.classifiers.base_classifier import ClassifierError
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams
from pipecat.pipeline.worker import PipelineWorker
from pipecat.workers.runner import WorkerRunner

from src.voice.audio import SAMPLE_RATE
from src.router.turn_router import classify_turn
from src.voice.constants import TURN_EVENTS
from src.voice.flux_stt import make_stt
from src.voice.live_turns import LiveTurnTracker
from src.voice.mic_source import MicSource

import logging

LOGGER = logging.getLogger(__name__)

WARM_UP_ATTEMPTS = 2


async def warm_up_router(classifier) -> bool:
    """
    The first Jev call pays for the connection, so it is made before the
    user speaks instead of on their first turn. Jev only judges whether a
    turn sounds finished, so a failed warm-up is logged and the call goes on
    without it.
    """
    for attempt in range(1, WARM_UP_ATTEMPTS + 1):
        try:
            await classifier.client.connect()

        except ClassifierError as error:
            LOGGER.warning("[Warm up] Jev connection failed (attempt %d): %s", attempt, error)
            continue

        await classify_turn(
            classifier,
            user_text="Hello there.",
            last_bot_line=None,
        )
        return True

    LOGGER.warning("[Warm up] going on without Jev, so a pause may be taken for the end of a turn")
    return False


async def listen(tracker: LiveTurnTracker, mic: MicSource, eager_threshold: float) -> None:
    stt = make_stt(eager_threshold)
    for event in TURN_EVENTS:
        stt.add_event_handler(event, getattr(tracker, event))

    worker = PipelineWorker(
        Pipeline([mic, stt]),
        params=PipelineParams(audio_in_sample_rate=SAMPLE_RATE),
        idle_timeout_secs=None,
    )
    # Ctrl+C ends the pipeline cleanly, which stops the recorder too
    runner = WorkerRunner(handle_sigint=True)
    await runner.add_workers(worker)
    await runner.run()
