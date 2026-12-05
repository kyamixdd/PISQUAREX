import asyncio
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from pi2x.core.engine import AgentEngine
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / "agents"


def _call(call_id, name, arguments):
    return {
        "tool_calls": [{
            "id": call_id,
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }],
    }


class FrontendProvider:
    def __init__(self, plan, old_css, new_css, url):
        self.steps = [
            {"content": json.dumps(plan)},
            _call("browser-start", "browser_start", {"url": url}),
            _call("screenshot-before", "browser_screenshot", {
                "path": "artifacts/checkout-before.png",
            }),
            _call("read-css", "workspace_read", {"path": "app.css"}),
            _call("preview-css", "workspace_preview_write", {
                "path": "app.css", "content": new_css,
                "requirement_id": "REQ-FE-01",
            }),
            _call("write-css", "workspace_write", {
                "path": "app.css", "content": new_css,
                "requirement_id": "REQ-FE-01",
            }),
            _call("reload", "browser_navigate", {"url": url}),
            _call("screenshot-after", "browser_screenshot", {
                "path": "artifacts/checkout-after.png",
            }),
            {"content": "The panel is visible after the layout repair.\nOVERALL_STATUS: PASS"},
            _call("browser-test", "run_command", {
                "command": "python -m pytest -q tests/test_layout.py",
            }),
            {"content": "Browser regression passed.\nOVERALL_STATUS: PASS"},
            {"content": "Review confirms the CSS repair is scoped.\nOVERALL_STATUS: PASS"},
            {"content": "Visual and test evidence reviewed.\nOVERALL_STATUS: PASS"},
        ]
        self.old_css = old_css

    def chat(self, messages, tools=None, temperature=0.1):
        if not self.steps:
            raise AssertionError("Frontend workflow made an unexpected provider call")
        response = self.steps.pop(0)
        if response.get("tool_calls") and response["tool_calls"][0]["function"]["name"] == "workspace_preview_write":
            assert self.old_css.splitlines()[0] in json.dumps(messages)
        return response


def test_e2e_c_browser_reproduces_repairs_and_verifies_frontend_defect(monkeypatch, tmp_path):
    pytest.importorskip("playwright.sync_api")
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "true")
    monkeypatch.setenv("PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES")
    monkeypatch.setenv("PI2X_COMMANDS_ENABLED", "true")
    monkeypatch.setenv("PI2X_COMMANDS_CONSENT", "I_ALLOW_WORKSPACE_COMMANDS")
    monkeypatch.setenv("PI2X_BROWSER_CONSENT", "I_ALLOW_BROWSER_AUTOMATION")
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "extended-execution")

    old_css = ".checkout-panel { position: absolute; top: -9999px; }\n"
    new_css = (
        ".checkout-panel { position: static; display: block; "
        "margin: 1rem 0; padding: 1rem; }\n"
    )
    (tmp_path / "index.html").write_text(
        "<!doctype html><html><head><title>Sample checkout</title>"
        "<link rel='stylesheet' href='/app.css'></head><body>"
        "<main><h1>Checkout</h1><section id='checkout' class='checkout-panel'>"
        "<p>Review your order</p><button>Place order</button></section></main>"
        "</body></html>",
        encoding="utf-8",
    )
    css_path = tmp_path / "app.css"
    css_path.write_text(old_css, encoding="utf-8")
    test_path = tmp_path / "tests" / "test_layout.py"
    test_path.parent.mkdir()

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    test_path.write_text(
        "import os\n"
        "from pathlib import Path\n"
        "from playwright.sync_api import sync_playwright\n\n"
        "def test_checkout_panel_is_visible_and_in_viewport():\n"
        "    with sync_playwright() as playwright:\n"
        "        browser = playwright.chromium.launch()\n"
        "        try:\n"
        "            page = browser.new_page(viewport={\"width\": 800, \"height\": 600})\n"
        "            page.goto(os.environ[\"PI2X_E2E_APP_URL\"])\n"
        "            panel = page.locator(\"#checkout\")\n"
        "            assert panel.is_visible(), 'Checkout panel is hidden by the seeded defect.'\n"
        "            bounds = panel.bounding_box()\n"
        "            assert bounds and 0 <= bounds[\"y\"] < 600\n"
        "            Path(\"artifacts\").mkdir(exist_ok=True)\n"
        "            page.screenshot(path=\"artifacts/checkout.png\")\n"
        "        finally:\n"
        "            browser.close()\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PI2X_E2E_APP_URL", url)
    plan = {
        "summary": "Restore the hidden checkout panel and verify it in a real browser.",
        "requirements": [{
            "id": "REQ-FE-01",
            "statement": "The checkout panel is visible and within the viewport.",
            "acceptance_criteria": ["Playwright observes the panel in the viewport."],
            "verification": "Run the sample Playwright test and capture a screenshot.",
        }],
        "tasks": [
            {
                "id": "T-FE-IMPLEMENT", "agent": "frontend_engineer",
                "title": "Repair hidden checkout panel",
                "description": "Inspect the CSS, reproduce the hidden panel in-browser, and make the smallest layout repair.",
                "requirement_ids": ["REQ-FE-01"],
                "acceptance_criteria": ["Checkout panel is visible and positioned in the viewport."],
                "depends_on": [], "files": ["app.css"],
                "verification": "Open the local app and inspect the panel.",
            },
            {
                "id": "T-FE-TEST", "agent": "e2e_test_engineer",
                "title": "Run browser regression",
                "description": "Run the real Chromium test and inspect screenshot evidence.",
                "requirement_ids": ["REQ-FE-01"],
                "acceptance_criteria": ["Playwright confirms visibility and captures a screenshot."],
                "depends_on": ["T-FE-IMPLEMENT"], "files": ["tests/test_layout.py"],
                "verification": "python -m pytest -q tests/test_layout.py",
            },
            {
                "id": "T-FE-REVIEW", "agent": "code_reviewer",
                "title": "Review frontend repair",
                "description": "Review the layout change and browser evidence.",
                "requirement_ids": ["REQ-FE-01"],
                "acceptance_criteria": ["Repair is scoped and evidence supports the result."],
                "depends_on": ["T-FE-IMPLEMENT", "T-FE-TEST"], "files": [],
                "verification": "Inspect CSS diff and Playwright evidence.",
            },
        ],
    }
    provider = FrontendProvider(plan, old_css, new_css, url)
    workspace = Workspace(
        tmp_path, write_enabled=True, permission_level="extended-execution",
        browser_enabled=True, allowed_commands=["python"],
    )
    server = workspace.start_process(
        f"python -m http.server {port} --bind 127.0.0.1",
        ready_url=url,
        ready_timeout_seconds=10,
    )
    baseline = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_layout.py"],
        cwd=tmp_path, capture_output=True, text=True, timeout=60, check=False,
    )
    assert baseline.returncode != 0
    assert "Checkout panel is hidden by the seeded defect" in baseline.stdout

    engine = AgentEngine(
        provider, AgentRegistry(AGENTS), workspace,
        (AGENTS / "BOSS.md").read_text(encoding="utf-8"),
        max_parallel_agents=1,
    )
    try:
        result = asyncio.run(engine.run(
            "Repair the hidden checkout panel, verify it in Chromium, and capture evidence.",
            max_parallel=1,
        ))
    finally:
        workspace.stop_process(server["pid"])

    assert result["status"] == "awaiting_verification"
    assert result["completed"]["T-FE-TEST"]["tool_evidence"][0]["passed"] is True
    assert (tmp_path / "artifacts" / "checkout-before.png").is_file()
    assert (tmp_path / "artifacts" / "checkout-after.png").is_file()
    assert (tmp_path / "artifacts" / "checkout.png").is_file()
    assert css_path.read_text(encoding="utf-8") == new_css
    assert provider.steps == []
