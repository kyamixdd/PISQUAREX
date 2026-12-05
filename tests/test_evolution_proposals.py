"""Evolution proposal lifecycle and experiment isolation tests."""
import pytest

from pi2x.evolution.experiments import IsolatedExperiment
from pi2x.evolution.proposals import ProposalError, ProposalManager
from pi2x.evolution.versioning import VersionManager
from pi2x.memory import ProjectMemory


@pytest.fixture
def memory(tmp_path):
    return ProjectMemory(tmp_path)


@pytest.fixture
def manager(memory):
    return ProposalManager(memory)


def _make_promotable(manager, proposal_id):
    """Walk a proposal draft -> experimenting -> evaluated -> review."""
    manager.transition(proposal_id, "experimenting")
    manager.transition(
        proposal_id, "evaluated",
        evidence=[{"kind": "note", "text": "sandbox run done"}],
    )
    manager.transition(
        proposal_id, "review",
        evidence=[{"kind": "benchmark", "vs_baseline_delta": 0.05}],
    )


def test_full_happy_path_lifecycle(manager, memory):
    pid = manager.create(
        "Better planning prompt", "agent_prompt:BOSS",
        "Raise plan validity rate by 10%",
        baseline_ref="selftest:v1", rollback_ref="snap-1",
    )
    _make_promotable(manager, pid)
    assert manager.get(pid)["state"] == "review"


def test_experimenting_requires_baseline_and_rollback(manager):
    pid = manager.create("No baseline", "x", "objective here")
    with pytest.raises(ProposalError, match="baseline"):
        manager.transition(pid, "experimenting")


def test_review_requires_benchmark_evidence(manager, memory):
    pid = manager.create(
        "T", "x", "objective", baseline_ref="b", rollback_ref="r",
    )
    manager.transition(pid, "experimenting")
    manager.transition(pid, "evaluated")
    with pytest.raises(ProposalError, match="benchmark"):
        manager.transition(pid, "review", evidence=[{"kind": "note"}])


def test_illegal_transitions_refused(manager):
    pid = manager.create("T", "x", "objective")
    with pytest.raises(ProposalError, match="Illegal"):
        manager.transition(pid, "promoted")
    with pytest.raises(ProposalError, match="Illegal"):
        manager.transition(pid, "review")


def test_rejected_is_terminal(manager, memory):
    pid = manager.create("T", "x", "objective")
    manager.transition(pid, "rejected")
    with pytest.raises(ProposalError, match="Illegal"):
        manager.transition(pid, "experimenting")


def test_experiment_sandbox_is_contained(memory):
    pid = ProposalManager(memory).create("Sandbox test", "x", "objective here")
    experiment = IsolatedExperiment(memory, pid)
    root = experiment.setup()
    assert ".pi2x" in str(root) and "experiments" in str(root)
    # Writes stay inside
    target = experiment.write_file("agents/test.md", "draft prompt v2")
    assert str(root) in str(target)
    # Outside writes refused
    with pytest.raises(ValueError, match="sandbox"):
        experiment.write_file("../../escape.md", "nope")
    experiment.finish([{"benchmark": "selftest", "overall": 0.9}])
    experiment.cleanup()
    assert not root.exists()


def test_experiment_root_outside_state_dir_refused(memory, tmp_path):
    outside = tmp_path / "elsewhere"
    with pytest.raises(ValueError, match="Experiment root"):
        IsolatedExperiment(memory, "prop-abc", root=outside)


def test_rollback_restores_snapshot(memory, tmp_path):
    home = tmp_path / "home"
    (home / "agents").mkdir(parents=True)
    prompt = home / "agents" / "demo.md"
    prompt.write_text("# v1 prompt", encoding="utf-8")
    versions = VersionManager(memory, home=home)
    snap = versions.snapshot("agent_prompt", "demo")
    prompt.write_text("# v2 mutated", encoding="utf-8")
    versions.rollback(snap)
    assert "v1 prompt" in prompt.read_text(encoding="utf-8")
