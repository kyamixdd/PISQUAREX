"""Execute a Principle-led engineering workflow."""
import asyncio
import os

from ...core.orchestrator import Orchestrator
from ...server import build_engine
from ..output import print_json


def execute(args) -> int:
    if args.workspace is not None:
        os.environ["PI2X_WORKSPACE"] = str(args.workspace.expanduser().resolve())

    engine, _ = build_engine()
    result = asyncio.run(
        Orchestrator(engine).run(
            " ".join(args.task),
            args.parallel,
            args.session_id,
        )
    )
    print_json(result)
    return 0
