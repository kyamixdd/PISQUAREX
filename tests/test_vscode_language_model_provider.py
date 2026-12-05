import json
from io import BytesIO
from urllib.error import HTTPError

import pytest

from pi2x.provider import ProviderError
from pi2x.providers.routing import RoutingProvider
from pi2x.providers.vscode_language_model import (
    VSCodeLanguageModelProvider,
    create_provider,
    read_config,
)
from pi2x.server import build_engine


def _config(path, **updates):
    value = {
        "host": "127.0.0.1",
        "port": 43125,
        "token": "a" * 64,
        "model": "copilot/gpt-4.1",
    }
    value.update(updates)
    path.write_text(json.dumps(value), encoding="utf-8")
    return value


def test_create_provider_returns_none_without_bridge_config(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_VSCODE_BRIDGE_CONFIG", str(tmp_path / "missing.json"))

    assert create_provider() is None


def test_engine_uses_ide_provider_when_bridge_config_exists(monkeypatch, tmp_path):
    root = tmp_path / "install"
    root.mkdir()
    (root / "agents").mkdir()
    source_root = __import__("pathlib").Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PI2X_HOME", str(source_root))
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path / "workspace"))
    monkeypatch.setenv("PI2X_VSCODE_BRIDGE_CONFIG", str(tmp_path / "bridge.json"))
    _config(tmp_path / "bridge.json")
    monkeypatch.delenv("PI2X_PROVIDER_FACTORY", raising=False)

    engine, _ = build_engine()

    assert isinstance(engine.provider, RoutingProvider)
    assert isinstance(engine.provider.default, VSCodeLanguageModelProvider)


def test_bridge_config_rejects_non_loopback_hosts(monkeypatch, tmp_path):
    config_path = tmp_path / "bridge.json"
    _config(config_path, host="192.0.2.1")
    monkeypatch.setenv("PI2X_VSCODE_BRIDGE_CONFIG", str(config_path))

    with pytest.raises(ProviderError, match="loopback"):
        read_config()


def test_provider_lists_models_and_forwards_chat_request(monkeypatch, tmp_path):
    config_path = tmp_path / "bridge.json"
    config = _config(config_path)
    monkeypatch.setenv("PI2X_VSCODE_BRIDGE_CONFIG", str(config_path))
    provider = create_provider()
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request)
        if request.full_url.endswith("/models"):
            body = {"data": [{"id": "copilot/gpt-4.1", "vendor": "GitHub Copilot"}]}
        else:
            payload = json.loads(request.data)
            assert payload["model"] == config["model"]
            assert payload["tools"][0]["function"]["name"] == "workspace_read_file"
            body = {
                "model": "copilot/gpt-4.1",
                "choices": [{"message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "workspace_read_file", "arguments": "{}"},
                    }],
                }}],
            }
        return _FakeResponse(body)

    monkeypatch.setattr("pi2x.providers.vscode_language_model.urlopen", fake_urlopen)

    assert provider.list_models()[0]["vendor"] == "GitHub Copilot"
    response = provider.chat(
        [{"role": "user", "content": "Inspect this workspace"}],
        tools=[{"type": "function", "function": {"name": "workspace_read_file", "parameters": {"type": "object"}}}],
    )

    assert response["tool_calls"][0]["id"] == "call-1"
    assert requests[0].get_method() == "GET"
    assert requests[1].get_method() == "POST"
    assert requests[1].get_header("Authorization") == f"Bearer {config['token']}"


def test_http_error_includes_sanitized_bridge_detail(monkeypatch, tmp_path):
    config_path = tmp_path / "bridge.json"
    config = _config(config_path)
    monkeypatch.setenv("PI2X_VSCODE_BRIDGE_CONFIG", str(config_path))
    provider = VSCodeLanguageModelProvider(config)

    def fake_urlopen(*_args, **_kwargs):
        raise HTTPError(
            "http://127.0.0.1:43125/v1/chat/completions",
            400,
            "Bad Request",
            {},
            BytesIO(json.dumps({"error": {"message": "Selected model rejected the request"}}).encode()),
        )

    monkeypatch.setattr("pi2x.providers.vscode_language_model.urlopen", fake_urlopen)

    with pytest.raises(ProviderError, match="Selected model rejected the request"):
        provider.chat([{"role": "user", "content": "hello"}])


def test_select_model_persists_id_without_changing_bridge_credentials(monkeypatch, tmp_path):
    config_path = tmp_path / "bridge.json"
    config = _config(config_path, model=None)
    monkeypatch.setenv("PI2X_VSCODE_BRIDGE_CONFIG", str(config_path))
    provider = VSCodeLanguageModelProvider(config)

    provider.select_model("copilot/claude-sonnet")

    saved = json.loads(config_path.read_text(encoding="utf-8"))
    assert saved["model"] == "copilot/claude-sonnet"
    assert saved["token"] == config["token"]
    assert not (tmp_path / "bridge.json.tmp").exists()


class _FakeResponse:
    def __init__(self, value):
        self._data = json.dumps(value).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def read(self, _limit):
        return self._data
