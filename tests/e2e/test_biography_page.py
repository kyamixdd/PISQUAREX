import socket
import subprocess
import sys

import pytest

pytest.importorskip("playwright.sync_api")


def test_biography_page_desktop_and_mobile(tmp_path):
    from playwright.sync_api import sync_playwright

    repo = __import__("pathlib").Path(__file__).resolve().parents[2]
    website = repo / "website"

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(website)],
        cwd=repo,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")

                assert page.locator("h1").inner_text() == "PI²: X"
                assert page.locator("section").count() >= 7
                assert page.locator(".proof-grid article").count() == 3

                desktop_overflow = page.evaluate(
                    "document.documentElement.scrollWidth > document.documentElement.clientWidth"
                )
                assert desktop_overflow is False

                page.screenshot(path=str(tmp_path / "pi2x-biography-desktop.png"), full_page=True)

                mobile = browser.new_page(viewport={"width": 390, "height": 844})
                mobile.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")

                mobile_overflow = mobile.evaluate(
                    "document.documentElement.scrollWidth > document.documentElement.clientWidth"
                )
                assert mobile_overflow is False

                assert mobile.locator(".hero h1").is_visible()
                assert mobile.locator(".system-card").is_visible()
                mobile.screenshot(path=str(tmp_path / "pi2x-biography-mobile.png"), full_page=True)
            finally:
                browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
