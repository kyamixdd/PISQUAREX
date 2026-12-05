import asyncio
import importlib.util
import socket

import pytest

from pi2x.browser import BrowserAutomation, BrowserError
from pi2x.workspace import Workspace, WorkspaceError


def _browser(tmp_path, **options):
    workspace = Workspace(
        tmp_path, permission_level="extended-execution", browser_enabled=True,
        **options,
    )
    return BrowserAutomation(workspace)


def test_browser_allows_loopback_and_blocks_unapproved_origins(tmp_path):
    browser = _browser(tmp_path)
    assert browser._check_url("http://127.0.0.1:8000") == "http://127.0.0.1:8000"
    with pytest.raises(BrowserError, match="loopback or explicitly allowed"):
        browser._check_url("https://example.test")


def test_browser_can_always_close_without_automation_consent(tmp_path):
    browser = BrowserAutomation(Workspace(tmp_path, browser_enabled=False))
    assert asyncio.run(browser.dispatch("browser_close", {})) == {"closed": True}


def test_browser_remote_origin_requires_network_policy_allowlist(tmp_path):
    browser = _browser(
        tmp_path, network_enabled=True,
        allowed_browser_origins=["https://staging.example.test"],
    )
    assert browser._check_url("https://staging.example.test/login") == "https://staging.example.test"
    with pytest.raises(BrowserError, match="loopback or explicitly allowed"):
        browser._check_url("https://other.example.test")


def test_browser_route_aborts_unapproved_redirects(tmp_path):
    browser = _browser(tmp_path)

    class Request:
        url = "https://outside.example/test"

    class Route:
        request = Request()
        aborted = False
        continued = False

        async def abort(self):
            self.aborted = True

        async def continue_(self):
            self.continued = True

    route = Route()
    asyncio.run(browser._route(route))
    assert route.aborted is True
    assert route.continued is False


def test_browser_diagnostics_redact_error_text_and_query_strings(tmp_path):
    browser = _browser(tmp_path)

    class Page:
        def __init__(self):
            self.callbacks = {}

        def on(self, event, callback):
            self.callbacks[event] = callback

    class ConsoleMessage:
        type = "error"
        text = "token=private-value"

    class Request:
        url = "https://staging.example.test/api?token=private-value"
        failure = "connection refused"

    class Response:
        url = "https://staging.example.test/missing?secret=private-value"
        status = 503

    page = Page()
    browser._attach_diagnostics(page)
    page.callbacks["console"](ConsoleMessage())
    page.callbacks["requestfailed"](Request())
    page.callbacks["response"](Response())

    assert "[REDACTED]" in browser._diagnostics["console_errors"][0]["text"]
    assert "private-value" not in str(browser._diagnostics)
    assert "?token" not in browser._diagnostics["network_failures"][0]["url"]


def test_browser_close_attempts_all_resources_after_failure(tmp_path):
    browser = _browser(tmp_path)
    closed = []

    class Resource:
        def __init__(self, name, fails=False):
            self.name = name
            self.fails = fails

        async def close(self):
            closed.append(self.name)
            if self.fails:
                raise RuntimeError("close failed")

        async def stop(self):
            closed.append(self.name)

    browser._context = Resource("context", fails=True)
    browser._browser = Resource("browser")
    browser._playwright = Resource("playwright")

    with pytest.raises(BrowserError, match="context"):
        asyncio.run(browser.close())

    assert closed == ["context", "browser", "playwright"]
    assert browser._context is browser._browser is browser._playwright is None


def test_browser_screenshot_obeys_workspace_write_consent(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_BROWSER_CONSENT", "I_ALLOW_BROWSER_AUTOMATION")
    browser = _browser(tmp_path)

    class Page:
        async def screenshot(self, path, full_page=False):
            from pathlib import Path
            Path(path).write_bytes(b"png")
            return b"png"

    browser._page = Page()
    with pytest.raises(WorkspaceError, match="Workspace writes are disabled"):
        asyncio.run(browser.dispatch("browser_screenshot", {}))


def test_playwright_local_form_workflow(tmp_path, monkeypatch):
    if importlib.util.find_spec("playwright") is None:
        pytest.skip("Install the optional browser extra to run Playwright integration tests")
    monkeypatch.setenv("PI2X_COMMANDS_ENABLED", "true")
    monkeypatch.setenv("PI2X_COMMANDS_CONSENT", "I_ALLOW_WORKSPACE_COMMANDS")
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "extended-execution")
    monkeypatch.setenv("PI2X_BROWSER_CONSENT", "I_ALLOW_BROWSER_AUTOMATION")
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "true")
    monkeypatch.setenv("PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES")
    (tmp_path / "index.html").write_text(
        "<!doctype html><title>Local form</title>"
        "<form onsubmit=\"event.preventDefault();document.querySelector('#result').textContent=document.querySelector('#name').value\">"
        "<input id=name aria-label=name><button type=submit>Save</button></form><p id=result></p>",
        encoding="utf-8",
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    workspace = Workspace(
        tmp_path, write_enabled=True, permission_level="extended-execution",
        browser_enabled=True,
    )
    server = workspace.start_process(
        f"python -m http.server {port} --bind 127.0.0.1",
        ready_url=f"http://127.0.0.1:{port}/",
    )
    browser = BrowserAutomation(workspace)

    async def exercise():
        await browser.dispatch("browser_start", {"url": f"http://127.0.0.1:{port}/"})
        await browser.dispatch("browser_fill", {"selector": "#name", "text": "PI²: X"})
        await browser.dispatch("browser_click", {"selector": "button[type=submit]"})
        await browser.dispatch("browser_wait", {"selector": "#result"})
        result = await browser.dispatch(
            "browser_assert_text", {"selector": "#result", "text": "PI²: X"}
        )
        assert result["passed"] is True
        await browser.dispatch("browser_viewport", {"width": 375, "height": 812})
        screenshot = await browser.dispatch(
            "browser_screenshot", {"path": "artifacts/browser/form.png"}
        )
        assert (tmp_path / screenshot["path"]).is_file()
        assert await browser.dispatch("browser_diagnostics", {}) == {
            "url": f"http://127.0.0.1:{port}/",
            "console_errors": [], "page_errors": [], "network_failures": [],
        }
        await browser.close()

    try:
        asyncio.run(exercise())
    finally:
        workspace.stop_process(server["pid"])