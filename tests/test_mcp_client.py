import asyncio
import sys
from pathlib import Path

import pytest

from pi2x.core.engine import AgentEngine
from pi2x.mcp_client import MCPClientError, MCPClientManager
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace

ROOT = Path(__file__).resolve().parents[1]
ECHO_SERVER = ROOT / "tests" / "mcp_echo_server.py"


def _manager(tmp_path, monkeypatch, *, allowed_tools=None, require_tool_consent=True):
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "extended-execution")
    monkeypatch.setenv("PI2X_MCP_CONSENT", "I_ALLOW_MCP_SERVERS")
    if require_tool_consent:
        monkeypatch.setenv("PI2X_MCP_TOOL_CONSENT", "I_ALLOW_MCP_TOOL_EXECUTION")
    else:
        monkeypatch.delenv("PI2X_MCP_TOOL_CONSENT", raising=False)
    workspace = Workspace(tmp_path, permission_level="extended-execution")
    config = {
        "enabled": True,
        "servers": [{
            "name": "local-test",
            "enabled": True,
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(ECHO_SERVER)],
            "allowed_tools": ["add_numbers"] if allowed_tools is None else allowed_tools,
            "approval_required": True,
        }],
    }
    return MCPClientManager(workspace, config)


def test_stdio_discovery_validation_execution_and_cleanup(monkeypatch, tmp_path):
    manager = _manager(tmp_path, monkeypatch)

    async def exercise():
        try:
            statuses = await manager.connect_all(strict=True)
            assert statuses[0]["state"] == "connected"
            assert statuses[0]["tools"] == ["add_numbers"]
            exposed = manager.tool_schemas()
            assert exposed[0]["function"]["name"] == "mcp__local-test__add_numbers"
            assert "untrusted external mcp tool" in exposed[0]["function"]["description"].lower()

            with pytest.raises(MCPClientError, match="schema validation"):
                await manager.call_tool("mcp__local-test__add_numbers", {"left": "bad", "right": 3})

            result = await manager.call_tool(
                "mcp__local-test__add_numbers", {"left": 20, "right": 22}
            )
            assert result["isError"] is False
            assert "42" in str(result)
        finally:
            await manager.close()
        assert manager.status()[0]["state"] == "disconnected"
        assert manager.tool_schemas() == []

    asyncio.run(exercise())


def test_mcp_connection_requires_consent_and_can_remain_optional(monkeypatch, tmp_path):
    monkeypatch.delenv("PI2X_MCP_CONSENT", raising=False)
    manager = _manager(tmp_path, monkeypatch)
    monkeypatch.delenv("PI2X_MCP_CONSENT", raising=False)

    async def exercise():
        statuses = await manager.connect_all()
        assert statuses[0]["state"] == "blocked"
        assert manager.tool_schemas() == []
        with pytest.raises(MCPClientError, match="PI2X_MCP_CONSENT"):
            await manager.connect_all(strict=True)
        await manager.close()

    asyncio.run(exercise())


def test_mcp_tool_requires_separate_execution_consent(monkeypatch, tmp_path):
    manager = _manager(tmp_path, monkeypatch, require_tool_consent=False)

    async def exercise():
        await manager.connect_all(strict=True)
        with pytest.raises(MCPClientError, match="PI2X_MCP_TOOL_CONSENT"):
            await manager.call_tool("mcp__local-test__add_numbers", {"left": 2, "right": 3})
        await manager.close()

    asyncio.run(exercise())


def test_mcp_allowlist_blocks_unapproved_discovered_tool(monkeypatch, tmp_path):
    manager = _manager(tmp_path, monkeypatch, allowed_tools=[])

    async def exercise():
        await manager.connect_all(strict=True)
        assert manager.tool_schemas() == []
        with pytest.raises(MCPClientError, match="allowed_tools"):
            await manager.call_tool("mcp__local-test__add_numbers", {"left": 2, "right": 3})
        await manager.close()

    asyncio.run(exercise())


def test_mcp_http_requires_https_network_permission_and_origin_allowlist(tmp_path):
    workspace = Workspace(
        tmp_path, network_enabled=True,
        allowed_mcp_origins=["https://mcp.example.test"],
    )
    manager = MCPClientManager(workspace)
    manager._validate_remote_origin("https://mcp.example.test/mcp")
    with pytest.raises(MCPClientError, match="not allowed"):
        manager._validate_remote_origin("https://other.example.test/mcp")
    with pytest.raises(MCPClientError, match="HTTPS"):
        manager._validate_remote_origin("http://mcp.example.test/mcp")


def test_invalid_optional_mcp_config_does_not_break_disabled_runtime(tmp_path):
    manager = MCPClientManager(
        Workspace(tmp_path),
        {"enabled": False, "servers": [{"name": "invalid name", "transport": "stdio"}]},
    )
    assert manager.status()[0]["state"] == "error"
    assert "Invalid or duplicate" in manager.status()[0]["error"]
    assert asyncio.run(manager.connect_all())[0]["state"] == "error"


def test_engine_dispatches_external_tools_only_after_discovery(monkeypatch, tmp_path):
    manager = _manager(tmp_path, monkeypatch)

    class Provider:
        calls = 0

        def chat(self, messages, tools=None):
            self.calls += 1
            if self.calls == 1:
                names = {tool["function"]["name"] for tool in tools}
                assert "mcp__local-test__add_numbers" in names
                return {"tool_calls": [{
                    "id": "external-call",
                    "function": {
                        "name": "mcp__local-test__add_numbers",
                        "arguments": '{"left": 20, "right": 22}',
                    },
                }]}
            tool_messages = [message["content"] for message in messages if message.get("role") == "tool"]
            assert "42" in str(tool_messages)
            return {"content": "External tool result received."}

    engine = AgentEngine(
        Provider(), AgentRegistry(ROOT / "agents"), manager.workspace,
        "Boss prompt", mcp_manager=manager,
    )

    async def exercise():
        await manager.connect_all(strict=True)
        try:
            return await engine._chat([{"role": "user", "content": "add 20 and 22"}])
        finally:
            await manager.close()

    assert asyncio.run(exercise()) == "External tool result received."


def test_mcp_cli_parser_preserves_server_mode_and_exposes_management_commands():
    from pi2x.cli.main import _build_parser

    parser = _build_parser()
    assert parser.parse_args(["mcp"]).mcp_action is None
    assert parser.parse_args(["mcp", "discover"]).mcp_action == "discover"
    call = parser.parse_args(["mcp", "call", "docs", "search", '{"q":"guide"}'])
    assert (call.server, call.tool, call.arguments) == ("docs", "search", '{"q":"guide"}')


def test_mcp_status_cli_reports_server_state_and_closes_manager(monkeypatch, capsys):
    from pi2x.cli.commands import mcp_client
    from pi2x.cli.main import _build_parser

    class Manager:
        closed = False

        async def connect_all(self, strict=False):
            assert strict is False

        def status(self):
            return [{"name": "docs", "state": "connected", "tool_count": 1}]

        async def close(self):
            self.closed = True

    manager = Manager()
    class Engine:
        mcp_manager = manager

    monkeypatch.setattr(mcp_client, "build_engine", lambda: (Engine(), None))
    args = _build_parser().parse_args(["mcp", "status"])

    assert mcp_client.execute(args) == 0
    assert manager.closed is True
    assert '"state": "connected"' in capsys.readouterr().out


def test_tool_failure_updates_server_status(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)

    class FailedSession:
        async def call_tool(self, name, arguments):
            raise RuntimeError("remote server disconnected")

    manager._connections["local-test"] = FailedSession()
    manager._tools["mcp__local-test__add_numbers"] = {
        "server": "local-test", "name": "add_numbers",
        "schema": {"type": "object"}, "description": "add",
    }
    manager._states["local-test"]["state"] = "connected"

    async def exercise():
        with pytest.raises(MCPClientError, match="disconnected"):
            await manager.call_tool("mcp__local-test__add_numbers", {})

    asyncio.run(exercise())
    assert manager.status()[0]["state"] == "error"
    assert "disconnected" in manager.status()[0]["error"]
