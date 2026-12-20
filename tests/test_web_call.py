from hashlib import sha1
from pathlib import Path

from playwright.async_api import Page
from playwright.async_api import async_playwright

from backend.config.constants import PROJECT_ROOT
from backend.config.constants import SAMPLES_DIR
from backend.server.constants import WEB_DIST_DIR

import asyncio
import base64
import os
import pytest
import pytest_asyncio
import socket
import sys
import time
import urllib.request

# Whole calls through the web page in a real browser, against the real
# services. Set WEB_SCREENSHOTS to a folder to look at each screen afterwards.

SPEECH_DIR = SAMPLES_DIR / "bench"
SPEECH_VOICE = "pNInz6obpgDQGcFmaJgB"
SCREENSHOTS = os.environ.get("WEB_SCREENSHOTS")
# The public demo has taken 80 seconds to let a browser in
OPENING_LIMIT_MS = 120000

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.live,
    pytest.mark.llm,
    pytest.mark.skipif(not WEB_DIST_DIR.exists(), reason="run pnpm build in web/ first"),
]

# Stands in for the visitor's microphone, so recorded lines can be spoken
# into the page at the right moment
MADE_MICROPHONE = """
navigator.mediaDevices.getUserMedia = async () => {
    const context = new AudioContext();
    const microphone = context.createMediaStreamDestination();
    window.speak = (encoded) => new Promise((done) => {
        const bytes = Uint8Array.from(atob(encoded), (letter) => letter.charCodeAt(0));
        const pcm = new Int16Array(bytes.buffer);
        const buffer = context.createBuffer(1, pcm.length, 16000);
        buffer.getChannelData(0).set(Array.from(pcm, (sample) => sample / 32768));
        const source = context.createBufferSource();
        source.buffer = buffer;
        source.connect(microphone);
        source.onended = done;
        source.start();
    });
    return microphone.stream;
};
"""
BLOCKED_MICROPHONE = """
navigator.mediaDevices.getUserMedia = async () => {
    throw new DOMException('no', 'NotAllowedError');
};
"""


def speech_file(line: str) -> Path:
    name = sha1(f"{SPEECH_VOICE}|{line}".encode()).hexdigest()[:16]
    return SPEECH_DIR / f"{name}.pcm"


NEEDS_RECORDED_LINES = pytest.mark.skipif(
    not speech_file("Yes.").exists(),
    reason="the recorded caller lines are not on this machine",
)


def free_port() -> int:
    with socket.socket() as finder:
        finder.bind(("127.0.0.1", 0))
        return finder.getsockname()[1]


async def wait_for_server(url: str) -> None:
    for _ in range(300):
        try:
            await asyncio.to_thread(urllib.request.urlopen, url)
            return

        except OSError:
            await asyncio.sleep(0.2)

    raise TimeoutError("the server did not start")


@pytest_asyncio.fixture(scope="module")
async def server_url():
    port = free_port()
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "uvicorn",
        "backend.server.app:app",
        "--port",
        str(port),
        cwd=PROJECT_ROOT,
        stdout=asyncio.subprocess.DEVNULL,
    )
    url = f"http://localhost:{port}/"
    await wait_for_server(url)
    yield url
    process.terminate()
    await process.wait()


@pytest_asyncio.fixture(scope="module")
async def browser():
    async with async_playwright() as playwright:
        chrome = await playwright.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        yield chrome
        await chrome.close()


async def open_page(browser, url: str, microphone: str = "", width: int = 2560, height: int = 1310) -> Page:
    page = await browser.new_page(viewport={"width": width, "height": height})
    page.problems = []
    page.on("pageerror", lambda error: page.problems.append(str(error)))
    if microphone:
        await page.add_init_script(microphone)

    await page.goto(url)
    return page


async def look(page: Page, name: str) -> None:
    """
    Nothing may stick out sideways, on any screen
    """
    if SCREENSHOTS:
        Path(SCREENSHOTS).mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=Path(SCREENSHOTS) / f"{name}.png")

    assert await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), name


async def speak(page: Page, line: str) -> None:
    encoded = base64.b64encode(speech_file(line).read_bytes()).decode()
    await page.evaluate("(data) => window.speak(data)", encoded)


async def until_idle(page: Page, idle_label: str, seconds: float = 3.0, limit: float = 60.0) -> None:
    """
    Nobody is talking and the browser has no step running
    """
    calm = 0.0
    ends_at = time.perf_counter() + limit
    while calm < seconds:
        assert time.perf_counter() < ends_at, "the call never went quiet"
        nobody_talks = await page.get_by_text(idle_label, exact=True).count() > 0
        step = (await page.locator("header h2").inner_text()).strip()
        calm = calm + 0.1 if nobody_talks and not step else 0.0
        await asyncio.sleep(0.1)


async def said(page: Page) -> list[str]:
    return await page.get_by_role("log").locator("p:not([aria-hidden])").all_inner_texts()


async def until_asked(page: Page) -> None:
    """
    The agent has read the details back, in whatever words, and is quiet
    """
    await until_idle(page, "Listening")
    last_line = (await said(page))[-1]
    assert last_line.startswith("Jot") and last_line.endswith("?"), last_line


def card_row(page: Page, label: str):
    return page.locator("dl > div").filter(has=page.locator(f"dt:text-is('{label}')"))


async def test_a_blocked_microphone_says_what_to_do(browser, server_url):
    page = await open_page(browser, server_url, BLOCKED_MICROPHONE)
    await page.get_by_role("button", name="Start talking").click()
    await page.get_by_role("alert").get_by_text("The microphone is blocked").wait_for()
    await look(page, "blocked")
    await page.close()


async def test_typing_a_contact_on_a_phone(browser, server_url):
    page = await open_page(browser, server_url, width=390, height=844)
    await look(page, "phone-start")
    await page.get_by_role("button", name="Start without a microphone").click()
    await page.get_by_role("log").get_by_text("Hi, I can help you").wait_for(timeout=OPENING_LIMIT_MS)
    message = page.get_by_label("Message")
    await message.fill("Add Jon Webb, phone +1 512 555 0147, he lives in Łódź")
    await message.press("Enter")
    await card_row(page, "City").get_by_text("On form").wait_for(timeout=60000)
    await look(page, "phone-call")
    assert "On form" in await card_row(page, "Phone").inner_text()

    second = await open_page(browser, server_url)
    await second.get_by_role("button", name="Start without a microphone").click()
    await second.get_by_role("heading", name="Another call is in progress").wait_for()
    await look(second, "busy")
    await second.close()

    await page.get_by_role("button", name="End call").click()
    await page.get_by_text("No contact was saved.").wait_for()
    await look(page, "phone-ended")
    assert page.problems == []
    await page.close()


@NEEDS_RECORDED_LINES
async def test_a_spoken_contact_with_a_correction_and_an_interruption(browser, server_url):
    page = await open_page(browser, server_url, MADE_MICROPHONE)
    await page.evaluate("document.fonts.ready")
    await look(page, "start")
    await page.get_by_role("button", name="Start talking").click()
    await page.get_by_role("log").get_by_text("Hi, I can help you").wait_for(timeout=OPENING_LIMIT_MS)
    await until_idle(page, "Listening")

    await speak(page, "Okay, add a contact. Her name is Priya Ramaswamy, and her email is priya at example dot com.")
    await card_row(page, "Email").get_by_text("Heard").wait_for(timeout=30000)
    await asyncio.sleep(0.3)
    await look(page, "heard")
    await card_row(page, "Email").get_by_text("On form").wait_for(timeout=40000)
    await until_idle(page, "Listening")

    await speak(page, "The first name is spelled P R I A.")
    await page.locator("del").wait_for(timeout=30000)
    await look(page, "changing")
    await card_row(page, "First name").get_by_text("On form").wait_for(timeout=30000)
    assert await page.locator("del").count() == 0
    await until_idle(page, "Listening")

    await speak(page, "That's everything, please save it.")
    # The words come in time with the voice and not all at once
    hidden_words = page.get_by_role("log").locator("p span.invisible")
    await hidden_words.wait_for(state="attached", timeout=20000)
    first = len(await hidden_words.text_content())
    await asyncio.sleep(0.8)
    await look(page, "speaking")
    until_later = await hidden_words.text_content() if await hidden_words.count() else ""
    assert len(until_later) < first
    await until_asked(page)
    assert await page.get_by_text("Saved", exact=True).count() == 0

    await speak(page, "Yes.")
    await asyncio.sleep(0.5)
    await speak(page, "Wait, hold on.")
    await until_idle(page, "Listening")
    assert await page.get_by_text("Saved", exact=True).count() == 0, await said(page)

    # The yes before that "wait" no longer counts, so it asks again and the
    # page stays on the form until the caller answers
    await speak(page, "That's everything, please save it.")
    await until_asked(page)
    assert not any("already" in line for line in (await said(page))[-2:]), await said(page)
    assert await page.get_by_text("Saved", exact=True).count() == 0

    # It asks once more when the demo holds an earlier run's contact with
    # this name or email, or when the read-back came from the quick model
    for _ in range(3):
        await speak(page, "Yes.")
        await until_idle(page, "Listening")
        if await page.get_by_text("Saved", exact=True).count():
            break

    await page.get_by_text("Saved", exact=True).wait_for(timeout=40000)
    await asyncio.sleep(0.4)
    await look(page, "saved-call")
    await until_idle(page, "Listening")
    print("\n".join(await said(page)))

    await page.get_by_role("button", name="End call").click()
    await page.get_by_role("heading", name="Contact saved").wait_for()
    # The stamp takes a moment to land
    await asyncio.sleep(0.5)
    assert await page.get_by_text("Saved", exact=True).is_visible()
    await look(page, "saved")
    log = await page.get_by_role("list", name="Call log").inner_text()
    print(log)
    for entry in ["First name changed from Priya to Pria", "Pria Ramaswamy saved to EspoCRM"]:
        assert entry in log, entry

    link = await page.get_by_role("link", name="View in EspoCRM").get_attribute("href")
    assert "#Contact/view/" in link
    assert page.problems == []
    await page.close()


@NEEDS_RECORDED_LINES
async def test_what_the_reviewers_will_try(browser, server_url):
    """
    The three things the job post says they do: ask to be guided, give
    details and open the saved record, and interrupt with a question and a
    corrected name before Save
    """
    page = await open_page(browser, server_url, MADE_MICROPHONE, width=1440, height=900)
    await page.get_by_role("button", name="Start talking").click()
    await page.get_by_role("log").get_by_text("Hi, I can help you").wait_for(timeout=OPENING_LIMIT_MS)
    await until_idle(page, "Listening")

    # 1. Talk to it
    await speak(page, "Can you show me how to create a contact?")
    await until_idle(page, "Listening")
    await look(page, "review-guided")

    # 2. Give it details, and 3. interrupt while it works
    await speak(page, "Her name is Sarah Chen and she works at Acme.")
    await card_row(page, "Last name").get_by_text("Chen").wait_for(timeout=30000)
    await speak(page, "Wait, what are you doing right now?")
    await until_idle(page, "Listening")
    await look(page, "review-question")
    await speak(page, "Actually her last name is Chan, not Chen.")
    await until_idle(page, "Listening")
    # Chan sounds like John, so a misheard name is spelled out as a caller would
    if "Chan" not in await card_row(page, "Last name").inner_text():
        print("misheard:", await card_row(page, "Last name").inner_text())
        await speak(page, "Her last name is spelled C H A N.")
        await until_idle(page, "Listening")
    await card_row(page, "Last name").get_by_text("Chan").wait_for(timeout=30000)
    assert "On form" in await card_row(page, "Last name").inner_text(), await said(page)

    await speak(page, "That's everything, please save it.")
    await until_idle(page, "Listening")
    assert await page.get_by_text("Saved", exact=True).count() == 0, "saved without a yes"
    for _ in range(3):
        await speak(page, "Yes.")
        await until_idle(page, "Listening")
        if await page.get_by_text("Saved", exact=True).count():
            break

    print("\n".join(await said(page)))
    await page.get_by_role("button", name="End call").click()
    await page.get_by_role("heading", name="Contact saved").wait_for()
    print(await page.get_by_role("list", name="Call log").inner_text())

    # The saved record opens from the link, in a browser that has never been there
    link = await page.get_by_role("link", name="View in EspoCRM").get_attribute("href")
    record = await browser.new_page()
    await record.goto(link)
    await record.locator("#btn-login").click(timeout=OPENING_LIMIT_MS)
    await record.locator(".header-title, .page-header").get_by_text("Sarah Chan").first.wait_for(timeout=60000)
    await look(record, "review-record")
    await record.close()
    assert page.problems == []
    await page.close()
