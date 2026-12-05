"""Inspect saved workflow checkpoints."""
import asyncio
import json
import os
import re
from pathlib import Path


def execute(args) -> int:
    sessions_dir = (
        Path(os.getenv("PI2X_WORKSPACE", ".")).expanduser().resolve()
        / ".pi2x"
        / "sessions"
    )
    if args.action == "list":
        if sessions_dir.exists():
            for session_file in sorted(sessions_dir.glob("*.json")):
                print(session_file.stem)
        return 0

    if args.action == "resume":
        if not args.session_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.session_id):
            raise ValueError("A valid session ID is required to resume")
        session_file = sessions_dir / f"{args.session_id}.json"
        if not session_file.is_file():
            raise FileNotFoundError(f"Session not found: {args.session_id}")
        payload = json.loads(session_file.read_text(encoding="utf-8")).get("payload", {})
        objective = payload.get("task")
        if not objective:
            raise ValueError(f"Session has no resumable objective: {args.session_id}")
        from ...server import build_engine

        engine, _ = build_engine()
        result = asyncio.run(engine.run(objective, args.parallel, args.session_id))
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return 0

    if (
        not args.session_id
        or not args.session_id.replace("-", "").replace("_", "").isalnum()
    ):
        raise ValueError("A valid session ID is required")

    session_file = sessions_dir / f"{args.session_id}.json"
    if not session_file.is_file():
        raise FileNotFoundError(f"Session not found: {args.session_id}")
    payload = json.loads(session_file.read_text(encoding="utf-8"))
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0
