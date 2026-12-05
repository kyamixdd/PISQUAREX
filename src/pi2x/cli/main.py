"""PI²: X CLI entry point."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .. import __release_name__, __version__
from ..logging_config import configure_logging


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pi2x",
        description="Run the PI²: X specialist engineering team.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__} ({__release_name__})",
    )
    commands = parser.add_subparsers(dest="command")

    run = commands.add_parser("run", help="Run a specialist engineering workflow")
    run.add_argument("task", nargs="+")
    run.add_argument("--parallel", type=int)
    run.add_argument("--session-id")
    run.add_argument("--workspace", type=Path)

    agents = commands.add_parser("agents", help="Inspect specialist agents")
    agent_commands = agents.add_subparsers(dest="agent_command")
    agent_commands.add_parser("list")
    show = agent_commands.add_parser("show")
    show.add_argument("agent_id")
    agent_commands.add_parser("stats")
    agent_memory = agent_commands.add_parser("memory")
    agent_memory.add_argument("agent_id")
    agent_commands.add_parser("classes")
    gap_cmd = agent_commands.add_parser("gap")
    gap_cmd.add_argument("task_text", nargs="+")
    agent_history = agent_commands.add_parser("history")
    agent_history.add_argument("agent_id")
    agent_commands.add_parser("assignments")
    dynamic = agent_commands.add_parser("dynamic")
    dynamic_commands = dynamic.add_subparsers(dest="dynamic_command")
    dynamic_list = dynamic_commands.add_parser("list")
    dynamic_list.add_argument("--state")
    dynamic_show = dynamic_commands.add_parser("show")
    dynamic_show.add_argument("agent_id")
    dynamic_create = dynamic_commands.add_parser("create")
    dynamic_create.add_argument("--name", required=True)
    dynamic_create.add_argument("--specialization", required=True)
    dynamic_create.add_argument("--description", required=True)
    dynamic_create.add_argument("--instructions-file", required=True)
    dynamic_create.add_argument("--capabilities", default="")
    dynamic_archive = dynamic_commands.add_parser("archive")
    dynamic_archive.add_argument("agent_id")
    dynamic_archive.add_argument("--reason", default="")
    dynamic_reactivate = dynamic_commands.add_parser("reactivate")
    dynamic_reactivate.add_argument("query")

    memory_cmd = commands.add_parser("memory", help="Inspect persistent memory")
    memory_commands = memory_cmd.add_subparsers(dest="memory_command")
    memory_search = memory_commands.add_parser("search")
    memory_search.add_argument("query")
    memory_search.add_argument("--category")
    memory_search.add_argument("--status")
    memory_search.add_argument("--agent")
    memory_search.add_argument("--shared", action="store_true")
    memory_search.add_argument("--limit", type=int, default=10)
    memory_add = memory_commands.add_parser("add")
    memory_add.add_argument("content")
    memory_add.add_argument("--category", default="note")
    memory_add.add_argument("--status", choices=["active", "verified", "unverified", "assumption"], default="active")
    memory_add.add_argument("--importance", type=int, default=3)
    memory_add.add_argument("--tag", action="append", default=[])
    memory_commands.add_parser("profile")
    memory_reindex = memory_commands.add_parser(
        "reindex", help="Build/update local semantic memory vectors"
    )
    memory_reindex.add_argument("--limit", type=int, default=5000)
    memory_show = memory_commands.add_parser("show")
    memory_show.add_argument("memory_id")
    memory_commands.add_parser("stats")
    memory_commands.add_parser("migrate")
    memory_agent = memory_commands.add_parser("agent")
    memory_agent.add_argument("agent_id")
    memory_export = memory_commands.add_parser("export")
    memory_export.add_argument("agent_id")
    memory_export.add_argument("--format", choices=["json", "markdown"], default="json")
    memory_export.add_argument("--out", type=Path)
    memory_backup = memory_commands.add_parser("backup")
    memory_backup.add_argument("--out", type=Path)
    memory_update = memory_commands.add_parser("update")
    memory_update.add_argument("memory_id")
    memory_update.add_argument("--content")
    memory_update.add_argument("--category")
    memory_update.add_argument("--status")
    memory_update.add_argument("--importance", type=int)
    memory_update.add_argument("--tag", action="append")
    memory_clear = memory_commands.add_parser("clear")
    memory_clear.add_argument("--confirm", action="store_true")
    memory_publish = memory_commands.add_parser("publish")
    memory_publish.add_argument("memory_id")
    memory_publish.add_argument("--agent", required=True)
    memory_publish.add_argument("--task", default="")
    memory_unpublish = memory_commands.add_parser("unpublish")
    memory_unpublish.add_argument("memory_id")
    memory_unpublish.add_argument("--agent", required=True)

    evolution = commands.add_parser(
        "evolution", help="Evolution Core status and human approval gates"
    )
    evolution_commands = evolution.add_subparsers(dest="evolution_command")
    evolution_commands.add_parser("status")
    benchmark = evolution_commands.add_parser(
        "benchmark", help="Run a deterministic versioned benchmark suite"
    )
    benchmark.add_argument("name", nargs="?", default="selftest")
    baseline = evolution_commands.add_parser(
        "baseline", help="Pin a fully passing benchmark run as the baseline"
    )
    baseline.add_argument("--run-id")
    evolution_create = evolution_commands.add_parser("create")
    evolution_create.add_argument("title")
    evolution_create.add_argument("target")
    evolution_create.add_argument("objective")
    evolution_create.add_argument("--baseline-ref", default="")
    evolution_create.add_argument("--rollback-ref", default="")
    evolution_experiment = evolution_commands.add_parser("experiment")
    evolution_experiment.add_argument("proposal_id")
    evolution_experiment.add_argument("--benchmark-json")
    evolution_experiment.add_argument("--cleanup", action="store_true")
    proposal_list = evolution_commands.add_parser("proposals")
    proposal_list.add_argument("--state")
    evolution_show = evolution_commands.add_parser("show")
    evolution_show.add_argument("proposal_id")
    evolution_review = evolution_commands.add_parser("review")
    evolution_review.add_argument("proposal_id")
    evolution_promote = evolution_commands.add_parser("promote")
    evolution_promote.add_argument("proposal_id")
    evolution_reject = evolution_commands.add_parser("reject")
    evolution_reject.add_argument("proposal_id")
    evolution_rollback = evolution_commands.add_parser("rollback")
    evolution_rollback.add_argument("version_id")

    commands.add_parser("config", help="Show effective non-secret configuration")
    session = commands.add_parser("session", help="Inspect saved sessions")
    session.add_argument("action", nargs="?", choices=["list", "show", "resume"], default="list")
    session.add_argument("session_id", nargs="?")
    session.add_argument("--parallel", type=int)
    verify = commands.add_parser("verify", help="Review verification evidence")
    verify.add_argument("--session-id", required=True)
    provider = commands.add_parser("provider", help="Select a model available in VS Code")
    provider_commands = provider.add_subparsers(dest="provider_command")
    provider_commands.add_parser("list", help="List chat models exposed by VS Code")
    provider_use = provider_commands.add_parser("use", help="Select a VS Code model by ID")
    provider_use.add_argument("model_id")
    provider_commands.add_parser("status", help="Check the IDE model bridge and selection")
    commands.add_parser("tui", help="Open the terminal command center")
    mcp_cmd = commands.add_parser("mcp", help="Start the MCP server or manage external MCP clients")
    mcp_commands = mcp_cmd.add_subparsers(dest="mcp_action")
    mcp_commands.add_parser("servers", help="List configured external MCP servers")
    mcp_commands.add_parser("status", help="Connect and report external MCP server status")
    mcp_commands.add_parser("discover", help="Discover allowlisted external MCP tools")
    mcp_call = mcp_commands.add_parser("call", help="Call an allowlisted external MCP tool")
    mcp_call.add_argument("server")
    mcp_call.add_argument("tool")
    mcp_call.add_argument("arguments", nargs="?", default="{}")
    return parser


def main() -> int:
    configure_logging()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")

    parser = _build_parser()
    args = parser.parse_args()

    if args.command is None or args.command == "tui":
        from ..tui import main as launch_tui

        launch_tui()
        return 0

    if args.command == "mcp" and args.mcp_action is None:
        from ..server import main as start_server

        start_server()
        return 0

    try:
        if args.command == "run":
            from .commands.run import execute
        elif args.command == "agents":
            from .commands.agents import execute
        elif args.command == "memory":
            from .commands.memory import execute
        elif args.command == "evolution":
            from .commands.evolution import execute
        elif args.command == "config":
            from .commands.config import execute
        elif args.command == "session":
            from .commands.session import execute
        elif args.command == "verify":
            from .commands.verify import execute
        elif args.command == "provider":
            from .commands.provider import execute
        elif args.command == "mcp":
            from .commands.mcp_client import execute
        else:
            parser.print_help()
            return 0
        return execute(args)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"PI²: X: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
