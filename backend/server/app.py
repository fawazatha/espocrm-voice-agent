from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi import WebSocket
from fastapi import WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from backend.config.constants import LOGS_DIR
from backend.server.constants import WEB_DIST_DIR
from backend.server.events import EndedEvent
from backend.server.events import StartMessage
from backend.server.events import StatusEvent
from backend.server.outbox import Outbox
from backend.server.ready_browser import ReadyBrowser
from backend.server.web_call import WebCall
from backend.utils.log_setup import setup_logging
from backend.utils.log_setup import stage
from backend.utils.tasks import spawn
from backend.voice.call import load_call_phrases

import asyncio
import logging

LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(log_file=LOGS_DIR / f"server-{datetime.now():%Y%m%d-%H%M%S}.log")
    with stage(1, 2, "CACHE PHRASES", LOGGER):
        app.state.phrases = await asyncio.to_thread(load_call_phrases)

    with stage(2, 2, "BROWSER", LOGGER):
        app.state.browser = ReadyBrowser()
        app.state.browser.prepare()

    app.state.in_call = False
    yield
    await app.state.browser.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def from_our_page(socket: WebSocket) -> bool:
    """
    Browsers let any site open a connection to any server, so another page
    could otherwise start a call on ours
    """
    origin = socket.headers.get("origin", "")
    return urlsplit(origin).netloc == socket.headers.get("host")


async def hold_call(socket: WebSocket, outbox: Outbox) -> str:
    """
    Returns why the call ended
    """
    start = StartMessage.model_validate_json(await socket.receive_text())
    outbox.send(StatusEvent(status="opening"))
    try:
        session = await app.state.browser.take()

    except Exception:
        LOGGER.exception("[Web] the CRM could not be opened")
        return "crm_unavailable"

    return await WebCall(
        socket=socket,
        outbox=outbox,
        session=session,
        phrases=app.state.phrases,
    ).run(start.microphone, start.picture_width)


@app.websocket("/call")
async def call(socket: WebSocket) -> None:
    if not from_our_page(socket):
        await socket.close(code=1008)
        return

    await socket.accept()
    if app.state.in_call:
        await socket.send_text(EndedEvent(reason="busy").model_dump_json())
        await socket.close()
        return

    app.state.in_call = True
    outbox = Outbox(socket)
    tasks: set[asyncio.Task] = set()
    sending = spawn(tasks, outbox.run())
    reason = "error"
    try:
        reason = await hold_call(socket, outbox)

    except (WebSocketDisconnect, ValidationError) as error:
        LOGGER.info("[Web] the page left before the call started: %r", error)

    except Exception:
        LOGGER.exception("[Web] the call failed")

    finally:
        sending.cancel()
        app.state.in_call = False
        app.state.browser.prepare()

    LOGGER.info("[Web] call ended: %s", reason)

    try:
        outbox.send(EndedEvent(reason=reason))
        await outbox.flush()
        await socket.close()

    except (WebSocketDisconnect, RuntimeError):
        # The page was closed, so there is nobody left to tell
        LOGGER.debug("[Web] the page had already gone")


app.mount("/", StaticFiles(directory=WEB_DIST_DIR, html=True, check_dir=False))
