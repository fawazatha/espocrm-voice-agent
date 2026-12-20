from collections.abc import Callable

from playwright.async_api import CDPSession
from playwright.async_api import Error as PlaywrightError

from backend.espocrm.session import EspoSession
from backend.server.constants import CRM_WINDOW_HEIGHT
from backend.server.constants import CRM_WINDOW_WIDTH
from backend.server.constants import PICTURE_GAP_SECONDS
from backend.server.constants import PICTURE_QUALITY
from backend.server.constants import PICTURE_SCALE
from backend.utils.tasks import spawn

import asyncio
import base64
import logging

LOGGER = logging.getLogger(__name__)


class CrmView:
    """
    Live pictures of the CRM page, from Chrome's own screencast. Chrome
    sends one only when the page changes, so a still page costs nothing.
    """

    def __init__(self, session: EspoSession, on_picture: Callable[[bytes], None]):
        self._session = session
        self._on_picture = on_picture
        self._connection: CDPSession | None = None
        self._background: set[asyncio.Task] = set()

    async def start(self, wanted_width: int) -> None:
        width = min(wanted_width, CRM_WINDOW_WIDTH * PICTURE_SCALE)
        height = round(width * CRM_WINDOW_HEIGHT / CRM_WINDOW_WIDTH)
        page = self._session.page
        self._connection = await page.context.new_cdp_session(page)
        self._connection.on("Page.screencastFrame", self.receive)
        await self._connection.send(
            "Page.startScreencast",
            {
                "format": "jpeg",
                "quality": PICTURE_QUALITY,
                "maxWidth": width,
                "maxHeight": height,
            },
        )

    def receive(self, frame: dict) -> None:
        self._on_picture(base64.b64decode(frame["data"]))
        spawn(self._background, self.ask_for_next(frame["sessionId"]))

    async def ask_for_next(self, frame_session: int) -> None:
        await asyncio.sleep(PICTURE_GAP_SECONDS)
        try:
            await self._connection.send("Page.screencastFrameAck", {"sessionId": frame_session})

        except PlaywrightError as error:
            # The browser closed at the end of the call
            LOGGER.debug("[View] picture not acknowledged: %s", error)

    def stop(self) -> None:
        for task in list(self._background):
            task.cancel()
