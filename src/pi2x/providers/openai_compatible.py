"""Chat Completions adapter for compatible, explicitly configured endpoints."""
from __future__ import annotations

import ipaddress
import json
import math
import os
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from ..provider import ProviderError

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


def _is_loopback(hostname: str) -> bool:
    if hostname.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _normalize_base_url(base_url: str) -> str:
    if any(character.isspace() for character in base_url):
        raise ProviderError("PI2X_CHAT_BASE_URL must not contain whitespace.")
    try:
        parsed = urlsplit(base_url)
        hostname = parsed.hostname
        _port = parsed.port
    except ValueError as error:
        raise ProviderError("PI2X_CHAT_BASE_URL is not a valid HTTP(S) URL.") from error
    if (
        parsed.scheme not in {"http", "https"}
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ProviderError(
            "PI2X_CHAT_BASE_URL must be an HTTP(S) API base URL without "
            "embedded credentials, query parameters, or a fragment."
        )
    if parsed.scheme != "https" and not _is_loopback(hostname):
        raise ProviderError("Use HTTPS for non-local chat endpoints.")
    return base_url.rstrip("/")


@dataclass(frozen=True)
class OpenAICompatibleProvider:
    """Synchronous adapter for an OpenAI Chat Completions-compatible endpoint."""

    base_url: str
    model: str
    api_key: str | None = None
    timeout: float = 120.0

    def __post_init__(self) -> None:
        normalized_url = _normalize_base_url(self.base_url.strip())
        if not self.model.strip():
            raise ProviderError("PI2X_CHAT_MODEL must not be empty.")
        if not math.isfinite(self.timeout) or not 0 < self.timeout <= 600:
            raise ProviderError(
                "PI2X_CHAT_TIMEOUT_SECONDS must be greater than 0 and at most 600."
            )
        if self.api_key and ("\r" in self.api_key or "\n" in self.api_key):
            raise ProviderError("PI2X_CHAT_API_KEY contains invalid line breaks.")
        object.__setattr__(self, "base_url", normalized_url)
        object.__setattr__(self, "model", self.model.strip())

    @property
    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools is not None:
            payload["tools"] = tools

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            body = json.dumps(payload).encode("utf-8")
        except (TypeError, ValueError) as error:
            raise ProviderError("Chat request contains data that is not JSON serializable.") from error

        request = Request(self.endpoint, data=body, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                response_body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            status = error.code
            error.close()
            raise ProviderError(f"Chat endpoint returned HTTP {status}.") from error
        except (URLError, TimeoutError, OSError, HTTPException) as error:
            raise ProviderError(
                "Could not reach the configured chat endpoint; check its URL and timeout."
            ) from error

        if len(response_body) > MAX_RESPONSE_BYTES:
            raise ProviderError("Chat endpoint response exceeded the 8 MiB limit.")
        try:
            data = json.loads(response_body)
            choices = data["choices"]
            message = choices[0]["message"]
        except (json.JSONDecodeError, UnicodeDecodeError, KeyError, IndexError, TypeError) as error:
            raise ProviderError(
                "Chat endpoint returned an invalid OpenAI-compatible response."
            ) from error

        if not isinstance(message, dict):
            raise ProviderError("Chat endpoint response message must be a JSON object.")
        content = message.get("content")
        tool_calls = message.get("tool_calls") or []
        if content is not None and not isinstance(content, str):
            raise ProviderError("Chat endpoint response content must be text or null.")
        if not isinstance(tool_calls, list) or any(
            not isinstance(call, dict) or not isinstance(call.get("function"), dict)
            for call in tool_calls
        ):
            raise ProviderError("Chat endpoint returned malformed tool calls.")

        usage = data.get("usage")
        if usage is not None and not isinstance(usage, dict):
            usage = None

        return {
            "role": "assistant",
            "content": content,
            "tool_calls": tool_calls,
            "model": data.get("model") or self.model,
            "usage": usage,
        }


def create_provider() -> OpenAICompatibleProvider:
    """Create the adapter from PI²: X-specific environment variables."""
    base_url = os.getenv("PI2X_CHAT_BASE_URL", "").strip()
    model = os.getenv("PI2X_CHAT_MODEL", "").strip()
    if not base_url or not model:
        raise ProviderError(
            "Set PI2X_CHAT_BASE_URL and PI2X_CHAT_MODEL to configure the "
            "OpenAI-compatible ChatProvider."
        )

    timeout_value = os.getenv("PI2X_CHAT_TIMEOUT_SECONDS", "120")
    try:
        timeout = float(timeout_value)
    except ValueError as error:
        raise ProviderError("PI2X_CHAT_TIMEOUT_SECONDS must be a number.") from error

    return OpenAICompatibleProvider(
        base_url=base_url,
        model=model,
        api_key=os.getenv("PI2X_CHAT_API_KEY", "").strip() or None,
        timeout=timeout,
    )
