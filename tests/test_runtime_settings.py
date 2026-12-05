import json
import os

import pytest

from pi2x.runtime_settings import (
    apply_user_consents,
    load_effective_settings,
    load_user_consents,
    save_user_settings,
    settings_path,
)


def test_user_settings_override_project_toml_without_rewriting_it(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    config_path = config_dir / "team.toml"
    original = '[team]\nwrite_enabled = false\nmax_parallel_agents = 2\n[security]\npermission_level = "read-only"\n'
    config_path.write_text(original, encoding="utf-8")
    monkeypatch.setenv("PI2X_TUI_SETTINGS", str(tmp_path / "user-settings.json"))

    save_user_settings({
        "team": {"write_enabled": True, "max_parallel_agents": 4},
        "security": {"permission_level": "workspace-editing"},
    })

    effective = load_effective_settings(tmp_path)
    saved = json.loads(settings_path().read_text(encoding="utf-8"))
    assert effective["team"]["write_enabled"] is True
    assert effective["team"]["max_parallel_agents"] == 4
    assert effective["security"]["permission_level"] == "workspace-editing"
    assert config_path.read_text(encoding="utf-8") == original
    assert saved["version"] == 1


def test_user_settings_reject_unknown_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("PI2X_TUI_SETTINGS", str(tmp_path / "user-settings.json"))
    with pytest.raises(ValueError, match="Unsupported team setting"):
        save_user_settings({"team": {"unknown": True}})


def test_saved_consents_apply_to_cli_but_explicit_environment_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("PI2X_TUI_SETTINGS", str(tmp_path / "user-settings.json"))
    save_user_settings(
        {"team": {"write_enabled": True}},
        {"writes": True, "commands": True, "browser": True, "mcp_connect": True},
    )
    for key in (
        "PI2X_PERMISSION_LEVEL", "PI2X_WRITES_ENABLED", "PI2X_WRITES_CONSENT",
        "PI2X_COMMANDS_ENABLED", "PI2X_COMMANDS_CONSENT", "PI2X_BROWSER_CONSENT",
        "PI2X_MCP_CONSENT",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "false")

    assert load_user_consents() == {
        "writes": True, "commands": True, "browser": True, "mcp_connect": True,
    }
    apply_user_consents({"mcp": {}})

    assert os.getenv("PI2X_WRITES_ENABLED") == "false"
    assert os.getenv("PI2X_WRITES_CONSENT") == "I_ALLOW_WORKSPACE_WRITES"
    assert os.getenv("PI2X_COMMANDS_ENABLED") == "true"
    assert os.getenv("PI2X_COMMANDS_CONSENT") == "I_ALLOW_WORKSPACE_COMMANDS"
    assert os.getenv("PI2X_BROWSER_CONSENT") == "I_ALLOW_BROWSER_AUTOMATION"
    assert os.getenv("PI2X_MCP_CONSENT") == "I_ALLOW_MCP_SERVERS"