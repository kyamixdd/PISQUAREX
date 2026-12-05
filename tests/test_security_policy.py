import json
import socket
from urllib.request import urlopen as urllib_urlopen

import pytest

from pi2x.security import PermissionManager
from pi2x.workspace import Workspace, WorkspaceError


def _allow_commands(monkeypatch):
    monkeypatch.setenv("PI2X_COMMANDS_ENABLED", "true")
    monkeypatch.setenv("PI2X_COMMANDS_CONSENT", "I_ALLOW_WORKSPACE_COMMANDS")


def test_directory_scope_filters_listing_and_blocks_reads(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "src" / "app.py").write_text("pass", encoding="utf-8")
    (tmp_path / "docs" / "notes.md").write_text("private", encoding="utf-8")
    workspace = Workspace(tmp_path, allowed_directories=["src"])

    assert [path.replace("\\", "/") for path in workspace.list_files()] == ["src/app.py"]
    with pytest.raises(WorkspaceError, match="allowed directories"):
        workspace.read_file("docs/notes.md")


def test_allowed_directory_cannot_escape_workspace(tmp_path):
    with pytest.raises(WorkspaceError, match="escapes workspace"):
        Workspace(tmp_path, allowed_directories=["../outside"])


def test_read_only_permission_blocks_consented_write_and_audits(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "true")
    monkeypatch.setenv("PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES")
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "read-only")
    workspace = Workspace(tmp_path, write_enabled=True)

    with pytest.raises(WorkspaceError, match="workspace-editing permission"):
        workspace.write_file("src.py", "pass", "REQ-001")

    audit = [json.loads(line) for line in workspace.permissions.audit_path.read_text().splitlines()]
    assert audit[-1]["operation"] == "workspace_write"
    assert audit[-1]["decision"] == "deny"


def test_network_capable_command_is_blocked_by_default(monkeypatch, tmp_path):
    _allow_commands(monkeypatch)
    workspace = Workspace(tmp_path, network_enabled=False)

    with pytest.raises(WorkspaceError, match="Network-capable"):
        workspace.run_command("npm install")


def test_command_policy_uses_configured_timeout(monkeypatch, tmp_path):
    _allow_commands(monkeypatch)
    workspace = Workspace(tmp_path, max_command_duration_seconds=7)
    observed = {}

    def fake_run(args, **kwargs):
        observed.update(kwargs)
        return type("Result", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()

    monkeypatch.setattr("pi2x.workspace.subprocess.run", fake_run)
    workspace.run_command("python --version", timeout=60)
    assert observed["timeout"] == 7
    assert observed["shell"] is False


def test_approval_requirements_are_configurable_but_privileged_stays_gated(tmp_path):
    execution = PermissionManager(tmp_path, "extended-execution", approval_required=[])
    assert execution.authorize("command_execute", enabled=True, consented=False)

    privileged = PermissionManager(tmp_path, "privileged", approval_required=[])
    assert not privileged.authorize(
        "privileged_operation", enabled=True, consented=False
    )


def test_local_application_launch_waits_for_readiness_and_stops(monkeypatch, tmp_path):
    _allow_commands(monkeypatch)
    workspace = Workspace(tmp_path, shutdown_behavior="stop")
    successful_probes = 0

    def track_urlopen(url, timeout):
        nonlocal successful_probes
        response = urllib_urlopen(url, timeout=timeout)
        if response.status < 500:
            successful_probes += 1
        return response

    monkeypatch.setattr("pi2x.workspace.urlopen", track_urlopen)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    launched = workspace.start_process(
        f"python -m http.server {port} --bind 127.0.0.1",
        ready_url=f"http://127.0.0.1:{port}/",
        ready_timeout_seconds=10,
    )
    try:
        assert successful_probes == 1
        assert launched["started"] is True
        assert launched["ready"] is True
        assert workspace.process_status(launched["pid"])["processes"][0]["running"] is True
    finally:
        workspace.stop_process(launched["pid"])

    workspace.stop_started_processes()
    assert workspace.process_status(launched["pid"])["processes"][0]["running"] is False


def test_process_shutdown_attempts_remaining_children_after_failure(tmp_path, monkeypatch, caplog):
    workspace = Workspace(tmp_path, shutdown_behavior="stop")
    attempts = []

    class RunningProcess:
        def poll(self):
            return None

    workspace._started_processes = {
        101: {"process": RunningProcess()},
        102: {"process": RunningProcess()},
    }

    def stop_process(pid):
        attempts.append(pid)
        if pid == 101:
            raise OSError("termination failed")

    monkeypatch.setattr(workspace, "stop_process", stop_process)

    with pytest.raises(WorkspaceError, match="1 workspace child process"):
        workspace.stop_started_processes()

    assert attempts == [101, 102]
    assert "Failed to stop workspace child process 101" in caplog.text