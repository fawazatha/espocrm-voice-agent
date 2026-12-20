from backend.espocrm.session import EspoSession
from backend.server.constants import CRM_WINDOW_HEIGHT
from backend.server.constants import CRM_WINDOW_WIDTH
from backend.server.constants import PICTURE_SCALE

import asyncio
import logging

LOGGER = logging.getLogger(__name__)


class ReadyBrowser:
    """
    Logging into the demo takes about 12 seconds, so one browser is always
    logged in ahead of the next visitor
    """

    def __init__(self):
        self._next: asyncio.Task[EspoSession] | None = None

    def prepare(self) -> None:
        if self._next is None:
            self._next = asyncio.create_task(open_session())

    async def take(self) -> EspoSession:
        """
        Tries once more when the browser prepared earlier did not work, since
        that may have been long ago
        """
        self.prepare()
        prepared, self._next = self._next, None
        try:
            session = await prepared

        except Exception as error:
            LOGGER.warning("[Browser] the prepared browser failed, opening another: %r", error)
            return await open_session()

        # The demo may have logged it out while it waited
        await session.ensure_logged_in()
        return session

    async def close(self) -> None:
        if self._next is None:
            return

        prepared, self._next = self._next, None
        if prepared.done() and prepared.exception() is None:
            await prepared.result().close()

        prepared.cancel()


async def open_session() -> EspoSession:
    session = EspoSession(
        headless=True,
        window_width=CRM_WINDOW_WIDTH,
        window_height=CRM_WINDOW_HEIGHT,
        picture_scale=PICTURE_SCALE,
    )
    try:
        await session.start()

    except BaseException:
        # A browser that never logged in would otherwise keep running
        await session.close()
        raise

    LOGGER.info("[Browser] one browser is logged in and ready")
    return session
