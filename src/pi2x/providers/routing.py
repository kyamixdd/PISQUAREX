"""Model routing: pick the delegate provider per call purpose (Engine #7).

Models are replaceable reasoning engines. A lightweight/local model handles
low-stakes calls (planning shape checks, summarization); the capable default
model handles the rest. Configuration is environment-driven so no provider
is hard-wired:

- PI2X_CHAT_*               primary delegate (existing vars)
- PI2X_CHAT_LIGHT_BASE_URL / _MODEL / _API_KEY   lightweight delegate
- PI2X_MODEL_ROUTE          optional JSON: {"plan": "light", "task": "default"}

RoutingProvider is a ChatProvider: it implements chat(messages, tools,
temperature) and dispatches by the purpose contextvar the engine sets.
With no light delegate configured it is a transparent pass-through —
zero behavior change by default.
"""
from __future__ import annotations

import contextvars
import json
import os
from typing import Any

# Set by the engine before each logical call phase ("plan", "task", "recovery").
current_purpose: contextvars.ContextVar[str] = contextvars.ContextVar(
    "pi2x_routing_purpose", default="task"
)


class purpose_of:
    """Context manager: set the routing purpose for the enclosed calls."""

    def __init__(self, purpose: str):
        self.purpose = purpose
        self._token = None

    def __enter__(self) -> str:
        self._token = current_purpose.set(self.purpose)
        return self.purpose

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self._token is not None:
            current_purpose.reset(self._token)
        return False


class RoutingProvider:
    """Dispatches chat calls to a delegate chosen by call purpose."""

    def __init__(self, default, light=None, route_rules: dict[str, str] | None = None):
        self.default = default
        self.light = light
        self.route_rules = route_rules or {}
        self.calls: list[dict[str, Any]] = []

    @classmethod
    def from_env(cls, default):
        """Build from environment; returns a pass-through when unconfigured."""
        light_base = os.getenv("PI2X_CHAT_LIGHT_BASE_URL", "").strip()
        light_model = os.getenv("PI2X_CHAT_LIGHT_MODEL", "").strip()
        if not (light_base and light_model):
            return cls(default, light=None)
        from .openai_compatible import OpenAICompatibleProvider

        light = OpenAICompatibleProvider(
            base_url=light_base,
            model=light_model,
            api_key=os.getenv("PI2X_CHAT_LIGHT_API_KEY", "").strip() or None,
        )
        rules: dict[str, str] = {}
        raw_rules = os.getenv("PI2X_MODEL_ROUTE", "").strip()
        if raw_rules:
            try:
                parsed = json.loads(raw_rules)
                if isinstance(parsed, dict):
                    rules = {
                        str(k): str(v) for k, v in parsed.items()
                        if str(v) in {"light", "default"}
                    }
            except json.JSONDecodeError:
                rules = {}
        return cls(default, light=light, route_rules=rules)

    def _pick(self, purpose: str):
        target = self.route_rules.get(purpose, "light" if purpose == "plan" else "default")
        if target == "light" and self.light is not None:
            return self.light, "light"
        return self.default, "default"

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        purpose = current_purpose.get()
        delegate, delegate_name = self._pick(purpose)
        result = delegate.chat(messages, tools, temperature)
        if isinstance(result, dict):
            result = dict(result)
            result["_routing_delegate"] = delegate_name
        # Tag which delegate served the call for cost attribution.
        self.calls.append({
            "purpose": purpose,
            "delegate": delegate_name,
            "model": result.get("model", "unknown"),
        })
        return result
