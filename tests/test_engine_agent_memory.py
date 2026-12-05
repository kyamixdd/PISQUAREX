"""Engine integration: agent-scoped retrieval, failure lessons, feedback (ACs 5, 6, 11)."""
import asyncio
import json
from pathlib import Path

import pytest

from pi2x.core.engine import AgentEngine
from pi2x.lifecycle import AgentLifecycleManager
from pi2x.memory import ProjectMemory
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace

AGENTS_DIR = Path(__file__).resolve().parents[1] / "agents"


class FakeProvider:
    def __init__(self, plan_agent="backend_engineer"):
        self.calls = 0
        self.plan_agent = plan_agent
        self.tool_calls_made = 0

    def chat(self, messages, tools=None, temperature=0.1):
        self.calls += 1
        if self.calls == 1:
            plan = {
                "summary": "Implement backend fix",
                "requirements": [{
                    "id": "REQ-001",
                    "statement": "Fix works",
                    "acceptance_criteria": ["tests pass"],
                    "verification": "pytest",
                }],
                "tasks": [{
                    "id": "T-1",
                    "agent": self.plan_agent,
                    "title": "Implement backend fix",
                    "description": "fix the pagination retry logic",
                    "requirement_ids": ["REQ-001"],
                    "acceptance_criteria": ["fix applied"],
                    "depends_on": [],
                    "files": [],
                    "verification": "pytest",
                }, {
                    "id": "T-2",
                    "agent": "code_reviewer",
                    "title": "Independent review",
                    "description": "review the fix",
                    "requirement_ids": ["REQ-001"],
                    "acceptance_criteria": ["review recorded"],
                    "depends_on": ["T-1"],
                    "files": [],
                    "verification": "inspect diff",
                }, {
                    "id": "T-3",
                    "agent": "build_release_verifier",
                    "title": "Final gate",
                    "description": "verify",
                    "requirement_ids": ["REQ-001"],
                    "acceptance_criteria": ["evidence recorded"],
                    "depends_on": ["T-1", "T-2"],
                    "files": [],
                    "verification": "inspect evidence",
                }],
            }
            return {"role": "assistant", "content": json.dumps(plan)}
        # Task execution: report PASS
        return {
            "role": "assistant",
            "content": "Task done.\nOVERALL_STATUS: PASS",
        }


@pytest.fixture
def memory(tmp_path):
    memory = ProjectMemory(tmp_path)
    AgentLifecycleManager(memory).ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    return memory


def _run_engine(memory, tmp_path, provider=None):
    provider = provider or FakeProvider()
    workspace = Workspace(tmp_path, write_enabled=False)
    registry = AgentRegistry(AGENTS_DIR)
    boss = (AGENTS_DIR / "BOSS.md").read_text(encoding="utf-8")
    engine = AgentEngine(provider, registry, workspace, boss, memory=memory)
    return engine, asyncio.run(engine.run("fix the pagination retry logic"))


# AC5: agents retrieve their own relevant experience
def test_task_context_contains_agent_scoped_memory(memory, tmp_path):
    memory.agent_memory.remember_agent(
        "backend_engineer", "pagination lesson: use cursor pagination not offsets",
        category="procedural", status="verified",
    )
    # Another agent's private memory that must NOT leak into the context
    memory.agent_memory.remember_agent(
        "frontend_engineer", "frontend secret: private css convention",
        category="semantic",
    )
    _, result = _run_engine(memory, tmp_path)
    assert result["status"] in {"awaiting_verification", "partial"}
    # Find the recorded work history: the task ran with backend context.
    history = memory.work_history(agent_id="backend_engineer")
    assert history, "backend task should be recorded"
    # The engine's context is not stored verbatim, but the agent's own
    # memory retrieval is observable via feedback rows.
    feedback = memory.store.execute(
        "SELECT * FROM memory_feedback WHERE agent_id='backend_engineer'"
    )
    assert feedback, "retrieval feedback should be recorded for the scoped retrieval"


def test_other_agents_private_memory_not_retrieved(memory, tmp_path):
    memory.agent_memory.remember_agent(
        "frontend_engineer", "unique-frontend-marker private convention",
        category="semantic",
    )
    _, result = _run_engine(memory, tmp_path)
    assert result["status"] in {"awaiting_verification", "partial"}
    # The backend task's retrieval should never have pulled the frontend
    # agent's private memory: no feedback row for its id.
    frontend_rows = memory.store.execute(
        """SELECT f.* FROM memory_feedback f JOIN memories m ON m.id=f.memory_id
           WHERE m.content LIKE '%unique-frontend-marker%'"""
    )
    assert not frontend_rows


# AC6: agents learn from failure in their own namespace
def test_failure_lessons_carry_agent_id(memory, tmp_path):
    from pi2x.evolution import ExperienceRecorder

    recorder = ExperienceRecorder(memory)
    recorder.record_failure_lesson("T-99", "backend_engineer", "timeout on retry loop")
    rows = memory.store.execute(
        "SELECT * FROM memories WHERE agent_id='backend_engineer' AND category='failure'"
    )
    assert rows and "timeout on retry loop" in rows[0]["content"]
    # And it's retrievable by that agent only
    hits = memory.agent_memory.retrieve_for_agent("backend_engineer", "timeout retry")
    assert hits and "timeout" in hits[0]["content"]
    other = memory.agent_memory.retrieve_for_agent("frontend_engineer", "timeout retry")
    assert all("timeout on retry loop" not in r["content"] for r in other)


# AC11: feedback rows recorded after a workflow run
def test_feedback_recorded_after_workflow(memory, tmp_path):
    memory.agent_memory.remember_agent(
        "backend_engineer", "retry pattern: exponential backoff",
        category="procedural", status="verified",
    )
    _, result = _run_engine(memory, tmp_path)
    assert result["status"] in {"awaiting_verification", "partial"}
    feedback = memory.store.execute(
        "SELECT COUNT(*) c FROM memory_feedback"
    )[0]["c"]
    assert feedback >= 1


# Tool-scoped memory during tasks
def test_memory_remember_tool_scopes_to_active_agent(memory, tmp_path):
    engine, _ = _run_engine(memory, tmp_path)
    # Simulate a tool call as if made during a backend task
    token = engine._active_agent.set("backend_engineer")
    try:
        record = engine._tool("memory_remember", {
            "content": "learned during task: backoff formula",
            "category": "procedural",
        })
    finally:
        engine._active_agent.reset(token)
    assert record["agent_id"] == "backend_engineer"
    hits = memory.agent_memory.retrieve_for_agent(
        "backend_engineer", "backoff formula"
    )
    assert hits


def test_memory_retrieve_tool_scopes_to_active_agent(memory, tmp_path):
    memory.agent_memory.remember_agent(
        "backend_engineer", "scoped retrieval target pattern",
        category="semantic",
    )
    engine, _ = _run_engine(memory, tmp_path)
    token = engine._active_agent.set("backend_engineer")
    try:
        results = engine._tool("memory_retrieve", {"query": "scoped retrieval target"})
    finally:
        engine._active_agent.reset(token)
    assert results and "scoped retrieval target" in results[0]["content"]
