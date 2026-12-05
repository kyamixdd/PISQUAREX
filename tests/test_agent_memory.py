"""Per-agent memory namespaces, shared network, and evaluation (ACs 1,2,5,7,11)."""
from pathlib import Path

import pytest

from pi2x.lifecycle import AgentLifecycleManager
from pi2x.memory import ProjectMemory
from pi2x.registry import AgentRegistry

AGENTS_DIR = Path(__file__).resolve().parents[1] / "agents"


@pytest.fixture
def memory(tmp_path):
    return ProjectMemory(tmp_path)


@pytest.fixture
def manager(memory):
    mgr = AgentLifecycleManager(memory)
    mgr.ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    return mgr


# AC1: all 50 permanent agents get separate namespaces
def test_permanent_agents_have_separate_namespaces(memory, manager):
    memory.agent_memory.remember_agent(
        "backend_engineer", "Backend lesson: always parameterize SQL",
        category="semantic", status="verified",
    )
    memory.agent_memory.remember_agent(
        "frontend_engineer", "Frontend lesson: focus rings must stay visible",
        category="semantic",
    )
    backend = memory.agent_memory.retrieve_for_agent("backend_engineer", "SQL lesson")
    frontend = memory.agent_memory.retrieve_for_agent("frontend_engineer", "SQL lesson")
    assert backend and "parameterize SQL" in backend[0]["content"]
    assert backend[0]["origin"] == "personal"
    # Frontend agent cannot see backend's private memory
    assert all("parameterize SQL" not in r["content"] for r in frontend)


def test_dynamic_agents_get_namespaces(memory, manager):
    agent = manager.create_dynamic({
        "name": "Rust Specialist", "specialization": "rust cargo systems",
        "description": "Rust work.", "system_instructions": "Own Rust tasks.",
        "capability_profile": ["rust"], "evaluation_criteria": ["cargo test"],
    }, actor="test")
    memory.agent_memory.remember_agent(
        agent["id"], "Rust lesson: prefer borrow checker over clones",
        category="procedural", status="verified",
    )
    hits = memory.agent_memory.retrieve_for_agent(agent["id"], "borrow checker")
    assert hits and "borrow checker" in hits[0]["content"]


def test_remember_agent_requires_agent_id(memory):
    with pytest.raises(ValueError, match="agent_id"):
        memory.agent_memory.remember_agent("", "orphan memory")


# AC7: verified-only publish with provenance
def test_publish_refuses_unverified(memory):
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "Unverified claim: ORM X is slow", category="semantic",
    )
    with pytest.raises(ValueError, match="verified"):
        memory.agent_memory.publish("backend_engineer", rec["id"])


def test_publish_verified_with_provenance(memory):
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "Verified: index fixed the slow query",
        category="semantic", status="verified",
    )
    result = memory.agent_memory.publish(
        "backend_engineer", rec["id"], task_id="T-77"
    )
    assert result["visibility"] == "shared"
    assert result["origin_agent"] == "backend_engineer"
    assert result["published_from_task"] == "T-77"


def test_publish_refuses_non_owner(memory):
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "Verified fact", category="semantic", status="verified",
    )
    with pytest.raises(ValueError, match="does not belong"):
        memory.agent_memory.publish("frontend_engineer", rec["id"])


def test_shared_retrieval_across_agents_with_demotion(memory):
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "Shared verified deadlock fix technique",
        category="procedural", status="verified",
    )
    memory.agent_memory.publish("backend_engineer", rec["id"], task_id="T-1")
    # Another agent retrieves it as shared knowledge
    hits = memory.agent_memory.retrieve_for_agent(
        "database_engineer", "deadlock fix technique", limit=5
    )
    assert hits and any(
        h["origin"] == "shared" and "deadlock" in h["content"] for h in hits
    )
    # Unpublish retracts it
    memory.agent_memory.unpublish("backend_engineer", rec["id"])
    assert memory.agent_memory.retrieve_shared("deadlock fix") == []


def test_own_published_memory_stays_personal(memory):
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "Own shared technique", category="procedural",
        status="verified",
    )
    memory.agent_memory.publish("backend_engineer", rec["id"])
    hits = memory.agent_memory.retrieve_for_agent("backend_engineer", "shared technique")
    assert hits and hits[0]["origin"] == "personal"


# AC11: bounded retrieval + feedback
def test_retrieval_is_bounded(memory, manager):
    for i in range(40):
        memory.agent_memory.remember_agent(
            "backend_engineer", f"pattern number {i} retry logic",
            category="procedural",
        )
    hits = memory.agent_memory.retrieve_for_agent(
        "backend_engineer", "retry logic patterns", limit=6
    )
    assert len(hits) <= 6


def test_retrieval_feedback_records_usage(memory):
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "useful pattern for pagination", category="procedural",
    )
    memory.agent_memory.record_retrieval_feedback(
        [rec["id"]], "backend_engineer", "T-9", used_ids={rec["id"]}
    )
    memory.agent_memory.record_retrieval_feedback(
        [rec["id"]], "backend_engineer", "T-10", used_ids=set()
    )
    stats = memory.agent_memory.memory_stats("backend_engineer")
    assert stats["feedback"]["retrievals"] == 2
    assert stats["feedback"]["used"] == 1
    assert stats["feedback"]["hit_rate"] == 0.5


# Stats, evolution, export
def test_memory_stats_breakdown(memory):
    memory.agent_memory.remember_agent(
        "backend_engineer", "semantic fact", category="semantic", status="verified",
    )
    memory.agent_memory.remember_agent(
        "backend_engineer", "failure lesson", category="failure",
    )
    stats = memory.agent_memory.memory_stats("backend_engineer")
    assert stats["total"] == 2
    assert stats["by_category"]["semantic"] == 1
    assert stats["by_category"]["failure"] == 1
    assert stats["by_status"]["verified"] == 1


def test_evolution_history_from_config_versions(memory, manager):
    agent = manager.create_dynamic({
        "name": "Evolving Specialist", "specialization": "evolution testing",
        "description": "Test evolution.", "system_instructions": "v1 instructions.",
        "capability_profile": ["evolution"], "evaluation_criteria": ["works"],
    }, actor="test")
    manager.reactivate(agent["id"], actor="test") if False else None
    manager.archive(agent["id"], reason="done")
    manager.reactivate(agent["id"], actor="test")
    history = memory.agent_memory.evolution_history(agent["id"])
    assert len(history) >= 2  # creation snapshot + reactivation snapshot


def test_export_agent_json_and_markdown(memory, tmp_path):
    memory.agent_memory.remember_agent(
        "backend_engineer", "exported lesson", category="semantic",
    )
    memory.record_work_history({
        "session_id": "s1", "task_id": "T-1", "agent_id": "backend_engineer",
        "objective": "export test", "outcome": "PARTIALLY_VERIFIED",
    })
    json_out = memory.agent_memory.export_agent("backend_engineer", fmt="json")
    assert "exported lesson" in json_out
    md_path = tmp_path / "career.md"
    memory.agent_memory.export_agent(
        "backend_engineer", fmt="markdown", out_path=md_path
    )
    content = md_path.read_text(encoding="utf-8")
    assert "Agent Career" in content and "backend_engineer" in content
    assert "exported lesson" in content


def test_evaluation_summary_project_wide(memory):
    rec = memory.agent_memory.remember_agent(
        "backend_engineer", "some knowledge", category="semantic",
    )
    memory.agent_memory.record_retrieval_feedback(
        [rec["id"]], "backend_engineer", "T-1", used_ids={rec["id"]}
    )
    summary = memory.agent_memory.evaluation_summary()
    assert summary["agents_with_memory"] >= 1
    assert summary["feedback"]["retrievals"] >= 1
