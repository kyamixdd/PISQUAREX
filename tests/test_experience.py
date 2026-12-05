import pytest

from pi2x.evolution import AgentMetricsStore, ExperienceRecorder
from pi2x.memory import ProjectMemory


@pytest.fixture
def memory(tmp_path):
    return ProjectMemory(tmp_path)


def test_task_outcome_mapping(memory):
    recorder = ExperienceRecorder(memory)
    task = {"id": "T-1", "title": "fix", "description": "fix bug",
            "requirement_ids": ["REQ-001"]}
    # Agent-reported PASS without command evidence: NOT_VERIFIED
    recorder.record_task("s1", task, "backend_engineer", "PASS",
                         [{"tool": "workspace_read"}], 2, 1.0)
    rows = memory.work_history(agent_id="backend_engineer")
    assert rows[0]["outcome"] == "NOT_VERIFIED"
    # With run_command evidence: PARTIALLY_VERIFIED
    recorder.record_task("s1", task, "backend_engineer", "PASS",
                         [{"tool": "run_command", "result": "3 passed"}], 3, 2.0)
    rows = memory.work_history(agent_id="backend_engineer")
    assert rows[0]["outcome"] == "PARTIALLY_VERIFIED"
    # FAIL maps to FAILED
    recorder.record_task("s1", task, "backend_engineer", "FAIL", [], 1, 1.0,
                         errors="test failed")
    rows = memory.work_history(agent_id="backend_engineer")
    assert rows[0]["outcome"] == "FAILED"


def test_recorder_never_raises_and_logs_storage_errors(memory, monkeypatch, caplog):
    recorder = ExperienceRecorder(memory)

    def boom(*args, **kwargs):
        raise RuntimeError("db exploded")

    monkeypatch.setattr(memory, "record_work_history", boom)
    # Must not raise
    assert recorder.record_workflow_start("s1", "obj") is None
    assert "Failed to record workflow start experience" in caplog.text
    recorder.record_workflow_end("s1", "partial", {"T-1": "err"}, 1.0)
    assert recorder.record_task("s1", {"id": "T-1"}, "a", "PASS", [], 0, 0) is None


def test_metrics_aggregation_and_recommendation(memory):
    recorder = ExperienceRecorder(memory)
    metrics = AgentMetricsStore(memory)
    for status in ("PASS", "PASS", "FAIL"):
        recorder.record_task("s1", {"id": "T", "title": "", "description": ""},
                             "code_reviewer", status, [], 2, 1.0)
        metrics.record_task_result("code_reviewer", status, 2, 0, 1.0)
    metrics.record_task_result("code_reviewer", "FAIL", 2, 1, 1.0,
                               recovery_used=True)
    snap = metrics.snapshot()["code_reviewer"]
    assert snap["tasks_total"] == 4
    assert snap["tasks_pass"] == 2
    assert snap["pass_rate"] == 0.5
    ranked = metrics.recommend(["code_reviewer", "unknown_agent"])
    assert ranked[0][0] in {"code_reviewer", "unknown_agent"}
    # unknown agents get neutral 0.5
    assert dict(ranked)["unknown_agent"] == 0.5


def test_model_call_token_usage_without_cost_is_estimated(memory):
    recorder = memory.agent_memory
    recorder.remember_agent("model_specialist", "temporary test record")
    memory.record_model_call(
        "m-tokens", purpose="task", usage_estimated=True,
        tokens_in=25, tokens_out=10,
    )
    rows = memory.store.execute(
        "SELECT usage_estimated, cost_usd FROM model_calls WHERE model=?",
        ("m-tokens",),
    )
    assert rows[0]["usage_estimated"] == 1
    assert float(rows[0]["cost_usd"]) == 0.0


def test_model_call_recording_estimated_vs_real(memory):
    recorder = ExperienceRecorder(memory)
    recorder.record_model_call("m1", "plan", "s1", 0.5,
                               {"prompt_tokens": 10, "completion_tokens": 5})
    recorder.record_model_call("m1", "task", "s1", 0.5, None)
    summary = memory.model_usage_summary()
    assert summary[0]["calls"] == 2
    assert summary[0]["estimated_calls"] == 2
    assert summary[0]["tin"] == 10


def test_extract_lessons_prioritizes_failures(memory):
    recorder = ExperienceRecorder(memory)
    task = {"id": "T-9", "title": "t", "description": "d"}
    recorder.record_task("s1", task, "a1", "FAIL", [], 1, 1.0, errors="boom")
    recorder.record_task("s1", {"id": "T-10", "title": "", "description": ""},
                         "a1", "PASS", [], 1, 1.0)
    lessons = recorder.extract_lessons(session_id="s1")
    assert len(lessons) == 1
    assert lessons[0]["task_id"] == "T-9"


def test_enriched_work_history_fields_persist(tmp_path):
    memory = ProjectMemory(tmp_path)
    memory.record_work_history({
        "session_id": "s1", "task_id": "T-5", "agent_id": "backend_engineer",
        "objective": "fix deadlock", "outcome": "PARTIALLY_VERIFIED",
        "project_id": "demo-project",
        "initial_findings": "lock acquired in reverse order",
        "decisions": "switch to ordered lock acquisition",
        "successful_approaches": "ordering + timeout",
        "failed_approaches": "retry without ordering",
    })
    rows = memory.work_history(agent_id="backend_engineer")
    assert rows[0]["project_id"] == "demo-project"
    assert rows[0]["initial_findings"] == "lock acquired in reverse order"
    assert rows[0]["decisions"] == "switch to ordered lock acquisition"
    assert rows[0]["successful_approaches"] == "ordering + timeout"
    assert rows[0]["failed_approaches"] == "retry without ordering"


def test_experience_record_task_defaults_enrichment(tmp_path):
    from pi2x.evolution import ExperienceRecorder

    memory = ProjectMemory(tmp_path)
    recorder = ExperienceRecorder(memory)
    recorder.record_task("s1", {"id": "T-1", "title": "t", "description": "d"},
                         "backend_engineer", "PASS", [], 1, 1.0)
    rows = memory.work_history(agent_id="backend_engineer")
    assert rows[0]["project_id"] == ""  # defaults, no plan fields present
    assert rows[0]["initial_findings"] == ""


def test_project_id_recorded_from_task(tmp_path):
    from pi2x.evolution import ExperienceRecorder

    memory = ProjectMemory(tmp_path)
    recorder = ExperienceRecorder(memory)
    recorder.record_task("s1", {"id": "T-1", "title": "t", "description": "d",
                                "project_id": "my-project"},
                         "backend_engineer", "PASS", [], 1, 1.0)
    rows = memory.work_history(agent_id="backend_engineer")
    assert rows[0]["project_id"] == "my-project"
