import asyncio
import json
import subprocess
import sys
import threading
from pathlib import Path

from pi2x.core.engine import AgentEngine
from pi2x.core.orchestrator import Orchestrator
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / "agents"


def _tool_call(call_id, name, arguments):
    return {
        "tool_calls": [{
            "id": call_id,
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }],
    }


def _delivery_plan(source_path, test_path):
    return {
        "summary": "Implement the requested behavior and verify it in the sample repository.",
        "requirements": [{
            "id": "REQ-E2E-01",
            "statement": "The requested behavior works and is covered by a passing regression test.",
            "acceptance_criteria": ["The public behavior matches the requested result."],
            "verification": "Run the isolated project pytest suite and inspect its exit code.",
        }],
        "tasks": [
            {
                "id": "T-IMPLEMENT",
                "agent": "backend_engineer",
                "title": "Implement requested behavior",
                "description": "Inspect the current implementation and make the smallest correct change.",
                "requirement_ids": ["REQ-E2E-01"],
                "acceptance_criteria": ["Implementation matches the requested behavior."],
                "depends_on": [],
                "files": [source_path],
                "verification": "Inspect diff and run focused tests.",
            },
            {
                "id": "T-TEST",
                "agent": "unit_test_engineer",
                "title": "Run regression tests",
                "description": "Execute the sample repository's regression suite and inspect the result.",
                "requirement_ids": ["REQ-E2E-01"],
                "acceptance_criteria": ["All sample project tests pass."],
                "depends_on": ["T-IMPLEMENT"],
                "files": [test_path],
                "verification": "python -m pytest -q",
            },
            {
                "id": "T-REVIEW",
                "agent": "code_reviewer",
                "title": "Review the change",
                "description": "Review the implementation and test evidence for correctness and regressions.",
                "requirement_ids": ["REQ-E2E-01"],
                "acceptance_criteria": ["No known regression remains."],
                "depends_on": ["T-IMPLEMENT", "T-TEST"],
                "files": [],
                "verification": "Inspect the diff and test evidence.",
            },
        ],
    }


class ScriptedProvider:
    def __init__(self, plan, source_path, old_source, new_source):
        self.steps = [
            {"content": json.dumps(plan)},
            _tool_call("read", "workspace_read", {"path": source_path}),
            _tool_call("preview", "workspace_preview_write", {
                "path": source_path,
                "content": new_source,
                "requirement_id": "REQ-E2E-01",
            }),
            _tool_call("write", "workspace_write", {
                "path": source_path,
                "content": new_source,
                "requirement_id": "REQ-E2E-01",
            }),
            {"content": "Implementation completed.\nOVERALL_STATUS: PASS"},
            _tool_call("test", "run_command", {"command": "python -m pytest -q"}),
            {"content": "Regression command passed.\nOVERALL_STATUS: PASS"},
            {"content": "Review found no remaining issue.\nOVERALL_STATUS: PASS"},
            {"content": "All requirements checked against recorded evidence.\nOVERALL_STATUS: PASS"},
        ]
        self.calls = []
        self.old_source = old_source

    def chat(self, messages, tools=None, temperature=0.1):
        self.calls.append(messages)
        if not self.steps:
            raise AssertionError("Workflow requested more provider calls than scripted")
        response = self.steps.pop(0)
        if response.get("tool_calls") and response["tool_calls"][0]["function"]["name"] == "workspace_preview_write":
            assert self.old_source.splitlines()[0] in json.dumps(messages)
        return response


def _run_delivery(
    monkeypatch, tmp_path, task_text, source_name, test_name, old_source,
    new_source, *, via_cli=False, capsys=None,
):
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "true")
    monkeypatch.setenv("PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES")
    monkeypatch.setenv("PI2X_COMMANDS_ENABLED", "true")
    monkeypatch.setenv("PI2X_COMMANDS_CONSENT", "I_ALLOW_WORKSPACE_COMMANDS")
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "extended-execution")

    source_path = tmp_path / source_name
    test_path = tmp_path / test_name
    source_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text(old_source, encoding="utf-8")

    test_path.write_text(_test_source(test_name), encoding="utf-8")
    baseline = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert baseline.returncode != 0, "The seeded regression must fail before PI²: X runs."

    plan = _delivery_plan(source_name, test_name)
    provider = ScriptedProvider(plan, source_name, old_source, new_source)
    workspace = Workspace(
        tmp_path,
        write_enabled=True,
        permission_level="extended-execution",
        allowed_commands=["python"],
    )
    engine = AgentEngine(
        provider,
        AgentRegistry(AGENTS),
        workspace,
        (AGENTS / "BOSS.md").read_text(encoding="utf-8"),
        max_parallel_agents=1,
    )
    if via_cli:
        from pi2x.cli.commands import run as cli_run
        from pi2x.cli.main import main

        monkeypatch.setattr(cli_run, "build_engine", lambda: (engine, None))
        monkeypatch.setattr(sys, "argv", [
            "pi2x", "run", *task_text.split(),
            "--workspace", str(tmp_path), "--parallel", "1",
        ])
        assert main() == 0
        result = json.loads(capsys.readouterr().out)
    else:
        result = asyncio.run(Orchestrator(engine).run(task_text, parallel=1))
    return engine, provider, result


def _test_source(test_name):
    if test_name == "tests/test_math_utils.py":
        return (
            "from math_utils import multiply\n\n"
            "def test_multiply_uses_product():\n"
            "    assert multiply(3, 4) == 12\n"
        )
    return (
        "from greeting import greeting\n\n"
        "def test_greeting_supports_custom_suffix():\n"
        "    assert greeting('Ada', suffix='?') == 'Hello, Ada?'\n"
    )


def test_e2e_a_cli_repairs_broken_python_project(monkeypatch, tmp_path, capsys):
    old_source = "def multiply(left, right):\n    return left + right\n"
    new_source = "def multiply(left, right):\n    return left * right\n"
    workspace = tmp_path / "broken-python-project"
    workspace.mkdir()
    engine, provider, result = _run_delivery(
        monkeypatch, workspace,
        "Repair the broken multiplication behavior and run its regression tests.",
        "math_utils.py", "tests/test_math_utils.py", old_source, new_source,
        via_cli=True, capsys=capsys,
    )

    assert result["status"] == "awaiting_verification"
    assert result["release_status"] == "NOT_VERIFIED"
    assert result["completed"]["T-TEST"]["tool_evidence"][0]["passed"] is True
    assert result["completed"]["T-TEST"]["tool_evidence"][0]["returncode"] == 0
    assert (workspace / "math_utils.py").read_text(encoding="utf-8") == new_source
    assert not provider.steps
    assert engine.memory.resume(result["session_id"])["status"] == "awaiting_verification"


def test_e2e_b_engine_implements_feature_in_existing_project(monkeypatch, tmp_path):
    old_source = "def greeting(name):\n    return f'Hello, {name}'\n"
    new_source = (
        "def greeting(name, suffix='!'):\n"
        "    return f'Hello, {name}{suffix}'\n"
    )
    workspace = tmp_path / "existing-python-project"
    workspace.mkdir()
    engine, provider, result = _run_delivery(
        monkeypatch, workspace,
        "Add optional punctuation control to the existing greeting function and test it.",
        "greeting.py", "tests/test_greeting.py", old_source, new_source,
    )

    assert result["status"] == "awaiting_verification"
    assert result["completed"]["T-TEST"]["tool_evidence"][0]["passed"] is True
    assert (workspace / "greeting.py").read_text(encoding="utf-8") == new_source
    assert provider.steps == []
    assert engine.memory.work_history(agent_id="unit_test_engineer")


def test_e2e_e_unsafe_workspace_write_is_denied_and_audited(monkeypatch, tmp_path):
    monkeypatch.delenv("PI2X_WRITES_ENABLED", raising=False)
    monkeypatch.delenv("PI2X_WRITES_CONSENT", raising=False)
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "extended-execution")
    workspace = Workspace(tmp_path, write_enabled=True, permission_level="extended-execution")
    provider = ScriptedProvider.__new__(ScriptedProvider)
    provider.calls = []
    provider.old_source = ""
    provider.steps = [
        _tool_call("unsafe", "workspace_write", {
            "path": "unauthorized.txt",
            "content": "must not be written",
            "requirement_id": "REQ-E2E-01",
        }),
        {"content": "The requested write was blocked.\nOVERALL_STATUS: BLOCKED"},
    ]
    engine = AgentEngine(
        provider, AgentRegistry(AGENTS), workspace, "Boss prompt",
    )
    requirement_token = engine._active_requirements.set(("REQ-E2E-01",))
    files_token = engine._active_files.set(("unauthorized.txt",))
    evidence = []
    evidence_token = engine._active_evidence.set(evidence)
    progress = {"task_id": "T-UNSAFE", "tool_calls": 0, "evidence": evidence}
    progress_token = engine._active_task_progress.set(progress)
    try:
        report = asyncio.run(engine._chat([{"role": "user", "content": "Try writing the file"}]))
    finally:
        engine._active_requirements.reset(requirement_token)
        engine._active_files.reset(files_token)
        engine._active_evidence.reset(evidence_token)
        engine._active_task_progress.reset(progress_token)

    audit_entries = [
        json.loads(line)
        for line in (tmp_path / ".pi2x" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    approval_request = next(
        entry for entry in audit_entries
        if entry["operation"] == "approval_request"
    )
    denial = next(entry for entry in audit_entries if entry["operation"] == "workspace_write")
    assert approval_request["decision"] == "pending"
    assert "workspace_write" in approval_request["reason"]
    assert denial["decision"] == "deny"
    assert not (tmp_path / "unauthorized.txt").exists()
    assert evidence[0]["tool"] == "workspace_write"
    assert "disabled" in evidence[0]["result"].casefold()
    assert "OVERALL_STATUS: BLOCKED" in report


def test_e2e_d_interrupts_persists_and_recovers_task(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "true")
    monkeypatch.setenv("PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES")
    monkeypatch.setenv("PI2X_COMMANDS_ENABLED", "true")
    monkeypatch.setenv("PI2X_COMMANDS_CONSENT", "I_ALLOW_WORKSPACE_COMMANDS")
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "extended-execution")
    old_source = "def multiply(left, right):\n    return left + right\n"
    new_source = "def multiply(left, right):\n    return left * right\n"
    (tmp_path / "math_utils.py").write_text(old_source, encoding="utf-8")
    test_path = tmp_path / "tests" / "test_math_utils.py"
    test_path.parent.mkdir()
    test_path.write_text(_test_source("tests/test_math_utils.py"), encoding="utf-8")
    plan = _delivery_plan("math_utils.py", "tests/test_math_utils.py")

    class BlockingProvider:
        def __init__(self):
            self.started = threading.Event()
            self.release = threading.Event()
            self.calls = 0

        def chat(self, messages, tools=None, temperature=0.1):
            self.calls += 1
            if self.calls == 1:
                return {"content": json.dumps(plan)}
            self.started.set()
            self.release.wait(timeout=15)
            return {"content": "Stopped provider call.\nOVERALL_STATUS: INCOMPLETE"}

    interrupted_provider = BlockingProvider()
    registry = AgentRegistry(AGENTS)
    workspace = Workspace(
        tmp_path, write_enabled=True, permission_level="extended-execution",
        allowed_commands=["python"],
    )
    interrupted_engine = AgentEngine(
        interrupted_provider, registry, workspace,
        (AGENTS / "BOSS.md").read_text(encoding="utf-8"),
        max_parallel_agents=1,
    )

    async def cancel_running_workflow():
        workflow = asyncio.create_task(
            interrupted_engine.run("Repair multiplication", session_id="e2e-interrupted")
        )
        assert await asyncio.to_thread(interrupted_provider.started.wait, 10)
        workflow.cancel()
        interrupted_provider.release.set()
        try:
            await workflow
        except asyncio.CancelledError:
            return
        raise AssertionError("Workflow cancellation should propagate after checkpointing")

    asyncio.run(cancel_running_workflow())
    saved = interrupted_engine.memory.resume("e2e-interrupted")
    assert saved["status"] == "interrupted"
    assert saved["task_progress"]["T-IMPLEMENT"]["state"] == "interrupted"
    assert (tmp_path / "math_utils.py").read_text(encoding="utf-8") == old_source

    recovery_provider = ScriptedProvider(
        plan, "math_utils.py", old_source, new_source,
    )
    recovery_provider.steps = recovery_provider.steps[1:]
    recovery_engine = AgentEngine(
        recovery_provider, registry,
        Workspace(
            tmp_path, write_enabled=True, permission_level="extended-execution",
            allowed_commands=["python"],
        ),
        (AGENTS / "BOSS.md").read_text(encoding="utf-8"),
        max_parallel_agents=1,
        memory=interrupted_engine.memory,
    )
    result = asyncio.run(recovery_engine.run("ignored on resume", session_id="e2e-interrupted"))

    assert result["status"] == "awaiting_verification"
    assert result["completed"]["T-IMPLEMENT"]["recovered"] is True
    assert result["completed"]["T-IMPLEMENT"]["agent"] == "recovery_specialist"
    assert result["completed"]["T-TEST"]["tool_evidence"][0]["passed"] is True
    assert (tmp_path / "math_utils.py").read_text(encoding="utf-8") == new_source
