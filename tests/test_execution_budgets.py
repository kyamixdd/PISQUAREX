import asyncio
import time
from pathlib import Path

import pytest

from pi2x.core.engine import AgentEngine, ExecutionBudgetExceeded
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace

AGENTS = Path(__file__).resolve().parents[1] / "agents"


def _engine(tmp_path, provider, **limits):
    return AgentEngine(
        provider, AgentRegistry(AGENTS), Workspace(tmp_path), "Boss prompt", **limits
    )


def test_tool_invocation_cap_is_checkpointed(tmp_path):
    class Provider:
        def chat(self, messages, tools=None):
            return {"tool_calls": [
                {"id": "1", "function": {"name": "workspace_list", "arguments": "{}"}},
                {"id": "2", "function": {"name": "workspace_list", "arguments": "{}"}},
            ]}

    engine = _engine(tmp_path, Provider(), max_tool_invocations=1)
    engine._run_started_at = time.monotonic()
    engine._run_checkpoint = {"session_id": "tool-budget"}

    with pytest.raises(ExecutionBudgetExceeded, match="tool-invocation budget"):
        asyncio.run(engine._chat([{"role": "user", "content": "list"}]))

    saved = engine.memory.resume("tool-budget")
    assert saved["execution_budget"]["tool_invocations"] == 1


def test_model_cost_cap_uses_provider_reported_cost(tmp_path):
    class Provider:
        def chat(self, messages, tools=None):
            return {"content": "done", "usage": {"cost_usd": 0.03}}

    engine = _engine(tmp_path, Provider(), max_model_cost_usd=0.01)
    engine._run_started_at = time.monotonic()
    engine._run_checkpoint = {"session_id": "cost-budget"}

    with pytest.raises(ExecutionBudgetExceeded, match="cost budget exceeded"):
        asyncio.run(engine._chat([{"role": "user", "content": "work"}]))

    assert engine.memory.resume("cost-budget")["execution_budget"]["model_cost_usd"] == 0.03


def test_cost_cap_fails_closed_when_cost_cannot_be_measured(tmp_path):
    class Provider:
        def chat(self, messages, tools=None):
            return {"content": "done", "usage": {"prompt_tokens": 10}}

    engine = _engine(tmp_path, Provider(), max_model_cost_usd=1.0)
    engine._run_started_at = time.monotonic()

    with pytest.raises(ExecutionBudgetExceeded, match="cost data.*unavailable"):
        asyncio.run(engine._chat([{"role": "user", "content": "work"}]))


def test_runtime_limit_stops_before_provider_call(tmp_path):
    class Provider:
        called = False

        def chat(self, messages, tools=None):
            self.called = True
            return {"content": "unexpected"}

    provider = Provider()
    engine = _engine(tmp_path, provider, max_runtime_seconds=1)
    engine._run_started_at = time.monotonic() - 2

    with pytest.raises(ExecutionBudgetExceeded, match="Maximum workflow runtime"):
        asyncio.run(engine._chat([{"role": "user", "content": "work"}]))
    assert provider.called is False


def test_zero_repair_attempts_blocks_without_reassigning(tmp_path):
    class Provider:
        def chat(self, messages, tools=None):
            raise AssertionError("No recovery call should be made")

    engine = _engine(tmp_path, Provider(), max_repair_attempts=0)
    engine._run_checkpoint = {"session_id": "no-repair"}
    progress = {"task_id": "T1", "assigned_agent": "backend_engineer", "recovery_attempts": 0}

    result = asyncio.run(engine._recover_task(
        {"id": "T1", "agent": "backend_engineer"}, {}, progress, "blocked"
    ))

    assert result["status"] == "recovery_failed"
    assert result["recovery_attempts"] == 0


def test_greeting_routes_directly_to_chat(tmp_path):
    class Provider:
        def chat(self, messages, tools=None, temperature=0.1):
            return {"content": "Hello! How can I help?", "tool_calls": []}

    engine = _engine(tmp_path, Provider())

    result = asyncio.run(engine.run("hi"))

    assert result["status"] == "completed"
    assert result["result"] == "Hello! How can I help?"


def test_model_semantics_classify_project_status_as_chat(tmp_path):
    class Provider:
        def chat(self, messages, tools=None, temperature=0.1):
            if tools is not None:
                return {"content": "The project is available for analysis.", "tool_calls": []}
            return {"content": '{"mode":"chat","reason":"status question"}', "tool_calls": []}

    engine = _engine(tmp_path, Provider())

    result = asyncio.run(engine.run("What's the current state of this repository?"))

    assert result["status"] == "completed"


def test_model_semantics_classify_repair_request_as_workflow(tmp_path, monkeypatch):
    class Provider:
        def chat(self, messages, tools=None, temperature=0.1):
            return {"content": '{"mode":"workflow","reason":"user requests repair"}', "tool_calls": []}

    engine = _engine(tmp_path, Provider())
    called = []

    async def workflow(*args):
        called.append(args)
        return {"status": "complete"}

    monkeypatch.setattr(engine, "_run_workflow", workflow)

    result = asyncio.run(engine.run("Please bring this repository back to a healthy state"))

    assert result == {"status": "complete"}
    assert called


def test_project_status_question_routes_to_direct_chat(tmp_path):
    class Provider:
        def chat(self, messages, tools=None, temperature=0.1):
            return {"content": "The project is available for analysis.", "tool_calls": []}

    engine = _engine(tmp_path, Provider())

    result = asyncio.run(engine.run("What's going on with my project?"))

    assert result["status"] == "completed"
    assert "project" in result["result"].lower()


def test_plan_shaped_direct_response_routes_to_workflow(tmp_path, monkeypatch):
    class Provider:
        def chat(self, messages, tools=None, temperature=0.1):
            return {"content": '{"summary":"Redesign","requirements":[{"id":"REQ-001"}],"tasks":[{"id":"T-01","agent":"frontend_engineer"}]}' , "tool_calls": []}

    engine = _engine(tmp_path, Provider())

    async def workflow(*args):
        return {"status": "complete"}

    async def classify(_task):
        return "chat"

    engine._classify_intent = classify
    monkeypatch.setattr(engine, "_run_workflow", workflow)

    result = asyncio.run(engine.run("redesign my website"))

    assert result == {"status": "complete"}


def test_explicit_action_routes_to_workflow(tmp_path, monkeypatch):
    engine = _engine(tmp_path, provider=None)
    called = []

    async def workflow(*args):
        called.append(args)
        return {"status": "complete"}

    monkeypatch.setattr(engine, "_run_workflow", workflow)

    result = asyncio.run(engine.run("Fix the failing test"))

    assert result == {"status": "complete"}
    assert called


def test_run_cleanup_continues_after_browser_close_failure(tmp_path, monkeypatch):
    engine = _engine(tmp_path, provider=None)
    engine.owns_memory = True
    calls = []

    async def workflow(*args):
        return {"status": "complete"}

    async def fail_browser_close():
        calls.append("browser")
        raise RuntimeError("browser close failed")

    async def close_mcp():
        calls.append("mcp")

    def stop_processes():
        calls.append("processes")

    close_memory = engine.memory.close

    def close_owned_memory():
        calls.append("memory")
        close_memory()

    monkeypatch.setattr(engine, "_run_workflow", workflow)
    monkeypatch.setattr(engine.browser, "close", fail_browser_close)
    monkeypatch.setattr(engine.mcp_manager, "close", close_mcp)
    monkeypatch.setattr(engine.workspace, "stop_started_processes", stop_processes)
    monkeypatch.setattr(engine.memory, "close", close_owned_memory)

    result = asyncio.run(engine.run("test cleanup"))

    assert result == {"status": "complete"}
    assert calls == ["browser", "mcp", "processes", "memory"]