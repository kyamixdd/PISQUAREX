"""Inspect and search persistent project memory."""
import os
from pathlib import Path

from ...memory import ProjectMemory
from ..output import print_json, print_table


def _memory() -> ProjectMemory:
    root = Path(os.getenv("PI2X_WORKSPACE", ".")).expanduser().resolve()
    return ProjectMemory(root)


def execute(args) -> int:
    memory = _memory()
    try:
        return _execute(args, memory)
    finally:
        memory.close()


def _execute(args, memory: ProjectMemory) -> int:
    action = getattr(args, "memory_command", None) or "stats"
    if action == "search":
        if getattr(args, "agent", None):
            rows = memory.agent_memory.retrieve_for_agent(
                args.agent, args.query,
                limit=getattr(args, "limit", 10) or 10,
                include_shared=True,
            )
        elif getattr(args, "shared", False):
            rows = memory.agent_memory.retrieve_shared(
                args.query, limit=getattr(args, "limit", 10) or 10,
            )
        else:
            rows = memory.retrieve(
                args.query,
                limit=getattr(args, "limit", 10) or 10,
                category=getattr(args, "category", None),
                status=getattr(args, "status", None),
            )
        if not rows:
            print("(no matching memories)")
            return 0
        for row in rows:
            print_table([
                ("id", row["id"]),
                ("category", row["category"]),
                ("status", row["status"]),
                ("origin", row.get("origin", "project")),
                ("agent", row.get("agent_id") or "-"),
                ("importance", row["importance"]),
                ("tags", ", ".join(row["tags"])),
                ("content", row["content"][:200]),
            ])
            print("-" * 40)
        return 0
    if action == "add":
        record = memory.remember(
            args.content,
            category=args.category,
            status=args.status,
            importance=args.importance,
            tags=args.tag,
            source="cli:user",
        )
        print_json(record)
        return 0
    if action == "profile":
        from ...workspace import Workspace

        workspace = Workspace(
            memory.root,
            write_enabled=False,
            allowed_directories=["."],
            permission_level="read-only",
        )
        print_json(memory.refresh_project_profile(workspace))
        return 0
    if action == "reindex":
        indexed = memory.reindex_semantic(getattr(args, "limit", 5000))
        print_json({
            "indexed": indexed,
            "model": memory.semantic_embedder.model_id,
        })
        return 0
    if action == "show":
        record = memory.retriever.get_by_id(args.memory_id)
        if record is None:
            raise KeyError(f"Memory not found: {args.memory_id}")
        print_json(record.__dict__)
        return 0
    if action == "update":
        changes = {
            key: getattr(args, key, None)
            for key in ("content", "category", "status", "importance", "tag")
            if getattr(args, key, None) is not None
        }
        if not changes:
            raise ValueError("Specify at least one field to update")
        if "tag" in changes:
            changes["tags"] = changes.pop("tag")
        print_json(memory.update_memory(args.memory_id, **changes))
        return 0
    if action == "clear":
        if not getattr(args, "confirm", False):
            raise ValueError(
                "Memory clear refused. Re-run with --confirm; sessions and work history are preserved."
            )
        deleted = memory.clear_memories()
        print(f"Cleared {deleted} memory records; sessions and work history were preserved.")
        return 0
    if action == "stats":
        stats = memory.knowledge.stats()
        stats["db_path"] = str(memory.store.db_path)
        stats["integrity"] = memory.store.integrity_check()
        stats["evaluation"] = memory.agent_memory.evaluation_summary()
        print_json(stats)
        return 0
    if action == "agent":
        print_json(memory.agent_memory.memory_stats(args.agent_id))
        return 0
    if action == "export":
        out = memory.agent_memory.export_agent(
            args.agent_id, fmt=args.format, out_path=args.out,
        )
        if args.out is None:
            print(out)
        else:
            print(f"Exported {args.agent_id} memory to {out}")
        return 0
    if action == "backup":
        path = memory.agent_memory.backup(args.out)
        print(f"Memory database backed up to {path}")
        return 0
    if action == "publish":
        result = memory.agent_memory.publish(
            args.agent, args.memory_id, task_id=args.task,
        )
        print_json(result)
        return 0
    if action == "unpublish":
        print_json(memory.agent_memory.unpublish(args.agent, args.memory_id))
        return 0
    if action == "migrate":
        from ...memory.migrate import migrate_jsonl_to_sqlite

        result = migrate_jsonl_to_sqlite(memory.journal, memory.store)
        print_json(result)
        return 0
    raise ValueError(f"Unknown memory action: {action}")
