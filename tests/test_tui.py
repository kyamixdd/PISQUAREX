import asyncio
import json
import os

from pi2x.providers.settings import saved_provider_summary
from pi2x.tui import Pi2xTUI


def test_opencode_style_tui_has_operational_navigation():
    actions = {action for _, action in Pi2xTUI.MENU}
    assert {"run", "agents", "search", "discover", "filter", "settings", "analytics"} <= actions
    assert len(Pi2xTUI.MENU) == 10


def test_tui_mounts_chat_command_center():
    async def exercise_app():
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            assert app.query_one("#sidebar")
            assert app.query_one("#new-task")
            assert app.query_one("#task-input")
            assert app.query_one("#console")
            assert app.query_one("#side-provider")
            assert f"{len(app._agents)} specialists" in app._status_text()
            app._session_id = "run-old"
            app._task_phase = "BLOCKED"
            app._refresh_session_panel()
            await pilot.click("#new-task")
            await pilot.pause()
            assert app._session_id is None
            assert "No active session" in str(app.query_one("#session-list").render())
            assert "READY" in str(app.query_one("#runtime-status").render())
            assert app.query_one("#task-input").has_focus
            await pilot.click("#side-provider")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "ProviderSetupScreen"
            assert app.screen.query_one("#provider-api-key").password
            await pilot.press("escape")
            await pilot.press("ctrl+a")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "WorkforceModal"
            await pilot.press("escape")
            await pilot.press("q")

    asyncio.run(exercise_app())


def test_tui_mounts_at_narrow_and_wide_terminal_sizes():
    async def exercise_app():
        for size in ((80, 24), (120, 42)):
            app = Pi2xTUI()
            async with app.run_test(size=size) as pilot:
                assert app.query_one("#sidebar")
                assert app.query_one("#main")
                assert app.query_one("#task-input")
                await pilot.click("#side-settings")
                await pilot.pause()
                assert app.screen.__class__.__name__ == "SettingsScreen"
                assert app.screen.query_one("#settings-category")
                await pilot.press("escape")
                await pilot.press("q")

    asyncio.run(exercise_app())


def test_tui_shows_live_progress_and_prevents_overlapping_tasks(monkeypatch):
    created = []

    class FakeEngine:
        def __init__(self, progress_callback, release):
            self.progress_callback = progress_callback
            self.release = release
            self.calls = 0

        async def run(self, task):
            self.calls += 1
            self.progress_callback({
                "kind": "checkpoint",
                "session_id": "run-live",
                "status": "running",
                "task_count": 2,
                "completed_count": 1,
                "pending_count": 1,
                "failed_tasks": [],
                "active_tasks": [{"task_id": "T-02", "title": "Inspect runtime", "state": "running", "last_tool": "workspace_read"}],
            })
            await self.release.wait()
            return {
                "status": "partial",
                "session_id": "run-live",
                "plan": [{"id": "T-01"}, {"id": "T-02"}],
                "completed": {"T-01": {}},
                "failed": {"T-02": "blocked by a permission gate"},
                "note": "Verification is incomplete.",
            }

    async def exercise_app():
        release = asyncio.Event()

        def fake_build_engine(*, workspace_root, progress_callback):
            engine = FakeEngine(progress_callback, release)
            created.append(engine)
            return engine, None

        monkeypatch.setattr("pi2x.tui.build_engine", fake_build_engine)
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            app._start_task("Inspect this project")
            assert app.query_one("#task-input").disabled
            await pilot.pause(0.1)

            session_panel = str(app.query_one("#session-list").render())
            assert "run-live" in session_panel
            assert "1/2 complete" in session_panel
            assert "Inspect runtime" in session_panel
            assert "Tool  workspace_read" in session_panel

            app._start_task("Start a second task")
            assert len(created) == 1
            release.set()
            await pilot.pause(0.1)

            assert created[0].calls == 1
            final_panel = str(app.query_one("#session-list").render())
            assert "Blocked  T-02" in final_panel
            assert "BLOCKED" in str(app.query_one("#runtime-status").render())
            assert not app.query_one("#task-input").disabled

    monkeypatch.setattr("pi2x.tui.build_engine", lambda **kwargs: None)

    asyncio.run(exercise_app())


def test_tui_more_specialist_selector_dispatches_categories(monkeypatch):
    dispatched = []

    async def exercise_app():
        app = Pi2xTUI()
        app._dispatch = dispatched.append
        async with app.run_test(size=(120, 42)) as pilot:
            app.query_one("#side-more").value = "commerce"
            await pilot.pause()
            assert dispatched == ["commerce"]

    asyncio.run(exercise_app())


def test_tui_attaches_workspace_paths_and_clears_them(tmp_path, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    source_file = source_dir / "main.py"
    source_file.write_text("print('hello')", encoding="utf-8")
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()

    async def exercise_app():
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.click("#attach-file")
            await pilot.pause()
            app.screen.query_one("#entry-input").value = "src/main.py"
            await pilot.press("enter")
            await pilot.pause()

            assert app._attachments == [source_file.resolve()]
            assert "- src/main.py" in app._task_with_attachments("Inspect this file")
            assert "ATTACHMENTS  /  1" in str(app.query_one("#attachment-heading").render())

            await pilot.click("#attach-folder")
            await pilot.pause()
            app.screen.query_one("#entry-input").value = "docs"
            await pilot.press("enter")
            await pilot.pause()
            assert app._attachments == [source_file.resolve(), docs_dir.resolve()]
            assert "- docs" in app._task_with_attachments("Inspect this project")

            await pilot.click("#clear-attachments")
            await pilot.pause()
            assert app._attachments == []

            await pilot.click("#attach-file")
            await pilot.pause()
            app.screen.query_one("#entry-input").value = __file__
            await pilot.press("enter")
            await pilot.pause()
            assert app._attachments == []

            await pilot.click("#workspace-picker")
            await pilot.pause()
            app.screen.query_one("#entry-input").value = str(source_dir)
            await pilot.press("enter")
            await pilot.pause()

            assert app._workspace_root == source_dir.resolve()
            assert app._attachments == []

    asyncio.run(exercise_app())


def test_provider_setup_saves_selected_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(tmp_path / "provider.json"))
    monkeypatch.setenv("PI2X_VSCODE_BRIDGE_CONFIG", str(tmp_path / "missing-bridge.json"))

    async def exercise_app():
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.click("#side-provider")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "ProviderSetupScreen"
            app.screen.query_one("#provider-base-url").value = "https://provider.example/v1"
            app.screen.query_one("#provider-model").value = "tool-model"
            app.screen.query_one("#provider-api-key").value = "test-secret"
            await pilot.click("#provider-save")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "Screen"

    asyncio.run(exercise_app())

    assert saved_provider_summary() == {
        "provider": "OpenAI-compatible",
        "model": "tool-model",
        "base_url": "https://provider.example/v1",
    }


def test_provider_setup_defaults_to_detected_vscode_bridge(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(tmp_path / "provider.json"))
    monkeypatch.setattr("pi2x.tui.saved_provider_summary", lambda: None)
    monkeypatch.setattr(
        "pi2x.tui.read_vscode_config",
        lambda: {"host": "127.0.0.1", "port": 34567, "token": "a" * 64, "model": None},
    )

    async def exercise_app():
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.click("#side-provider")
            await pilot.pause()
            assert str(app.screen.query_one("#provider-kind").value) == "vscode"
            assert not app.screen.query_one("#provider-fetch").disabled
            assert app.screen.query_one("#provider-base-url").disabled

    asyncio.run(exercise_app())


def test_provider_fetch_explains_how_to_start_installed_bridge(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(tmp_path / "provider.json"))
    monkeypatch.setattr("pi2x.tui.saved_provider_summary", lambda: None)
    monkeypatch.setattr("pi2x.tui.read_vscode_config", lambda: None)
    monkeypatch.setattr("pi2x.tui.create_vscode_provider", lambda: None)

    async def exercise_app():
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.click("#side-provider")
            await pilot.pause()
            app.screen.query_one("#provider-kind").value = "vscode"
            await pilot.pause()
            await pilot.click("#provider-fetch")
            await pilot.pause()
            message = str(app.screen.query_one("#provider-message").render())
            assert "Start IDE Model Bridge" in message
            assert "extension is installed" in message

    asyncio.run(exercise_app())


def test_tui_settings_persist_config_and_keep_consent_session_only(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_TUI_SETTINGS", str(tmp_path / "tui-settings.json"))
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    for variable in (
        "PI2X_PERMISSION_LEVEL", "PI2X_WRITES_ENABLED", "PI2X_WRITES_CONSENT",
        "PI2X_COMMANDS_ENABLED", "PI2X_COMMANDS_CONSENT", "PI2X_GUI_ENABLED",
        "PI2X_GUI_CONSENT", "PI2X_BROWSER_CONSENT", "PI2X_MCP_CONSENT",
        "PI2X_MCP_TOOL_CONSENT", "PI2X_LIFECYCLE_CONSENT",
        "PI2X_EVOLUTION_CONSENT",
    ):
        monkeypatch.setenv(variable, "")

    async def exercise_app():
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.click("#side-settings")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "SettingsScreen"
            app.screen.query_one("#setting-team-write_enabled").value = True
            await pilot.click("#settings-save")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "Screen"
            assert app._workspace_root == tmp_path.resolve()

    asyncio.run(exercise_app())

    saved = json.loads((tmp_path / "tui-settings.json").read_text(encoding="utf-8"))
    assert saved["settings"]["team"]["write_enabled"] is True
    assert os.getenv("PI2X_WRITES_CONSENT") == ""


def test_tui_settings_require_confirmation_for_session_consent(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_TUI_SETTINGS", str(tmp_path / "tui-settings.json"))
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    for variable in (
        "PI2X_PERMISSION_LEVEL", "PI2X_WRITES_ENABLED", "PI2X_WRITES_CONSENT",
        "PI2X_COMMANDS_ENABLED", "PI2X_COMMANDS_CONSENT", "PI2X_GUI_ENABLED",
        "PI2X_GUI_CONSENT", "PI2X_BROWSER_CONSENT", "PI2X_MCP_CONSENT",
        "PI2X_MCP_TOOL_CONSENT", "PI2X_LIFECYCLE_CONSENT",
        "PI2X_EVOLUTION_CONSENT",
    ):
        monkeypatch.setenv(variable, "")

    async def exercise_app():
        app = Pi2xTUI()
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.click("#side-settings")
            await pilot.pause()
            settings = app.screen
            settings.query_one("#settings-category").value = "safety"
            await pilot.pause(0.1)
            settings.query_one("#setting-security-permission_level").value = "workspace-editing"
            settings.query_one("#consent-writes").value = True
            await pilot.click("#settings-save")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "SettingsConsentScreen"
            assert os.getenv("PI2X_WRITES_CONSENT") == ""
            await pilot.click("#consent-confirm")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "Screen"
            assert os.getenv("PI2X_WRITES_ENABLED") == "true"
            assert os.getenv("PI2X_WRITES_CONSENT") == "I_ALLOW_WORKSPACE_WRITES"
            assert os.getenv("PI2X_PERMISSION_LEVEL") == "workspace-editing"

    asyncio.run(exercise_app())
