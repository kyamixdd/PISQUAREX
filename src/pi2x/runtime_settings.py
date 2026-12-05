"""User-level, non-secret runtime overrides for the TUI settings screen."""
from __future__ import annotations

import json
import os
import tempfile
import tomllib
from pathlib import Path
from typing import Any

SETTING_KEYS = {
    "team": {
        "workspace", "write_enabled", "max_parallel_agents",
        "max_tool_rounds_per_agent", "max_plan_tasks",
    },
    "workflow": {"require_review", "require_tests_for_code_changes", "stop_on_blocker"},
    "quality_gates": {
        "require_independent_review", "require_tests_for_code_changes", "max_plan_tasks",
    },
    "execution": {
        "max_runtime_seconds", "max_repair_attempts", "max_tool_invocations",
        "max_command_duration_seconds", "shutdown_behavior", "max_model_cost_usd",
        "model_cost_input_per_million_usd", "model_cost_output_per_million_usd",
    },
    "security": {
        "permission_level", "allowed_directories", "allowed_commands",
        "network_enabled", "browser_enabled", "allowed_browser_origins",
        "allowed_mcp_origins", "approval_required",
    },
    "mcp": {"enabled", "consent_env", "consent_value", "tool_consent_env", "servers"},
}

CONSENT_KEYS = {
    "writes", "commands", "desktop", "browser", "mcp_connect",
    "mcp_tools", "lifecycle", "evolution",
}


def settings_path() -> Path:
    configured = os.getenv("PI2X_TUI_SETTINGS")
    if configured:
        return Path(configured).expanduser()
    app_data = os.getenv("APPDATA")
    if app_data:
        return Path(app_data) / "PI2X" / "tui-settings.json"
    config_home = os.getenv("XDG_CONFIG_HOME")
    root = Path(config_home).expanduser() if config_home else Path.home() / ".config"
    return root / "pi2x" / "tui-settings.json"


def _read_user_settings() -> dict[str, dict[str, Any]]:
    path = settings_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Saved TUI settings are unreadable or invalid JSON.") from error
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Saved TUI settings have an unsupported format.")
    sections = data.get("settings", {})
    if not isinstance(sections, dict):
        raise TypeError("Saved TUI settings must contain a settings object.")
    return {
        section: {
            key: value for key, value in values.items()
            if key in SETTING_KEYS[section]
        }
        for section, values in sections.items()
        if section in SETTING_KEYS and isinstance(values, dict)
    }


def load_user_consents() -> dict[str, bool]:
    path = settings_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Saved TUI settings are unreadable or invalid JSON.") from error
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Saved TUI settings have an unsupported format.")
    consents = data.get("consents", {})
    if not isinstance(consents, dict):
        raise TypeError("Saved TUI consents must be an object.")
    return {
        key: value for key, value in consents.items()
        if key in CONSENT_KEYS and isinstance(value, bool)
    }


def apply_user_consents(settings: dict[str, dict[str, Any]]) -> None:
    consents = load_user_consents()
    if not consents:
        return
    mcp = settings.get("mcp", {})
    entries = {
        "writes": ("PI2X_WRITES_ENABLED", "PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES"),
        "commands": ("PI2X_COMMANDS_ENABLED", "PI2X_COMMANDS_CONSENT", "I_ALLOW_WORKSPACE_COMMANDS"),
        "desktop": ("PI2X_GUI_ENABLED", "PI2X_GUI_CONSENT", "I_ALLOW_LOCAL_GUI_AUTOMATION"),
        "browser": (None, "PI2X_BROWSER_CONSENT", "I_ALLOW_BROWSER_AUTOMATION"),
        "mcp_connect": (None, str(mcp.get("consent_env", "PI2X_MCP_CONSENT")), str(mcp.get("consent_value", "I_ALLOW_MCP_SERVERS"))),
        "mcp_tools": (None, str(mcp.get("tool_consent_env", "PI2X_MCP_TOOL_CONSENT")), "I_ALLOW_MCP_TOOL_EXECUTION"),
        "lifecycle": (None, "PI2X_LIFECYCLE_CONSENT", "I_APPROVE_LIFECYCLE_CHANGES"),
        "evolution": (None, "PI2X_EVOLUTION_CONSENT", "I_APPROVE_PROMOTION"),
    }
    for key, (enabled_variable, consent_variable, consent_value) in entries.items():
        if key not in consents:
            continue
        enabled = consents[key]
        if enabled_variable and enabled_variable not in os.environ:
            os.environ[enabled_variable] = "true" if enabled else "false"
        if consent_variable not in os.environ:
            os.environ[consent_variable] = consent_value if enabled else ""


def load_effective_settings(home: str | Path) -> dict[str, dict[str, Any]]:
    root = Path(home)
    config_path = root / "config" / "team.toml"
    try:
        config = tomllib.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ValueError(f"Project settings could not be read: {error}") from error
    effective = {
        section: {
            key: value for key, value in config.get(section, {}).items()
            if key in keys
        }
        for section, keys in SETTING_KEYS.items()
    }
    for section, values in _read_user_settings().items():
        effective.setdefault(section, {}).update(values)
    return effective


def save_user_settings(
    settings: dict[str, dict[str, Any]],
    consents: dict[str, bool] | None = None,
) -> None:
    normalized: dict[str, dict[str, Any]] = {}
    for section, values in settings.items():
        if section not in SETTING_KEYS or not isinstance(values, dict):
            raise ValueError(f"Unsupported TUI settings section: {section}")
        unknown = set(values) - SETTING_KEYS[section]
        if unknown:
            raise ValueError(f"Unsupported {section} setting: {min(unknown)}")
        normalized[section] = values

    saved_consents = load_user_consents() if consents is None else consents
    unknown_consents = set(saved_consents) - CONSENT_KEYS
    if unknown_consents:
        raise ValueError(f"Unsupported TUI consent: {min(unknown_consents)}")
    if any(not isinstance(value, bool) for value in saved_consents.values()):
        raise TypeError("TUI consent preferences must be boolean values.")

    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".tui-settings-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
            json.dump(
                {"version": 1, "settings": normalized, "consents": saved_consents},
                output, ensure_ascii=False, indent=2,
            )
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