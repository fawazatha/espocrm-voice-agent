from dataclasses import dataclass

from anthropic import AsyncAnthropic
from httpx import AsyncClient

from backend.agent.crm_worker import CrmWorker
from backend.agent.crm_worker import make_client as make_agent_client
from backend.agent.state import AgentState
from backend.agent.talker import Talker
from backend.agent.tools.context import ToolContext
from backend.config.env import ELEVENLABS_VOICE_ID
from backend.espocrm.contact_form import GUIDE_LINES
from backend.espocrm.session import EspoSession
from backend.voice.audio import PLAYBACK_RATE
from backend.voice.constants import SPEECH_FAILED_LINE
from backend.voice.hearing.live_turns import LiveTurnTracker
from backend.voice.hearing.mic_source import AudioSource
from backend.voice.speaking.elevenlabs import make_async_client
from backend.voice.speaking.elevenlabs import make_client
from backend.voice.speaking.phrases import load_phrase_audio
from backend.voice.speaking.phrases import OPENING_LINE
from backend.voice.speaking.progress_lines import FILLER_PHRASES
from backend.voice.speaking.speaker import Speaker
from backend.voice.voice_loop import VoiceLoop

import logging

LOGGER = logging.getLogger(__name__)


def load_call_phrases() -> dict[str, bytes]:
    """
    The fixed lines, made once and kept on disk, so they play at once
    """
    eleven = make_client()
    try:
        return load_phrase_audio(
            eleven,
            ELEVENLABS_VOICE_ID,
            PLAYBACK_RATE,
            [
                *FILLER_PHRASES,
                *GUIDE_LINES,
                OPENING_LINE,
                SPEECH_FAILED_LINE,
            ],
        )

    finally:
        eleven.close()


@dataclass
class Call:
    """
    Everything one call needs, wired together. The terminal and the web
    page differ only in the microphone and the speaker they hand in.
    """
    session: EspoSession
    tracker: LiveTurnTracker
    voice: VoiceLoop
    talker: Talker
    crm_worker: CrmWorker
    agent_client: AsyncAnthropic
    tts_client: AsyncClient

    async def warm_up(self) -> None:
        seconds = await self.crm_worker.warm_up()
        LOGGER.info("[Warm up] Claude connection open (%.2fs)", seconds)

    def start(self) -> None:
        self.voice.start(self.talker, self.crm_worker)

    async def close(self) -> None:
        self.voice.stop()
        await self.voice.speaker.stop()
        await self.agent_client.close()
        await self.tts_client.aclose()
        await self.session.close()


def build_call(
    session: EspoSession,
    mic: AudioSource,
    speaker: Speaker,
    phrases: dict[str, bytes],
) -> Call:
    agent_client = make_agent_client()
    tts_client = make_async_client()
    tracker = LiveTurnTracker(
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
    crm_worker = CrmWorker(
        agent_client,
        ToolContext(session=session, state=AgentState()),
        on_tool_change=voice.on_tool_change,
    )
    return Call(
        session=session,
        tracker=tracker,
        voice=voice,
        talker=Talker(agent_client),
        crm_worker=crm_worker,
        agent_client=agent_client,
        tts_client=tts_client,
    )
