import pytest

from pi2x.workspace import Workspace, WorkspaceError


def test_path_escape_is_blocked(tmp_path):
    ws=Workspace(tmp_path)
    with pytest.raises(WorkspaceError): ws.read_file("../outside.txt")

def test_secret_file_write_blocked(tmp_path):
    ws=Workspace(tmp_path)
    with pytest.raises(WorkspaceError): ws.write_file(".env", "secret")
    with pytest.raises(WorkspaceError): ws.write_file(".env.local", "secret")

def test_secret_files_cannot_be_read_or_searched(tmp_path):
    ws=Workspace(tmp_path)
    secret=tmp_path/".env.local"
    secret.write_text("API_TOKEN=do-not-read",encoding="utf-8")
    git_config=tmp_path/".git"/"config"
    git_config.parent.mkdir()
    git_config.write_text("private remote config",encoding="utf-8")
    assert ".env.local" not in ws.list_files()
    assert ".git/config" not in ws.list_files()
    with pytest.raises(WorkspaceError,match="Reading secret"):
        ws.read_file(".env.local")
    with pytest.raises(WorkspaceError,match="Reading secret"):
        ws.read_file(".git/config")
    assert ws.search("do-not-read") == []

def test_environment_example_remains_readable(tmp_path):
    ws=Workspace(tmp_path)
    example=tmp_path/".env.example"
    example.write_text("API_KEY=",encoding="utf-8")
    assert ws.read_file(".env.example") == "API_KEY="

def test_shell_operators_blocked(tmp_path):
    ws=Workspace(tmp_path)
    ws.commands_enabled=True
    with pytest.raises(WorkspaceError): ws.run_command("python -V && git status")

def test_commands_require_explicit_local_consent(monkeypatch, tmp_path):
    monkeypatch.delenv("PI2X_COMMANDS_ENABLED",raising=False)
    monkeypatch.delenv("PI2X_COMMANDS_CONSENT",raising=False)
    ws=Workspace(tmp_path)
    with pytest.raises(WorkspaceError,match="command execution is disabled"):
        ws.run_command("python --version")

    monkeypatch.setenv("PI2X_COMMANDS_ENABLED","true")
    ws=Workspace(tmp_path)
    with pytest.raises(WorkspaceError,match="command execution is disabled"):
        ws.run_command("python --version")

    monkeypatch.setenv("PI2X_COMMANDS_CONSENT","I_ALLOW_WORKSPACE_COMMANDS")
    ws=Workspace(tmp_path)
    result=ws.run_command("python --version")
    assert result["returncode"] == 0

def test_unknown_command_blocked(tmp_path):
    ws=Workspace(tmp_path)
    ws.commands_enabled=True
    with pytest.raises(WorkspaceError): ws.run_command("curl https://example.com")

def test_desktop_gui_is_disabled_without_explicit_consent(monkeypatch, tmp_path):
    from pi2x.gui import DesktopGUI, GUIError
    monkeypatch.delenv("PI2X_GUI_ENABLED", raising=False)
    monkeypatch.delenv("PI2X_GUI_CONSENT", raising=False)
    gui = DesktopGUI(Workspace(tmp_path))
    try:
        gui.action("screenshot")
    except GUIError as exc:
        assert "disabled" in str(exc).lower()
    else:
        raise AssertionError("GUI automation must remain disabled by default")
