from pipecat.services.deepgram.flux.stt import DeepgramFluxSTTService

from backend.config.constants import FLUX_MODEL
from backend.config.env import DEEPGRAM_API_KEY
from backend.voice.constants import KEYTERMS


def make_stt(eager_threshold: float) -> DeepgramFluxSTTService:
    """
    Callers have not agreed to have their voice kept, so every connection
    opts out of Deepgram's model improvement program. Deepgram then holds
    the audio only while it transcribes it.
    """
    return DeepgramFluxSTTService(
        api_key=DEEPGRAM_API_KEY,
        mip_opt_out=True,
        enable_eager_end_of_turn=True,
        settings=DeepgramFluxSTTService.Settings(
            model=FLUX_MODEL,
            eager_eot_threshold=eager_threshold,
            keyterm=KEYTERMS,
        ),
    )
