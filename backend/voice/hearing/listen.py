from pipecat.frames.frames import EndFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams
from pipecat.pipeline.worker import PipelineWorker
from pipecat.workers.runner import WorkerRunner

from backend.voice.audio import SAMPLE_RATE
from backend.voice.constants import TURN_EVENTS
from backend.voice.hearing.flux_stt import make_stt
from backend.voice.hearing.live_turns import LiveTurnTracker
from backend.voice.hearing.mic_source import AudioSource


class Listener:
    """
    Turns the caller's voice into turns for the tracker, until the call ends
    """

    def __init__(
        self,
        tracker: LiveTurnTracker,
        mic: AudioSource,
        eager_threshold: float,
    ):
        stt = make_stt(eager_threshold)
        for event in TURN_EVENTS:
            stt.add_event_handler(event, getattr(tracker, event))

        self._worker = PipelineWorker(
            Pipeline([mic, stt]),
            params=PipelineParams(audio_in_sample_rate=SAMPLE_RATE),
            idle_timeout_secs=None,
        )

    async def run(self, handle_sigint: bool) -> None:
        """
        In the terminal, Ctrl+C ends the pipeline cleanly, which stops the
        recorder too. The web server handles Ctrl+C itself.
        """
        runner = WorkerRunner(handle_sigint=handle_sigint)
        await runner.add_workers(self._worker)
        await runner.run()

    async def end(self) -> None:
        await self._worker.queue_frame(EndFrame())
