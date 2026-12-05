"""Manage the VS Code IDE language-model connection."""
from __future__ import annotations

from ...providers.vscode_language_model import (
    VSCodeLanguageModelProvider,
    create_provider,
)
from ..output import print_json


def _provider() -> VSCodeLanguageModelProvider:
    provider = create_provider()
    if provider is None:
        raise ValueError(
            "No VS Code model bridge is configured. Install/enable the PI²: X IDE Model Bridge "
            "extension, then run 'PI²: X: Connect IDE Model' in VS Code."
        )
    return provider


def execute(args) -> int:
    provider = _provider()
    if args.provider_command == "list":
        models = provider.list_models()
        if not models:
            print("No chat models are currently available to VS Code extensions.")
            return 0
        for model in models:
            vendor = model.get("vendor") or model.get("owned_by") or "unknown provider"
            family = model.get("family") or "model"
            name = model.get("name") or model.get("id")
            selected = " [selected]" if model.get("id") == provider.selected_model else ""
            print(f"{model.get('id')}  {vendor} / {family}  {name}{selected}")
        return 0

    if args.provider_command == "use":
        models = provider.list_models()
        selected = next((model for model in models if model.get("id") == args.model_id), None)
        if selected is None:
            raise ValueError(
                f"Model '{args.model_id}' is not currently exposed by VS Code. Run 'pi2x provider list'."
            )
        provider.select_model(args.model_id)
        print(f"PI²: X will use {selected.get('name') or args.model_id} ({args.model_id}).")
        return 0

    if args.provider_command == "status":
        models = provider.list_models()
        selected_id = provider.selected_model
        selected = next((model for model in models if model.get("id") == selected_id), None)
        print_json({
            "bridge": "connected",
            "available_models": len(models),
            "selected_model": selected,
        })
        return 0

    raise ValueError("Choose a provider command: list, use, or status.")
