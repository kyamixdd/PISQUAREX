import asyncio
import json
from pathlib import Path

from pi2x.engine import AgentEngine
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace


def build_engine(tmp_path, provider):
    root = Path(__file__).resolve().parents[1]
    registry = AgentRegistry(root / "agents")
    engine = AgentEngine(provider, registry, Workspace(tmp_path), "Boss prompt")
    engine.workspace.requirement_ids = {"REQ-001"}
    return engine


def one_task_plan():
    return {
        "summary": "recover one task",
        "requirements": [{"id": "REQ-001", "statement": "Feature"}],
        "tasks": [{
            "id": "T1",
            "agent": "backend_engineer",
            "title": "Implement the feature",
            "description": "Complete the assigned feature",
            "requirement_ids": ["REQ-001"],
            "acceptance_criteria": ["Feature works"],
            "depends_on": [],
            "files": ["src/feature.py"],
            "verification": "Run focused tests",
        }],
    }


def test_resume_reassigns_in_progress_task_with_saved_evidence(tmp_path):
    class ResumeEngine(AgentEngine):
        async def plan(self, task):
            raise AssertionError("A saved plan should be reused")

        async def execute_task(self, task, prior, *, agent_id=None, recovery_context=None, progress=None):
            assert agent_id == "recovery_specialist"
            assert recovery_context["last_known_progress"]["last_tool"] == "workspace_write"
            assert recovery_context["last_known_progress"]["tool_evidence"][0]["tool"] == "workspace_write"
            progress["state"] = "reported"
            progress["overall_status"] = "PASS"
            progress["last_report"] = "OVERALL_STATUS: PASS"
            self._save_task_progress(progress)
            return {
                "task_id": task["id"],
                "agent": agent_id,
                "status": "agent_reported",
                "overall_status": "PASS",
                "result": progress["last_report"],
                "tool_evidence": progress["evidence"],
                "verification": "NOT_INDEPENDENTLY_VERIFIED",
            }

    engine = ResumeEngine(
        provider=object(),
        registry=AgentRegistry(Path(__file__).resolve().parents[1] / "agents"),
        workspace=Workspace(tmp_path),
        boss_prompt="Boss prompt",
    )
    engine.memory.checkpoint("resume-session", {
        "task": "Implement the feature",
        "plan": one_task_plan(),
        "pending": ["T1"],
        "completed": {},
        "failed": {},
        "status": "running",
        "task_progress": {
            "T1": {
                "task_id": "T1",
                "original_agent": "backend_engineer",
                "assigned_agent": "backend_engineer",
                "recovery_attempts": 0,
                "tool_calls": 1,
                "last_tool": "workspace_write",
                "evidence": [{"tool": "workspace_write", "result": "{\"path\":\"src/feature.py\"}"}],
                "state": "running",
            },
        },
    })

    result = asyncio.run(engine.run("ignored", session_id="resume-session"))

    assert result["completed"]["T1"]["recovered"] is True
    assert result["completed"]["T1"]["original_agent"] == "backend_engineer"
    assert result["status"] == "awaiting_verification"
    assert result["release_status"] == "NOT_VERIFIED"


def test_interrupted_recovery_continues_same_bounded_attempt(tmp_path):
    class ResumeRecoveryEngine(AgentEngine):
        async def plan(self, task):
            raise AssertionError("A saved plan should be reused")

        async def execute_task(self, task, prior, *, agent_id=None, recovery_context=None, progress=None):
            assert agent_id == "recovery_specialist"
            assert recovery_context["recovery_attempt"] == 1
            progress["state"] = "reported"
            progress["overall_status"] = "PASS"
            progress["last_report"] = "OVERALL_STATUS: PASS"
            self._save_task_progress(progress)
            return {
                "task_id": task["id"],
                "agent": agent_id,
                "status": "agent_reported",
                "overall_status": "PASS",
                "result": progress["last_report"],
                "tool_evidence": progress["evidence"],
                "verification": "NOT_INDEPENDENTLY_VERIFIED",
            }

    engine = ResumeRecoveryEngine(
        provider=object(),
        registry=AgentRegistry(Path(__file__).resolve().parents[1] / "agents"),
        workspace=Workspace(tmp_path),
        boss_prompt="Boss prompt",
    )
    engine.memory.checkpoint("recovery-session", {
        "task": "Implement the feature",
        "plan": one_task_plan(),
        "pending": ["T1"],
        "completed": {},
        "failed": {},
        "status": "running",
        "task_progress": {
            "T1": {
                "task_id": "T1",
                "original_agent": "backend_engineer",
                "assigned_agent": "recovery_specialist",
                "recovery_attempts": 1,
                "recovery_reason": "Original agent stopped.",
                "tool_calls": 2,
                "last_tool": "workspace_read",
                "evidence": [],
                "state": "running",
            },
        },
    })

    result = asyncio.run(engine.run("ignored", session_id="recovery-session"))

    assert result["completed"]["T1"]["recovered"] is True
    assert result["completed"]["T1"]["recovery_attempts"] == 1


def test_tool_results_are_checkpointed_during_task_execution(tmp_path):
    class ToolThenPassProvider:
        def __init__(self):
            self.calls = 0

        def chat(self, messages, tools=None):
            self.calls += 1
            if self.calls == 1:
                return {"tool_calls": [{
                    "id": "call-1",
                    "function": {"name": "workspace_list", "arguments": "{}"},
                }]}
            return {"content": "All criteria verified from tool evidence.\nOVERALL_STATUS: PASS"}

    engine = build_engine(tmp_path, ToolThenPassProvider())
    engine._run_checkpoint = {
        "session_id": "tool-checkpoint",
        "task_progress": {},
        "pending": ["T1"],
        "completed": {},
        "failed": {},
        "status": "running",
    }
    task = one_task_plan()["tasks"][0]
    progress = {
        "task_id": "T1",
        "original_agent": "backend_engineer",
        "assigned_agent": "backend_engineer",
        "recovery_attempts": 0,
        "tool_calls": 0,
        "evidence": [],
        "state": "running",
    }

    result = asyncio.run(engine.execute_task(task, {}, progress=progress))
    saved = engine.memory.resume("tool-checkpoint")["task_progress"]["T1"]

    assert result["overall_status"] == "PASS"
    assert saved["tool_calls"] == 1
    assert saved["last_tool"] == "workspace_list"
    assert isinstance(json.loads(saved["evidence"][0]["result"])["result"], str)


def test_recovery_error_redacts_endpoint_credentials():
    error = AgentEngine._safe_error(
        "request failed: https://user:private-pass@example.test/api?token=private-token"
    )

    assert "private-pass" not in error
    assert "private-token" not in error
    assert "[REDACTED]" in error
