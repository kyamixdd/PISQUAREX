import asyncio
import json
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from pi2x.provider import ProviderError
from pi2x.providers.openai_compatible import (
    OpenAICompatibleProvider,
    create_provider,
)

ROOT = Path(__file__).resolve().parents[1]
PLAN = {
    "summary": "Provider smoke test",
    "requirements": [
        {
            "id": "REQ-01",
            "statement": "Run the configured Python workflow.",
            "acceptance_criteria": ["The local chat endpoint completes the workflow."],
            "verification": "The CLI or MCP tool returns awaiting_verification.",
        }
    ],
    "tasks": [
        {
            "id": "provider-smoke",
            "agent": "documentation_engineer",
            "title": "Exercise configured provider",
            "description": "Complete a harmless provider smoke test.",
            "requirement_ids": ["REQ-01"],
            "acceptance_criteria": ["Return a PASS status."],
            "depends_on": [],
            "files": [],
            "verification": "The configured provider returns a PASS status.",
        },
        {
            "id": "provider-review",
            "agent": "code_reviewer",
            "title": "Review provider smoke test",
            "description": "Confirm the smoke test completed.",
            "requirement_ids": ["REQ-01"],
            "acceptance_criteria": ["Return a PASS status."],
            "depends_on": [],
            "files": [],
            "verification": "The review agent returns a PASS status.",
        },
    ],
}


@contextmanager
def local_chat_endpoint(response_factory, status=200):
    requests = []
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            request_body = json.loads(self.rfile.read(length))
            with lock:
                requests.append(
                    {
                        "path": self.path,
                        "headers": dict(self.headers.items()),
                        "body": request_body,
                    }
                )
            response_body = json.dumps(response_factory(request_body)).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response_body)))
            self.end_headers()
            self.wfile.write(response_body)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_provider_requires_endpoint_and_model(monkeypatch):
    monkeypatch.delenv("PI2X_CHAT_BASE_URL", raising=False)
    monkeypatch.delenv("PI2X_CHAT_MODEL", raising=False)

    with pytest.raises(ProviderError, match="PI2X_CHAT_BASE_URL"):
        create_provider()


@pytest.mark.parametrize(
    "base_url",
    [
        "http://example.invalid/v1",
        "https://user:password@example.invalid/v1",
        "https://example.invalid/v1?api_key=secret",
    ],
)
def test_provider_rejects_insecure_or_credential_bearing_endpoint(base_url):
    with pytest.raises(ProviderError):
        OpenAICompatibleProvider(base_url, "test-model", "test-key")


def test_provider_sends_chat_and_tool_schemas_and_normalizes_response():
    tool_call = {
        "id": "call-1",
        "type": "function",
        "function": {"name": "workspace_list", "arguments": "{}"},
    }

    def response(_):
        return {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [tool_call],
                    }
                }
            ]
        }

    with local_chat_endpoint(response) as (base_url, requests):
        provider = OpenAICompatibleProvider(base_url, "test-model", "test-secret")
        messages = [{"role": "user", "content": "inspect"}]
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "workspace_list",
                    "parameters": {"type": "object"},
                },
            }
        ]
        result = provider.chat(messages, tools, temperature=0.25)

    assert result == {
        "role": "assistant",
        "content": None,
        "tool_calls": [tool_call],
        "model": "test-model",
        "usage": None,
    }
    assert requests[0]["path"] == "/v1/chat/completions"
    assert requests[0]["headers"]["Authorization"] == "Bearer test-secret"
    assert requests[0]["body"] == {
        "model": "test-model",
        "messages": messages,
        "temperature": 0.25,
        "tools": tools,
    }


def test_provider_reports_http_status_without_echoing_response_body():
    def response(_):
        return {"error": "test-secret"}

    with local_chat_endpoint(response, status=503) as (base_url, _):
        provider = OpenAICompatibleProvider(base_url, "test-model", "test-secret")
        with pytest.raises(ProviderError, match="HTTP 503") as error:
            provider.chat([{"role": "user", "content": "hello"}])

    assert "test-secret" not in str(error.value)


def runtime_environment(workspace: Path, base_url: str) -> dict[str, str]:
    environment = os.environ.copy()
    environment.update(
        {
            "PI2X_HOME": str(ROOT),
            "PI2X_WORKSPACE": str(workspace),
            "PI2X_PROVIDER_FACTORY": (
                "pi2x.providers.openai_compatible:create_provider"
            ),
            "PI2X_CHAT_BASE_URL": base_url,
            "PI2X_CHAT_MODEL": "runtime-smoke-test",
            "PI2X_CHAT_API_KEY": "local-test-key",
            "PI2X_CHAT_TIMEOUT_SECONDS": "10",
        }
    )
    return environment


def runtime_response(request_body):
    last_user_message = next(
        message
        for message in reversed(request_body["messages"])
        if message["role"] == "user"
    )
    has_tool_result = any(
        message["role"] == "tool" for message in request_body["messages"]
    )
    if not has_tool_result:
        return {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "local-smoke-call",
                                "type": "function",
                                "function": {
                                    "name": "workspace_list",
                                    "arguments": '{"limit":1}',
                                },
                            }
                        ],
                    }
                }
            ]
        }
    if "Create a rigorous full-stack delivery plan" in last_user_message["content"]:
        content = json.dumps(PLAN)
    else:
        content = "Local provider smoke test passed.\nOVERALL_STATUS: PASS"
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def test_cli_runs_with_explicit_local_chat_provider(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with local_chat_endpoint(runtime_response) as (base_url, requests):
        result = subprocess.run(
            [sys.executable, "-m", "pi2x.cli", "run", "smoke test the provider"],
            cwd=ROOT,
            env=runtime_environment(workspace, base_url),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    assert result.returncode == 0, result.stderr
    workflow = json.loads(result.stdout)
    assert workflow["status"] == "awaiting_verification"
    assert not workflow["failed"]
    assert len(requests) >= 6


def test_mcp_run_tool_uses_explicit_local_chat_provider(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    async def call_workflow(base_url):
        parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "pi2x.server"],
            env=runtime_environment(workspace, base_url),
        )
        async with (
            stdio_client(parameters) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            response = await session.call_tool(
                "run_coding_team",
                {"task": "smoke test the MCP provider", "max_parallel": 1},
            )
            assert not response.isError
            text = "\n".join(
                item.text for item in response.content if hasattr(item, "text")
            )
            return json.loads(text)

    with local_chat_endpoint(runtime_response) as (base_url, requests):
        workflow = asyncio.run(call_workflow(base_url))

    assert workflow["status"] == "awaiting_verification"
    assert not workflow["failed"]
    assert len(requests) >= 6
