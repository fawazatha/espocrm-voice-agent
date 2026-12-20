from backend.voice.voice_loop import VoiceLoop

import logging
import math

LOGGER = logging.getLogger(__name__)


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
    talker_seconds = [
        turn.talker_seconds
        for turn in turns
    ]
    saved = voice.crm_worker.context.state.saved_records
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

    if talker_seconds:
        LOGGER.info(
            "    talker: p50 %.2f | max %.2f s",
            percentile(talker_seconds, 0.5),
            max(talker_seconds),
        )

    if voice.crm_runs:
        LOGGER.info(
            "    browser work: %d runs, p50 %.1f | max %.1f s",
            len(voice.crm_runs),
            percentile([run.seconds for run in voice.crm_runs], 0.5),
            max(run.seconds for run in voice.crm_runs),
        )
