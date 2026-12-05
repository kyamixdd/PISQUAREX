import asyncio
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from pi2x.engine import AgentEngine
from pi2x.provider import ProviderError, load_provider
from pi2x.providers.routing import RoutingProvider
from pi2x.registry import AgentRegistry
from pi2x.server import build_engine
from pi2x.workspace import Workspace


@pytest.fixture(autouse=True)
def isolate_vscode_bridge_config(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "PI2X_VSCODE_BRIDGE_CONFIG",
        str(tmp_path / "vscode-bridge-config.json"),
    )
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(tmp_path / "provider-settings.json"))


def test_provider_is_not_selected_without_an_explicit_factory():
    assert load_provider(None) is None


def test_provider_factory_is_loaded_by_import_path(monkeypatch):
    module = ModuleType("test_chat_adapter")

    class Adapter:
        def chat(self, messages, tools=None, temperature=0.1):
            return {"content": "ok"}

    module.create = Adapter
    monkeypatch.setitem(sys.modules, module.__name__, module)

    provider = load_provider("test_chat_adapter:create")

    assert isinstance(provider, Adapter)


def test_invalid_provider_factory_is_reported():
    with pytest.raises(ProviderError, match="module:create_provider"):
        load_provider("invalid-factory-path")


def test_engine_without_provider_fails_explicitly(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    engine = AgentEngine(
        None,
        AgentRegistry(Path(__file__).resolve().parents[1] / "agents"),
        Workspace(root),
        "Boss instructions",
    )

    with pytest.raises(ProviderError, match="PI²: X IDE Model Bridge"):
        asyncio.run(engine._chat([{"role": "user", "content": "hello"}]))


def test_server_build_engine_has_no_default_provider(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PI2X_HOME", str(root))
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    monkeypatch.delenv("PI2X_PROVIDER_FACTORY", raising=False)

    engine, registry = build_engine()

    assert engine.provider is None
    assert len(registry.all()) == len(AgentRegistry(root / "agents").all())


def test_server_build_engine_loads_saved_provider_without_network(monkeypatch, tmp_path):
    from pi2x.providers.settings import save_openai_compatible

    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PI2X_HOME", str(root))
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    monkeypatch.delenv("PI2X_PROVIDER_FACTORY", raising=False)
    save_openai_compatible(
        "https://provider.example/v1", "test-model", "test-secret", 60
    )

    engine, _ = build_engine()
    try:
        assert isinstance(engine.provider, RoutingProvider)
        assert engine.provider.default.model == "test-model"
        assert engine.provider.default.api_key == "test-secret"
    finally:
        engine.memory.close()


def test_server_wraps_configured_provider_with_routing(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[1]

    class Adapter:
        def chat(self, messages, tools=None, temperature=0.1):
            return {"content": "ok"}

    configured = Adapter()
    monkeypatch.setenv("PI2X_HOME", str(root))
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("PI2X_PROVIDER_FACTORY", "test:create_provider")
    monkeypatch.delenv("PI2X_CHAT_LIGHT_BASE_URL", raising=False)
    monkeypatch.delenv("PI2X_CHAT_LIGHT_MODEL", raising=False)
    monkeypatch.setattr("pi2x.server.load_provider", lambda factory: configured)

    engine, _ = build_engine()

    assert isinstance(engine.provider, RoutingProvider)
    assert engine.provider.default is configured


def test_cli_reports_missing_provider_without_fallback(tmp_path):
    env = os.environ.copy()
    env["PI2X_HOME"] = str(Path(__file__).resolve().parents[1])
    env["PI2X_WORKSPACE"] = str(tmp_path)
    env.pop("PI2X_PROVIDER_FACTORY", None)
    result = subprocess.run(
        [sys.executable, "-m", "pi2x.cli", "run", "inspect the project"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 2
    assert "PI²: X: Connect IDE Model" in result.stderr
