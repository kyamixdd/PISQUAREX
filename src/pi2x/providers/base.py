"""Provider-neutral contracts for programmatic PI²: X workflows."""
from __future__ import annotations

import importlib
from typing import Any, Protocol


class ProviderError(RuntimeError):
    """Raised when a programmatic workflow has no usable chat provider."""


class ChatProvider(Protocol):
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.1,
    ) -> dict[str, Any]: ...


def load_provider(factory_path: str | None) -> ChatProvider | None:
    """Load an explicitly configured ``module:factory`` adapter."""
    if not factory_path:
        from .vscode_language_model import create_provider

        return create_provider()

    module_name, separator, factory_name = factory_path.partition(":")
    if not separator or not module_name or not factory_name:
        raise ProviderError(
            "PI2X_PROVIDER_FACTORY must use the form 'python.module:create_provider'."
        )

    try:
        factory = getattr(importlib.import_module(module_name), factory_name)
    except (ImportError, AttributeError) as exc:
        raise ProviderError(
            f"Could not load provider factory '{factory_path}': {exc}"
        ) from exc

    if not callable(factory):
        raise ProviderError(f"Provider factory '{factory_path}' is not callable.")

    provider = factory()
    if not callable(getattr(provider, "chat", None)):
        raise ProviderError(
            f"Provider factory '{factory_path}' must return an object with a callable chat method."
        )
    return provider
