from contextlib import contextmanager
from pathlib import Path
from loguru import logger as loguru_logger

import logging
import sys
import time

NOISY_LOGGERS = [
    "httpx",
    "httpcore",
    "urllib3",
    "websockets",
    "hpack",
    "anthropic",
]


LOG_FORMAT = "%(asctime)s %(levelname)-5s %(message)s"


def setup_logging(level: int = logging.INFO, log_file: Path | None = None) -> None:
    """
    Pipecat logs through loguru at DEBUG by default, which buries the stage
    lines, so it is turned down to warnings here. A log file, when given,
    keeps the DEBUG lines the screen leaves out, for looking into a run later.
    """
    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        root = logging.getLogger()
        for handler in root.handlers:
            handler.setLevel(level)

        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d %(levelname)-5s %(name)s %(message)s", "%H:%M:%S"))
        root.addHandler(file_handler)
        root.setLevel(logging.DEBUG)
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)

    loguru_logger.remove()
    loguru_logger.add(sys.stderr, level="WARNING")


@contextmanager
def stage(number: int, total: int, name: str, logger: logging.Logger):
    logger.info("=== [%d/%d] %s ===", number, total, name)
    started = time.perf_counter()
    try:
        yield

    finally:
        logger.info("%s took %.1fs", name, time.perf_counter() - started)
