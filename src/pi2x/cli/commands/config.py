"""Show effective non-secret configuration."""
import os

from ...providers.vscode_language_model import read_config as read_vscode_config
from ...runtime_settings import apply_user_consents, load_effective_settings
from ...server import _resolve_home
from ..output import print_table


def execute(args) -> int:
    root = _resolve_home()
    config = load_effective_settings(root)
    apply_user_consents(config)
    team = config.get("team", {})
    execution = config.get("execution", {})
    security = config.get("security", {})
    mcp = config.get("mcp", {})
    provider_factory = os.getenv("PI2X_PROVIDER_FACTORY")
    vscode_provider = read_vscode_config() if not provider_factory else None
    provider_name = provider_factory or (
        "VS Code Language Model" if vscode_provider else "(not configured)"
    )
    provider_model = os.getenv("PI2X_CHAT_MODEL") or (
        vscode_provider.get("model") or "(select with pi2x provider use)"
        if vscode_provider
        else "(not configured)"
    )
    rows = [
        ("project_root", str(root)),
        ("workspace", os.getenv("PI2X_WORKSPACE", str(team.get("workspace", ".")))),
        ("provider_factory", provider_name),
        ("provider_model", provider_model),
        ("writes_enabled", team.get("write_enabled", False)),
        ("write_session_consent", os.getenv("PI2X_WRITES_CONSENT") == "I_ALLOW_WORKSPACE_WRITES"),
        ("commands_enabled", os.getenv("PI2X_COMMANDS_ENABLED", "false")),
        ("desktop_enabled", os.getenv("PI2X_GUI_ENABLED", "false")),
        ("permission_level", os.getenv("PI2X_PERMISSION_LEVEL", security.get("permission_level", "read-only"))),
        ("max_runtime_seconds", execution.get("max_runtime_seconds", 3600)),
        ("max_tool_invocations", execution.get("max_tool_invocations", 200)),
        ("max_repair_attempts", execution.get("max_repair_attempts", 1)),
        ("max_model_cost_usd", execution.get("max_model_cost_usd", "(uncapped)")),
        ("max_command_duration_seconds", execution.get("max_command_duration_seconds", 300)),
        ("allowed_directories", ", ".join(security.get("allowed_directories", ["."]))),
        ("network_commands_enabled", security.get("network_enabled", False)),
        ("browser_enabled", security.get("browser_enabled", False)),
        ("browser_consent", os.getenv("PI2X_BROWSER_CONSENT", "false")),
        ("approval_required", ", ".join(security.get("approval_required", []))),
        ("shutdown_behavior", execution.get("shutdown_behavior", "stop")),
        ("mcp_client_enabled", mcp.get("enabled", False)),
        ("mcp_servers", ", ".join(
            str(server.get("name", "")) for server in mcp.get("servers", [])
            if isinstance(server, dict)
        )),
    ]
    print_table(rows)
    return 0
