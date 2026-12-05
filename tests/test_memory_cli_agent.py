"""CLI tests for per-agent memory commands (agent stats, export, backup, publish)."""
import json

import pytest

from pi2x.cli.main import _build_parser
from pi2x.memory import ProjectMemory


def _dispatch(*argv):
    args = _build_parser().parse_args(list(argv))
    if args.command == "memory":
        from pi2x.cli.commands.memory import execute

        return execute(args)
    if args.command == "agents":
        from pi2x.cli.commands.agents import execute

        return execute(args)
    raise AssertionError(f"unhandled command: {args.command}")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    memory = ProjectMemory(tmp_path)
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "CLI export target lesson", category="semantic",
        status="verified",
    )
    memory.record_work_history({
        "session_id": "s", "task_id": "T-1", "agent_id": "backend_engineer",
        "objective": "cli test", "outcome": "PARTIALLY_VERIFIED",
    })
    return memory, rec


def test_memory_agent_stats(workspace, capsys):
    _memory, _rec = workspace
    assert _dispatch("memory", "agent", "backend_engineer") == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["agent_id"] == "backend_engineer"
    assert stats["total"] == 1


def test_memory_export_json_stdout(workspace, capsys):
    _memory, _rec = workspace
    assert _dispatch("memory", "export", "backend_engineer", "--format", "json") == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert any("CLI export target lesson" in m["content"] for m in data["memories"])
    assert data["work_history"]


def test_memory_export_markdown_to_file(workspace, capsys, tmp_path):
    _memory, _rec = workspace
    out_path = tmp_path / "career" / "backend.md"
    assert _dispatch(
        "memory", "export", "backend_engineer",
        "--format", "markdown", "--out", str(out_path),
    ) == 0
    assert "Exported" in capsys.readouterr().out
    content = out_path.read_text(encoding="utf-8")
    assert "Agent Career" in content and "backend_engineer" in content


def test_memory_backup_creates_file(workspace, capsys, tmp_path):
    _memory, _rec = workspace
    out = tmp_path / "snapshots" / "mem.db"
    assert _dispatch("memory", "backup", "--out", str(out)) == 0
    assert "backed up" in capsys.readouterr().out
    assert out.exists()


def test_memory_publish_refuses_unverified(workspace, capsys):
    memory, _rec = workspace
    unverified = memory.agent_memory.remember_agent(
        "backend_engineer", "claim without verification", category="semantic",
    )
    with pytest.raises(ValueError, match="verified"):
        _dispatch("memory", "publish", unverified["id"], "--agent", "backend_engineer")


def test_memory_publish_verified(workspace, capsys):
    _memory, rec = workspace
    assert _dispatch(
        "memory", "publish", rec["id"], "--agent", "backend_engineer", "--task", "T-1"
    ) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["visibility"] == "shared"
    assert result["published_from_task"] == "T-1"


def test_memory_unpublish_revokes_cross_project_visibility(monkeypatch, tmp_path, capsys):
    global_path = tmp_path / "global-memory.db"
    workspace_path = tmp_path / "project-a"
    monkeypatch.setenv("PI2X_GLOBAL_MEMORY_PATH", str(global_path))
    monkeypatch.setenv("PI2X_WORKSPACE", str(workspace_path))
    memory = ProjectMemory(workspace_path)
    record = memory.agent_memory.remember_agent(
        "backend_engineer", "verified shared rollout guidance", category="procedural",
        status="verified",
    )
    memory.agent_memory.publish("backend_engineer", record["id"], task_id="T-SHARE")

    assert _dispatch(
        "memory", "unpublish", record["id"], "--agent", "backend_engineer"
    ) == 0
    assert json.loads(capsys.readouterr().out)["visibility"] == "private"

    other_project = ProjectMemory(tmp_path / "project-b")
    assert other_project.agent_memory.retrieve_for_agent(
        "frontend_engineer", "rollout guidance", limit=5
    ) == []


def test_memory_search_scoped_to_agent(workspace, capsys):
    memory, _rec = workspace
    memory.agent_memory.remember_agent(
        "frontend_engineer", "frontend only convention", category="semantic",
    )
    assert _dispatch("memory", "search", "CLI export target", "--agent", "backend_engineer") == 0
    out = capsys.readouterr().out
    assert "CLI export target lesson" in out


def test_agents_memory_delegates(workspace, capsys):
    _memory, _rec = workspace
    assert _dispatch("agents", "memory", "backend_engineer") == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["total"] == 1


def test_memory_update_changes_searchable_record(workspace, capsys):
    memory, rec = workspace
    assert _dispatch(
        "memory", "update", rec["id"], "--content", "Updated searchable note",
        "--status", "verified",
    ) == 0
    updated = json.loads(capsys.readouterr().out)
    assert updated["content"] == "Updated searchable note"
    assert updated["status"] == "verified"
    assert memory.retrieve("Updated searchable note")
    assert memory.retrieve("CLI export target lesson") == []


def test_memory_add_creates_searchable_project_note(workspace, capsys):
    memory, _record = workspace
    assert _dispatch(
        "memory", "add", "Architecture decision uses SQLite", "--category", "semantic",
        "--tag", "architecture",
    ) == 0
    added = json.loads(capsys.readouterr().out)
    assert added["source"] == "cli:user"
    assert memory.retrieve("SQLite architecture")


def test_memory_clear_requires_confirmation_and_preserves_history(workspace, capsys):
    memory, _ = workspace
    with pytest.raises(ValueError, match="--confirm"):
        _dispatch("memory", "clear")
    assert memory.records()

    assert _dispatch("memory", "clear", "--confirm") == 0
    assert "preserved" in capsys.readouterr().out
    assert memory.records() == []
    assert memory.work_history(agent_id="backend_engineer")


def test_bare_memory_command_shows_stats(workspace, capsys):
    _memory, _record = workspace
    assert _dispatch("memory") == 0
    assert json.loads(capsys.readouterr().out)["total"] == 1
