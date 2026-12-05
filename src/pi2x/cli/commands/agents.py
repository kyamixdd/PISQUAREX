"""List and inspect specialist agents without loading a model provider."""
import os
from pathlib import Path

from ...evolution import AgentMetricsStore
from ...lifecycle import AgentLifecycleManager
from ...memory import ProjectMemory
from ...registry import AgentRegistry
from ...server import _resolve_home
from ..output import print_json, print_table

LIFECYCLE_CONSENT_ENV = "PI2X_LIFECYCLE_CONSENT"
LIFECYCLE_CONSENT_VALUE = "I_APPROVE_LIFECYCLE_CHANGES"


def _workspace_memory() -> ProjectMemory:
    root = Path(os.getenv("PI2X_WORKSPACE", ".")).expanduser().resolve()
    return ProjectMemory(root)


def _lifecycle(memory: ProjectMemory) -> AgentLifecycleManager:
    manager = AgentLifecycleManager(memory)
    registry = AgentRegistry(_resolve_home() / "agents")
    manager.ensure_permanent_roster(registry)
    return manager


def _require_lifecycle_consent(action: str) -> None:
    if os.getenv(LIFECYCLE_CONSENT_ENV, "") != LIFECYCLE_CONSENT_VALUE:
        raise ValueError(
            f"{action} refused: set {LIFECYCLE_CONSENT_ENV}="
            f"{LIFECYCLE_CONSENT_VALUE} to approve lifecycle changes. "
            "Agent lifecycle mutations require explicit human consent."
        )


def _print_agent(agent: dict) -> None:
    rows = [
        ("id", agent["id"]),
        ("mur_id", agent["mur_id"]),
        ("class", agent["agent_class"]),
        ("origin", agent["origin"]),
        ("state", agent["lifecycle_state"]),
        ("version", agent["version"]),
        ("specialization", agent["specialization"][:100]),
    ]
    print_table(rows)


def execute(args) -> int:
    registry = AgentRegistry(_resolve_home() / "agents")
    command = args.agent_command

    if command == "show":
        print(registry.get(args.agent_id).prompt)
        return 0
    if command == "stats":
        memory = _workspace_memory()
        snapshot = AgentMetricsStore(memory).snapshot()
        if not snapshot:
            print("(no agent metrics recorded yet)")
            return 0
        for agent_id, stats in snapshot.items():
            print(agent_id)
            print_table([(key, value) for key, value in stats.items()])
            print("-" * 40)
        return 0
    if command == "memory":
        memory = _workspace_memory()
        print_json(memory.agent_memory.memory_stats(args.agent_id))
        return 0
    if command == "classes":
        from ...lifecycle.roster import ROSTER

        rows = []
        for agent in registry.all():
            entry = ROSTER.get(agent.id, {})
            rows.append((entry.get("mur_id", "MUR-DYN-?"), agent.id,
                         entry.get("agent_class", "dynamic")))
        for mur_id, agent_id, agent_class in rows:
            print(f"{mur_id:<14} {agent_class:<12} {agent_id}")
        return 0
    if command == "gap":
        manager = _lifecycle(_workspace_memory())
        detection = manager.detect_gap(" ".join(args.task_text))
        print_json(detection)
        return 0
    if command == "history":
        manager = _lifecycle(_workspace_memory())
        entries = manager.history(args.agent_id)
        if not entries:
            print("(no lifecycle history)")
            return 0
        for entry in entries:
            print(
                f"{entry['created_at']:.0f}  {entry['action']:<16} "
                f"{entry['from_state']}->{entry['to_state']}  "
                f"actor={entry['actor']}  {entry['reason'][:80]}"
            )
        return 0
    if command == "assignments":
        manager = _lifecycle(_workspace_memory())
        rows = manager.assignments()
        if not rows:
            print("(no assignments recorded)")
            return 0
        for row in rows:
            print(
                f"{row['agent_id']:<40} {row['task_id']:<20} "
                f"{row['state']:<10} {row['outcome'][:40]}"
            )
        return 0
    if command == "dynamic":
        return _dynamic(args, registry)
    if command == "list":
        print_table([(agent.id, agent.name) for agent in registry.all()])
        return 0
    print("(unknown agents subcommand)")
    return 2


def _dynamic(args, registry) -> int:
    memory = _workspace_memory()
    manager = _lifecycle(memory)
    action = getattr(args, "dynamic_command", None) or "list"

    if action == "list":
        rows = manager.list(agent_class="dynamic", state=args.state)
        if not rows:
            print("(no dynamic agents)")
            return 0
        for agent in rows:
            _print_agent(agent)
            print("-" * 40)
        return 0
    if action == "show":
        agent = manager.get(args.agent_id)
        if agent is None:
            raise KeyError(f"Agent not found: {args.agent_id}")
        print_json(agent)
        return 0
    if action == "create":
        _require_lifecycle_consent("Dynamic agent creation")
        instructions = Path(args.instructions_file).expanduser().read_text(
            encoding="utf-8"
        )
        capabilities = [
            c.strip() for c in args.capabilities.split(",") if c.strip()
        ] or args.specialization.lower().split()
        agent = manager.create_dynamic({
            "name": args.name,
            "specialization": args.specialization,
            "description": args.description,
            "system_instructions": instructions,
            "capability_profile": capabilities,
            "evaluation_criteria": ["task completion with recorded evidence"],
        }, actor="cli:human")
        print(f"Created dynamic agent {agent['id']} ({agent['mur_id']})")
        return 0
    if action == "archive":
        _require_lifecycle_consent("Archival")
        agent = manager.archive(args.agent_id, reason=args.reason,
                                actor="cli:human")
        print(f"Archived {agent['id']} ({agent['mur_id']}); identity preserved.")
        return 0
    if action == "reactivate":
        _require_lifecycle_consent("Reactivation")
        agent = manager.reactivate(args.query, actor="cli:human")
        print(f"Reactivated {agent['id']} ({agent['mur_id']}) "
              f"version {agent['version']}")
        return 0
    raise ValueError(f"Unknown dynamic action: {action}")
