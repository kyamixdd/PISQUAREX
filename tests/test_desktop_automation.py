import sys
import types

from pi2x.gui import DesktopGUI
from pi2x.workspace import Workspace


def test_desktop_launch_tracks_process_and_crash_status(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_GUI_ENABLED", "true")
    monkeypatch.setenv("PI2X_GUI_CONSENT", "I_ALLOW_LOCAL_GUI_AUTOMATION")
    monkeypatch.setitem(sys.modules, "pyautogui", types.ModuleType("pyautogui"))

    class Process:
        pid = 1234

        def __init__(self):
            self.exit_code = None

        def poll(self):
            return self.exit_code

    process = Process()
    monkeypatch.setattr("pi2x.gui.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr("pi2x.gui.time.sleep", lambda _seconds: None)
    gui = DesktopGUI(Workspace(tmp_path, permission_level="extended-execution"))

    launched = gui.launch("sample-app.exe", wait_seconds=0)
    assert launched["started"] is True
    assert gui._process_status()[0]["running"] is True

    process.exit_code = 17
    status = gui._process_status()[0]
    assert status["running"] is False
    assert status["exit_code"] == 17
    assert status["crashed"] is True


def test_desktop_window_action_uses_platform_adapter(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_GUI_ENABLED", "true")
    monkeypatch.setenv("PI2X_GUI_CONSENT", "I_ALLOW_LOCAL_GUI_AUTOMATION")
    monkeypatch.setitem(sys.modules, "pyautogui", types.ModuleType("pyautogui"))
    gui = DesktopGUI(Workspace(tmp_path, permission_level="extended-execution"))
    gui._windows = lambda: [{"title": "Test Window", "process_id": 1}]

    assert gui.action("windows")["windows"][0]["title"] == "Test Window"