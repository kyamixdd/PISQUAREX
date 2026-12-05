"""Client for the authenticated loopback VS Code language-model bridge."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .base import ProviderError


def config_path() -> Path:
    configured = os.getenv("PI2X_VSCODE_BRIDGE_CONFIG")
    if configured:
        return Path(configured).expanduser()
    app_data = os.getenv("APPDATA")
    root = Path(app_data) / "PI2X" if app_data else Path.home() / ".pi2x"
    return root / "vscode-model-bridge.json"


def read_config() -> dict[str, Any] | None:
    path = config_path()
    if not path.is_file():
        return None
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ProviderError("The VS Code model bridge configuration is unreadable.") from error
    if not isinstance(config, dict):
        raise ProviderError("The VS Code model bridge configuration is invalid.")
    host = config.get("host", "127.0.0.1")
    port = config.get("port")
    token = config.get("token")
    model = config.get("model")
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise ProviderError("The VS Code model bridge must use a loopback host.")
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ProviderError("The VS Code model bridge port is invalid.")
    if not isinstance(token, str) or len(token) < 32:
        raise ProviderError("The VS Code model bridge token is invalid.")
    if model is not None and not isinstance(model, str):
        raise ProviderError("The selected VS Code model is invalid.")
    return {"host": host, "port": port, "token": token, "model": model}


class VSCodeLanguageModelProvider:
    """OpenAI-compatible client backed by a VS Code extension host."""

    def __init__(self, config: dict[str, Any], timeout: float = 300.0):
        self._config = config
        self._timeout = timeout

    @property
    def _base_url(self) -> str:
        host = self._config["host"]
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"http://{host}:{self._config['port']}/v1"

    @property
    def selected_model(self) -> str | None:
        return self._config.get("model")

    def _request(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self._base_url}{path}",
            data=data,
            headers={
                "Authorization": f"Bearer {self._config['token']}",
                "Content-Type": "application/json",
            },
            method="POST" if payload is not None else "GET",
        )
        try:
            with urlopen(request, timeout=self._timeout) as response:
                raw = response.read(8 * 1024 * 1024 + 1)
        except HTTPError as error:
            detail = ""
            try:
                body = error.read(2048)
                payload = json.loads(body)
                detail_value = payload.get("error", {}).get("message") if isinstance(payload, dict) else None
                if isinstance(detail_value, str):
                    detail = detail_value.strip()[:500]
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                pass
            error.close()
            message = f"VS Code model bridge returned HTTP {error.code}."
            if detail:
                message = f"{message} {detail}"
            raise ProviderError(message) from error
        except (URLError, TimeoutError, OSError) as error:
            raise ProviderError(
                "Cannot reach the VS Code model bridge. In VS Code, run "
                "'PI²: X: Start IDE Model Bridge' and keep VS Code open."
            ) from error
        if len(raw) > 8 * 1024 * 1024:
            raise ProviderError("VS Code model bridge response exceeded the 8 MiB limit.")
        try:
            response_data = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("VS Code model bridge returned invalid JSON.") from error
        if not isinstance(response_data, dict):
            raise ProviderError("VS Code model bridge response must be an object.")
        return response_data

    def list_models(self) -> list[dict[str, Any]]:
        response_data = self._request("/models")
        models = response_data.get("data")
        if not isinstance(models, list):
            raise ProviderError("VS Code model bridge returned an invalid model list.")
        return [model for model in models if isinstance(model, dict)]

    def select_model(self, model_id: str) -> None:
        model_id = model_id.strip()
        if not model_id or len(model_id) > 256:
            raise ProviderError("Choose a valid model ID from 'pi2x provider list'.")
        config = read_config()
        if config is None:
            raise ProviderError("No VS Code model bridge is configured.")
        config["model"] = model_id
        path = config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(config, indent=2), encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        temporary.replace(path)
        self._config = config

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        model = self._config.get("model")
        if not model:
            raise ProviderError(
                "No VS Code model is selected. Run 'pi2x provider list', then "
                "'pi2x provider use <model-id>'."
            )
        response_data = self._request("/chat/completions", {
            "model": model,
            "messages": messages,
            "tools": tools,
            "temperature": temperature,
        })
        try:
            response_message = response_data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as error:
            raise ProviderError("VS Code model bridge returned an invalid chat response.") from error
        if not isinstance(response_message, dict):
            raise ProviderError("VS Code model bridge returned an invalid chat message.")
        response_message.setdefault("model", response_data.get("model", model))
        response_message.setdefault("usage", response_data.get("usage"))
        return response_message


def create_provider() -> VSCodeLanguageModelProvider | None:
    """Load the IDE provider when the extension has written bridge settings."""
    config = read_config()
    return VSCodeLanguageModelProvider(config) if config else None
