"""Routing provider tests (Engine #7)."""
import asyncio
from pathlib import Path

from pi2x.core.engine import AgentEngine
from pi2x.providers import routing
from pi2x.providers.routing import RoutingProvider
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace


class FakeDelegate:
    def __init__(self, name):
        self.name = name

    def chat(self, messages, tools=None, temperature=0.1):
        return {"role": "assistant", "content": self.name, "model": self.name}


def test_passthrough_when_no_light():
    default = FakeDelegate("main")
    router = RoutingProvider.from_env(default)
    assert router.light is None
    result = router.chat([{"role": "user", "content": "hi"}])
    assert result["content"] == "main"


def test_dispatch_by_purpose():
    default = FakeDelegate("capable")
    light = FakeDelegate("local")
    router = RoutingProvider(default, light=light)
    with routing.purpose_of("plan"):
        result = router.chat([{"role": "user", "content": "plan this"}])
    assert result["content"] == "local"
    with routing.purpose_of("task"):
        result = router.chat([{"role": "user", "content": "do work"}])
    assert result["content"] == "capable"
    assert len(router.calls) == 2
    assert router.calls[0]["delegate"] == "light"
    assert router.calls[1]["delegate"] == "default"


def test_route_rules_override_defaults():
    default = FakeDelegate("capable")
    light = FakeDelegate("local")
    router = RoutingProvider(default, light=light, route_rules={"plan": "default"})
    with routing.purpose_of("plan"):
        result = router.chat([])
    assert result["content"] == "capable"


def test_rules_fall_back_when_target_missing():
    default = FakeDelegate("capable")
    router = RoutingProvider(default, light=None, route_rules={"plan": "light"})
    with routing.purpose_of("plan"):
        result = router.chat([])
    # light not configured -> falls back to default
    assert result["content"] == "capable"


def test_from_env_builds_light_delegate(monkeypatch):
    default = FakeDelegate("capable")
    monkeypatch.setenv("PI2X_CHAT_LIGHT_BASE_URL", "http://localhost:1234/v1")
    monkeypatch.setenv("PI2X_CHAT_LIGHT_MODEL", "tiny-local")
    router = RoutingProvider.from_env(default)
    # A real OpenAICompatibleProvider was constructed from env vars.
    from pi2x.providers.openai_compatible import OpenAICompatibleProvider
    assert isinstance(router.light, OpenAICompatibleProvider)
    assert router.light.model == "tiny-local"


def test_invalid_route_rules_ignored(monkeypatch):
    default = FakeDelegate("capable")
    monkeypatch.setenv("PI2X_MODEL_ROUTE", "not json")
    router = RoutingProvider.from_env(default)
    assert router.route_rules == {}


def test_routing_response_tags_delegate(tmp_path):
    default = FakeDelegate("capable")
    light = FakeDelegate("local")
    router = RoutingProvider(default, light=light)

    with routing.purpose_of("plan"):
        result = router.chat([{"role": "user", "content": "make a plan"}])

    assert result["_routing_delegate"] == "light"


def test_engine_sets_routing_purpose_for_model_calls(tmp_path):
    default = FakeDelegate("capable")
    light = FakeDelegate("local")
    router = RoutingProvider(default, light=light)
    agents_dir = Path(__file__).resolve().parents[1] / "agents"
    engine = AgentEngine(
        router, AgentRegistry(agents_dir), Workspace(tmp_path), "Boss instructions"
    )

    result = asyncio.run(engine._chat(
        [{"role": "user", "content": "make a plan"}],
        use_tools=False,
        purpose="plan",
    ))

    assert result == "local"
    assert router.calls[-1]["purpose"] == "plan"
    assert router.calls[-1]["delegate"] == "light"
    summary = engine.memory.model_usage_summary()
    assert summary
    assert summary[0]["delegate"] == "light"
