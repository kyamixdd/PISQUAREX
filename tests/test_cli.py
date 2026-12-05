from __future__ import annotations

import importlib
import json
import sys
from types import SimpleNamespace

from pi2x.cli import main


def test_no_arguments_launches_tui(monkeypatch):
    calls = []
    from pi2x import tui
    monkeypatch.setattr(tui.Pi2xTUI, "run", lambda self: calls.append("launched"))
    monkeypatch.setattr(sys, "argv", ["pi2x"])
    assert main() == 0
    assert calls == ["launched"]


def test_version(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["pi2x", "--version"])
    try:
        main()
    except SystemExit as exc:
        assert exc.code == 0
    assert "pi2x 1.0.0 (modulus)" in capsys.readouterr().out.lower()


def test_bare_session_command_defaults_to_list():
    cli_module = importlib.import_module("pi2x.cli.main")
    args = cli_module._build_parser().parse_args(["session"])
    assert args.action == "list"


def test_session_resume_uses_saved_objective(monkeypatch, tmp_path, capsys):
    module = importlib.import_module("pi2x.cli.commands.session")
    server = importlib.import_module("pi2x.server")
    calls = []

    class Engine:
        async def run(self, task, parallel, session_id):
            calls.append((task, parallel, session_id))
            return {"status": "resumed"}

    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    checkpoint = tmp_path / ".pi2x" / "sessions" / "session-1.json"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_text(
        json.dumps({"payload": {"task": "Continue implementation"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(server, "build_engine", lambda: (Engine(), None))

    cli_module = importlib.import_module("pi2x.cli.main")
    args = cli_module._build_parser().parse_args(["session", "resume", "session-1", "--parallel", "2"])
    assert module.execute(args) == 0
    assert calls == [("Continue implementation", 2, "session-1")]
    assert json.loads(capsys.readouterr().out)["status"] == "resumed"


def test_session_resume_rejects_path_traversal(monkeypatch, tmp_path):
    module = importlib.import_module("pi2x.cli.commands.session")
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    args = SimpleNamespace(action="resume", session_id="../outside", parallel=None)
    try:
        module.execute(args)
    except ValueError as exc:
        assert "valid session ID" in str(exc)
    else:
        raise AssertionError("Session resume must reject path traversal")


def test_verify_loads_requirements_from_saved_plan(monkeypatch, tmp_path, capsys):
    from pi2x.cli.commands.verify import execute

    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    session_file = tmp_path / ".pi2x" / "sessions" / "verify-1.json"
    session_file.parent.mkdir(parents=True)
    session_file.write_text(
        json.dumps({
            "payload": {
                "plan": {
                    "requirements": [{
                        "id": "REQ-001",
                        "statement": "Feature works",
                        "acceptance_criteria": ["Boundary case is covered"],
                    }]
                }
            }
        }),
        encoding="utf-8",
    )

    assert execute(SimpleNamespace(session_id="verify-1")) == 0

    output = capsys.readouterr().out
    report = json.loads(output.split("\nIndependent evidence", 1)[0])
    assert report["total"] == 1
    assert report["release_status"] == "NOT_VERIFIED"
    assert report["requirements"][0]["requirement_id"] == "REQ-001"
    assert "Boundary case is covered" in report["requirements"][0]["criterion"]


def test_agents_list_uses_registry_without_provider(monkeypatch, capsys):
    module = importlib.import_module("pi2x.cli.commands.agents")
    registry = SimpleNamespace(all=lambda: [SimpleNamespace(id="backend_engineer", name="Backend Engineer")])
    monkeypatch.setattr(module, "_resolve_home", lambda: __import__("pathlib").Path("."))
    monkeypatch.setattr(module, "AgentRegistry", lambda path: registry)
    monkeypatch.setattr(sys, "argv", ["pi2x", "agents", "list"])
    assert main() == 0
    assert "backend_engineer" in capsys.readouterr().out


def test_agents_show_prints_full_role_prompt(monkeypatch, capsys):
    module = importlib.import_module("pi2x.cli.commands.agents")
    registry = SimpleNamespace(get=lambda agent_id: SimpleNamespace(prompt=f"Prompt for {agent_id}"))
    monkeypatch.setattr(module, "_resolve_home", lambda: __import__("pathlib").Path("."))
    monkeypatch.setattr(module, "AgentRegistry", lambda path: registry)
    monkeypatch.setattr(sys, "argv", ["pi2x", "agents", "show", "security_engineer"])
    assert main() == 0
    assert "Prompt for security_engineer" in capsys.readouterr().out


def test_run_passes_task_and_session(monkeypatch, capsys):
    module = importlib.import_module("pi2x.cli.commands.run")
    calls = []
    class Engine:
        async def run(self, task, parallel, session_id):
            calls.append((task, parallel, session_id))
            return {"status": "NOT_VERIFIED"}
    monkeypatch.setattr(module, "build_engine", lambda: (Engine(), None))
    monkeypatch.setattr(sys, "argv", ["pi2x", "run", "continue", "the", "task", "--parallel", "3", "--session-id", "session-1"])
    assert main() == 0
    assert calls == [("continue the task", 3, "session-1")]
    assert json.loads(capsys.readouterr().out)["status"] == "NOT_VERIFIED"


def test_mcp_command_delegates_to_server(monkeypatch):
    calls = []
    server = importlib.import_module("pi2x.server")
    monkeypatch.setattr(server, "main", lambda: calls.append("started"))
    monkeypatch.setattr(sys, "argv", ["pi2x", "mcp"])
    assert main() == 0
    assert calls == ["started"]


def test_core_package_exports_engine_and_orchestrator():
    from pi2x.core import AgentEngine, Orchestrator
    assert AgentEngine.__name__ == "AgentEngine"
    assert Orchestrator.__name__ == "Orchestrator"


def test_config_reports_mcp_servers_once(monkeypatch, tmp_path, capsys):
    module = importlib.import_module("pi2x.cli.commands.config")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "team.toml").write_text(
        '[mcp]\nenabled = true\n[[mcp.servers]]\nname = "docs"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(module, "_resolve_home", lambda: tmp_path)

    assert module.execute(SimpleNamespace()) == 0

    assert capsys.readouterr().out.count("mcp_servers") == 1
