import array

SAMPLE_RATE = 16000
# What the voice is made and played at
PLAYBACK_RATE = 24000
BYTES_PER_SAMPLE = 2
CHUNK_MS = 20
CHUNK_BYTES = SAMPLE_RATE * CHUNK_MS // 1000 * BYTES_PER_SAMPLE


def chunk_peak(chunk: bytes) -> int:
    samples = array.array("h", chunk)
    if not samples:
        return 0

    return max(
        abs(sample)
        for sample in samples
    )
