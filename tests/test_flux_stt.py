from backend.voice.hearing.flux_stt import make_stt

import pytest

pytestmark = pytest.mark.asyncio


async def test_deepgram_is_told_not_to_keep_the_audio():
    """
    Deepgram keeps audio by default, and once did for every call made here
    """
    service = make_stt(eager_threshold=0.3)
    assert service._mip_opt_out is True
