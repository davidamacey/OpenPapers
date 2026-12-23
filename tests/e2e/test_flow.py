"""The household's main path in a real browser: sign in, upload, view, search, share a link.

Needs the throw-away stack of scripts/e2e.sh.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Page, expect
from stack import COMPOSE_FILES, DESKTOP, PHONE, ROOT, URL

pytestmark = [pytest.mark.e2e, pytest.mark.timeout(600)]

LOGIN = "e2e-owner"
PASSWORD = "e2e-only-password"
FIXTURE = ROOT / "tests/fixtures/docs/report.pdf"
PROCESSING_MS = 300_000


@pytest.fixture(scope="module")
def account() -> None:
    """One admin, made the way an owner makes one; getpass reads stdin without a terminal."""
    files = [part for name in COMPOSE_FILES for part in ("-f", name)]
    subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            "/dev/null",
            *files,
            "exec",
            "-T",
            "api",
            "python",
            "scripts/add_person.py",
            LOGIN,
            "--name",
            "Owner",
            "--role",
            "admin",
        ],
        cwd=ROOT,
        input=f"{PASSWORD}\n{PASSWORD}\n",
        check=True,
        timeout=120,
        capture_output=True,
        text=True,
    )


@pytest.fixture(params=[DESKTOP, PHONE], ids=["desktop", "phone"])
def page(request: pytest.FixtureRequest, browser: Browser, account: None) -> Iterator[Page]:
    context = browser.new_context(viewport=request.param, base_url=URL)
    opened = context.new_page()
    refused: list[str] = []
    opened.on(
        "console",
        lambda message: (
            refused.append(message.text) if "Content Security Policy" in message.text else None
        ),
    )
    opened.goto("/signin")
    opened.get_by_label("Name").fill(LOGIN)
    opened.get_by_label("Password").fill(PASSWORD)
    opened.get_by_role("button", name="Sign in").click()
    expect(opened.get_by_role("heading", name="Library")).to_be_visible()
    yield opened
    context.close()
    assert refused == []


def test_upload_view_search_and_link(page: Page, browser: Browser) -> None:
    page.goto("/upload")
    page.get_by_label("Files").set_input_files(str(FIXTURE))
    # The second viewport finds the first one's copy and keeps both.
    keep = page.get_by_role("button", name="Keep both")
    opened = page.get_by_role("link", name="Open", exact=True)
    expect(keep.or_(opened)).to_be_visible()
    if keep.is_visible():
        keep.click()
    expect(page.get_by_text("Ready", exact=True)).to_be_visible(timeout=PROCESSING_MS)
    opened.click()
    expect(page.locator(".pdfViewer .page").first).to_be_visible()

    page.goto("/search?q=thermostat")
    page.get_by_role("link", name=re.compile("Open at page")).first.click()
    expect(page.locator(".cited").first).to_be_visible()

    page.get_by_role("button", name="Share", exact=True).click()
    page.get_by_role("button", name="Make a link").click()
    link = page.locator("output").inner_text()
    assert link.startswith(f"{URL}/s/")
    guest = browser.new_context()
    visitor = guest.new_page()
    visitor.goto(link)
    visitor.get_by_role("button", name="Open document").click()
    expect(visitor.get_by_role("img", name="Page 1")).to_be_visible()
    guest.close()
