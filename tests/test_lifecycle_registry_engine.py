"""Registry dynamic-agent resolution + engine integration + TUI modal tests."""
import asyncio
from pathlib import Path

import pytest

from pi2x.core.engine import AgentEngine
from pi2x.lifecycle import AgentLifecycleManager, DynamicAgentSource
from pi2x.memory import ProjectMemory
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace

AGENTS_DIR = Path(__file__).resolve().parents[1] / "agents"


class FakeProvider:
    """Canned chat responses: plan then task PASS (pattern from test_engine_plan)."""

    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None, temperature=0.1):
        self.calls += 1
        if self.calls == 1:
            plan = {
                "summary": "Use a dynamic specialist",
                "requirements": [{
                    "id": "REQ-001",
                    "statement": "Rust module implemented",
                    "acceptance_criteria": ["module compiles"],
                    "verification": "cargo test",
                }],
                "tasks": [{
                    "id": "T-1",
                    "agent": "DYNAMIC_ID",
                    "title": "Implement Rust module",
                    "description": "write the module",
                    "requirement_ids": ["REQ-001"],
                    "acceptance_criteria": ["module compiles"],
                    "depends_on": [],
                    "files": [],
                    "verification": "cargo test",
                }, {
                    "id": "T-2",
                    "agent": "code_reviewer",
                    "title": "Independent review",
                    "description": "review the module",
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
            import json
            return {"role": "assistant", "content": json.dumps(plan)}
        return {
            "role": "assistant",
            "content": "Task done.\nOVERALL_STATUS: PASS",
        }


@pytest.fixture
def memory(tmp_path):
    return ProjectMemory(tmp_path)


def _dynamic_spec():
    return {
        "name": "Rust Systems Specialist",
        "specialization": "rust ownership lifetimes cargo systems programming",
        "description": "Implements and reviews Rust code.",
        "system_instructions": "Own Rust implementation tasks. Report evidence.",
        "capability_profile": ["rust", "cargo", "systems"],
        "evaluation_criteria": ["cargo test passes"],
    }


def test_registry_resolves_dynamic_agents(memory):
    manager = AgentLifecycleManager(memory)
    manager.ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    registry = AgentRegistry(AGENTS_DIR, dynamic_source=DynamicAgentSource(memory))
    # Dynamic id visible through ids()/get()/all()
    assert agent["id"] in registry.ids()
    resolved = registry.get(agent["id"])
    assert resolved.id == agent["id"]
    # Constitution prepended like permanent roles
    assert "Engineering Constitution" in resolved.prompt
    assert agent["id"] in {a.id for a in registry.all()}
    # Permanent ids still work
    assert "backend_engineer" in registry.ids()


def test_archived_dynamic_hidden_from_registry(memory):
    manager = AgentLifecycleManager(memory)
    manager.ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    registry = AgentRegistry(AGENTS_DIR, dynamic_source=DynamicAgentSource(memory))
    assert agent["id"] in registry.ids()
    manager.archive(agent["id"], reason="done")
    assert agent["id"] not in registry.ids()
    with pytest.raises(KeyError):
        registry.get(agent["id"])


def test_engine_plans_with_dynamic_agent(memory, tmp_path):
    manager = AgentLifecycleManager(memory)
    manager.ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    provider = FakeProvider()
    # First call returns the plan; swap the dynamic id in.
    original_chat = provider.chat

    def chat_with_dynamic_id(messages, tools=None, temperature=0.1):
        result = original_chat(messages, tools, temperature)
        if isinstance(result.get("content"), str):
            result["content"] = result["content"].replace(
                "DYNAMIC_ID", agent["id"]
            )
        return result

    provider.chat = chat_with_dynamic_id
    workspace = Workspace(tmp_path, write_enabled=False)
    registry = AgentRegistry(AGENTS_DIR, dynamic_source=DynamicAgentSource(memory))
    boss = (AGENTS_DIR / "BOSS.md").read_text(encoding="utf-8")
    engine = AgentEngine(provider, registry, workspace, boss, memory=memory)
    result = asyncio.run(engine.run("implement a rust module"))
    # The dynamic agent executed a task and its result was recorded.
    assert result["status"] in {"awaiting_verification", "partial"}
    assert any(
        entry["agent_id"] == agent["id"]
        for entry in memory.work_history(agent_id=agent["id"])
    )


def test_engine_rejects_archived_dynamic_in_plan(memory, tmp_path):
    manager = AgentLifecycleManager(memory)
    manager.ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    manager.archive(agent["id"], reason="done")
    registry = AgentRegistry(AGENTS_DIR, dynamic_source=DynamicAgentSource(memory))
    provider = FakeProvider()
    original_chat = provider.chat

    def chat_with_archived_id(messages, tools=None, temperature=0.1):
        result = original_chat(messages, tools, temperature)
        if isinstance(result.get("content"), str):
            result["content"] = result["content"].replace(
                "DYNAMIC_ID", agent["id"]
            )
        return result

    provider.chat = chat_with_archived_id
    workspace = Workspace(tmp_path, write_enabled=False)
    boss = (AGENTS_DIR / "BOSS.md").read_text(encoding="utf-8")
    engine = AgentEngine(provider, registry, workspace, boss, memory=memory)
    with pytest.raises(RuntimeError, match="unregistered agent"):
        asyncio.run(engine.run("implement a rust module"))


def test_workforce_modal_mounts_with_eight_tabs(tmp_path):
    from pi2x.tui import WorkforceModal

    registry = AgentRegistry(AGENTS_DIR)
    app = WorkforceModal(registry)
    assert len(WorkforceModal.TABS) == 8
    assert [t[0] for t in WorkforceModal.TABS] == [
        "base", "additional", "dynamic", "archived",
        "assignments", "performance", "history", "memory",
    ]
    # Tab content renders without exceptions
    content = app._tab_content()
    assert isinstance(content, str)
    assert "backend_engineer" in content
