"""CLI lifecycle subcommand tests (consent gate, list/classes/gap/history)."""
import json
from pathlib import Path

import pytest

from pi2x.cli.commands.agents import (
    LIFECYCLE_CONSENT_ENV,
    LIFECYCLE_CONSENT_VALUE,
)
from pi2x.cli.main import _build_parser
from pi2x.memory import ProjectMemory


def _dispatch(*argv):
    """Run the agents command handler through the real parser."""
    args = _build_parser().parse_args(list(argv))
    from pi2x.cli.commands import agents as agents_module

    return agents_module.execute(args)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    memory = ProjectMemory(tmp_path)
    return memory


def test_agents_classes_lists_62_with_mur_ids(workspace, capsys):
    assert _dispatch("agents", "classes") == 0
    out = capsys.readouterr().out
    assert "MUR-BASE-001" in out and "MUR-EXT-062" in out
    assert len(out.strip().splitlines()) == 62


def test_agents_gap_outputs_detection(workspace, capsys):
    assert _dispatch("agents", "gap", "security threat model review") == 0
    out = capsys.readouterr().out
    detection = json.loads(out)
    assert detection["gap"] is False


def test_agents_dynamic_list_empty(workspace, capsys):
    assert _dispatch("agents", "dynamic", "list") == 0
    assert "no dynamic agents" in capsys.readouterr().out


def test_create_requires_lifecycle_consent(workspace, capsys, monkeypatch, tmp_path):
    monkeypatch.delenv(LIFECYCLE_CONSENT_ENV, raising=False)
    instructions = tmp_path / "instructions.md"
    instructions.write_text("Own Rust tasks. Report evidence.", encoding="utf-8")
    with pytest.raises(ValueError, match="consent"):
        _dispatch(
            "agents", "dynamic", "create",
            "--name", "Rust Specialist",
            "--specialization", "rust cargo systems programming",
            "--description", "Rust implementation specialist.",
            "--instructions-file", str(instructions),
            "--capabilities", "rust,cargo,systems",
        )


def test_create_with_consent_persists(workspace, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv(LIFECYCLE_CONSENT_ENV, LIFECYCLE_CONSENT_VALUE)
    instructions = tmp_path / "instructions.md"
    instructions.write_text("Own Rust tasks. Report evidence.", encoding="utf-8")
    assert _dispatch(
        "agents", "dynamic", "create",
        "--name", "Rust Systems Specialist",
        "--specialization", "rust cargo systems programming",
        "--description", "Rust implementation specialist.",
        "--instructions-file", str(instructions),
        "--capabilities", "rust,cargo,systems",
    ) == 0
    out = capsys.readouterr().out
    assert "Created dynamic agent" in out
    rows = workspace.store.execute(
        "SELECT COUNT(*) c FROM agent_registry WHERE origin='dynamic'"
    )
    assert rows[0]["c"] == 1


def test_archive_and_reactivate_require_consent(workspace, capsys, monkeypatch):
    monkeypatch.setenv(LIFECYCLE_CONSENT_ENV, LIFECYCLE_CONSENT_VALUE)
    from pi2x.lifecycle import AgentLifecycleManager

    manager = AgentLifecycleManager(workspace)
    from pi2x.registry import AgentRegistry

    manager.ensure_permanent_roster(AgentRegistry(
        Path(__file__).resolve().parents[1] / "agents"
    ))
    agent = manager.create_dynamic({
        "name": "Rust Systems Specialist",
        "specialization": "rust cargo systems programming",
        "description": "Rust specialist.",
        "system_instructions": "Own Rust tasks.",
        "capability_profile": ["rust"],
        "evaluation_criteria": ["cargo test passes"],
    }, actor="test")
    monkeypatch.delenv(LIFECYCLE_CONSENT_ENV, raising=False)
    with pytest.raises(ValueError, match="consent"):
        _dispatch("agents", "dynamic", "archive", agent["id"])
    monkeypatch.setenv(LIFECYCLE_CONSENT_ENV, LIFECYCLE_CONSENT_VALUE)
    assert _dispatch(
        "agents", "dynamic", "archive", agent["id"], "--reason", "done"
    ) == 0
    assert _dispatch(
        "agents", "dynamic", "reactivate", agent["id"]
    ) == 0
    out = capsys.readouterr().out
    assert "Reactivated" in out


def test_agents_history_shows_lifecycle(workspace, capsys):
    from pi2x.lifecycle import AgentLifecycleManager
    from pi2x.registry import AgentRegistry

    manager = AgentLifecycleManager(workspace)
    manager.ensure_permanent_roster(AgentRegistry(
        Path(__file__).resolve().parents[1] / "agents"
    ))
    assert _dispatch("agents", "history", "backend_engineer") == 0
    out = capsys.readouterr().out
    assert "register" in out


def test_agents_assignments_empty(workspace, capsys):
    assert _dispatch("agents", "assignments") == 0
    assert "no assignments" in capsys.readouterr().out
