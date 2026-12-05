"""Persist the user's selected model provider without exposing Windows API keys."""
from __future__ import annotations

import base64
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .base import ChatProvider, ProviderError
from .openai_compatible import OpenAICompatibleProvider


def settings_path() -> Path:
    configured = os.getenv("PI2X_PROVIDER_SETTINGS")
    if configured:
        return Path(configured).expanduser()
    app_data = os.getenv("APPDATA")
    if app_data:
        return Path(app_data) / "PI2X" / "provider-settings.json"
    config_home = os.getenv("XDG_CONFIG_HOME")
    root = Path(config_home).expanduser() if config_home else Path.home() / ".config"
    return root / "pi2x" / "provider-settings.json"


def _credential_path() -> Path:
    path = settings_path()
    return path.with_name(f"{path.name}.credentials")


def _read_settings() -> dict[str, Any] | None:
    path = settings_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProviderError("Saved provider settings are unreadable or invalid JSON.") from error
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ProviderError("Saved provider settings have an unsupported format.")
    return data


def _write_private_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    descriptor, temporary_name = tempfile.mkstemp(prefix=".provider-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
            json.dump(data, output, ensure_ascii=False, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        try:
            os.chmod(temporary_name, 0o600)
        except OSError:
            pass
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def _write_settings(data: dict[str, Any]) -> None:
    _write_private_json(settings_path(), data)


def _read_local_credentials() -> dict[str, str]:
    path = _credential_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProviderError("Saved provider credentials are unreadable or invalid JSON.") from error
    if not isinstance(data, dict) or any(not isinstance(value, str) for value in data.values()):
        raise ProviderError("Saved provider credentials have an invalid format.")
    return data


def _protect_api_key(api_key: str) -> dict[str, str]:
    encoded = api_key.encode("utf-8")
    if os.name == "nt":
        try:
            import win32crypt

            protected = win32crypt.CryptProtectData(
                encoded, "PI2X provider API key", None, None, None, 0
            )
        except Exception as error:
            raise ProviderError(
                "Windows could not encrypt the API key with DPAPI; it was not saved."
            ) from error
        return {"api_key_dpapi": base64.b64encode(protected).decode("ascii")}
    credentials = _read_local_credentials()
    credentials["openai_compatible"] = api_key
    _write_private_json(_credential_path(), credentials)
    return {"api_key_ref": "openai_compatible"}


def _unprotect_api_key(data: dict[str, Any]) -> str | None:
    protected_value = data.get("api_key_dpapi")
    if protected_value is not None:
        if os.name != "nt" or not isinstance(protected_value, str):
            raise ProviderError("This saved API key can only be decrypted by its Windows user.")
        try:
            import win32crypt

            protected = base64.b64decode(protected_value, validate=True)
            _, cleartext = win32crypt.CryptUnprotectData(protected, None, None, None, 0)
            return cleartext.decode("utf-8")
        except Exception as error:
            raise ProviderError(
                "Windows could not decrypt the saved API key for this user."
            ) from error
    credential_ref = data.get("api_key_ref")
    if credential_ref is not None:
        if credential_ref != "openai_compatible":
            raise ProviderError("Saved provider API key reference is invalid.")
        api_key = _read_local_credentials().get(credential_ref)
        if api_key is None:
            raise ProviderError("Saved provider API key is missing from its private credential file.")
        return api_key
    api_key = data.get("api_key")
    if api_key is not None and not isinstance(api_key, str):
        raise ProviderError("Saved API key has an invalid format.")
    if api_key is not None and os.name == "nt":
        raise ProviderError(
            "A plaintext API key was found in provider settings. Re-enter it in Provider setup to encrypt it with DPAPI."
        )
    return api_key


def save_openai_compatible(
    base_url: str,
    model: str,
    api_key: str = "",
    timeout: float = 120.0,
) -> dict[str, str]:
    api_key = api_key.strip()
    provider = OpenAICompatibleProvider(
        base_url=base_url,
        model=model,
        api_key=api_key or None,
        timeout=timeout,
    )
    data: dict[str, Any] = {
        "version": 1,
        "provider": "openai_compatible",
        "base_url": provider.base_url,
        "model": provider.model,
        "timeout": provider.timeout,
    }
    previous = _read_settings()
    if api_key:
        data.update(_protect_api_key(api_key))
    elif (
        previous
        and previous.get("provider") == "openai_compatible"
        and previous.get("base_url") == provider.base_url
    ):
        for key in ("api_key_dpapi", "api_key_ref", "api_key"):
            if key == "api_key" and os.name == "nt":
                continue
            if key in previous:
                if key == "api_key" and isinstance(previous[key], str):
                    data.update(_protect_api_key(previous[key]))
                else:
                    data[key] = previous[key]
    _write_settings(data)
    return {"provider": "OpenAI-compatible", "model": provider.model}


def save_vscode_selection(model: str) -> dict[str, str]:
    model = model.strip()
    if not model or len(model) > 256:
        raise ProviderError("Enter a model ID exposed by the VS Code bridge.")
    _write_settings({"version": 1, "provider": "vscode", "model": model})
    return {"provider": "VS Code", "model": model}


def saved_provider_summary() -> dict[str, str] | None:
    data = _read_settings()
    if data is None:
        return None
    model = data.get("model")
    if not isinstance(model, str):
        raise ProviderError("Saved provider model is missing or invalid.")
    if data.get("provider") == "openai_compatible":
        base_url = data.get("base_url")
        if not isinstance(base_url, str):
            raise ProviderError("Saved provider URL is missing or invalid.")
        return {"provider": "OpenAI-compatible", "model": model, "base_url": base_url}
    if data.get("provider") == "vscode":
        return {"provider": "VS Code", "model": model}
    raise ProviderError("Saved provider type is not supported.")


def load_saved_provider() -> ChatProvider | None:
    data = _read_settings()
    if data is None:
        return None
    if data.get("provider") == "openai_compatible":
        try:
            base_url = data["base_url"]
            model = data["model"]
            timeout = float(data.get("timeout", 120.0))
        except (KeyError, TypeError, ValueError) as error:
            raise ProviderError("Saved OpenAI-compatible provider settings are invalid.") from error
        return OpenAICompatibleProvider(
            base_url=base_url,
            model=model,
            api_key=_unprotect_api_key(data),
            timeout=timeout,
        )
    if data.get("provider") == "vscode":
        from .vscode_language_model import create_provider

        provider = create_provider()
        if provider is None:
            raise ProviderError(
                "VS Code was selected as the provider, but its model bridge is not configured."
            )
        model = data.get("model")
        if not isinstance(model, str):
            raise ProviderError("Saved VS Code model selection is invalid.")
        if provider.selected_model != model:
            provider.select_model(model)
        return provider
    raise ProviderError("Saved provider type is not supported.")