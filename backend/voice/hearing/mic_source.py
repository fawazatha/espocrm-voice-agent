from pipecat.frames.frames import CancelFrame
from pipecat.frames.frames import EndFrame
from pipecat.frames.frames import Frame
from pipecat.frames.frames import InputAudioRawFrame
from pipecat.frames.frames import StartFrame
from pipecat.processors.frame_processor import FrameDirection
from pipecat.processors.frame_processor import FrameProcessor

from backend.voice.audio import CHUNK_BYTES
from backend.voice.audio import chunk_peak
from backend.voice.audio import SAMPLE_RATE

from pathlib import Path

import asyncio
import logging
import time
import wave

LOGGER = logging.getLogger(__name__)

# On recorded calls the room alone stays under 500, and a word said quietly
# peaks near 1100
SPEECH_PEAK = 600

RECORD_COMMAND = [
    "pw-record",
    "--raw",
    "--rate",
    str(SAMPLE_RATE),
    "--channels",
    "1",
    "--format",
    "s16",
    "-",
]


class AudioSource(FrameProcessor):
    """
    Where the caller's voice enters the call. The terminal reads this
    machine's microphone, and the web page sends the visitor's.
    """

    def __init__(self):
        super().__init__()
        # Kept so latencies can be measured from the last loud moment,
        # the closest thing a live mic has to "speech ended"
        self.last_speech_at: float | None = None

    async def hear(self, chunk: bytes) -> None:
        if chunk_peak(chunk) >= SPEECH_PEAK:
            self.last_speech_at = time.perf_counter()

        await self.push_frame(
            InputAudioRawFrame(
                audio=chunk,
                sample_rate=SAMPLE_RATE,
                num_channels=1,
            )
        )


class MicSource(AudioSource):
    """
    PortAudio is not installed on this machine, so the microphone is read
    through PipeWire's recorder as raw 16 kHz mono PCM on its stdout
    """

    def __init__(self, record_path: Path | None = None):
        """
        With a record_path, everything the mic hears is also kept as a WAV
        file, so a call where speech was misheard can be replayed through
        the recognizer with different settings
        """
        super().__init__()
        self._process = None
        self._task = None
        self._record_path = record_path
        self._recording: wave.Wave_write | None = None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, (EndFrame, CancelFrame)):
            await self._stop()

        await self.push_frame(frame, direction)
        if isinstance(frame, StartFrame) and self._task is None:
            self._process = await asyncio.create_subprocess_exec(
                *RECORD_COMMAND,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            if self._record_path is not None:
                self._recording = wave.open(str(self._record_path), "wb")
                self._recording.setnchannels(1)
                self._recording.setsampwidth(2)
                self._recording.setframerate(SAMPLE_RATE)

            self._task = self.create_task(self._read(), "mic_reader")
            LOGGER.info("[Mic] listening, speak now (Ctrl+C to stop)")

    async def _read(self):
        while True:
            try:
                chunk = await self._process.stdout.readexactly(CHUNK_BYTES)

            except asyncio.IncompleteReadError:
                LOGGER.warning("[Mic] recorder stopped")
                return

            if self._recording is not None:
                self._recording.writeframes(chunk)

            await self.hear(chunk)

    async def _stop(self):
        if self._process is not None and self._process.returncode is None:
            self._process.terminate()
            await self._process.wait()

        if self._task is not None:
            await self.cancel_task(self._task)
            self._task = None

        if self._recording is not None:
            self._recording.close()
            self._recording = None
            LOGGER.info("[Mic] call audio kept in %s", self._record_path)

    async def cleanup(self):
        await self._stop()
        await super().cleanup()
