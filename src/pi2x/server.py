import os
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .core.engine import AgentEngine
from .lifecycle import DynamicAgentSource
from .logging_config import configure_logging
from .mcp_client import MCPClientManager
from .memory import ProjectMemory
from .provider import ChatProvider, load_provider
from .providers.routing import RoutingProvider
from .providers.settings import load_saved_provider
from .registry import AgentRegistry
from .runtime_settings import apply_user_consents, load_effective_settings
from .workspace import Workspace


def _resolve_home() -> Path:
    configured = os.getenv("PI2X_HOME")
    if configured:
        root = Path(configured).expanduser().resolve()
        if not (root / "agents" / "BOSS.md").is_file():
            raise FileNotFoundError(f"PI2X_HOME does not contain agents/BOSS.md: {root}")
        return root

    source_root = Path(__file__).resolve().parents[2]
    candidates = (source_root, Path(sys.prefix), Path(sys.prefix) / "share" / "pi2x")
    for candidate in candidates:
        if (candidate / "agents" / "BOSS.md").is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "Cannot locate PI²: X's agent directory. Reinstall the package or set PI2X_HOME."
    )


def build_engine(
    provider: ChatProvider | None = None, *, workspace_root: str | Path | None = None,
    progress_callback=None,
):
    configure_logging()
    root = _resolve_home()
    cfg = load_effective_settings(root)
    apply_user_consents(cfg)
    team = cfg.get("team", {})
    quality = cfg.get("quality_gates", {})
    workflow = cfg.get("workflow", {})
    execution = cfg.get("execution", {})
    security = cfg.get("security", {})
    mcp_config = cfg.get("mcp", {})
    workspace = Workspace(
        workspace_root or os.getenv("PI2X_WORKSPACE", team.get("workspace", ".")),
        team.get("write_enabled", False),
        permission_level=security.get("permission_level", "read-only"),
        allowed_directories=security.get("allowed_directories", ["."]),
        allowed_commands=security.get("allowed_commands"),
        max_command_duration_seconds=execution.get("max_command_duration_seconds", 300),
        network_enabled=security.get("network_enabled", False),
        allowed_browser_origins=security.get("allowed_browser_origins", []),
        allowed_mcp_origins=security.get("allowed_mcp_origins", []),
        browser_enabled=security.get("browser_enabled", False),
        shutdown_behavior=execution.get("shutdown_behavior", "stop"),
        approval_required=security.get("approval_required"),
    )
    if provider is None:
        factory = os.getenv("PI2X_PROVIDER_FACTORY")
        if factory:
            provider = load_provider(factory)
        else:
            provider = load_saved_provider()
            if provider is None:
                provider = load_provider(None)
    if provider is not None:
        provider = RoutingProvider.from_env(provider)
    memory = ProjectMemory(workspace.root)
    mcp_manager = MCPClientManager(workspace, mcp_config)
    registry = AgentRegistry(
        root / "agents",
        dynamic_source=DynamicAgentSource(memory, agents_dir=root / "agents"),
    )
    boss = (root / "agents" / "BOSS.md").read_text(encoding="utf-8")
    max_plan_tasks = min(
        int(team.get("max_plan_tasks", 20)),
        int(quality.get("max_plan_tasks", 20)),
    )
    require_review = quality.get(
        "require_independent_review", workflow.get("require_review", True)
    )
    require_tests = quality.get(
        "require_tests_for_code_changes",
        workflow.get("require_tests_for_code_changes", True),
    )
    engine = AgentEngine(
        provider,
        registry,
        workspace,
        boss,
        max_rounds=team.get("max_tool_rounds_per_agent", 12),
        max_plan_tasks=max_plan_tasks,
        max_parallel_agents=team.get("max_parallel_agents", 4),
        max_runtime_seconds=execution.get("max_runtime_seconds", 3600),
        max_tool_invocations=execution.get("max_tool_invocations", 200),
        max_repair_attempts=execution.get("max_repair_attempts", 1),
        max_model_cost_usd=execution.get("max_model_cost_usd"),
        model_cost_input_per_million_usd=execution.get("model_cost_input_per_million_usd"),
        model_cost_output_per_million_usd=execution.get("model_cost_output_per_million_usd"),
        require_independent_review=require_review,
        require_tests_for_code_changes=require_tests,
        stop_on_blocker=workflow.get("stop_on_blocker", False),
        memory=memory,
        mcp_manager=mcp_manager,
        owns_memory=True,
        progress_callback=progress_callback,
    )
    return engine, registry


mcp = FastMCP("PI²: X")


@mcp.tool()
async def run_coding_team(
    task: str, max_parallel: int | None = None, session_id: str | None = None
) -> dict:
    """Run or resume a coding workflow with one bounded recovery handoff per failed task."""
    engine, _ = build_engine()
    return await engine.run(task, max_parallel, session_id)


@mcp.tool()
def list_specialist_agents() -> list[dict]:
    """List all registered specialist coding agents and their role descriptions."""
    engine, registry = build_engine()
    try:
        return [
            {
                "id": agent.id,
                "name": agent.name,
                "mission": agent.prompt.split("## Mission\n", 1)[-1].split("\n", 1)[0],
            }
            for agent in registry.all()
        ]
    finally:
        engine.memory.close()


@mcp.tool()
def inspect_workspace(path: str = ".") -> list[str]:
    """List workspace files for project inspection."""
    engine, _ = build_engine()
    try:
        return engine.workspace.list_files(path)
    finally:
        engine.memory.close()


@mcp.tool()
def memory_search(query: str, limit: int = 8) -> list[dict]:
    """Search persistent project memory by relevance."""
    engine, _ = build_engine()
    try:
        return engine.memory.retrieve(query, limit=limit)
    finally:
        engine.memory.close()


@mcp.tool()
def agent_performance_stats() -> dict:
    """Per-agent performance metrics from recorded work history."""
    engine, _ = build_engine()
    try:
        return engine.metrics.snapshot()
    finally:
        engine.memory.close()


def main():
    configure_logging()
    mcp.run()


if __name__ == "__main__":
    main()
