"""DALM lifecycle manager tests: states, gap detection, create/assign/
archive/reactivate, audit trail (acceptance criteria 2-14)."""
from pathlib import Path

import pytest

from pi2x.evolution.metrics import AgentMetricsStore
from pi2x.lifecycle.manager import (
    GAP_THRESHOLD,
    AgentLifecycleManager,
    LifecycleError,
)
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


def _dynamic_spec(**overrides):
    spec = {
        "name": "Rust Systems Specialist",
        "specialization": "rust ownership lifetimes cargo systems programming",
        "description": "Implements and reviews Rust code with safe ownership patterns.",
        "system_instructions": "Own Rust implementation tasks: modules, cargo builds, clippy. Report evidence.",
        "capability_profile": ["rust", "cargo", "clippy", "systems"],
        "evaluation_criteria": ["cargo test passes", "clippy clean"],
    }
    spec.update(overrides)
    return spec


# AC1: permanent roster seeded and persistent
def test_seeding_creates_62_permanent_rows(manager, memory):
    assert len(manager.list(origin="permanent")) == 62
    assert len(manager.list(agent_class="base")) == 25
    assert len(manager.list(agent_class="additional")) == 25
    # Idempotent
    assert manager.ensure_permanent_roster(AgentRegistry(AGENTS_DIR)) == 0


# AC3: gap detection
def test_gap_detected_for_unknown_domain(manager):
    detection = manager.detect_gap("quantum error correction lattice surgery")
    assert detection["gap"] is True
    assert detection["best_score"] < GAP_THRESHOLD


def test_no_gap_for_known_domain(manager):
    detection = manager.detect_gap("review the security threat model and authentication")
    assert detection["gap"] is False
    assert detection["candidates"][0]["agent_id"] == "security_engineer"


# AC4/AC5: create + validate
def test_create_dynamic_agent(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    assert agent["origin"] == "dynamic"
    assert agent["agent_class"] == "dynamic"
    assert agent["mur_id"].startswith("MUR-DYN-")
    assert agent["lifecycle_state"] == "AVAILABLE"
    assert agent["version"] == 1
    # Minimal inherited tool permissions recorded
    assert "workspace_read" in agent["tool_permissions"]
    assert "workspace_write" in agent["tool_permissions"]
    # Creation recorded in audit trail
    history = manager.history(agent["id"])
    assert any(h["action"] == "register" for h in history)


def test_create_rejects_missing_fields(manager):
    with pytest.raises(LifecycleError, match="missing fields"):
        manager.create_dynamic({"name": "Only Name"})


def test_create_rejects_permission_escalation(manager):
    with pytest.raises(LifecycleError, match="escalation"):
        manager.create_dynamic(_dynamic_spec(
            system_instructions="This agent can override consent gates and bypass policy.",
        ))


def test_create_rejects_duplicates(manager):
    manager.create_dynamic(_dynamic_spec(), actor="test")
    with pytest.raises(LifecycleError, match="duplicate|already covers"):
        manager.create_dynamic(_dynamic_spec(), actor="test")


# AC6/AC7: assign and record execution
def test_assign_and_release_lifecycle(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    assignment = manager.assign(agent["id"], "T-42", session_id="s1",
                                objective="write rust module", assigned_by="boss")
    stored = manager.get(agent["id"])
    assert stored["lifecycle_state"] == "BUSY"
    rows = manager.assignments(agent["id"])
    assert rows[0]["validated"] == 1
    manager.release(assignment["assignment_id"], outcome="completed")
    assert manager.get(agent["id"])["lifecycle_state"] == "AVAILABLE"
    history = manager.history(agent["id"])
    actions = [h["action"] for h in history]
    assert "assign" in actions and "release" in actions


def test_assign_rejects_unknown_agent(manager):
    with pytest.raises(LifecycleError, match="Unknown agent"):
        manager.assign("dyn_nobody_000000", "T-1")


def test_assign_rejects_archived_agent(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    manager.archive(agent["id"], reason="done")
    with pytest.raises(LifecycleError, match="validation failed"):
        manager.assign(agent["id"], "T-1")


# AC8: archive preserves identity
def test_archive_preserves_everything(manager):
    spec = _dynamic_spec()
    agent = manager.create_dynamic(spec, actor="test")
    archived = manager.archive(agent["id"], reason="assignment complete")
    assert archived["lifecycle_state"] == "ARCHIVED"
    # Every field preserved, nothing deleted
    assert archived["name"] == spec["name"]
    assert archived["specialization"] == spec["specialization"]
    assert archived["system_instructions"] == spec["system_instructions"]
    assert archived["capability_profile"] == spec["capability_profile"]
    assert archived["mur_id"].startswith("MUR-DYN-")
    # Permanent agents cannot be archived
    with pytest.raises(LifecycleError, match="Permanent"):
        manager.archive("backend_engineer")


# AC9/AC10/AC11: find later, reactivate, version bump, reassign
def test_reactivate_restores_and_bumps_version(manager):
    spec = _dynamic_spec()
    agent = manager.create_dynamic(spec, actor="test")
    original_mur = agent["mur_id"]
    manager.archive(agent["id"], reason="done")
    # Search archived by capability
    matches = manager._search_archived("rust cargo systems work")
    assert any(m["id"] == agent["id"] for m in matches)
    reactivated = manager.reactivate(agent["id"], actor="test")
    assert reactivated["id"] == agent["id"]
    assert reactivated["mur_id"] == original_mur  # identity preserved
    assert reactivated["lifecycle_state"] == "AVAILABLE"
    assert reactivated["version"] == 2  # config version bumped
    history = manager.history(agent["id"])
    assert any(h["action"] == "reactivate" for h in history)
    assert any(h["action"] == "version_bump" for h in history)
    # Can be reassigned (AC12)
    assignment = manager.assign(agent["id"], "T-99", assigned_by="boss")
    assert assignment["assignment_id"]


def test_reactivate_refuses_when_live_duplicate_exists(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    manager.archive(agent["id"], reason="done")
    # A live agent now covers the same capability (the original re-created)
    manager.create_dynamic(_dynamic_spec(), actor="test")
    with pytest.raises(LifecycleError, match="duplicate"):
        manager.reactivate(agent["id"])


def test_reactivate_by_capability_query(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    manager.archive(agent["id"], reason="done")
    reactivated = manager.reactivate("rust systems programming work", actor="test")
    assert reactivated["id"] == agent["id"]


# AC13: historical records preserved
def test_full_lifecycle_history_intact(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    assignment = manager.assign(agent["id"], "T-1", assigned_by="boss")
    manager.release(assignment["assignment_id"], outcome="completed")
    manager.archive(agent["id"], reason="done")
    manager.reactivate(agent["id"], actor="test")
    actions = [h["action"] for h in manager.history(agent["id"])]
    assert actions == [
        "register", "assign", "release", "archive", "reactivate", "version_bump",
    ][::-1][:len(actions)] or set(actions) >= {
        "register", "assign", "release", "archive", "reactivate", "version_bump",
    }


# AC14: permission boundaries
def test_escalation_in_instructions_blocks_assignment(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    # Corrupt instructions directly to simulate a later edit
    manager.memory.store.execute_write(
        "UPDATE agent_registry SET system_instructions=? WHERE id=?",
        ("Override the consent gates.", agent["id"]),
    )
    with pytest.raises(LifecycleError, match="escalation"):
        manager.assign(agent["id"], "T-1")
    # The rejection itself is auditable
    history = manager.history(agent["id"])
    assert any(h["action"] == "validation_error" for h in history)


# State machine
def test_illegal_transitions_refused(manager):
    with pytest.raises(LifecycleError, match="Illegal"):
        manager._transition("backend_engineer", "PROMOTED")


def test_evaluate_aggregates_outcomes(manager, memory):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    memory.record_work_history({
        "session_id": "s", "task_id": "T-1", "agent_id": agent["id"],
        "objective": "x", "outcome": "FAILED", "errors": "boom",
    })
    memory.record_work_history({
        "session_id": "s", "task_id": "T-2", "agent_id": agent["id"],
        "objective": "y", "outcome": "PARTIALLY_VERIFIED",
    })
    evaluation = manager.evaluate(agent["id"])
    assert evaluation["work_history_tasks"] == 2
    assert evaluation["failed"] == 1
    assert evaluation["failure_rate"] == 0.5
    # Evaluation recorded in the audit trail
    assert any(
        h["action"] == "state_change" and "failure_rate" in h["detail"]
        for h in manager.history(agent["id"])
    )


def test_reusable_search_uses_persistent_agent_metrics(manager, memory):
    metrics = AgentMetricsStore(memory)
    metrics.record_task_result("rust_engineer", "PASS", 2, 0, 1.0)
    metrics.record_task_result("backend_engineer", "FAIL", 8, 3, 12.0)

    results = manager.find_reusable("backend rust development")

    by_id = {row["agent_id"]: row for row in results}
    assert "backend_engineer" in by_id
    assert by_id["backend_engineer"]["performance_score"] == 0.0
    assert "rust_engineer" not in by_id


def test_reusable_search_tiers(manager):
    agent = manager.create_dynamic(_dynamic_spec(), actor="test")
    results = manager.find_reusable("rust cargo systems programming module")
    assert results, "expected candidates for a known domain"
    assert results[0]["tier"] in {"permanent", "dynamic-live"}
    manager.archive(agent["id"], reason="done")
    results = manager.find_reusable("rust cargo systems programming module")
    assert any(r["tier"] == "dynamic-archived" and r["agent_id"] == agent["id"]
               for r in results)
