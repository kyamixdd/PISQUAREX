import asyncio
from types import SimpleNamespace

from pi2x import server


def test_mcp_run_tool_passes_session_id(monkeypatch):
    class Engine:
        async def run(self, task, max_parallel, session_id):
            return {"task": task, "max_parallel": max_parallel, "session_id": session_id}

    monkeypatch.setattr(server, "build_engine", lambda: (Engine(), None))

    result = asyncio.run(server.run_coding_team("continue work", 2, "resume-123"))

    assert result == {
        "task": "continue work",
        "max_parallel": 2,
        "session_id": "resume-123",
    }


def test_server_main_starts_mcp(monkeypatch):
    calls = []
    monkeypatch.setattr(server.mcp, "run", lambda: calls.append("started"))

    server.main()

    assert calls == ["started"]


def test_read_only_server_tool_closes_factory_memory(monkeypatch):
    closed = []
    memory = SimpleNamespace(close=lambda: closed.append(True))
    agent = SimpleNamespace(
        id="backend_engineer", name="Backend Engineer",
        prompt="## Mission\nBuild backend systems",
    )
    engine = SimpleNamespace(memory=memory)
    registry = SimpleNamespace(all=lambda: [agent])
    monkeypatch.setattr(server, "build_engine", lambda: (engine, registry))

    result = server.list_specialist_agents()

    assert result == [{
        "id": "backend_engineer",
        "name": "Backend Engineer",
        "mission": "Build backend systems",
    }]
    assert closed == [True]
