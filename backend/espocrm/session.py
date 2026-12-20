from collections.abc import Awaitable
from collections.abc import Callable

from playwright.async_api import Browser
from playwright.async_api import Locator
from playwright.async_api import Page
from playwright.async_api import Playwright
from playwright.async_api import async_playwright

from backend.espocrm.models import FormState

import asyncio
import logging

LOGGER = logging.getLogger(__name__)

BASE_URL = "https://demo.us.espocrm.com/"

ACTION_TIMEOUT_MS = 10_000

WINDOW_WIDTH = 1400
WINDOW_HEIGHT = 900

# Logging in loads the whole app (measured about 10.5 s on the demo), so it
# gets far longer than a single click or fill
LOGIN_TIMEOUT_MS = 45_000

HIGHLIGHT_CLASS = "cedric-highlight"

# Human pace, so a viewer can follow each step: the drawn cursor glides to
# the next element, the agent clicks into it and types it out. The action
# waits for the cursor, so the viewer sees where it goes before it acts.
HUMAN_CURSOR_SECONDS = 0.35
HUMAN_TYPING_DELAY_MS = 45
HUMAN_FIELD_PAUSE_SECONDS = 0.12
# The cursor rests on Save this long before the click. In a recorded call
# "wait" came half a second after the click, too late to stop it.
HUMAN_SAVE_PAUSE_SECONDS = 1.0

# Machine pace, for tests that only check the result
FAST_CURSOR_SECONDS = 0.0

# Run before every action. It puts its own style and cursor into the page if
# they are missing, so they survive reloads and re-logins. The cursor glides
# to the element, and the element gets an outline, so whoever is watching
# can follow which field the agent is about to touch.
HIGHLIGHT_SCRIPT = f"""
([element, travelMs]) => {{
    if (!document.getElementById('cedric-style')) {{
        const style = document.createElement('style');
        style.id = 'cedric-style';
        style.textContent = `
            .{HIGHLIGHT_CLASS} {{
                outline: 3px solid #1C2B9A !important;
                outline-offset: 2px !important;
            }}
            #cedric-cursor {{
                position: fixed;
                left: 0;
                top: 0;
                width: 26px;
                height: 26px;
                z-index: 2147483647;
                pointer-events: none;
                filter: drop-shadow(0 2px 3px rgba(0, 0, 0, 0.45));
            }}
        `;
        document.head.appendChild(style);
    }}
    let cursor = document.getElementById('cedric-cursor');
    if (!cursor) {{
        cursor = document.createElement('div');
        cursor.id = 'cedric-cursor';
        cursor.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26">'
            + '<path d="M4 2 L4 20 L9 15 L12.5 22 L15.5 20.5 L12 14 L19 14 Z" '
            + 'fill="#1C2B9A" stroke="#ffffff" stroke-width="1.5" stroke-linejoin="round"/></svg>';
        cursor.style.transform = `translate(${{window.innerWidth / 2}}px, ${{window.innerHeight / 2}}px)`;
        document.body.appendChild(cursor);
    }}
    element.scrollIntoViewIfNeeded?.();
    const box = element.getBoundingClientRect();
    const x = box.left + Math.min(24, box.width / 2);
    const y = box.top + box.height / 2;
    cursor.style.transition = `transform ${{travelMs}}ms ease-in-out`;
    cursor.style.transform = `translate(${{x}}px, ${{y}}px)`;
    document.querySelectorAll('.{HIGHLIGHT_CLASS}').forEach(
        (marked) => marked.classList.remove('{HIGHLIGHT_CLASS}')
    );
    element.classList.add('{HIGHLIGHT_CLASS}');
}}
"""


class StoppedByCaller(Exception):
    """
    Raised between two browser steps when the caller has asked for something
    new. Never raised halfway through one, so the page is always left in a
    state the next request can start from.
    """


class EspoSession:
    """
    One browser page logged into the EspoCRM demo. The demo logs sessions
    out on its own schedule, so every action goes through ensure_logged_in.
    """

    def __init__(
        self,
        headless: bool = True,
        slow_mo_ms: int = 0,
        human_pace: bool = True,
        window_width: int = WINDOW_WIDTH,
        window_height: int = WINDOW_HEIGHT,
        picture_scale: int = 1,
    ):
        self._headless = headless
        self._window_width = window_width
        self._window_height = window_height
        self._picture_scale = picture_scale
        # Slows every browser action so a person watching can follow it
        self._slow_mo_ms = slow_mo_ms
        self.human_pace = human_pace
        self.cursor_seconds = HUMAN_CURSOR_SECONDS if human_pace else FAST_CURSOR_SECONDS
        self.typing_delay_ms = HUMAN_TYPING_DELAY_MS
        self.field_pause_seconds = HUMAN_FIELD_PAUSE_SECONDS if human_pace else 0.0
        self.save_pause_seconds = HUMAN_SAVE_PAUSE_SECONDS if human_pace else 0.0
        # True from the click on Save until its result is known. The save can
        # no longer be stopped then, and the caller must not be told it was.
        self.save_clicked = False
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self.page: Page | None = None
        # Says a step out loud as it happens on screen, and returns whether
        # it was said. Set by the voice loop; without one, steps run silently.
        self.narrator: Callable[[str], Awaitable[bool]] | None = None
        self._said: list[str] = []
        # What the form showed when it was last read, field by field
        self.shown: FormState | None = None
        # Whether the caller has asked for something new since this work
        # began, and a wait for words that are not understood yet. Also set
        # by the voice loop; without them, the work always runs to its end.
        self.has_new_request: Callable[[], bool] | None = None
        self.wait_until_understood: Callable[[], Awaitable[bool]] | None = None

    async def start(self) -> None:
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self._headless,
            slow_mo=self._slow_mo_ms,
            # Ctrl+C reaches every process the terminal started. Left to
            # handle it, Chrome closes before close() does, and the run
            # ends with an error from the dropped connection. The browser
            # still goes away when the program exits.
            handle_sigint=False,
            # Playwright's own scale setting is ignored by Chrome's live
            # pictures, so the whole browser runs at the higher resolution
            args=[
                f"--force-device-scale-factor={self._picture_scale}",
                f"--window-size={self._window_width},{self._window_height}",
            ],
        )
        if self._picture_scale == 1:
            self.page = await self._browser.new_page(
                viewport={
                    "width": self._window_width,
                    "height": self._window_height,
                }
            )

        else:
            self.page = await self._browser.new_page(no_viewport=True)

        self.page.set_default_timeout(ACTION_TIMEOUT_MS)
        await self.ensure_logged_in()

    async def close(self) -> None:
        if self._browser is not None:
            await self._browser.close()

        if self._playwright is not None:
            await self._playwright.stop()

    async def ensure_logged_in(self) -> None:
        if self.page.url.startswith(BASE_URL) and await self.page.locator("#btn-login").count() == 0:
            return

        await self.page.goto(BASE_URL, wait_until="domcontentloaded", timeout=LOGIN_TIMEOUT_MS)
        # The page is a script-built app: either the login button or the
        # app's navbar appears once the scripts have run
        await self.page.wait_for_selector("#btn-login, #navbar", timeout=LOGIN_TIMEOUT_MS)
        if await self.page.locator("#btn-login").count() == 0:
            return

        # The demo's login form comes filled in, so clicking Login is all it takes
        await self.page.click("#btn-login")
        await self.page.wait_for_selector("#navbar", state="attached", timeout=LOGIN_TIMEOUT_MS)
        LOGGER.info("[Session] logged into the EspoCRM demo")

    async def open(self, hash_route: str) -> None:
        await self.ensure_logged_in()
        await self.page.goto(BASE_URL + hash_route)

    async def narrate(self, line: str) -> None:
        if self.narrator is None:
            return

        if await self.narrator(line):
            self._said.append(line)

    def redirected(self) -> bool:
        return self.has_new_request is not None and self.has_new_request()

    def stop_if_redirected(self) -> None:
        if self.redirected():
            raise StoppedByCaller

    async def hold_for_caller(self) -> bool:
        """
        Called before a step that changes the page for good or takes the
        caller somewhere else. Holds while they are talking, since the words
        may be "wait". Returns False if they are still not understood.
        """
        understood = True
        if self.wait_until_understood is not None:
            understood = await self.wait_until_understood()

        self.stop_if_redirected()
        return understood

    def take_said(self) -> list[str]:
        """
        The lines said aloud since the last call, so the agent's next reply
        does not repeat a step the caller has just heard
        """
        said, self._said = self._said, []
        return said

    async def highlight(self, locator: Locator) -> None:
        handle = await locator.element_handle()
        await self.page.evaluate(
            HIGHLIGHT_SCRIPT,
            [handle, int(self.cursor_seconds * 1000)],
        )
        await asyncio.sleep(self.cursor_seconds)
