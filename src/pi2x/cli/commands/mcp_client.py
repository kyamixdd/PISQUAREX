"""Manage configured external MCP servers without affecting local workflows."""
from __future__ import annotations

import asyncio
import json

from ...mcp_client import MCPClientError
from ...server import build_engine
from ..output import print_json


async def _run(args) -> dict:
    engine, _ = build_engine()
    manager = engine.mcp_manager
    try:
        if args.mcp_action == "servers":
            return {"servers": manager.status()}
        await manager.connect_all(strict=args.mcp_action in {"discover", "call"})
        if args.mcp_action == "status":
            return {"servers": manager.status()}
        if args.mcp_action == "discover":
            return {
                "servers": manager.status(),
                "tools": manager.discovered_tools(),
            }
        if args.mcp_action == "call":
            try:
                arguments = json.loads(args.arguments)
            except json.JSONDecodeError as exc:
                raise MCPClientError(f"Tool arguments must be valid JSON: {exc.msg}") from exc
            if not isinstance(arguments, dict):
                raise MCPClientError("MCP tool arguments must be a JSON object")
            qualified_name = f"mcp__{args.server}__{args.tool}"
            return await manager.call_tool(qualified_name, arguments)
        raise MCPClientError(f"Unknown MCP client action: {args.mcp_action}")
    finally:
        close = getattr(engine, "close", None)
        if close is None:
            await manager.close()
        else:
            await close()


def execute(args) -> int:
    result = asyncio.run(_run(args))
    print_json(result)
    return 0