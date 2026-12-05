import asyncio
import json
from pathlib import Path

import pytest

from pi2x.engine import AgentEngine
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace, WorkspaceError


class Provider:
    def __init__(self, payload): self.payload = payload
    def chat(self, messages, tools=None): return {"content": json.dumps(self.payload)}

def engine(tmp_path, payload):
    registry=AgentRegistry(Path(__file__).resolve().parents[1]/"agents")
    return AgentEngine(Provider(payload),registry,Workspace(tmp_path),"Boss prompt")

def sample_plan():
    return {"summary":"test plan","requirements":[{"id":"REQ-001","statement":"feature","acceptance_criteria":["observable behavior"],"verification":"pytest"}],"tasks":[
        {"id":"T1","agent":"backend_engineer","title":"implement","description":"implement behavior","requirement_ids":["REQ-001"],"acceptance_criteria":["behavior implemented"],"depends_on":[],"files":["src/feature.py"],"verification":"pytest"},
        {"id":"T2","agent":"unit_test_engineer","title":"test","description":"test implementation","requirement_ids":["REQ-001"],"acceptance_criteria":["test passes"],"depends_on":["T1"],"files":["tests/test_x.py"],"verification":"pytest"},
        {"id":"T3","agent":"code_reviewer","title":"review","description":"review changes","requirement_ids":["REQ-001"],"acceptance_criteria":["review findings reported"],"depends_on":["T1","T2"],"files":[],"verification":"inspect diff"},
        {"id":"T4","agent":"build_release_verifier","title":"final verification","description":"verify evidence","requirement_ids":["REQ-001"],"acceptance_criteria":["all required evidence checked"],"depends_on":["T1","T2","T3"],"files":[],"verification":"independent gate"}
    ]}

def test_plan_accepts_complete_requirement_trace(tmp_path):
    e=engine(tmp_path,sample_plan())
    result=asyncio.run(e.plan("implement"))
    assert result["requirements"][0]["id"] == "REQ-001"
    assert e.workspace.requirement_ids == {"REQ-001"}

@pytest.mark.parametrize("work_key",["tasks","plan"])
def test_run_routes_structured_plan_responses_to_workflow(tmp_path, work_key):
    response={
        "summary":"Make the website monochrome",
        "requirements":[{"id":"REQ-001","statement":"Use grayscale colors"}],
        work_key:[{"id":"T1","title":"Implement the theme"}],
    }
    e=engine(tmp_path,response)
    calls=[]
    async def workflow(task,max_parallel=None,session_id=None):
        calls.append((task,max_parallel,session_id))
        return {"status":"workflow_started","task":task}
    e._run_workflow=workflow

    result=asyncio.run(e.run("Make this website black and white",session_id="theme-task"))

    assert result == {"status":"workflow_started","task":"Make this website black and white"}
    assert calls == [("Make this website black and white",None,"theme-task")]


@pytest.mark.parametrize(
    "task",
    [
        "Fix the pagination retry logic",
        "Could you please implement a Rust module",
        "Create an analytical report from this repository",
        "Smoke test the provider",
        "Redesign the website as an editorial page",
    ],
)
def test_explicit_project_actions_skip_extra_intent_model_call(tmp_path, task):
    class UnexpectedProviderCall:
        def chat(self, messages, tools=None, temperature=0.1):
            raise AssertionError("Explicit project actions should not use a classification call")

    e=AgentEngine(
        UnexpectedProviderCall(), AgentRegistry(Path(__file__).resolve().parents[1]/"agents"),
        Workspace(tmp_path), "Boss prompt",
    )

    assert asyncio.run(e._classify_intent(task)) == "workflow"


def test_unclassified_recovery_report_is_preserved_in_workflow_result(tmp_path):
    class UnclassifiedRecoveryEngine(AgentEngine):
        async def plan(self, task):
            self.workspace.requirement_ids = {"REQ-001"}
            return {
                "summary": "recover incomplete report",
                "requirements": [{"id": "REQ-001", "statement": "Feature"}],
                "tasks": [{
                    "id": "T1", "agent": "backend_engineer", "title": "Implement",
                    "description": "Implement the feature", "requirement_ids": ["REQ-001"],
                    "acceptance_criteria": ["Feature works"], "depends_on": [],
                    "files": ["website/styles.css"], "verification": "Inspect result",
                }],
            }

        async def execute_task(self, task, prior, *, agent_id=None, recovery_context=None, progress=None):
            report = (
                "Workspace write permission is not enabled.\nOVERALL_STATUS:"
                if agent_id == "recovery_specialist"
                else "Implementation could not proceed.\nOVERALL_STATUS: BLOCKED"
            )
            status = self._reported_status(report)
            progress.update(state="reported", overall_status=status, last_report=report)
            self._save_task_progress(progress)
            return {
                "task_id": task["id"], "agent": agent_id or task["agent"],
                "status": "agent_reported", "overall_status": status,
                "result": report, "tool_evidence": [],
                "verification": "NOT_INDEPENDENTLY_VERIFIED",
            }

    instance = UnclassifiedRecoveryEngine(
        Provider({}), AgentRegistry(Path(__file__).resolve().parents[1] / "agents"),
        Workspace(tmp_path), "Boss prompt",
    )

    async def workflow_intent(_task):
        return "workflow"

    instance._classify_intent = workflow_intent
    result = asyncio.run(instance.run("Implement the feature", session_id="unclassified-report"))

    assert result["failed"]["T1"] == "Recovery report omitted a valid OVERALL_STATUS line."
    assert "Workspace write permission is not enabled." in result["recovery_reports"]["T1"]
    assert "OVERALL_STATUS:" in result["recovery_reports"]["T1"]

def test_plan_repairs_dependency_cycle_before_execution(tmp_path):
    plan=sample_plan(); plan["tasks"][0]["depends_on"]=["T2"]
    result=asyncio.run(engine(tmp_path,plan).plan("implement"))
    tasks={task["id"]:task for task in result["tasks"]}
    assert not ("T2" in tasks["T1"].get("depends_on",[]) and "T1" in tasks["T2"].get("depends_on",[]))

def test_plan_rejects_invalid_requirement_id_before_execution(tmp_path):
    plan=sample_plan()
    plan["requirements"][0]["id"]="feature"
    with pytest.raises(RuntimeError,match="unique ID"):
        asyncio.run(engine(tmp_path,plan).plan("implement"))

def test_plan_rejects_tasks_over_configured_limit(tmp_path):
    e=engine(tmp_path,sample_plan())
    e.max_plan_tasks=1
    with pytest.raises(RuntimeError,match="no more than 1"):
        asyncio.run(e.plan("implement"))

def test_plan_rejects_parent_traversal_in_declared_files(tmp_path):
    plan=sample_plan()
    plan["tasks"][0]["files"]=["../outside.py"]
    with pytest.raises(RuntimeError,match="unsafe file path"):
        asyncio.run(engine(tmp_path,plan).plan("implement"))

def test_plan_accepts_analysis_only_without_code_reviewer(tmp_path):
    plan={"summary":"analysis","requirements":[{"id":"REQ-001","statement":"analyze","acceptance_criteria":["findings reported"],"verification":"review evidence"}],"tasks":[
        {"id":"T1","agent":"research_agent","title":"analyze","description":"inspect evidence","requirement_ids":["REQ-001"],"acceptance_criteria":["findings reported"],"depends_on":[],"files":[],"verification":"review evidence"},
        {"id":"T2","agent":"build_release_verifier","title":"final verification","description":"verify findings","requirement_ids":["REQ-001"],"acceptance_criteria":["findings supported"],"depends_on":["T1"],"files":[],"verification":"inspect evidence"}
    ]}
    result=asyncio.run(engine(tmp_path,plan).plan("analyze only"))
    assert [task["agent"] for task in result["tasks"]] == ["research_agent","build_release_verifier"]


def test_plan_auto_adds_independent_reviewer_for_code_changes(tmp_path):
    plan=sample_plan()
    plan["tasks"]=plan["tasks"][:1]
    result=asyncio.run(engine(tmp_path,plan).plan("implement"))
    assert any(task["agent"]=="code_reviewer" for task in result["tasks"])

def test_plan_cannot_schedule_reserved_recovery_specialist(tmp_path):
    plan=sample_plan()
    plan["tasks"][0]["agent"]="recovery_specialist"
    with pytest.raises(RuntimeError,match="reserved for runtime task recovery"):
        asyncio.run(engine(tmp_path,plan).plan("implement"))

def test_reviewer_dependencies_are_repaired(tmp_path):
    plan=sample_plan()
    plan["tasks"][2]["depends_on"]=[]
    result=asyncio.run(engine(tmp_path,plan).plan("implement"))
    reviewer=next(task for task in result["tasks"] if task["agent"]=="code_reviewer")
    assert set(reviewer["depends_on"]) >= {"T1","T2"}

def test_code_plan_auto_adds_dedicated_test_task(tmp_path):
    plan=sample_plan()
    plan["tasks"].pop(1)
    result=asyncio.run(engine(tmp_path,plan).plan("implement"))
    assert any(task["agent"] in {"unit_test_engineer","integration_test_engineer","e2e_test_engineer","qa_analyst","test_architect"} for task in result["tasks"])

def test_task_write_must_use_assigned_requirement(tmp_path):
    e=engine(tmp_path,sample_plan())
    e._active_requirements.set(("REQ-001",))
    with pytest.raises(ValueError,match="assigned requirement"):
        e._tool("workspace_write",{"path":"a.txt","content":"x","requirement_id":"REQ-002"})

def test_command_tool_dispatch_reaches_workspace_permission_gate(monkeypatch, tmp_path):
    monkeypatch.delenv("PI2X_COMMANDS_ENABLED", raising=False)
    monkeypatch.delenv("PI2X_COMMANDS_CONSENT", raising=False)
    e=engine(tmp_path,{})

    with pytest.raises(WorkspaceError,match="Workspace command execution is disabled"):
        e._tool("run_command",{"command":"python --version"})


def test_task_metrics_ignore_malformed_write_evidence():
    evidence = [
        {"tool": "workspace_write", "result": '{"path":"website/index.html"}'},
        {"tool": "workspace_write", "result": '{"path":"truncated'},
        {"tool": "workspace_read", "result": '{"path":"ignored.txt"}'},
    ]

    assert AgentEngine._written_files_from_evidence(evidence) == ["website/index.html"]

def test_task_write_must_use_declared_file(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "true")
    monkeypatch.setenv("PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES")
    e=engine(tmp_path,sample_plan())
    e._active_requirements.set(("REQ-001",))
    e._active_files.set(("src/assigned.py",))
    with pytest.raises(ValueError,match="declared in this task"):
        e._tool("workspace_write",{"path":"src/unassigned.py","content":"x","requirement_id":"REQ-001"})
    result=e._tool("workspace_write",{"path":"src/assigned.py","content":"x","requirement_id":"REQ-001"})
    assert result["path"].replace("\\","/") == "src/assigned.py"

def test_nonpass_agent_report_is_reassigned_to_recovery_specialist(tmp_path):
    class RecoveryEngine(AgentEngine):
        async def plan(self, task):
            self.workspace.requirement_ids={"REQ-001"}
            return {"summary":"test","requirements":[{"id":"REQ-001"}],"tasks":[{
                "id":"T1","agent":"backend_engineer","title":"implement","description":"feature",
                "requirement_ids":["REQ-001"],"acceptance_criteria":["works"],
                "depends_on":[],"files":["src/feature.py"],"verification":"run tests",
            }]}

        async def execute_task(self, task, prior, *, agent_id=None, recovery_context=None, progress=None):
            assigned_agent=agent_id or task["agent"]
            progress["state"]="reported"
            progress["overall_status"]="BLOCKED" if assigned_agent=="backend_engineer" else "PASS"
            progress["last_report"]=f"OVERALL_STATUS: {progress['overall_status']}"
            self._save_task_progress(progress)
            return {
                "task_id":task["id"],"agent":assigned_agent,
                "status":"agent_reported","overall_status":progress["overall_status"],
                "result":progress["last_report"],"tool_evidence":[],
                "verification":"NOT_INDEPENDENTLY_VERIFIED",
            }

    registry=AgentRegistry(Path(__file__).resolve().parents[1]/"agents")
    e=RecoveryEngine(Provider({}),registry,Workspace(tmp_path),"Boss prompt")
    async def workflow_intent(_task): return "workflow"
    e._classify_intent=workflow_intent
    result=asyncio.run(e.run("implement",session_id="failed-report"))
    assert result["status"] == "awaiting_verification"
    assert result["release_status"] == "NOT_VERIFIED"
    assert result["completed"]["T1"]["recovered"] is True
    assert result["completed"]["T1"]["agent"] == "recovery_specialist"
    assert e.memory.resume("failed-report")["task_progress"]["T1"]["recovery_attempts"] == 1

def test_blocker_stops_dependent_tasks(tmp_path):
    class ErrorEngine(AgentEngine):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.assigned_agents=[]

        async def plan(self, task):
            self.workspace.requirement_ids={"REQ-001"}
            return sample_plan()

        async def execute_task(self, task, prior, *, agent_id=None, recovery_context=None, progress=None):
            self.assigned_agents.append(agent_id or task["agent"])
            raise RuntimeError("blocked")

    registry=AgentRegistry(Path(__file__).resolve().parents[1]/"agents")
    e=ErrorEngine(Provider({}),registry,Workspace(tmp_path),"Boss prompt")
    async def workflow_intent(_task): return "workflow"
    e._classify_intent=workflow_intent
    result=asyncio.run(e.run("implement",session_id="blocked-task"))
    assert result["status"] == "partial"
    assert "T1" in result["failed"]
    assert "T2" in e.memory.resume("blocked-task")["pending"]
    assert e.memory.resume("blocked-task")["task_progress"]["T1"]["recovery_attempts"] == 1
    assert e.assigned_agents == ["backend_engineer", "recovery_specialist"]
    asyncio.run(e.run("implement",session_id="blocked-task"))
    assert e.assigned_agents == ["backend_engineer", "recovery_specialist"]

def test_blocker_does_not_stop_independent_ready_work(tmp_path):
    class BranchingEngine(AgentEngine):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.assigned_tasks=[]

        async def plan(self, task):
            self.workspace.requirement_ids={"REQ-001"}
            return {
                "summary":"continue independent branch",
                "requirements":[{"id":"REQ-001"}],
                "tasks":[
                    {"id":"T_FAIL","agent":"backend_engineer","title":"blocked implementation",
                     "description":"fails and is recovered once","requirement_ids":["REQ-001"],
                     "acceptance_criteria":["safe result"],"depends_on":[],"files":["src/fails.py"],
                     "verification":"test"},
                    {"id":"T_BASE","agent":"backend_engineer","title":"independent implementation",
                     "description":"unrelated work","requirement_ids":["REQ-001"],
                     "acceptance_criteria":["works"],"depends_on":[],"files":["src/independent.py"],
                     "verification":"test"},
                    {"id":"T_DEPENDENT","agent":"code_reviewer","title":"final review",
                     "description":"waits for code work","requirement_ids":["REQ-001"],
                     "acceptance_criteria":["reviewed"],"depends_on":["T_FAIL","T_BASE"],
                     "files":[],"verification":"review diff"},
                    {"id":"T_CONTINUE","agent":"documentation_engineer","title":"independent follow-up",
                     "description":"continues after baseline branch","requirement_ids":["REQ-001"],
                     "acceptance_criteria":["documented"],"depends_on":["T_BASE"],
                     "files":["docs/guide.md"],"verification":"inspect docs"},
                ],
            }

        async def execute_task(self, task, prior, *, agent_id=None, recovery_context=None, progress=None):
            assigned_agent=agent_id or task["agent"]
            self.assigned_tasks.append((task["id"],assigned_agent))
            if task["id"]=="T_FAIL":
                raise RuntimeError("blocked implementation")
            progress["state"]="reported"
            progress["overall_status"]="PASS"
            progress["last_report"]="OVERALL_STATUS: PASS"
            self._save_task_progress(progress)
            return {
                "task_id":task["id"],"agent":assigned_agent,"status":"agent_reported",
                "overall_status":"PASS","result":"OVERALL_STATUS: PASS","tool_evidence":[],
                "verification":"NOT_INDEPENDENTLY_VERIFIED",
            }

    registry=AgentRegistry(Path(__file__).resolve().parents[1]/"agents")
    e=BranchingEngine(Provider({}),registry,Workspace(tmp_path),"Boss prompt")
    async def workflow_intent(_task): return "workflow"
    e._classify_intent=workflow_intent
    assert e.stop_on_blocker is False
    result=asyncio.run(e.run("implement",session_id="independent-after-blocker"))

    assert result["status"]=="partial"
    assert "T_FAIL" in result["failed"]
    assert "T_BASE" in result["completed"]
    assert "T_CONTINUE" in result["completed"]
    assert "T_DEPENDENT" in e.memory.resume("independent-after-blocker")["pending"]
    assert ("T_DEPENDENT","code_reviewer") not in e.assigned_tasks


def test_testing_dependencies_are_repaired(tmp_path):
    plan=sample_plan()
    plan["tasks"][1]["depends_on"]=[]
    result=asyncio.run(engine(tmp_path,plan).plan("implement"))
    test_task=next(task for task in result["tasks"] if task["agent"]=="unit_test_engineer")
    assert "T1" in test_task["depends_on"]


def test_final_verifier_dependencies_are_repaired(tmp_path):
    plan=sample_plan()
    plan["tasks"][3]["depends_on"]=["T1","T2"]
    result=asyncio.run(engine(tmp_path,plan).plan("implement"))
    final_task=next(task for task in result["tasks"] if task["agent"]=="build_release_verifier")
    assert set(final_task["depends_on"])=={"T1","T2","T3"}


def test_plan_prompt_includes_persistent_agent_reliability_hints(tmp_path):
    observed = {}

    class PromptProvider:
        def chat(self, messages, tools=None):
            observed["messages"] = messages
            return {"content": json.dumps(sample_plan())}

    e = engine(tmp_path, {})
    e.provider = PromptProvider()
    e.metrics.record_task_result("backend_engineer", "PASS", 2, 0, 1.0)

    asyncio.run(e.plan("implement measured feature"))

    prompt_text = observed["messages"][1]["content"]
    assert "Persistent agent reliability hints" in prompt_text
    assert "backend_engineer" in prompt_text
    assert '"pass_rate": 1.0' in prompt_text


def test_plan_adds_separate_final_verifier_when_legacy_plan_omits_it(tmp_path):
    plan=sample_plan()
    plan["tasks"].pop()
    result=asyncio.run(engine(tmp_path,plan).plan("implement"))
    final=[task for task in result["tasks"] if task["agent"]=="build_release_verifier"]
    assert len(final)==1
    assert final[0]["depends_on"]==["T1","T2","T3"]
    assert final[0]["files"]==[]
