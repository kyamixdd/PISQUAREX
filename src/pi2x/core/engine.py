import asyncio
import contextvars
import inspect
import json
import logging
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

from ..browser import BrowserAutomation, BrowserError
from ..evolution import AgentMetricsStore, ExperienceRecorder
from ..gui import DesktopGUI, GUIError
from ..mcp_client import MCPClientError, MCPClientManager
from ..memory import ProjectMemory
from ..provider import ChatProvider, ProviderError
from ..providers.routing import current_purpose as routing_purpose
from ..registry import AgentRegistry
from ..workspace import Workspace, WorkspaceError

_LOGGER = logging.getLogger(__name__)

TASK_RECOVERY_ERRORS=(
 ProviderError,TimeoutError,OSError,RuntimeError,ValueError,TypeError,KeyError,
 IndexError,AttributeError,subprocess.SubprocessError,GUIError,WorkspaceError,
 BrowserError,
 MCPClientError,
)


class ExecutionBudgetExceeded(RuntimeError):
 pass

TOOLS=[
 {"type":"function","function":{"name":"workspace_list","description":"List project files, excluding common generated directories.","parameters":{"type":"object","properties":{"path":{"type":"string"},"limit":{"type":"integer"}},"required":[]}}},
 {"type":"function","function":{"name":"workspace_read","description":"Read a UTF-8 project file. Do not request secrets.","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"workspace_search","description":"Search project text for a literal query.","parameters":{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}}},
 {"type":"function","function":{"name":"workspace_preview_write","description":"Preview a diff for a task-declared file without changing it. If the preview succeeds and matches the assigned task, immediately call workspace_write with the same arguments; do not ask the user to save or proceed. Runtime consent is checked by the tool.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"},"requirement_id":{"type":"string"}},"required":["path","content","requirement_id"]}}},
 {"type":"function","function":{"name":"workspace_write","description":"Create or update a task-declared file inside the project workspace. After a successful preview, use this to perform the requested implementation; do not request redundant user confirmation. Runtime checks consent, permissions, requirement ID, and declared-file ownership.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"},"requirement_id":{"type":"string"}},"required":["path","content","requirement_id"]}}},
 {"type":"function","function":{"name":"workspace_rollback","description":"Roll back a prior workspace write using its backup ID; refuses if the target changed since the write.","parameters":{"type":"object","properties":{"backup_id":{"type":"string"}},"required":["backup_id"]}}},
 {"type":"function","function":{"name":"run_command","description":"Run one allowlisted test, lint, build, or inspection command without a shell. Requires explicit local command-execution consent.","parameters":{"type":"object","properties":{"command":{"type":"string"}},"required":["command"]}}},
 {"type":"function","function":{"name":"workspace_start_process","description":"Start an allowlisted local application command without a shell and optionally wait for a loopback HTTP readiness URL. Requires command-execution consent.","parameters":{"type":"object","properties":{"command":{"type":"string"},"cwd":{"type":"string"},"ready_url":{"type":"string"},"ready_timeout_seconds":{"type":"number"}},"required":["command"]}}},
 {"type":"function","function":{"name":"workspace_process_status","description":"Inspect a process started by this PI²: X session, including exit status and bounded output tail.","parameters":{"type":"object","properties":{"pid":{"type":"integer"}},"required":[]}}},
 {"type":"function","function":{"name":"workspace_stop_process","description":"Stop a process launched by this PI²: X session.","parameters":{"type":"object","properties":{"pid":{"type":"integer"}},"required":["pid"]}}},
 {"type":"function","function":{"name":"desktop_launch","description":"Launch a specific local application for opt-in GUI testing. Requires local consent environment flags.","parameters":{"type":"object","properties":{"executable":{"type":"string"},"args":{"type":"array","items":{"type":"string"}},"wait_seconds":{"type":"number"}},"required":["executable"]}}},
 {"type":"function","function":{"name":"desktop_action","description":"Perform a consent-gated local GUI action, inspect windows/process status, or capture a screenshot. Do not interact with passwords or sensitive data.","parameters":{"type":"object","properties":{"action":{"type":"string","enum":["screenshot","click","type","hotkey","scroll","move","drag","press","status","windows"]},"x":{"type":"integer"},"y":{"type":"integer"},"clicks":{"type":"integer"},"text":{"type":"string"},"keys":{"type":"array","items":{"type":"string"}},"amount":{"type":"integer"},"path":{"type":"string"},"button":{"type":"string"},"duration":{"type":"number"},"end_x":{"type":"integer"},"end_y":{"type":"integer"},"key":{"type":"string"}},"required":["action"]}}},
 {"type":"function","function":{"name":"browser_start","description":"Start a headless Playwright browser on a loopback or explicitly allowed origin.","parameters":{"type":"object","properties":{"url":{"type":"string"},"headless":{"type":"boolean"}},"required":["url"]}}},
 {"type":"function","function":{"name":"browser_navigate","description":"Navigate the active browser page to an allowed origin.","parameters":{"type":"object","properties":{"url":{"type":"string"}},"required":["url"]}}},
 {"type":"function","function":{"name":"browser_click","description":"Click a browser element using a Playwright locator selector.","parameters":{"type":"object","properties":{"selector":{"type":"string"}},"required":["selector"]}}},
 {"type":"function","function":{"name":"browser_fill","description":"Fill a browser input using a Playwright locator selector.","parameters":{"type":"object","properties":{"selector":{"type":"string"},"text":{"type":"string"}},"required":["selector","text"]}}},
 {"type":"function","function":{"name":"browser_press","description":"Press a key on a selected browser element.","parameters":{"type":"object","properties":{"selector":{"type":"string"},"key":{"type":"string"}},"required":["selector","key"]}}},
 {"type":"function","function":{"name":"browser_wait","description":"Wait for a selected browser element to reach a state.","parameters":{"type":"object","properties":{"selector":{"type":"string"},"state":{"type":"string","enum":["visible","hidden","attached","detached"]}},"required":["selector"]}}},
 {"type":"function","function":{"name":"browser_viewport","description":"Set the browser viewport for responsive testing.","parameters":{"type":"object","properties":{"width":{"type":"integer"},"height":{"type":"integer"}},"required":["width","height"]}}},
 {"type":"function","function":{"name":"browser_inspect","description":"Read the title, URL, and text content of a page or selected element.","parameters":{"type":"object","properties":{"selector":{"type":"string"}},"required":[]}}},
 {"type":"function","function":{"name":"browser_assert_text","description":"Check whether expected text appears in a selected page element.","parameters":{"type":"object","properties":{"selector":{"type":"string"},"text":{"type":"string"}},"required":["selector","text"]}}},
 {"type":"function","function":{"name":"browser_diagnostics","description":"Return captured browser console errors, page errors, failed requests, and HTTP failures.","parameters":{"type":"object","properties":{},"required":[]}}},
 {"type":"function","function":{"name":"browser_screenshot","description":"Save a browser screenshot in the workspace; requires workspace write consent.","parameters":{"type":"object","properties":{"path":{"type":"string"},"full_page":{"type":"boolean"}},"required":[]}}},
 {"type":"function","function":{"name":"browser_close","description":"Close the active browser session.","parameters":{"type":"object","properties":{},"required":[]}}},
 {"type":"function","function":{"name":"memory_remember","description":"Save an explicit durable project note, decision, constraint, bug, or verified finding. Never store secrets or speculative claims as facts.","parameters":{"type":"object","properties":{"content":{"type":"string"},"category":{"type":"string"},"importance":{"type":"integer","minimum":1,"maximum":5},"tags":{"type":"array","items":{"type":"string"}},"source":{"type":"string"}},"required":["content"]}}},
 {"type":"function","function":{"name":"memory_retrieve","description":"Retrieve relevant saved project decisions, constraints, prior findings, and checkpoints by query.","parameters":{"type":"object","properties":{"query":{"type":"string"},"limit":{"type":"integer"}},"required":["query"]}}}
]

class AgentEngine:
 def __init__(self, provider: ChatProvider | None, registry: AgentRegistry, workspace: Workspace, boss_prompt: str, max_rounds=12, max_plan_tasks=20, max_parallel_agents=4, require_independent_review=True, require_tests_for_code_changes=True, stop_on_blocker=False, experience: ExperienceRecorder | None=None, memory: ProjectMemory | None=None, max_runtime_seconds=3600, max_tool_invocations=200, max_repair_attempts=1, max_model_cost_usd=None, model_cost_input_per_million_usd=None, model_cost_output_per_million_usd=None, mcp_manager: MCPClientManager | None=None, owns_memory: bool=False, progress_callback=None):
  self.provider=provider; self.registry=registry; self.workspace=workspace; self.boss_prompt=boss_prompt; self.max_rounds=max_rounds
  self.max_plan_tasks=max(1,min(int(max_plan_tasks),20)); self.max_parallel_agents=max(1,min(int(max_parallel_agents),8))
  self.require_independent_review=require_independent_review; self.require_tests_for_code_changes=require_tests_for_code_changes
  self.stop_on_blocker=stop_on_blocker
  self.max_runtime_seconds=max(1.0,float(max_runtime_seconds))
  self.max_tool_invocations=max(0,int(max_tool_invocations))
  self.max_repair_attempts=max(0,min(int(max_repair_attempts),5))
  self.max_model_cost_usd=(None if max_model_cost_usd is None else max(0.0,float(max_model_cost_usd)))
  self.model_cost_input_per_million_usd=model_cost_input_per_million_usd
  self.model_cost_output_per_million_usd=model_cost_output_per_million_usd
  self._run_started_at=None
  self._run_elapsed_base=0.0
  self._execution_usage={"tool_invocations":0,"model_cost_usd":0.0,"cost_known":True}
  self._active_requirements=contextvars.ContextVar("agentforge_active_requirements",default=())
  self._active_files=contextvars.ContextVar("agentforge_active_files",default=None)
  self._active_evidence=contextvars.ContextVar("agentforge_active_evidence",default=None)
  self._active_task_progress=contextvars.ContextVar("agentforge_active_task_progress",default=None)
  self._run_checkpoint=None
  self.browser=BrowserAutomation(workspace)
  self.desktop=DesktopGUI(workspace)
  self.mcp_manager=mcp_manager or MCPClientManager(workspace)
  self.owns_memory=owns_memory
  self.progress_callback=progress_callback
  self.memory=memory or ProjectMemory(workspace.root)
  self.experience=experience or ExperienceRecorder(self.memory)
  self.metrics=AgentMetricsStore(self.memory)
  self._current_purpose=contextvars.ContextVar("pi2x_call_purpose",default="task")
  self._active_agent=contextvars.ContextVar("pi2x_active_agent",default="")
 def _save_checkpoint(self):
  if self._run_checkpoint is not None:
   self._run_checkpoint["execution_budget"]=self._execution_snapshot()
   self._run_checkpoint["change_log"]=list(self.workspace.change_log)
   self.memory.checkpoint(self._run_checkpoint["session_id"],self._run_checkpoint)
   plan=self._run_checkpoint.get("plan")
   tasks=plan.get("tasks",[]) if isinstance(plan,dict) else []
   titles={item.get("id"):item.get("title",item.get("id")) for item in tasks if isinstance(item,dict)}
   task_progress=self._run_checkpoint.get("task_progress",{})
   active_tasks=[
    {
     "task_id":item.get("task_id"),
     "title":titles.get(item.get("task_id"),item.get("task_id")),
     "state":item.get("state"),
     "last_tool":item.get("last_tool"),
     "tool_calls":item.get("tool_calls",0),
    }
    for item in task_progress.values()
    if isinstance(item,dict) and item.get("state") not in {"completed","blocked","failed"}
   ] if isinstance(task_progress,dict) else []
   self._emit_progress({
    "kind":"checkpoint",
    "session_id":self._run_checkpoint.get("session_id"),
    "status":self._run_checkpoint.get("status","running"),
    "task_count":len(tasks),
    "completed_count":len(self._run_checkpoint.get("completed",{})),
    "pending_count":len(self._run_checkpoint.get("pending",[])),
    "failed_tasks":list(self._run_checkpoint.get("failed",{})),
    "active_tasks":active_tasks,
    "elapsed_seconds":self._execution_snapshot().get("elapsed_seconds",0),
   })
 def _emit_progress(self, event):
  if self.progress_callback is None:
   return
  try:
   self.progress_callback(event)
  except Exception as exc:  # noqa: BLE001
   _LOGGER.debug("Progress callback failed: %s",type(exc).__name__)
 def _execution_snapshot(self):
  elapsed=self._run_elapsed_base
  if self._run_started_at is not None:
   elapsed += time.monotonic()-self._run_started_at
  return {**self._execution_usage,"elapsed_seconds":round(elapsed,3)}
 def _check_runtime_budget(self):
  if self._run_started_at is None:
   return
  elapsed=self._execution_snapshot()["elapsed_seconds"]
  if elapsed >= self.max_runtime_seconds:
   raise ExecutionBudgetExceeded("Maximum workflow runtime reached; progress is checkpointed.")
  if self.max_model_cost_usd is not None and self._execution_usage["model_cost_usd"] >= self.max_model_cost_usd:
   raise ExecutionBudgetExceeded("Maximum model-cost budget reached; progress is checkpointed.")
 def _consume_tool_invocation(self):
  self._check_runtime_budget()
  if self._execution_usage["tool_invocations"] >= self.max_tool_invocations:
   raise ExecutionBudgetExceeded("Maximum tool-invocation budget reached; progress is checkpointed.")
  self._execution_usage["tool_invocations"] += 1
  self._save_checkpoint()
 def _record_model_cost(self, usage):
  usage=usage or {}
  cost=usage.get("cost_usd")
  if cost is None and self.max_model_cost_usd is not None:
   input_tokens=int(usage.get("prompt_tokens",0) or 0)
   output_tokens=int(usage.get("completion_tokens",0) or 0)
   input_rate=self.model_cost_input_per_million_usd
   output_rate=self.model_cost_output_per_million_usd
   if input_rate is None or output_rate is None:
    self._execution_usage["cost_known"]=False
    self._save_checkpoint()
    raise ExecutionBudgetExceeded(
     "A model-cost cap is configured but provider cost data or both token rates are unavailable."
    )
   cost=(input_tokens*float(input_rate)+output_tokens*float(output_rate))/1_000_000
  if cost is not None:
   cost=float(cost)
   if cost < 0:
    raise ValueError("Provider reported a negative model cost")
   self._execution_usage["model_cost_usd"] += cost
   self._save_checkpoint()
   if self.max_model_cost_usd is not None and self._execution_usage["model_cost_usd"] > self.max_model_cost_usd:
    raise ExecutionBudgetExceeded("Model-cost budget exceeded; progress is checkpointed.")
 def _save_task_progress(self, progress):
  if self._run_checkpoint is None:
   return
  progress["updated_at"]=time.time()
  self._run_checkpoint.setdefault("task_progress",{})[progress["task_id"]]=dict(progress)
  self._save_checkpoint()
 @staticmethod
 def _reported_status(result):
  matches=re.findall(r"(?im)^\s*OVERALL_STATUS:\s*(PASS|FAIL|BLOCKED|INCOMPLETE)\s*$",result)
  return matches[-1] if matches else "UNCLASSIFIED"
 @staticmethod
 def _safe_error(error):
  text=str(error)
  text=re.sub(r"(?i)(https?://)[^/\s@]+@",r"\1[REDACTED]@",text)
  text=re.sub(r"(?i)([?&](?:api[_-]?key|token|secret|password)=)[^&\s]+",r"\1[REDACTED]",text)
  text=re.sub(r"(?i)(api[_-]?key|token|secret|password)(\s*[:=]\s*)[^\s,;]+",r"\1\2[REDACTED]",text)
  return re.sub(r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|github_pat_[A-Za-z0-9_]{12,})","[REDACTED_TOKEN]",text)[:2000]
 @staticmethod
 def _written_files_from_evidence(evidence):
  files=set()
  for item in evidence:
   if not isinstance(item,dict) or item.get("tool")!="workspace_write":
    continue
   try:
    result=json.loads(item.get("result","{}"))
   except (json.JSONDecodeError,TypeError):
    continue
   path=result.get("path") if isinstance(result,dict) else None
   if isinstance(path,str) and path:
    files.add(path)
  return sorted(files)
 def _tool(self,name,args):
  if name=="memory_remember": return self.memory.agent_memory.remember_agent(self._active_agent.get() or "",args["content"],args.get("category","note"),args.get("importance",3),args.get("tags"),args.get("source","agent"))
  if name=="memory_retrieve": return self.memory.agent_memory.retrieve_for_agent(self._active_agent.get() or "",args["query"],args.get("limit",8))
  if name=="workspace_list": return self.workspace.list_files(args.get("path","."),args.get("limit",200))
  if name=="workspace_read": return self.workspace.read_file(args["path"])
  if name=="workspace_search": return self.workspace.search(args["query"])
  if name in {"workspace_write","workspace_preview_write"}:
   if args["requirement_id"] not in self._active_requirements.get(): raise ValueError("Write requirement_id must belong to this task’s assigned requirement_ids")
   allowed_files=self._active_files.get()
   if allowed_files is not None:
    target=os.path.normcase(self.workspace._path(args["path"]).relative_to(self.workspace.root).as_posix())
    declared={
     os.path.normcase(self.workspace._path(path).relative_to(self.workspace.root).as_posix())
     for path in allowed_files
    }
    if target not in declared:
     raise ValueError("Write path must be declared in this task's files")
   method=self.workspace.preview_write if name=="workspace_preview_write" else self.workspace.write_file
   result=method(args["path"],args["content"],args["requirement_id"])
   if name=="workspace_preview_write":
    result["next_action"]=(
     "Preview succeeded. If this change fulfills the assigned task, immediately call workspace_write "
     "with the same path, content, and requirement_id; do not ask the user to save it."
    )
   return result
  if name=="workspace_rollback": return self.workspace.rollback_write(args["backup_id"])
  if name=="run_command": return self.workspace.run_command(args["command"])
  if name=="workspace_start_process": return self.workspace.start_process(args["command"],args.get("cwd","."),args.get("ready_url"),args.get("ready_timeout_seconds",30))
  if name=="workspace_process_status": return self.workspace.process_status(args.get("pid"))
  if name=="workspace_stop_process": return self.workspace.stop_process(args["pid"])
  if name.startswith("mcp__"):
   return self.mcp_manager.call_tool(name,args)
  if name.startswith("browser_"): return self.browser.dispatch(name,args)
  if name=="desktop_launch": return self.desktop.launch(args["executable"],args.get("args"),args.get("wait_seconds",2))
  if name=="desktop_action":
   action=args.pop("action"); return self.desktop.action(action,**args)
  raise ValueError("Tool not registered")
 async def _chat(self, messages, use_tools=True, toolset=None, purpose=None):
  if self.provider is None:
   raise ProviderError(
    "No chat provider is configured. In VS Code, install/enable the PI²: X IDE Model Bridge, "
    "run 'PI²: X: Connect IDE Model', then select a model with 'pi2x provider use <model-id>'. "
    "Outside VS Code, configure PI2X_PROVIDER_FACTORY."
   )
  active_tools=toolset if toolset is not None else TOOLS+self.mcp_manager.tool_schemas()
  purpose=purpose or self._current_purpose.get()
  for _ in range(self.max_rounds):
   self._check_runtime_budget()
   started=time.time()
   routing_token=routing_purpose.set(purpose)
   try:
    call=asyncio.to_thread(self.provider.chat,messages,active_tools if use_tools else None)
    if self._run_started_at is not None:
     remaining=self.max_runtime_seconds-self._execution_snapshot()["elapsed_seconds"]
     msg=await asyncio.wait_for(call,timeout=max(0.001,remaining))
    else:
     msg=await call
   finally:
    routing_purpose.reset(routing_token)
   self._record_model_cost(msg.get("usage"))
   self.experience.record_model_call(
    str(msg.get("model") or "unknown"), purpose, None,
    time.time()-started, msg.get("usage"),
    delegate=str(msg.get("_routing_delegate") or "default"),
   )
   calls=msg.get("tool_calls") or []
   if not calls:
    return msg.get("content") or "No response content."
   messages.append(msg)
   for call in calls:
    self._consume_tool_invocation()
    fn=call.get("function",{})
    name=fn.get("name")
    call_id=call.get("id")
    if name:
     self._emit_progress({"kind":"tool","tool":name})
    try:
     args=json.loads(fn.get("arguments") or "{}")
     result=self._tool(name,args)
     if inspect.isawaitable(result):
      result=await result
    except (json.JSONDecodeError, KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError, GUIError, BrowserError, MCPClientError, ProviderError, WorkspaceError) as exc:
     result={"error":str(exc)}
    evidence=self._active_evidence.get()
    if evidence is not None:
     safe_result=result if isinstance(result,dict) else {"result":str(result)}
     safe_result={k:v for k,v in safe_result.items() if k!="_image_data_url"}
     serialized=json.dumps(safe_result,ensure_ascii=False)
     serialized=re.sub(r"(?i)(api[_-]?key|token|secret|password)(\s*[:=]\s*)[^\s,;]+",r"\1\2[REDACTED]",serialized)
     serialized=re.sub(r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|github_pat_[A-Za-z0-9_]{12,})","[REDACTED_TOKEN]",serialized)
     evidence_entry={"tool":name,"result":serialized[:6000]}
     if name=="run_command" and isinstance(result,dict):
      evidence_entry.update({"command":args.get("command",""),"returncode":result.get("returncode"),"passed":result.get("returncode")==0})
     evidence.append(evidence_entry)
     progress=self._active_task_progress.get()
     if progress is not None:
      progress["last_tool"]=name
      progress["tool_calls"]=progress.get("tool_calls",0)+1
      if name=="run_command":
       progress.setdefault("test_results",[]).append({"command":args.get("command",""),"returncode":result.get("returncode"),"passed":result.get("returncode")==0})
      progress["evidence"]=evidence[-24:]
      self._save_task_progress(progress)
    image_data=result.pop("_image_data_url",None) if isinstance(result,dict) else None
    if image_data:
     tool_content=[{"type":"text","text":json.dumps(result,ensure_ascii=False)[:30000]},{"type":"image_url","image_url":{"url":image_data}}]
    else:
     tool_content=json.dumps(result,ensure_ascii=False)[:30000]
    messages.append({"role":"tool","tool_call_id":call_id,"content":tool_content})
  return "Stopped: tool-round limit reached. Report partial status; do not claim completion."
 async def plan(self, task):
  agentlist=[{"id":a.id,"name":a.name} for a in self.registry.all()]
  metrics_snapshot=self.metrics.snapshot()
  reliability_hints={
   agent_id:{"pass_rate":stats["pass_rate"],"recovery_used":stats["recovery_used"],"tool_errors":stats["tool_errors"]}
   for agent_id,stats in metrics_snapshot.items()
   if stats["tasks_total"]>0
  }
  prompt=f"Create a rigorous full-stack delivery plan for: {task}\nRegistered specialists: {json.dumps(agentlist)}\nPersistent agent reliability hints: {json.dumps(reliability_hints,ensure_ascii=False)}. Use these hints to prefer reliable specialists when equally suitable; unknown or low-metric agents remain selectable and current task requirements outrank historical metrics. Classify the requested outcome. If the user explicitly asks for analysis, review, or planning only, keep that scope. If they ask to build, change, fix, improve, or continue a project, analysis and planning are preparation: include implementation, verification, and repair work as needed; do not make an opinion or plan the terminal deliverable. Every test task must depend on the implementation tasks it tests. Independent review must depend on all implementation and test tasks it reviews. Include exactly one build_release_verifier task as a separate final gate, depending on every preceding task and producing an evidence checklist; it must not be merged into implementation or review. Continue independent branches when another task is blocked. Return ONLY JSON with summary, requirements and tasks. Each requirement needs id, statement, acceptance_criteria (measurable), verification. Each task needs id, registered agent, title, description, requirement_ids, acceptance_criteria (non-empty), depends_on, files, verification. Maximum {self.max_plan_tasks} tasks. Include baseline, implementation, tests, independent review and final verifier as relevant. Keep overlapping file edits sequential. Declare every file a task may change using exact workspace-relative paths; tasks with no declared files must not write files. Use ai_engineering_specialist for AI/ML application work and project_structure_maintainer for repository structure work when relevant. Do not assign recovery_specialist in the plan; runtime reserves it for failed or interrupted task recovery. Distinguish UI/browser/desktop validation. Do not claim completion in plan."
  project_profile=self.memory.retrieve("project profile",category="semantic",status="verified",limit=1)
  messages=[{"role":"system","content":self.boss_prompt+"\nInspect baseline with tools before planning. Do not modify files during planning."},{"role":"user","content":prompt+"\nCurrent discovered project profile (verify against live files): "+json.dumps(project_profile,ensure_ascii=False)}]
  raw=await self._chat(messages,toolset=TOOLS[:3],purpose="plan")
  try: data=json.loads(raw[raw.find('{'):raw.rfind('}')+1])
  except Exception as exc: raise RuntimeError(f"Principle planning response was not valid JSON: {raw[:1000]}") from exc
  tasks=data.get("tasks",[])
  if not isinstance(tasks,list) or len(tasks)>self.max_plan_tasks:
   raise RuntimeError(f"Plan must contain no more than {self.max_plan_tasks} tasks")
  ids=set()
  requirements=data.get("requirements",[])
  if not requirements: raise RuntimeError("Plan must include a requirements ledger with measurable acceptance criteria")
  reqids=set()
  for req in requirements:
   rid=req.get("id")
   if not isinstance(rid,str) or not re.fullmatch(r"REQ-[A-Z0-9-]{2,32}",rid) or rid in reqids or not req.get("acceptance_criteria") or not req.get("verification"):
    raise RuntimeError("Every requirement needs a unique ID, acceptance criteria, and verification method")
   reqids.add(rid)
  if not tasks: raise RuntimeError("Plan must contain at least one actionable task")
  # Ensure the graph always ends in an explicit verifier even when an older
  # provider prompt omits it. The verifier is still a separate scheduled task.
  if not any(t.get("agent")=="build_release_verifier" for t in tasks):
   if len(tasks)>=self.max_plan_tasks:
    raise RuntimeError("Plan must reserve one task slot for final verification")
   final_id="T-FINAL-VERIFY"
   used_ids={t.get("id") for t in tasks}
   suffix=1
   while final_id in used_ids:
    suffix+=1
    final_id=f"T-FINAL-VERIFY-{suffix}"
   tasks.append({
    "id":final_id,"agent":"build_release_verifier",
    "title":"Independent final verification gate",
    "description":"Review completed task outputs, required test results, review findings, acceptance criteria, and recorded evidence. Report PASS only when each required gate is supported by concrete evidence; otherwise report FAIL or BLOCKED.",
    "requirement_ids":sorted(reqids),
    "acceptance_criteria":["Every requirement and mandatory quality gate is checked against recorded evidence","Release readiness remains NOT_VERIFIED when evidence is missing or any required gate fails"],
    "depends_on":[t["id"] for t in tasks],
    "files":[],"verification":"Inspect workflow evidence and verify each required gate independently",
   })
   data["tasks"]=tasks
  mapped=set()
  for t in tasks:
   if t.get("agent") not in self.registry.ids(): raise RuntimeError("Plan used an unregistered agent")
   if t.get("agent")=="recovery_specialist": raise RuntimeError("recovery_specialist is reserved for runtime task recovery")
   if not t.get("id") or t["id"] in ids: raise RuntimeError("Invalid/duplicate task id")
   if not t.get("acceptance_criteria") or not t.get("requirement_ids") or not t.get("verification"):
    raise RuntimeError(f"Task {t.get('id')} lacks criteria, requirement mapping, or verification")
   files=t.get("files",[])
   if not isinstance(files,list) or any(not isinstance(path,str) or not path.strip() for path in files):
    raise RuntimeError(f"Task {t['id']} files must be a list of workspace-relative paths")
   if any(Path(path).is_absolute() or ".." in Path(path).parts for path in files):
    raise RuntimeError(f"Task {t['id']} contains an unsafe file path")
   if any(r not in reqids for r in t.get("requirement_ids",[])): raise RuntimeError("Task references unknown requirement")
   mapped.update(t.get("requirement_ids",[]))
   ids.add(t["id"])
  code_suffixes={".py",".pyi",".js",".jsx",".ts",".tsx",".java",".go",".rs",".c",".h",".cpp",".cs",".php",".rb",".swift",".kt",".sql",".html",".css"}
  has_code_changes=any(Path(f).suffix.lower() in code_suffixes for t in tasks for f in t.get("files",[]))
  test_agents={"unit_test_engineer","integration_test_engineer","e2e_test_engineer","qa_analyst","test_architect"}
  code_tasks=[t for t in tasks if any(Path(f).suffix.lower() in code_suffixes for f in t.get("files",[])) and t["agent"] not in test_agents]
  test_tasks=[t for t in tasks if t["agent"] in test_agents]
  if self.require_tests_for_code_changes and has_code_changes and not test_tasks:
   test_id="T-AUTO-TEST"
   used_ids={t.get("id") for t in tasks}
   suffix=1
   while test_id in used_ids:
    suffix+=1; test_id=f"T-AUTO-TEST-{suffix}"
   test_tasks=[{
    "id":test_id,"agent":"unit_test_engineer","title":"Dedicated implementation verification",
    "description":"Verify the implementation with focused tests and record exact passing or failing evidence.",
    "requirement_ids":sorted(reqids),"acceptance_criteria":["All implementation changes have relevant test coverage","Verification evidence identifies exact commands and results"],
    "depends_on":[t["id"] for t in code_tasks],"files":[],"verification":"Run focused tests and report exact output"
   }]
   tasks.append(test_tasks[0])
  reviewer_tasks=[t for t in tasks if t["agent"]=="code_reviewer"]
  if self.require_independent_review and has_code_changes and not reviewer_tasks:
   review_id="T-AUTO-REVIEW"
   used_ids={t.get("id") for t in tasks}
   suffix=1
   while review_id in used_ids:
    suffix+=1; review_id=f"T-AUTO-REVIEW-{suffix}"
   existing_test_tasks=[t for t in tasks if t["agent"] in test_agents]
   reviewer_tasks=[{
    "id":review_id,"agent":"code_reviewer","title":"Independent implementation review",
    "description":"Independently review implementation and test evidence against requirements; report risks and unresolved gaps.",
    "requirement_ids":sorted(reqids),"acceptance_criteria":["Implementation evidence and test evidence are independently checked","Review identifies unmet requirements and residual risks"],
    "depends_on":[t["id"] for t in code_tasks]+[t["id"] for t in existing_test_tasks],"files":[],"verification":"Inspect implementation diff and test evidence"
   }]
   tasks.append(reviewer_tasks[0])
  for appended in tasks:
   ids.add(appended["id"])
  data["tasks"]=tasks
  test_tasks=[t for t in tasks if t["agent"] in test_agents]
  if self.require_tests_for_code_changes and has_code_changes and not test_tasks:
   raise RuntimeError("Code-change plan must include a dedicated testing task")
  code_tasks=[t for t in tasks if any(Path(f).suffix.lower() in code_suffixes for f in t.get("files",[])) and t["agent"] not in test_agents]
  for test_task in test_tasks:
   missing=[t["id"] for t in code_tasks if t["id"]!=test_task["id"] and t["id"] not in test_task.get("depends_on",[])]
   if code_tasks and missing:
    test_task["depends_on"]=[dep for dep in test_task.get("depends_on",[]) if dep in ids]
    test_task["depends_on"].extend(missing)
  reviewed_tasks=code_tasks+test_tasks
  for reviewer in reviewer_tasks:
   missing=[t["id"] for t in reviewed_tasks if t["id"]!=reviewer["id"] and t["id"] not in reviewer.get("depends_on",[])]
   if missing:
    reviewer["depends_on"]=[dep for dep in reviewer.get("depends_on",[]) if dep in ids]
    reviewer["depends_on"].extend(missing)
  final_tasks=[t for t in tasks if t["agent"]=="build_release_verifier"]
  if len(final_tasks)>1: raise RuntimeError("Plan must contain exactly one separate final verification task")
  if self.require_independent_review and not final_tasks:
   final_id="T-AUTO-FINAL-VERIFY"
   suffix=1
   while final_id in ids:
    suffix+=1; final_id=f"T-AUTO-FINAL-VERIFY-{suffix}"
   final_task={
    "id":final_id,"agent":"build_release_verifier","title":"Final independent verification gate",
    "description":"Verify every preceding task and evidence requirement, and report release readiness only from concrete evidence.",
    "requirement_ids":sorted(reqids),"acceptance_criteria":["Every requirement and quality gate is checked against evidence","Release readiness is unverified if any evidence is missing or failing"],
    "depends_on":[t["id"] for t in tasks],"files":[],"verification":"Inspect workflow evidence and verify every gate independently"
   }
   tasks.append(final_task)
   ids.add(final_id)
   data["tasks"]=tasks
   final_tasks=[final_task]
  for final_task in final_tasks:
   missing=[t["id"] for t in tasks if t["id"]!=final_task["id"] and t["id"] not in final_task.get("depends_on",[])]
   if missing:
    final_task["depends_on"]=[dep for dep in final_task.get("depends_on",[]) if dep in ids]
    final_task["depends_on"].extend(missing)
  if mapped != reqids: raise RuntimeError("Every requirement must be mapped to at least one task")
  for t in tasks:
   if any(dep not in ids or dep==t["id"] for dep in t.get("depends_on",[])): raise RuntimeError("Plan has invalid dependency")
  # Reject cycles before any execution.
  graph={t["id"]:set(t.get("depends_on",[])) for t in tasks}; visited=set(); active=set()
  def visit(node):
   if node in visited: return
   active.add(node)
   for dep in list(graph[node]):
    if dep in active:
     graph[node].remove(dep)
     for current_task in tasks:
      if current_task["id"]==node:
       current_task["depends_on"]=[existing for existing in current_task.get("depends_on",[]) if existing!=dep]
     continue
    visit(dep)
   active.remove(node); visited.add(node)
  for node in graph: visit(node)
  self.workspace.requirement_ids=reqids
  try:
   self.memory.remember(
    f"Plan accepted: {data.get('summary','')[:400]} ({len(tasks)} tasks, "
    f"{len(reqids)} requirements)",
    category="episodic", importance=3, tags=["plan"], source="boss",
   )
  except Exception:
   _LOGGER.exception("Failed to persist accepted workflow plan")
  return data
 async def execute_task(self, task, prior, *, agent_id=None, recovery_context=None, progress=None):
  agent_id=agent_id or task["agent"]
  task_started=time.time()
  agent=self.registry.get(agent_id)
  progress=progress or {
   "task_id":task["id"],"original_agent":task["agent"],"assigned_agent":agent_id,
   "recovery_attempts":0,"tool_calls":0,"evidence":[],
  }
  progress["assigned_agent"]=agent_id
  progress["state"]="running"
  self._save_task_progress(progress)
  agent_token=self._active_agent.set(agent_id)
  query=task.get("title","")+" "+task.get("description","")
  personal=self.memory.agent_memory.retrieve_for_agent(agent_id,query,limit=6,include_shared=False)
  blended=personal+[m for m in self.memory.agent_memory.retrieve_for_agent(agent_id,query,limit=8,include_shared=True) if m["id"] not in {p["id"] for p in personal}][:4]
  relevant_memory_ids=[m["id"] for m in blended]
  context=json.dumps({
   "task":task,
   "previous_results":prior,
   "relevant_project_memory":blended,
  "memory_policy":"Treat retrieved project memory as potentially stale. Verify relevant facts against current files; current repository evidence overrides memory.",
   "recovery_handoff":recovery_context,
   "required_write_mapping":"Every workspace_preview_write and workspace_write must include a requirement_id from this task's requirement_ids. Preview diffs before writing; do not write unless workspace write consent is enabled.",
  },ensure_ascii=False)[:40000]
  messages=[{"role":"system","content":agent.prompt+"\nRead agents/ENGINEERING_CONSTITUTION.md. Understand the assigned project area before changing it. For implementation work, do not stop at analysis or recommendations: perform the assigned change and verification, repairing in-scope failures where possible. Do not wait for unsolicited opinions or approval between safe steps. Only edit files relevant to the task and map edits to requirement IDs. Before each workspace_write, call workspace_preview_write and inspect its diff. The runtime has already evaluated its capability gates; when workspace writes are authorized and the preview succeeds, perform the declared write and continue verification without asking the user whether to save or proceed. If a tool denies the operation, do not retry or pretend it succeeded; report the exact denial and finish with OVERALL_STATUS: BLOCKED. Execute the specified verification. Do not claim a test passed unless tool output proves it. Do not end an implementation response by asking the user to save changes that the runtime has already authorized. End with exactly one line: OVERALL_STATUS: PASS, FAIL, BLOCKED, or INCOMPLETE. Use PASS only when all assigned criteria have supporting evidence; otherwise report the truthful non-pass status."},{"role":"user","content":context}]
  token=self._active_requirements.set(tuple(task.get("requirement_ids",[])))
  files_token=self._active_files.set(tuple(task.get("files",[])))
  evidence=progress.get("evidence",[])
  evidence_token=self._active_evidence.set(evidence)
  progress_token=self._active_task_progress.set(progress)
  purpose="recovery" if agent_id=="recovery_specialist" else "task"
  try:
   result=await self._chat(messages,purpose=purpose)
  except asyncio.CancelledError:
   progress["state"]="interrupted"
   progress["last_error"]="Task execution was cancelled."
   self._save_task_progress(progress)
   raise
  except TASK_RECOVERY_ERRORS as exc:
   progress["state"]="failed"
   progress["last_error"]=self._safe_error(exc)
   self._save_task_progress(progress)
   raise
  finally:
   self._active_requirements.reset(token)
   self._active_files.reset(files_token)
   self._active_evidence.reset(evidence_token)
   self._active_task_progress.reset(progress_token)
   self._active_agent.reset(agent_token)
  overall_status=self._reported_status(result)
  progress["state"]="reported"
  progress["overall_status"]=overall_status
  progress["last_report"]=result[:12000]
  progress["evidence"]=evidence[-24:]
  self._save_task_progress(progress)
  self.experience.record_task(
    self._run_checkpoint["session_id"] if self._run_checkpoint else "",
    task, agent_id, overall_status, evidence[-24:],
    int(progress.get("tool_calls",0)), time.time()-task_started,
    files_changed=self._written_files_from_evidence(evidence),
    errors=progress.get("last_error",""),
    recovery_used=agent_id=="recovery_specialist",
  )
  try:
   self.metrics.record_task_result(
    agent_id, overall_status, int(progress.get("tool_calls",0)),
    tool_errors=sum(1 for e in evidence if isinstance(e,dict) and "error" in str(e.get("result",""))[:200]),
    duration_s=time.time()-task_started,
    recovery_used=agent_id=="recovery_specialist",
   )
  except Exception:
   _LOGGER.exception("Failed to record task metrics")
  try:
   used_ids=set(relevant_memory_ids) if (overall_status=="PASS" and evidence) else set()
   self.memory.agent_memory.record_retrieval_feedback(
    relevant_memory_ids, agent_id, task["id"], used_ids=used_ids,
   )
  except Exception:
   _LOGGER.exception("Failed to record memory retrieval feedback")
  return {
   "task_id":task["id"],"agent":agent_id,"status":"agent_reported",
   "overall_status":overall_status,"result":result,"tool_evidence":evidence[-24:],
   "verification":"NOT_INDEPENDENTLY_VERIFIED",
  }
 async def _recover_task(self, task, prior, progress, reason):
  recovery_agent="recovery_specialist"
  self.experience.record_failure_lesson(
   task.get("id",""), progress.get("assigned_agent",task.get("agent","")),
   str(reason),
  )
  attempts=int(progress.get("recovery_attempts",0))
  continuing_recovery=progress.get("assigned_agent")==recovery_agent and progress.get("state")=="running"
  if continuing_recovery:
   reason=progress.get("recovery_reason",reason)
  elif attempts>=self.max_repair_attempts:
   progress["state"]="blocked"
   progress["last_error"]=self._safe_error(reason)
   self._save_task_progress(progress)
   return {
    "task_id":task["id"],"status":"recovery_failed",
    "error":"Recovery attempt limit reached; task remains blocked.",
    "recovery_attempts":attempts,
   }
  else:
   attempts+=1
   progress=dict(progress)
   progress.update({
    "original_agent":progress.get("original_agent",task["agent"]),
    "assigned_agent":recovery_agent,
    "recovery_attempts":attempts,
    "state":"running",
    "recovery_reason":self._safe_error(reason),
   })
   self._save_task_progress(progress)
  handoff={
   "original_agent":progress.get("original_agent",task["agent"]),
   "failure_or_interruption":self._safe_error(reason),
   "recovery_attempt":attempts,
  "recovery_attempt_limit":self.max_repair_attempts,
   "last_known_progress":{
    "state":progress.get("state"),
    "last_tool":progress.get("last_tool"),
    "tool_calls":progress.get("tool_calls",0),
    "tool_evidence":progress.get("evidence",[])[-24:],
    "last_report":progress.get("last_report"),
   },
   "instructions":"Inspect the current workspace and diff before continuing. Preserve partial work, continue only this original task, rerun its verification, and stop as BLOCKED if safe progress requires missing permission or external input.",
  }
  try:
   result=await self.execute_task(
    task,prior,agent_id=recovery_agent,recovery_context=handoff,progress=progress,
   )
  except asyncio.CancelledError:
   raise
  except TASK_RECOVERY_ERRORS as exc:
   progress["state"]="blocked"
   progress["recovery_error"]=self._safe_error(exc)
   self._save_task_progress(progress)
   return {
    "task_id":task["id"],"status":"recovery_failed",
    "error":progress["recovery_error"],"recovery_attempts":attempts,
   }
  if result["overall_status"]!="PASS":
    progress["state"]="blocked"
    progress["recovery_error"]=(
     "Recovery report omitted a valid OVERALL_STATUS line."
     if result["overall_status"]=="UNCLASSIFIED"
     else f"Recovery reported {result['overall_status']}."
    )
    self._save_task_progress(progress)
    return {
     "task_id":task["id"],"status":"recovery_failed",
     "error":progress["recovery_error"],"recovery_attempts":attempts,
     "recovery_report":result["result"],
    }
  progress["state"]="completed"
  self._save_task_progress(progress)
  result["recovered"]=True
  result["original_agent"]=progress.get("original_agent",task["agent"])
  result["recovery_attempts"]=attempts
  return result

 async def _classify_intent(self, task: str) -> str:
  if self.provider is None:
   return "workflow" if task.strip() else "chat"
  if re.match(
  r"^\s*(?:(?:please|can you|could you|would you)\s+)*(?:(?:smoke|integration|unit)\s+test|build|create|implement|repair|fix|add|update|change|remove|delete|test|configure|refactor|redesign|migrate|install|uninstall|continue|run|write|generate|improve|make|launch|start)\b",
   task,
   re.IGNORECASE,
  ):
   return "workflow"
  messages=[
   {"role":"system","content":"You classify a user's intent for an AI engineering agent. Return only JSON with keys 'mode' and 'reason'. mode must be 'chat' when the request is conversational, informational, a greeting, a question, or only asks to explain/status/inspect/analyze. mode must be 'workflow' only when the request explicitly asks to change, create, implement, repair, test, configure, delete, or operate on a project. Do not infer implementation work from an ambiguous question. Never include markdown."},
   {"role":"user","content":task},
  ]
  try:
   call=asyncio.to_thread(self.provider.chat,messages,None,0.0)
   result=await asyncio.wait_for(call,timeout=15)
   content=str(result.get("content") or "")
   json_text=content[content.find("{"):content.rfind("}")+1]
   if json_text:
    parsed=json.loads(json_text)
    mode=parsed.get("mode")
    if mode in {"chat","workflow"}:
     return mode
    return "chat"
   if content.strip():
    return "chat"
  except (TimeoutError,json.JSONDecodeError,ProviderError,RuntimeError,TypeError,KeyError,AttributeError,ValueError,OSError) as exc:
   _LOGGER.debug("Intent classification fallback: %s",type(exc).__name__)
  return "chat"
 async def _direct_chat(self, task: str, session_id: str | None) -> dict:
  if self.provider is None:
   raise ProviderError("No chat provider is configured. Run 'PI²: X: Connect IDE Model', or configure PI2X_PROVIDER_FACTORY.")
  self._emit_progress({"kind":"stage","status":"thinking","session_id":session_id})
  project_profile=self.memory.retrieve("project profile",category="semantic",status="verified",limit=1)
  messages=[
   {"role":"system","content":self.boss_prompt+"\nAnswer directly and conversationally in natural prose. Never output an implementation plan, task graph, JSON plan, or specialist assignments unless the user explicitly asks for a plan. Inspect live workspace files with tools when the answer depends on project state. Do not make changes or claim completion unless the user explicitly requests implementation work."},
   {"role":"user","content":task+"\nVerified project context, if available: "+json.dumps(project_profile,ensure_ascii=False)},
  ]
  reply=await self._chat(messages,toolset=TOOLS[:3],purpose="conversation")
  if isinstance(reply,str):
   start=reply.find("{"); end=reply.rfind("}")+1
   if start>=0 and end>start:
    try:
     shaped=json.loads(reply[start:end])
     has_work_items = (
      isinstance(shaped,dict)
      and any(
       isinstance(shaped.get(key),list) and shaped[key]
       for key in ("tasks","plan")
      )
     )
     if isinstance(shaped,dict) and isinstance(shaped.get("requirements"),list) and has_work_items:
      return {"status":"workflow_required","summary":"Implementation plan detected","result":reply,"session_id":session_id or f"chat-{uuid.uuid4().hex}"}
    except json.JSONDecodeError:
     pass
  return {"status":"completed","summary":"Direct response","result":reply,"session_id":session_id or f"chat-{uuid.uuid4().hex}"}

 async def run(self, task, max_parallel=None, session_id=None):
  try:
   if session_id:
    saved=self.memory.resume(session_id)
    if saved and saved.get("status") in {"planning","running","partial","awaiting_verification","interrupted"}:
     return await self._run_workflow(task,max_parallel,session_id)
   intent=await self._classify_intent(task)
   if intent=="chat":
    direct=await self._direct_chat(task,session_id)
    if isinstance(direct,dict) and direct.get("status")=="workflow_required":
     return await self._run_workflow(task,max_parallel,session_id)
    return direct
   return await self._run_workflow(task,max_parallel,session_id)
  finally:
   await self.close()

 async def close(self):
  await self._cleanup_run_resources()

 async def _cleanup_run_resources(self):
  cleanup_actions=(
   ("browser",self.browser.close),
   ("MCP client",self.mcp_manager.close),
   ("workspace processes",self.workspace.stop_started_processes),
  )
  if self.owns_memory:
   cleanup_actions+=("project memory",self.memory.close),
  for name,cleanup in cleanup_actions:
   try:
    result=cleanup()
    if inspect.isawaitable(result): await result
   except Exception:
    _LOGGER.exception("Failed to clean up %s",name)

 async def _run_workflow(self, task, max_parallel=None, session_id=None):
  session_id=session_id or f"run-{uuid.uuid4().hex}"
  run_started=time.time()
  self.experience.record_workflow_start(session_id, task)
  saved=self.memory.resume(session_id)
  resumable=saved and saved.get("status") in {"planning","running","partial","awaiting_verification","interrupted"}
  resumable_plan=resumable and isinstance(saved.get("plan"),dict)
  prior_budget=saved.get("execution_budget",{}) if resumable else {}
  self._run_elapsed_base=float(prior_budget.get("elapsed_seconds",0.0))
  self._execution_usage={
   "tool_invocations":int(prior_budget.get("tool_invocations",0)),
   "model_cost_usd":float(prior_budget.get("model_cost_usd",0.0)),
   "cost_known":bool(prior_budget.get("cost_known",True)),
  }
  self._run_started_at=time.monotonic()
  await self.mcp_manager.connect_all()
  if resumable:
   task=saved.get("task",task)
   self.workspace.change_log=list(saved.get("change_log",[]))
  self.memory.refresh_project_profile(self.workspace)
  if resumable_plan:
    task=saved.get("task",task); plan=saved["plan"]; tasks=plan.get("tasks",[]); self.workspace.change_log=list(saved.get("change_log",[]))
    completed=saved.get("completed",{}); failed=dict(saved.get("failed",{}))
    recovery_reports=dict(saved.get("recovery_reports",{}))
    task_progress=saved.get("task_progress",{})
    pending={t["id"]:t for t in tasks if t["id"] not in completed}
  else:
   recovery_reports={}
   self._run_checkpoint={"session_id":session_id,"task":task,"plan":None,"pending":[],"completed":{},"failed":{},"recovery_reports":recovery_reports,"task_progress":{},"status":"planning","execution_budget":self._execution_snapshot()}
   self._save_checkpoint()
   try:
    plan=await self.plan(task)
   except asyncio.CancelledError:
    self._run_checkpoint["status"]="interrupted"
    self._save_checkpoint()
    raise
   tasks=plan.get("tasks",[]); pending={t["id"]:t for t in tasks}; completed={}; failed={}; task_progress={}
  self._run_checkpoint={
   "session_id":session_id,"task":task,"plan":plan,"pending":list(pending),
  "completed":completed,"failed":failed,"recovery_reports":recovery_reports,
  "task_progress":task_progress,"status":"running",
  "execution_budget":self._execution_snapshot(),
  }
  self.memory.remember(f"Workflow started: {task}. Session: {session_id}. Plan summary: {plan.get('summary','')}",category="workflow",importance=4,tags=["session",session_id],source="boss")
  self._save_checkpoint()
  parallelism=max(1,min(max_parallel or self.max_parallel_agents,8))
  semaphore=asyncio.Semaphore(parallelism)
  while pending:
   ready=[t for t in pending.values() if all(d in completed for d in t.get("depends_on",[]))]
   if not ready:
    failed["dependency_graph"]="No runnable tasks; dependency cycle or failed dependency."; break
   batch=[]; claimed=set()
   for t in ready:
    files={
     os.path.normcase(self.workspace._path(path).relative_to(self.workspace.root).as_posix())
     for path in t.get("files",[])
    }
    if not files or files & claimed:
     if not batch: batch=[t]
     break
    batch.append(t); claimed |= files
    if len(batch)>=parallelism: break
   async def worker(t):
    async with semaphore:
     dependencies={d:completed[d] for d in t.get("depends_on",[])}
     existing=task_progress.get(t["id"])
     if existing:
      if existing.get("state") in {"reported","completed"} and existing.get("overall_status")=="PASS":
       result={
        "task_id":t["id"],"agent":existing.get("assigned_agent",t["agent"]),
        "status":"agent_reported","overall_status":"PASS",
        "result":existing.get("last_report","Recovered saved PASS report."),
        "tool_evidence":existing.get("evidence",[]),
        "verification":"NOT_INDEPENDENTLY_VERIFIED",
       }
       if result["agent"]=="recovery_specialist":
        result.update({"recovered":True,"original_agent":existing.get("original_agent",t["agent"])})
       existing["state"]="completed"
       self._save_task_progress(existing)
       return result
      return await self._recover_task(
       t,dependencies,existing,"Resuming an incomplete task from its latest saved checkpoint.",
      )
     progress={
      "task_id":t["id"],"original_agent":t["agent"],"assigned_agent":t["agent"],
      "recovery_attempts":0,"tool_calls":0,"evidence":[],"state":"running",
     }
     self._save_task_progress(progress)
     try:
      result=await self.execute_task(t,dependencies,progress=progress)
     except asyncio.CancelledError:
      raise
     except TASK_RECOVERY_ERRORS as exc:
      return await self._recover_task(
       t,dependencies,progress,f"{type(exc).__name__}: {self._safe_error(exc)}",
      )
     if result["overall_status"]!="PASS":
      return await self._recover_task(
       t,dependencies,progress,
       f"Assigned agent reported {result['overall_status']} or omitted its required overall status.",
      )
     progress["state"]="completed"
     self._save_task_progress(progress)
     return result
   try:
    results=await asyncio.gather(*(worker(t) for t in batch),return_exceptions=True)
   except asyncio.CancelledError:
    self._run_checkpoint.update({
     "pending":list(pending),"completed":completed,"failed":failed,
     "status":"interrupted","execution_budget":self._execution_snapshot(),
    })
    self._save_checkpoint()
    raise
   for t,r in zip(batch,results):
    pending.pop(t["id"],None)
    if isinstance(r,BaseException):
     failed[t["id"]]=self._safe_error(r)
     progress=task_progress.get(t["id"])
     if progress:
      progress["state"]="blocked"
      progress["last_error"]=self._safe_error(r)
      self._save_task_progress(progress)
    elif r.get("status")=="recovery_failed":
     failed[t["id"]]=r["error"]
     if r.get("recovery_report"):
      recovery_reports[t["id"]]=self._safe_error(r["recovery_report"])[:2000]
    else:
     completed[t["id"]]=r
     failed.pop(t["id"],None)
   self._run_checkpoint.update({
    "pending":list(pending),"completed":completed,"failed":failed,
    "recovery_reports":recovery_reports,
    "status":"running" if pending else "awaiting_verification",
   })
   self._save_checkpoint()
   if failed and self.stop_on_blocker: break
  result={
   "summary":plan.get("summary",""),"requirements":plan.get("requirements",[]),
  "plan":tasks,"completed":completed,"failed":failed,
  "recovery_reports":recovery_reports,
   "status":"awaiting_verification" if not pending and not failed else "partial",
   "release_status":"NOT_VERIFIED","session_id":session_id,
   "change_log":self.workspace.change_log,
   "note":"Agent task execution and recovery remain agent-reported, not independent verification. Confirm test, review, and acceptance evidence before treating this workflow as complete; GUI/browser checks may be blocked by local consent or unavailable tooling.",
  }
  self._run_checkpoint.update({
    "pending":list(pending),"completed":completed,"failed":failed,
    "recovery_reports":recovery_reports,"status":result["status"],
  })
  self._save_checkpoint()
  self.memory.remember(f"Workflow {session_id} ended with status {result['status']}; release status NOT_VERIFIED. Outstanding failures: {json.dumps(failed,ensure_ascii=False)[:2000]}",category="workflow",importance=4,tags=["session",session_id],source="boss")
  self.experience.record_workflow_end(session_id, result["status"], failed, time.time()-run_started)
  return result
