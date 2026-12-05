from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, ClassVar

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static, TextArea

from .runtime_settings import (
    SETTING_KEYS,
    load_effective_settings,
    load_user_consents,
    save_user_settings,
)

_FIELDS: dict[str, list[tuple[str, str, str, str]]] = {
    "workspace": [
        ("team", "workspace", "Workspace path", "path"),
        ("team", "write_enabled", "Allow workspace file changes", "switch"),
    ],
    "workflow": [
        ("team", "max_parallel_agents", "Maximum parallel specialists", "integer"),
        ("team", "max_tool_rounds_per_agent", "Maximum tool rounds per specialist", "integer"),
        ("team", "max_plan_tasks", "Maximum planned tasks", "integer"),
        ("workflow", "require_review", "Require independent review", "switch"),
        ("workflow", "require_tests_for_code_changes", "Require tests for code changes", "switch"),
        ("workflow", "stop_on_blocker", "Stop when a task is blocked", "switch"),
    ],
    "execution": [
        ("execution", "max_runtime_seconds", "Maximum workflow runtime (seconds)", "integer"),
        ("execution", "max_tool_invocations", "Maximum tool invocations", "integer"),
        ("execution", "max_repair_attempts", "Recovery attempts per task", "integer"),
        ("execution", "max_command_duration_seconds", "Maximum command duration (seconds)", "integer"),
        ("execution", "shutdown_behavior", "Child-process shutdown", "shutdown"),
        ("execution", "max_model_cost_usd", "Maximum model cost in USD (blank = uncapped)", "number"),
        ("execution", "model_cost_input_per_million_usd", "Input cost per million tokens (optional)", "number"),
        ("execution", "model_cost_output_per_million_usd", "Output cost per million tokens (optional)", "number"),
    ],
    "safety": [
        ("security", "permission_level", "Maximum permission level", "permission"),
        ("security", "allowed_directories", "Allowed workspace directories (comma-separated)", "list"),
        ("security", "allowed_commands", "Allowed commands (comma-separated)", "list"),
        ("security", "network_enabled", "Allow network access where separately permitted", "switch"),
        ("security", "browser_enabled", "Allow browser automation", "switch"),
        ("security", "allowed_browser_origins", "Allowed browser origins (comma-separated)", "list"),
        ("security", "allowed_mcp_origins", "Allowed MCP origins (comma-separated)", "list"),
        ("security", "approval_required", "Capabilities requiring approval (comma-separated)", "list"),
    ],
    "integrations": [
        ("mcp", "enabled", "Enable configured MCP servers", "switch"),
        ("mcp", "consent_env", "MCP connection consent variable", "text"),
        ("mcp", "consent_value", "MCP connection consent value", "text"),
        ("mcp", "tool_consent_env", "MCP tool consent variable", "text"),
    ],
}

_CONSENTS = {
    "writes": (
        "Workspace file writes",
        "PI2X_WRITES_ENABLED",
        "PI2X_WRITES_CONSENT",
        "I_ALLOW_WORKSPACE_WRITES",
    ),
    "commands": (
        "Allowlisted command execution",
        "PI2X_COMMANDS_ENABLED",
        "PI2X_COMMANDS_CONSENT",
        "I_ALLOW_WORKSPACE_COMMANDS",
    ),
    "desktop": (
        "Desktop automation",
        "PI2X_GUI_ENABLED",
        "PI2X_GUI_CONSENT",
        "I_ALLOW_LOCAL_GUI_AUTOMATION",
    ),
    "browser": (
        "Browser automation consent",
        None,
        "PI2X_BROWSER_CONSENT",
        "I_ALLOW_BROWSER_AUTOMATION",
    ),
    "mcp_connect": (
        "External MCP server connections",
        None,
        "PI2X_MCP_CONSENT",
        "I_ALLOW_MCP_SERVERS",
    ),
    "mcp_tools": (
        "MCP tool execution",
        None,
        "PI2X_MCP_TOOL_CONSENT",
        "I_ALLOW_MCP_TOOL_EXECUTION",
    ),
    "lifecycle": (
        "Dynamic agent lifecycle changes",
        None,
        "PI2X_LIFECYCLE_CONSENT",
        "I_APPROVE_LIFECYCLE_CHANGES",
    ),
    "evolution": (
        "Evolution promotion",
        None,
        "PI2X_EVOLUTION_CONSENT",
        "I_APPROVE_PROMOTION",
    ),
}

_DEFAULTS: dict[str, dict[str, Any]] = {
    "team": {
        "workspace": ".", "write_enabled": False, "max_parallel_agents": 4,
        "max_tool_rounds_per_agent": 12, "max_plan_tasks": 20,
    },
    "workflow": {
        "require_review": True, "require_tests_for_code_changes": True,
        "stop_on_blocker": False,
    },
    "quality_gates": {
        "require_independent_review": True,
        "require_tests_for_code_changes": True, "max_plan_tasks": 20,
    },
    "execution": {
        "max_runtime_seconds": 3600, "max_repair_attempts": 1,
        "max_tool_invocations": 200, "max_command_duration_seconds": 300,
        "shutdown_behavior": "stop", "max_model_cost_usd": None,
        "model_cost_input_per_million_usd": None,
        "model_cost_output_per_million_usd": None,
    },
    "security": {
        "permission_level": "read-only", "allowed_directories": ["."],
        "allowed_commands": ["python", "python3", "pytest", "ruff", "mypy", "npm", "pnpm", "yarn", "bun", "git", "cargo", "go", "dotnet"],
        "network_enabled": False, "browser_enabled": False,
        "allowed_browser_origins": [], "allowed_mcp_origins": [],
        "approval_required": ["workspace_write", "command_execute", "desktop_automation", "browser_automation", "mcp_connect", "mcp_tool_execute", "privileged_operation"],
    },
    "mcp": {
        "enabled": False, "consent_env": "PI2X_MCP_CONSENT",
        "consent_value": "I_ALLOW_MCP_SERVERS",
        "tool_consent_env": "PI2X_MCP_TOOL_CONSENT", "servers": [],
    },
}


def apply_session_settings(settings: dict[str, dict[str, Any]], consents: dict[str, bool]) -> None:
    security = settings.get("security", {})
    os.environ["PI2X_PERMISSION_LEVEL"] = str(security.get("permission_level", "read-only"))
    os.environ["PI2X_WORKSPACE"] = str(settings.get("team", {}).get("workspace", "."))
    mcp = settings.get("mcp", {})
    for key, (_, enabled_var, consent_var, expected) in _CONSENTS.items():
        selected = bool(consents.get(key, False))
        if key == "mcp_connect":
            consent_var = str(mcp.get("consent_env", consent_var))
            expected = str(mcp.get("consent_value", expected))
        elif key == "mcp_tools":
            consent_var = str(mcp.get("tool_consent_env", consent_var))
        if enabled_var:
            os.environ[enabled_var] = "true" if selected else "false"
        os.environ[consent_var] = expected if selected else ""


class SettingsScreen(ModalScreen[dict[str, Any] | None]):
    """Editable runtime settings with separately confirmed per-session consent."""

    CSS = """
    SettingsScreen { align: center middle; background: #111112 85%; }
    #settings-card { width: 94%; max-width: 112; height: 94%; padding: 1 2;
        background: #19191a; border: solid #f0eddf; }
    #settings-heading { height: 2; color: #f0eddf; text-style: bold; }
    #settings-category { height: 3; margin-bottom: 1; }
    #settings-fields { height: 1fr; border: solid #343433; padding: 0 1; }
    .settings-label { height: 1; margin-top: 1; color: #c5c2b8; }
    .settings-input { height: 3; border: tall #4a4945; background: #111112; color: #eceae2; }
    .settings-checkbox { height: 3; border-bottom: solid #343433; }
    .settings-note { height: auto; margin: 1 0; color: #a8a69e; }
    #setting-mcp-servers { height: 12; border: tall #4a4945; background: #111112; color: #eceae2; }
    #settings-message { height: 2; margin-top: 1; color: #a8a69e; }
    #settings-actions { height: 3; margin-top: 1; }
    #settings-save { background: #eceae2; color: #111112; }
    #settings-provider { background: #242425; color: #eceae2; }
    #settings-cancel { background: #19191a; color: #c5c2b8; }
    """
    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [("escape", "dismiss_modal", "Cancel")]
    CATEGORIES: ClassVar[list[tuple[str, str]]] = [
        ("Workspace", "workspace"), ("Workflow", "workflow"),
        ("Execution", "execution"), ("Safety", "safety"),
        ("Integrations", "integrations"), ("Provider", "provider"),
    ]

    def __init__(self, home: str | Path, workspace: str | Path):
        super().__init__()
        self.home = Path(home)
        try:
            self.values = load_effective_settings(self.home)
            saved_consents = load_user_consents()
        except (OSError, TypeError, ValueError) as error:
            self.values = {}
            saved_consents = {}
            self._load_error = str(error)
        else:
            self._load_error = ""
        for section, defaults in _DEFAULTS.items():
            self.values.setdefault(section, {}).update({
                key: value for key, value in defaults.items()
                if key not in self.values.get(section, {})
            })
        self.values["team"]["workspace"] = str(workspace)
        if os.getenv("PI2X_PERMISSION_LEVEL"):
            self.values["security"]["permission_level"] = os.environ["PI2X_PERMISSION_LEVEL"]
        self.current_category = "workspace"
        self.consents = {
            key: saved_consents.get(
                key, self._consent_is_enabled(enabled, variable, expected)
            )
            for key, (_, enabled, variable, expected) in _CONSENTS.items()
        }
        self.pending_values: dict[str, Any] | None = None

    @staticmethod
    def _consent_is_enabled(enabled: str | None, variable: str, expected: str) -> bool:
        return (
            (enabled is None or os.getenv(enabled, "").lower() == "true")
            and os.getenv(variable, "") == expected
        )

    def compose(self) -> ComposeResult:
        with Vertical(id="settings-card"):
            yield Label("TUI SETTINGS  /  RUNTIME CONFIGURATION", id="settings-heading")
            yield Select(
                [(label, value) for label, value in self.CATEGORIES],
                value="workspace", id="settings-category",
            )
            with VerticalScroll(id="settings-fields"):
                yield Static("", id="settings-placeholder")
            yield Label(self._load_error or "Changes save to your user profile; project TOML is not rewritten.", id="settings-message")
            with Horizontal(id="settings-actions"):
                yield Button("Provider setup", id="settings-provider")
                yield Button("Save settings", id="settings-save")
                yield Button("Cancel", id="settings-cancel")

    async def on_mount(self) -> None:
        await self._render_category()

    async def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id != "settings-category":
            return
        await self._change_category(str(event.value))

    async def _change_category(self, category: str) -> None:
        try:
            self._collect_visible()
        except (ValueError, OSError) as error:
            self.query_one("#settings-message", Label).update(str(error))
            self.query_one("#settings-category", Select).value = self.current_category
            return
        self.current_category = category
        await self._render_category()

    async def _render_category(self) -> None:
        body = self.query_one("#settings-fields", VerticalScroll)
        await body.remove_children()
        if self.current_category == "provider":
            await body.mount(Static(
                "Provider and model selection use Provider Setup. Choose an endpoint, "
                "fetch VS Code models, select a model, and save it there.",
                classes="settings-note",
            ))
            return
        if self.current_category == "safety":
            await body.mount(Static(
                "Session consent is not saved. Enabling a consent below requires a separate confirmation and lasts only until this TUI closes.",
                classes="settings-note",
            ))
        for section, key, label, kind in _FIELDS[self.current_category]:
            value = self.values.get(section, {}).get(key, _DEFAULTS[section].get(key))
            if section == "workflow" and key == "require_review":
                value = self.values["quality_gates"].get(
                    "require_independent_review", value
                )
            elif section == "workflow" and key == "require_tests_for_code_changes":
                value = self.values["quality_gates"].get(key, value)
            field_id = f"setting-{section}-{key}"
            if kind == "switch":
                await body.mount(Checkbox(
                    label, value=bool(value), id=field_id, classes="settings-checkbox"
                ))
                continue
            await body.mount(Label(label, classes="settings-label"))
            if kind == "permission":
                widget = Select(
                    [(name, name) for name in ("read-only", "workspace-editing", "extended-execution", "privileged")],
                    value=str(value), id=field_id,
                )
            elif kind == "shutdown":
                widget = Select([("Stop child processes", "stop"), ("Keep child processes", "keep")], value=str(value), id=field_id)
            elif kind == "list":
                widget = Input(value=", ".join(str(item) for item in value or []), id=field_id, classes="settings-input")
            else:
                widget = Input(value="" if value is None else str(value), id=field_id, classes="settings-input")
            await body.mount(widget)
        if self.current_category == "safety":
            await body.mount(Label("SESSION-ONLY CONSENTS", classes="settings-label"))
            for key, (label, _, _, _) in _CONSENTS.items():
                await body.mount(Checkbox(
                    label, value=self.consents[key], id=f"consent-{key}",
                    classes="settings-checkbox",
                ))
        elif self.current_category == "integrations":
            await body.mount(Label("Configured MCP servers (JSON array)", classes="settings-label"))
            await body.mount(Static(
                "Use ${ENV:VARIABLE} references for credentials. Do not paste API keys or tokens here.",
                classes="settings-note",
            ))
            servers = self.values.get("mcp", {}).get("servers", [])
            await body.mount(TextArea(json.dumps(servers, indent=2), id="setting-mcp-servers", soft_wrap=True))

    def _collect_visible(self) -> None:
        if self.current_category == "provider":
            return
        for section, key, _, kind in _FIELDS[self.current_category]:
            field_id = f"setting-{section}-{key}"
            if kind == "switch":
                value: Any = self.query_one(f"#{field_id}", Checkbox).value
            elif kind in {"permission", "shutdown"}:
                value = str(self.query_one(f"#{field_id}", Select).value)
            elif kind == "list":
                raw = self.query_one(f"#{field_id}", Input).value
                value = [item.strip() for item in re.split(r"[,\n]", raw) if item.strip()]
            else:
                raw = self.query_one(f"#{field_id}", Input).value.strip()
                if kind == "path":
                    if not raw:
                        raise ValueError("Workspace path cannot be empty.")
                    path = Path(raw).expanduser()
                    if not path.is_absolute():
                        path = self.values["team"].get("workspace", ".") and Path(self.values["team"]["workspace"]) / path
                    value = str(path.resolve(strict=True))
                    if not Path(value).is_dir():
                        raise ValueError("Workspace path must be an existing directory.")
                elif kind == "integer":
                    try:
                        value = int(raw)
                    except ValueError as error:
                        raise ValueError(f"{key.replace('_', ' ')} must be a whole number.") from error
                    minimum = 0 if key in {"max_repair_attempts", "max_tool_invocations"} else 1
                    if value < minimum:
                        raise ValueError(f"{key.replace('_', ' ')} is below its minimum.")
                    if key in {"max_plan_tasks"} and value > 20:
                        raise ValueError("Maximum planned tasks cannot exceed 20.")
                    if key == "max_repair_attempts" and value > 5:
                        raise ValueError("Recovery attempts cannot exceed 5.")
                elif kind == "number":
                    if not raw:
                        value = None
                    else:
                        try:
                            value = float(raw)
                        except ValueError as error:
                            raise ValueError(f"{key.replace('_', ' ')} must be a number.") from error
                        if value < 0:
                            raise ValueError(f"{key.replace('_', ' ')} cannot be negative.")
                else:
                    value = raw
            self.values.setdefault(section, {})[key] = value
        if self.current_category == "safety" and not self.values["security"].get("allowed_directories"):
            raise ValueError("At least one allowed workspace directory is required.")
        if self.current_category == "safety":
            for key in _CONSENTS:
                self.consents[key] = self.query_one(f"#consent-{key}", Checkbox).value
        elif self.current_category == "integrations":
            try:
                servers = json.loads(self.query_one("#setting-mcp-servers", TextArea).text)
            except json.JSONDecodeError as error:
                raise ValueError("MCP server definitions must be valid JSON.") from error
            if not isinstance(servers, list) or any(not isinstance(server, dict) for server in servers):
                raise ValueError("MCP server definitions must be a JSON array of objects.")
            self._validate_mcp_secrets(servers)
            self.values.setdefault("mcp", {})["servers"] = servers
            for key in ("consent_env", "tool_consent_env"):
                variable = self.values["mcp"].get(key, "")
                if not re.fullmatch(r"PI2X_[A-Z0-9_]+", str(variable)):
                    raise ValueError(f"{key.replace('_', ' ')} must start with PI2X_.")
        if self.current_category == "workflow":
            workflow = self.values["workflow"]
            gates = self.values.setdefault("quality_gates", {})
            gates["require_independent_review"] = workflow["require_review"]
            gates["require_tests_for_code_changes"] = workflow[
                "require_tests_for_code_changes"
            ]
            gates["max_plan_tasks"] = self.values["team"]["max_plan_tasks"]

    @classmethod
    def _validate_mcp_secrets(cls, value: Any, path: str = "MCP servers") -> None:
        secret_key = re.compile(r"api[_-]?key|token|secret|password|authorization", re.IGNORECASE)
        if isinstance(value, dict):
            for key, child in value.items():
                if (
                    secret_key.search(str(key))
                    and isinstance(child, str)
                    and not re.fullmatch(r"\$\{ENV:[A-Za-z_][A-Za-z0-9_]*}", child)
                ):
                    raise ValueError(f"{path}.{key} must reference a secret with ${{ENV:VARIABLE}}.")
                cls._validate_mcp_secrets(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                cls._validate_mcp_secrets(child, f"{path}[{index}]")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "settings-cancel":
            self.dismiss(None)
            return
        if event.button.id == "settings-provider":
            self.dismiss({"open_provider": True})
            return
        if event.button.id != "settings-save":
            return
        message = self.query_one("#settings-message", Label)
        try:
            self._collect_visible()
            settings = {
                section: {
                    key: value for key, value in values.items()
                    if key in SETTING_KEYS.get(section, set())
                }
                for section, values in self.values.items()
            }
        except (ValueError, OSError) as error:
            message.update(str(error))
            return
        active_consents = [label for key, (label, _, _, _) in _CONSENTS.items() if self.consents[key]]
        self.pending_values = {"settings": settings, "consents": self.consents.copy()}
        if active_consents:
            self.app.push_screen(SettingsConsentScreen(active_consents), self._consent_confirmed)
        else:
            self._persist_settings()

    def _consent_confirmed(self, confirmed: bool | None) -> None:
        if confirmed:
            self._persist_settings()

    def _persist_settings(self) -> None:
        if self.pending_values is None:
            return
        try:
            save_user_settings(
                self.pending_values["settings"], self.pending_values["consents"]
            )
            apply_session_settings(
                self.pending_values["settings"], self.pending_values["consents"]
            )
        except (OSError, ValueError) as error:
            self.query_one("#settings-message", Label).update(str(error))
            return
        self.dismiss(self.pending_values)

    def action_dismiss_modal(self) -> None:
        self.dismiss(None)


class SettingsConsentScreen(ModalScreen[bool | None]):
    CSS = """
    SettingsConsentScreen { align: center middle; background: #111112 85%; }
    #consent-card { width: 80%; max-width: 88; height: auto; padding: 1 2;
        background: #19191a; border: solid #f0eddf; }
    #consent-title { color: #f0eddf; text-style: bold; }
    #consent-list { height: auto; margin: 1 0; color: #d7d4ca; }
    #consent-warning { height: auto; margin-bottom: 1; color: #a8a69e; }
    #consent-actions { height: 3; }
    #consent-confirm { background: #eceae2; color: #111112; }
    #consent-cancel { background: #19191a; color: #c5c2b8; }
    """
    def __init__(self, consents: list[str]):
        super().__init__()
        self.consents = consents

    def compose(self) -> ComposeResult:
        with Vertical(id="consent-card"):
            yield Label("CONFIRM DEFAULT PERMISSIONS", id="consent-title")
            yield Static("\n".join(f"- {consent}" for consent in self.consents), id="consent-list")
            yield Label(
                "These consent choices are saved to your user profile and applied to future CLI runs. "
                "Permission level, allowlists, and capability-specific settings still apply.",
                id="consent-warning",
            )
            with Horizontal(id="consent-actions"):
                yield Button("Save and enable defaults", id="consent-confirm")
                yield Button("Cancel", id="consent-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "consent-confirm")

    def action_dismiss_modal(self) -> None:
        self.dismiss(None)
