"""Reference-inspired monochrome terminal interface for PI²: X."""
from __future__ import annotations

import asyncio
import os
import platform
import time
from pathlib import Path
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, RichLog, Select, Static

from .provider import ProviderError
from .providers.settings import (
    save_openai_compatible,
    save_vscode_selection,
    saved_provider_summary,
)
from .providers.vscode_language_model import (
    create_provider as create_vscode_provider,
)
from .providers.vscode_language_model import (
    read_config as read_vscode_config,
)
from .registry import AgentRegistry
from .server import _resolve_home, build_engine
from .settings_screen import SettingsScreen


def _provider_label() -> str:
    configured_factory = os.getenv("PI2X_PROVIDER_FACTORY")
    if configured_factory:
        return configured_factory
    try:
        saved = saved_provider_summary()
    except ProviderError:
        return "saved provider settings are invalid"
    if saved:
        return f"{saved['provider']} / {saved['model']}"
    try:
        config = read_vscode_config()
    except ProviderError:
        return "VS Code bridge configuration is invalid"
    if not config:
        return "not configured"
    return f"VS Code / {config.get('model') or 'model not selected'}"


class TextEntry(ModalScreen[str | None]):
    CSS = """
    TextEntry { align: center middle; background: #111112 85%; }
    #entry-card { width: 76%; max-width: 84; height: auto; padding: 2 3;
        background: #19191a; border: solid #f0eddf; }
    #entry-label { color: #f0eddf; margin-bottom: 1; }
    #entry-input { border: tall #f0eddf; background: #111112; color: #f0eddf; }
    #entry-help { color: #a8a69e; margin-top: 1; }
    """

    def __init__(self, title: str, placeholder: str = ""):
        super().__init__()
        self.title_text = title
        self.placeholder_text = placeholder

    def compose(self) -> ComposeResult:
        with Vertical(id="entry-card"):
            yield Label(self.title_text, id="entry-label")
            yield Input(placeholder=self.placeholder_text, id="entry-input")
            yield Label("ENTER  CONFIRM     ESC  CANCEL", id="entry-help")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(event.value.strip() or None)

    def on_key(self, event) -> None:
        if event.key == "escape":
            self.dismiss(None)


class ProviderSetupScreen(ModalScreen[str | None]):
    """Configure and persist a local chat provider selection."""

    CSS = """
    ProviderSetupScreen { align: center middle; background: #111112 85%; }
    #provider-card { width: 92%; max-width: 100; height: 92%; padding: 1 2;
        background: #19191a; border: solid #f0eddf; }
    #provider-heading { height: 2; color: #f0eddf; text-style: bold; }
    #provider-scroll { height: 1fr; border: none; }
    .provider-label { height: 1; margin-top: 1; color: #c5c2b8; }
    .provider-input { height: 3; border: tall #4a4945; background: #111112; color: #eceae2; }
    #provider-message { height: auto; min-height: 2; max-height: 5; margin-top: 1;
        color: #a8a69e; }
    #provider-actions { height: 3; margin-top: 1; }
    #provider-save { background: #eceae2; color: #111112; }
    #provider-fetch { background: #242425; color: #eceae2; }
    #provider-cancel { background: #19191a; color: #c5c2b8; }
    """
    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [("escape", "dismiss_modal", "Cancel")]

    def __init__(self):
        super().__init__()
        try:
            self.profile = saved_provider_summary() or {}
        except ProviderError:
            self.profile = {}
        try:
            bridge_available = read_vscode_config() is not None
        except ProviderError:
            bridge_available = False
        saved_kind = self.profile.get("provider", "")
        if saved_kind == "VS Code":
            saved_kind = "vscode"
        elif saved_kind == "OpenAI-compatible":
            saved_kind = "openai_compatible"
        self._default_provider = saved_kind or (
            "vscode" if bridge_available else "openai_compatible"
        )
        self._vscode_models: set[str] = set()

    def compose(self) -> ComposeResult:
        with Vertical(id="provider-card"):
            yield Label("PROVIDER SETUP  /  LOCAL CONFIGURATION", id="provider-heading")
            with VerticalScroll(id="provider-scroll"):
                yield Label("Provider", classes="provider-label")
                yield Select(
                    [
                        ("OpenAI-compatible endpoint", "openai_compatible"),
                        ("VS Code Language Model bridge", "vscode"),
                    ],
                    value=self._default_provider,
                    id="provider-kind",
                )
                yield Label("API base URL (HTTPS, or localhost for HTTP)", classes="provider-label", id="provider-url-label")
                yield Input(
                    value=self.profile.get("base_url", "https://api.openai.com/v1"),
                    placeholder="https://api.openai.com/v1",
                    id="provider-base-url",
                    classes="provider-input",
                )
                yield Label("Model ID", classes="provider-label")
                yield Input(
                    value=self.profile.get("model", ""),
                    placeholder="e.g. gpt-4.1-mini or your provider's model ID",
                    id="provider-model",
                    classes="provider-input",
                )
                yield Label("API key (optional for local endpoints)", classes="provider-label", id="provider-key-label")
                yield Input(
                    placeholder="Leave blank to keep the saved key",
                    password=True,
                    id="provider-api-key",
                    classes="provider-input",
                )
                yield Label("Request timeout in seconds", classes="provider-label", id="provider-timeout-label")
                yield Input(
                    value="120",
                    placeholder="120",
                    id="provider-timeout",
                    classes="provider-input",
                )
            yield Label(
                "On Windows, API keys are encrypted with your user account. Save validates settings but does not contact the endpoint.",
                id="provider-message",
            )
            with Horizontal(id="provider-actions"):
                yield Button("Fetch VS Code models", id="provider-fetch")
                yield Button("Save provider", id="provider-save")
                yield Button("Cancel", id="provider-cancel")

    def on_mount(self) -> None:
        self._update_provider_fields()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "provider-kind":
            self._update_provider_fields()

    def _provider_kind(self) -> str:
        return str(self.query_one("#provider-kind", Select).value)

    def _update_provider_fields(self) -> None:
        is_vscode = self._provider_kind() == "vscode"
        for selector in ("#provider-base-url", "#provider-api-key", "#provider-timeout"):
            self.query_one(selector, Input).disabled = is_vscode
        self.query_one("#provider-url-label", Label).update(
            "API base URL (HTTPS, or localhost for HTTP)" if not is_vscode else "API base URL (provided by VS Code)"
        )
        self.query_one("#provider-key-label", Label).update(
            "API key (optional for local endpoints)" if not is_vscode else "API key (handled by VS Code)"
        )
        self.query_one("#provider-timeout-label", Label).update(
            "Request timeout in seconds" if not is_vscode else "Request timeout (managed by VS Code)"
        )
        self.query_one("#provider-fetch", Button).disabled = not is_vscode
        self.query_one("#provider-model", Input).placeholder = (
            "Fetch models, then enter an available model ID" if is_vscode
            else "e.g. gpt-4.1-mini or your provider's model ID"
        )

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "provider-cancel":
            self.dismiss(None)
            return
        message = self.query_one("#provider-message", Label)
        try:
            if event.button.id == "provider-fetch":
                await self._fetch_vscode_models(message)
            elif event.button.id == "provider-save":
                await self._save_provider(message)
        except (ProviderError, OSError, ValueError) as error:
            message.update(str(error))

    async def _fetch_vscode_models(self, message: Label) -> None:
        provider = create_vscode_provider()
        if provider is None:
            raise ProviderError(
                "The extension is installed, but its bridge is not running. In VS Code, run "
                "'PI²: X: Start IDE Model Bridge' from the Command Palette, then fetch again. "
                "If that command is missing, reload VS Code and enable the PI²: X extension."
            )
        models = await asyncio.to_thread(provider.list_models)
        self._vscode_models = {
            model_id
            for item in models
            if isinstance((model_id := item.get("id")), str) and model_id
        }
        if not self._vscode_models:
            message.update("VS Code currently exposes no chat models to extensions.")
            return
        model_ids = sorted(self._vscode_models)
        self.query_one("#provider-model", Input).value = (
            provider.selected_model if provider.selected_model in self._vscode_models else model_ids[0]
        )
        shown = ", ".join(model_ids[:8])
        if len(model_ids) > 8:
            shown += f", and {len(model_ids) - 8} more"
        message.update(f"Available VS Code models: {shown}")

    async def _save_provider(self, message: Label) -> None:
        model = self.query_one("#provider-model", Input).value.strip()
        if self._provider_kind() == "vscode":
            provider = create_vscode_provider()
            if provider is None:
                raise ProviderError("VS Code bridge is not configured. Connect a model in VS Code first.")
            models = await asyncio.to_thread(provider.list_models)
            available = {item.get("id") for item in models if isinstance(item.get("id"), str)}
            if model not in available:
                raise ProviderError("Fetch VS Code models and choose an available model ID before saving.")
            await asyncio.to_thread(provider.select_model, model)
            saved = save_vscode_selection(model)
        else:
            timeout_text = self.query_one("#provider-timeout", Input).value.strip() or "120"
            try:
                timeout = float(timeout_text)
            except ValueError as error:
                raise ProviderError("Request timeout must be a number between 0 and 600 seconds.") from error
            saved = save_openai_compatible(
                self.query_one("#provider-base-url", Input).value,
                model,
                self.query_one("#provider-api-key", Input).value,
                timeout,
            )
        self.dismiss(f"{saved['provider']} / {saved['model']}")


class AgentList(ModalScreen[None]):
    CSS = """
    AgentList { align: center middle; background: #111112 85%; }
    #agent-card { width: 88%; height: 86%; padding: 1 2; background: #19191a;
        border: solid #f0eddf; }
    #agent-heading { color: #f0eddf; text-style: bold; margin-bottom: 1; }
    #agent-scroll { height: 1fr; border: none; }
    #agent-close { width: 18; margin-top: 1; background: #f0eddf; color: #111112; }
    """
    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [
        ("escape", "dismiss_modal", "Close")
    ]

    def __init__(self, agents: list[tuple[str, str]]):
        super().__init__()
        self.agents = agents

    def compose(self) -> ComposeResult:
        with Vertical(id="agent-card"):
            yield Label(f"SPECIALIST INDEX  /  {len(self.agents):02d} REGISTERED", id="agent-heading")
            with VerticalScroll(id="agent-scroll"):
                yield Static("\n".join(f"  {name.upper():<34}  {agent_id}" for agent_id, name in self.agents))
            yield Button("CLOSE  /  ESC", id="agent-close")

    def action_dismiss_modal(self) -> None:
        self.dismiss()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()


class WorkforceModal(ModalScreen[None]):
    """Agent management: seven views over the persistent workforce."""

    CSS = """
    WorkforceModal { align: center middle; background: #111112 85%; }
    #wf-card { width: 92%; height: 90%; padding: 1 2; background: #19191a;
        border: solid #f0eddf; }
    #wf-heading { color: #f0eddf; text-style: bold; }
    #wf-tabs { height: 1; color: #a8a69e; margin-bottom: 1; }
    #wf-body { height: 1fr; border: none; color: #d9d6ca; }
    #wf-help { height: 1; color: #77766f; }
    #wf-close { width: 18; margin-top: 1; background: #f0eddf; color: #111112; }
    """
    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [
        ("escape", "dismiss_modal", "Close"),
        ("1", "tab_base", "Base"),
        ("2", "tab_additional", "Additional"),
        ("3", "tab_dynamic", "Dynamic"),
        ("4", "tab_archived", "Archived"),
        ("5", "tab_assignments", "Assignments"),
        ("6", "tab_performance", "Performance"),
        ("7", "tab_history", "History"),
        ("8", "tab_memory", "Memory"),
    ]
    TABS: ClassVar[list[tuple[str, str, str]]] = [
        ("base", "BASE", "tab_base"),
        ("additional", "ADDITIONAL", "tab_additional"),
        ("dynamic", "DYNAMIC", "tab_dynamic"),
        ("archived", "ARCHIVED", "tab_archived"),
        ("assignments", "ASSIGNMENTS", "tab_assignments"),
        ("performance", "PERFORMANCE", "tab_performance"),
        ("history", "HISTORY", "tab_history"),
        ("memory", "MEMORY", "tab_memory"),
    ]

    def __init__(self, registry: AgentRegistry):
        super().__init__()
        self._registry = registry
        self._current_tab = "base"
        self._manager = None
        self._lifecycle_error: str | None = None
        try:
            from .lifecycle import AgentLifecycleManager
            from .memory import ProjectMemory

            self._manager = AgentLifecycleManager(
                ProjectMemory(Path(os.getenv("PI2X_WORKSPACE", ".")).expanduser().resolve())
            )
            self._manager.ensure_permanent_roster(registry)
        except Exception as exc:  # noqa: BLE001
            self._lifecycle_error = f"{type(exc).__name__}: {exc}"

    def compose(self) -> ComposeResult:
        with Vertical(id="wf-card"):
            yield Label("WORKFORCE MANAGEMENT  /  AGENT LIFECYCLE", id="wf-heading")
            yield Label(self._tab_bar(), id="wf-tabs")
            with VerticalScroll(id="wf-body"):
                yield Static(self._tab_content(), id="wf-content")
            yield Label("1-8  TABS    ←→  MOVE    ESC  CLOSE", id="wf-help")
            yield Button("CLOSE  /  ESC", id="wf-close")

    def _tab_bar(self) -> str:
        parts = []
        for index, (key, label, _) in enumerate(self.TABS, start=1):
            marker = "▪" if key == self._current_tab else "▫"
            parts.append(f"{index}{marker}{label}")
        return "   ".join(parts)

    def _tab_content(self) -> str:
        if self._lifecycle_error:
            return f"  Lifecycle store unavailable: {self._lifecycle_error}"
        try:
            if self._current_tab == "base":
                return self._class_view("base")
            if self._current_tab == "additional":
                return self._class_view("additional")
            if self._current_tab == "dynamic":
                return self._dynamic_view()
            if self._current_tab == "archived":
                return self._archived_view()
            if self._current_tab == "assignments":
                return self._assignments_view()
            if self._current_tab == "performance":
                return self._performance_view()
            if self._current_tab == "history":
                return self._history_view()
            if self._current_tab == "memory":
                return self._memory_view()
        except Exception as exc:  # noqa: BLE001
            return f"  View error: {type(exc).__name__}: {exc}"
        return "  (unknown view)"

    def _class_view(self, agent_class: str) -> str:
        agents = self._manager.list(agent_class=agent_class) if self._manager else []
        if not agents:
            return "  (no agents in this class)"
        return "\n".join(
            f"  {a['mur_id']:<14} {a['lifecycle_state']:<10} {a['id']}  —  {a['specialization'][:44]}"
            for a in agents
        )

    def _dynamic_view(self) -> str:
        agents = self._manager.list(agent_class="dynamic") if self._manager else []
        if not agents:
            return "  (no dynamic agents created yet)"
        return "\n".join(
            f"  {a['mur_id']:<14} {a['lifecycle_state']:<10} v{a['version']:<3} {a['id']}"
            for a in agents
        )

    def _archived_view(self) -> str:
        agents = self._manager.list(state="ARCHIVED") if self._manager else []
        if not agents:
            return "  (archive empty)"
        return "\n".join(
            f"  {a['mur_id']:<14} {a['id']}  —  {a['specialization'][:44]}"
            for a in agents
        )

    def _assignments_view(self) -> str:
        rows = self._manager.assignments() if self._manager else []
        if not rows:
            return "  (no assignments recorded)"
        return "\n".join(
            f"  {r['agent_id']:<38} {r['task_id']:<18} {r['state']:<10} {r['outcome'][:30]}"
            for r in rows[:40]
        )

    def _performance_view(self) -> str:
        from .evolution import AgentMetricsStore

        memory = self._manager.memory if self._manager else None
        if memory is None:
            return "  (metrics unavailable)"
        snapshot = AgentMetricsStore(memory).snapshot()
        if not snapshot:
            return "  (no performance data recorded yet)"
        return "\n".join(
            f"  {agent_id:<38} pass {s['tasks_pass']}/{s['tasks_total']}"
            f"  recovery {s['recovery_used']}  tool_err {s['tool_errors']}"
            for agent_id, s in list(snapshot.items())[:40]
        )

    def _history_view(self) -> str:
        rows = (
            self._manager.memory.store.execute(
                "SELECT * FROM agent_lifecycle ORDER BY created_at DESC LIMIT 40"
            )
            if self._manager else []
        )
        if not rows:
            return "  (no lifecycle history)"
        return "\n".join(
            f"  {r['created_at']:.0f}  {r['action']:<14} {r['agent_id'][:30]:<32} "
            f"{r['from_state']}->{r['to_state']}"
            for r in rows
        )

    def _refresh(self) -> None:
        self.query_one("#wf-tabs", Label).update(self._tab_bar())
        self.query_one("#wf-content", Static).update(self._tab_content())

    def action_tab_base(self) -> None:
        self._current_tab = "base"
        self._refresh()

    def action_tab_additional(self) -> None:
        self._current_tab = "additional"
        self._refresh()

    def action_tab_dynamic(self) -> None:
        self._current_tab = "dynamic"
        self._refresh()

    def action_tab_archived(self) -> None:
        self._current_tab = "archived"
        self._refresh()

    def action_tab_assignments(self) -> None:
        self._current_tab = "assignments"
        self._refresh()

    def action_tab_performance(self) -> None:
        self._current_tab = "performance"
        self._refresh()

    def action_tab_history(self) -> None:
        self._current_tab = "history"
        self._refresh()

    def action_tab_memory(self) -> None:
        self._current_tab = "memory"
        self._refresh()

    def _memory_view(self) -> str:
        if self._manager is None:
            return "  (memory unavailable)"
        memory = self._manager.memory
        rows = memory.store.execute(
            """SELECT agent_id, COUNT(*) total,
                      SUM(CASE WHEN visibility='shared' THEN 1 ELSE 0 END) shared
               FROM memories WHERE agent_id IS NOT NULL
               GROUP BY agent_id ORDER BY total DESC LIMIT 30"""
        )
        if not rows:
            return "  (no agent memories recorded yet)"
        lines = [
            f"  {r['agent_id']:<38} {r['total']:>5} memories  {r['shared']:>3} shared"
            for r in rows
        ]
        summary = memory.agent_memory.evaluation_summary()
        lines.append("")
        lines.append(
            f"  Feedback: {summary['feedback']['used']}/{summary['feedback']['retrievals']} used"
            f"  |  Stale: {summary['stale_memories']}"
            f"  |  Duplicate groups: {summary['duplicate_groups']}"
        )
        return "\n".join(lines)

    def action_dismiss_modal(self) -> None:
        self.dismiss()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()


class Pi2xTUI(App[None]):
    """Clean, keyboard-first chat command center."""

    TITLE = "PI²: X"
    SUB_TITLE = "LOCAL ENGINEERING AGENT"
    CSS = """
    Screen { background: #0d0d0e; color: #eceae2; }
    #shell { width: 100%; height: 100%; }
    #sidebar { width: 28; min-width: 24; max-width: 34; height: 100%;
        padding: 1 1; border-right: solid #302f2d; background: #111112; }
    #brand-row { height: 3; margin-bottom: 1; }
    #brand-symbol { width: 3; color: #eceae2; text-style: bold; }
    #brand-name { width: 1fr; color: #eceae2; text-style: bold; }
    #brand-version { height: 1; color: #77766f; }
    #new-task { width: 100%; height: 3; margin-bottom: 1;
        border: solid #55544f; background: #171718; color: #eceae2;
        content-align: left middle; }
    #new-task:hover { background: #eceae2; color: #111112; }
    #nav-title { height: 1; margin: 1 0 0 0; color: #77766f; text-style: bold; }
    #side-actions { height: 7; }
    .side-action-row { height: 2; }
    .side-action { width: 1fr; min-width: 0; height: 2; border: none;
        background: #111112; color: #c5c2b8; content-align: left middle; padding: 0 1; }
    .side-action:hover, .side-action:focus { background: #242425; color: #eceae2; }
    #side-more { width: 100%; height: 1; min-height: 1; padding: 0 1;
        border: none; background: #171718; color: #c5c2b8; }
    #session-list { height: 1fr; margin-top: 1; color: #77766f; }
    #sidebar-footer { height: 2; color: #77766f; }

    #main { width: 1fr; height: 100%; }
    #main-header { height: 3; padding: 0 2; border-bottom: solid #302f2d;
        align-vertical: middle; }
    #workspace-title { width: 1fr; color: #eceae2; text-style: bold; }
    #workspace-picker { width: 16; height: 1; min-height: 1; padding: 0 1;
        border: none; background: #171718; color: #c5c2b8; }
    #workspace-picker:hover { background: #eceae2; color: #111112; }
    #runtime-status { width: auto; color: #77766f; }
    #console { width: 100%; height: 1fr; margin: 0; padding: 1 2;
        border: none; background: #0d0d0e; color: #d8d5cb; }
    #composer { height: 8; min-height: 8; max-height: 8; padding: 1 1;
        border-top: solid #302f2d; background: #111112; }
    #prompt-column { width: 1fr; height: 100%; }
    #task-input { height: 3; border: tall #4a4945; background: #171718;
        color: #eceae2; padding: 0 1; }
    #task-input:focus { border: tall #eceae2; }
    #composer-hint { height: 1; margin-top: 1; color: #77766f; }
    #attachment-panel { width: 26; height: 100%; margin-left: 1;
        padding-left: 1; border-left: solid #302f2d; }
    #attachment-heading { height: 1; color: #a8a69e; text-style: bold; }
    #attachment-summary { height: 2; color: #77766f; }
    #attachment-actions { height: 3; }
    .attachment-action { width: 1fr; height: 3; min-width: 0; padding: 0;
        border: solid #4a4945; background: #171718; color: #c5c2b8; }
    .attachment-action:hover, .attachment-action:focus { background: #242425; color: #eceae2; }
    #main-footer { height: 1; padding: 0 2; color: #77766f; }
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+n", "focus_task", "New task", priority=True),
        Binding("q", "quit", "Quit"),
        Binding("escape", "focus_task", "Task input"),
        Binding("ctrl+a", "agents", "Agents", priority=True),
    ]
    MENU: ClassVar[list[tuple[str, str]]] = [
        ("RUN WORKFLOW", "run"), ("AGENT INDEX", "agents"),
        ("SEARCH", "search"), ("DISCOVER", "discover"),
        ("ML SPECIALISTS", "ml"), ("FILTER", "filter"),
        ("E-COMMERCE", "commerce"), ("MERGE / REVIEW", "merge"),
        ("PERSONALISATION", "settings"), ("ANALYTICS", "analytics"),
    ]

    def __init__(self):
        super().__init__()
        self._agents = self._load_agents()
        self._session_id: str | None = None
        self._workspace_root = Path(
            os.getenv("PI2X_WORKSPACE", ".")
        ).expanduser().resolve()
        self._attachments: list[Path] = []
        self._task_running = False
        self._task_phase = "READY"
        self._task_started_at: float | None = None
        self._live_progress: dict = {}

    @staticmethod
    def _load_agents() -> list[tuple[str, str]]:
        root = _resolve_home()
        return [(agent.id, agent.name) for agent in AgentRegistry(root / "agents").all()]

    def _status_text(self) -> str:
        return f"{len(self._agents)} specialists  /  READY"

    def compose(self) -> ComposeResult:
        with Horizontal(id="shell"):
            with Vertical(id="sidebar"):
                with Horizontal(id="brand-row"):
                    yield Static("π²", id="brand-symbol")
                    with Vertical():
                        yield Label("PI²: X", id="brand-name")
                        yield Label("MODULUS  /  v1.0.0", id="brand-version")
                yield Button("＋  New task", id="new-task")
                yield Label("NAVIGATION", id="nav-title")
                with Vertical(id="side-actions"):
                    with Horizontal(classes="side-action-row"):
                        yield Button("Agents", id="side-agents", classes="side-action")
                        yield Button("Search", id="side-search", classes="side-action")
                    with Horizontal(classes="side-action-row"):
                        yield Button("Discover", id="side-discover", classes="side-action")
                        yield Button("Provider", id="side-provider", classes="side-action")
                    with Horizontal(classes="side-action-row"):
                        yield Button("Settings", id="side-settings", classes="side-action")
                        yield Button("Analytics", id="side-analytics", classes="side-action")
                    yield Select(
                        [("More specialist views", ""), ("ML specialists", "ml"), ("E-commerce", "commerce"), ("Merge / review", "merge")],
                        value="",
                        id="side-more",
                    )
                yield Static("SESSIONS\n  No active session", id="session-list")
                yield Static("Python  /  permissions read-only", id="sidebar-footer")

            with Vertical(id="main"):
                with Horizontal(id="main-header"):
                    yield Label("Session / new task", id="workspace-title")
                    yield Button("⌂  Workspace", id="workspace-picker")
                    yield Label(self._status_text(), id="runtime-status")
                yield RichLog(id="console", wrap=True, markup=False, highlight=False)
                with Horizontal(id="composer"):
                    with Vertical(id="prompt-column"):
                        yield Input(
                            placeholder="Ask PI²: X to build, inspect, or repair...",
                            id="task-input",
                        )
                        yield Label("Enter to send  ·  Ctrl+N new task  ·  Ctrl+A agents", id="composer-hint")
                    with Vertical(id="attachment-panel"):
                        yield Label("ATTACHMENTS  /  0", id="attachment-heading")
                        yield Static("No files attached", id="attachment-summary")
                        with Horizontal(id="attachment-actions"):
                            yield Button("+ File", id="attach-file", classes="attachment-action")
                            yield Button("+ Folder", id="attach-folder", classes="attachment-action")
                            yield Button("Clear", id="clear-attachments", classes="attachment-action")
                yield Static(str(self._workspace_root), id="main-footer")

    def on_mount(self) -> None:
        log = self.query_one("#console", RichLog)
        log.write("PI²: X is ready.")
        log.write("Describe the work you want completed.")
        self.query_one("#workspace-title", Label).update(
            f"Session / {self._workspace_root.name or self._workspace_root}"
        )
        self.query_one("#task-input", Input).focus()
        self.set_interval(1.0, self._refresh_live_clock)

    def _refresh_live_clock(self) -> None:
        if not self._task_running or self._task_started_at is None:
            return
        elapsed = int(time.monotonic() - self._task_started_at)
        self.query_one("#runtime-status", Label).update(
            f"{self._task_phase}  /  {elapsed}s"
        )

    def _on_engine_progress(self, event: dict) -> None:
        self._live_progress = event
        session_id = event.get("session_id")
        if isinstance(session_id, str) and session_id:
            self._session_id = session_id
        if event.get("kind") == "tool":
            tool = str(event.get("tool") or "working")
            if tool in {"workspace_list", "workspace_read", "workspace_search"}:
                self._task_phase = "INSPECTING"
            elif tool == "run_command":
                self._task_phase = "VERIFYING"
            elif tool in {"workspace_write", "workspace_preview_write"}:
                self._task_phase = "UPDATING"
            else:
                self._task_phase = tool.replace("_", " ").upper()
        else:
            self._task_phase = str(event.get("status") or "running").replace("_", " ").upper()
        self._refresh_live_clock()
        self._refresh_session_panel(event)

    def _refresh_session_panel(self, event: dict | None = None) -> None:
        if not self._task_running and not self._session_id:
            text = "SESSIONS\n  No active session"
        else:
            lines = ["ACTIVE SESSION", f"  {self._session_id or 'Starting...'}", f"  {self._task_phase}"]
            progress = event or self._live_progress
            task_count = progress.get("task_count")
            if not isinstance(task_count, int):
                task_count = len(progress.get("plan", []))
            if isinstance(task_count, int) and task_count:
                completed = progress.get("completed_count")
                if not isinstance(completed, int):
                    completed = len(progress.get("completed", {}))
                pending = progress.get("pending_count")
                if not isinstance(pending, int):
                    pending = len(progress.get("pending", []))
                lines.append(f"  Tasks  {completed}/{task_count} complete  /  {pending} pending")
            active_tasks = progress.get("active_tasks") or []
            if active_tasks and self._task_running:
                active = active_tasks[0]
                title = active.get("title") or active.get("task_id") or "Task"
                lines.append(f"  Now  {title}")
                if active.get("last_tool"):
                    lines.append(f"  Tool  {active['last_tool']}")
            failed = progress.get("failed_tasks") or []
            if not failed:
                failed = list((progress.get("failed") or {}).keys())
            if failed:
                lines.append(f"  Blocked  {', '.join(map(str, failed[:3]))}")
            if progress.get("kind") == "tool":
                lines.append(f"  Activity  {progress.get('tool', 'working').replace('_', ' ')}")
            text = "\n".join(lines)
        self.query_one("#session-list", Static).update(text)

    def _set_task_controls_disabled(self, disabled: bool) -> None:
        for selector in (
            "#task-input", "#new-task", "#workspace-picker", "#attach-file",
            "#attach-folder", "#clear-attachments", "#side-settings",
        ):
            self.query_one(selector).disabled = disabled

    def action_focus_task(self) -> None:
        self.query_one("#task-input", Input).focus()

    async def _focus_task_after_click(self) -> None:
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.query_one("#task-input", Input).focus()

    def action_agents(self) -> None:
        self.push_screen(WorkforceModal(AgentRegistry(_resolve_home() / "agents")))

    def action_provider(self) -> None:
        self.push_screen(ProviderSetupScreen(), self._provider_saved)

    def _provider_saved(self, selection: str | None) -> None:
        if selection is None:
            return
        log = self.query_one("#console", RichLog)
        log.write(f"\nPROVIDER / SAVED  ::  {selection}")
        if os.getenv("PI2X_PROVIDER_FACTORY"):
            log.write("PI2X_PROVIDER_FACTORY overrides this saved selection in the current environment.")
        else:
            log.write("New workflows will use the saved provider selection.")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "new-task":
            self.query_one("#console", RichLog).clear()
            task_input = self.query_one("#task-input", Input)
            task_input.value = ""
            self._attachments.clear()
            self._session_id = None
            self._live_progress = {}
            self._task_phase = "READY"
            self._task_started_at = None
            self._refresh_attachments()
            self._refresh_session_panel()
            self.query_one("#runtime-status", Label).update(self._status_text())
            self.query_one("#workspace-title", Label).update("Session / new task")
            asyncio.create_task(self._focus_task_after_click())
        elif event.button.id == "side-agents":
            self.action_agents()
        elif event.button.id == "side-search":
            self.push_screen(TextEntry("SEARCH SPECIALISTS", "Search names or role IDs"), self._search_agents)
        elif event.button.id == "side-discover":
            self.action_agents()
        elif event.button.id == "side-provider":
            self.action_provider()
        elif event.button.id == "side-settings":
            self._show_settings()
        elif event.button.id == "side-analytics":
            self._show_analytics()
        elif event.button.id == "workspace-picker":
            self.push_screen(
                TextEntry("OPEN WORKSPACE", str(self._workspace_root)),
                self._workspace_selected,
            )
        elif event.button.id == "attach-file":
            self.push_screen(
                TextEntry("ATTACH FILE", "Workspace-relative path or absolute path"),
                lambda value: self._add_attachment(value, "file"),
            )
        elif event.button.id == "attach-folder":
            self.push_screen(
                TextEntry("ATTACH FOLDER", "Workspace-relative path or absolute path"),
                lambda value: self._add_attachment(value, "folder"),
            )
        elif event.button.id == "clear-attachments":
            self._attachments.clear()
            self._refresh_attachments()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id != "side-more" or event.value is Select.BLANK or not event.value:
            return
        action = str(event.value)
        event.select.value = ""
        self._dispatch(action)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "task-input":
            return
        task = event.value.strip()
        if task:
            event.input.value = ""
            self._start_task(task)

    def _dispatch(self, action: str) -> None:
        if action == "run":
            self.action_focus_task()
        elif action in {"agents", "discover"}:
            self.action_agents()
        elif action == "search" or action == "filter":
            self.push_screen(TextEntry("SEARCH SPECIALISTS", "Search names or role IDs"), self._search_agents)
        elif action in {"ml", "commerce", "merge"}:
            query = {"ml": "ai ml data model", "commerce": "commerce payment product", "merge": "review integration git"}[action]
            self._show_agents_matching(query, action.upper() + " SPECIALISTS")
        elif action == "settings":
            self._show_settings()
        elif action == "analytics":
            self._show_analytics()

    def _search_agents(self, query: str | None) -> None:
        if query:
            self._show_agents_matching(query, "SEARCH RESULTS")

    def _show_agents_matching(self, query: str, heading: str) -> None:
        terms = query.lower().split()
        matches = [(agent_id, name) for agent_id, name in self._agents
                   if any(term in agent_id.lower() or term in name.lower() for term in terms)]
        log = self.query_one("#console", RichLog)
        log.write(f"\n{heading}  /  {len(matches)} MATCHES")
        for agent_id, name in matches[:24]:
            log.write(f"  {name}  ·  {agent_id}")
        if not matches:
            log.write("No specialist matched that query.")

    def _show_settings(self) -> None:
        self.push_screen(
            SettingsScreen(_resolve_home(), self._workspace_root),
            self._settings_saved,
        )

    def _settings_saved(self, result: dict | None) -> None:
        if not result:
            return
        if result.get("open_provider"):
            self.action_provider()
            return
        settings = result.get("settings", {})
        self._workspace_root = Path(
            settings.get("team", {}).get("workspace", self._workspace_root)
        ).expanduser().resolve()
        self.query_one("#workspace-title", Label).update(
            f"Session / {self._workspace_root.name or self._workspace_root}"
        )
        self.query_one("#main-footer", Static).update(str(self._workspace_root))
        level = settings.get("security", {}).get("permission_level", "read-only")
        self.query_one("#sidebar-footer", Static).update(
            f"Python  /  permissions {level}"
        )
        self.query_one("#console", RichLog).write(
            "\nSETTINGS / SAVED  ::  user profile; session consents applied"
        )

    def _show_analytics(self) -> None:
        log = self.query_one("#console", RichLog)
        log.write("\nSYSTEM ANALYTICS / DIAGNOSTICS")
        log.write(f"Python {platform.python_version()}  /  {platform.system()}")
        log.write(f"{len(self._agents)} specialists  /  Workspace: {self._workspace_root}")
        log.write(f"Provider: {_provider_label()}")

    def _start_task(self, task: str) -> None:
        log = self.query_one("#console", RichLog)
        if self._task_running:
            log.write("TASK / An operation is already running. Wait for it to finish before starting another.")
            return
        self._task_running = True
        self._task_started_at = time.monotonic()
        self._task_phase = "STARTING"
        self._session_id = None
        self._live_progress = {}
        self._set_task_controls_disabled(True)
        self._refresh_session_panel()
        log.write(f"\nPRINCIPLE / TASK RECEIVED  ::  {task}")
        if self._attachments:
            log.write(f"TASK CONTEXT / {len(self._attachments)} attached path(s)")
        log.write("Processing request; workspace permissions and quality gates remain active.")
        asyncio.create_task(self._run_task(self._task_with_attachments(task)))

    def _task_with_attachments(self, task: str) -> str:
        if not self._attachments:
            return task
        paths = "\n".join(
            f"- {path.relative_to(self._workspace_root).as_posix()}"
            for path in self._attachments
        )
        return (
            f"{task}\n\nUser-attached workspace paths (inspect these as relevant):\n{paths}"
        )

    def _workspace_selected(self, value: str | None) -> None:
        if not value:
            return
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self._workspace_root / path
        try:
            resolved = path.resolve(strict=True)
            if not resolved.is_dir():
                raise ValueError("The selected workspace path is not a directory.")
        except (OSError, ValueError) as error:
            self.query_one("#console", RichLog).write(f"WORKSPACE / {error}")
            return
        self._workspace_root = resolved
        self._attachments.clear()
        self.query_one("#workspace-title", Label).update(
            f"Session / {resolved.name or resolved}"
        )
        self.query_one("#main-footer", Static).update(str(resolved))
        self._refresh_attachments()
        self.query_one("#console", RichLog).write(f"WORKSPACE / OPENED  ::  {resolved}")

    def _add_attachment(self, value: str | None, kind: str) -> None:
        if not value:
            return
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self._workspace_root / path
        try:
            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(self._workspace_root):
                raise ValueError("Attached paths must be inside the active workspace.")
            if kind == "file" and not resolved.is_file():
                raise ValueError("Choose a file to attach.")
            if kind == "folder" and not resolved.is_dir():
                raise ValueError("Choose a folder to attach.")
        except ValueError as error:
            message = str(error) or "Attached paths must be inside the open workspace."
            self.query_one("#console", RichLog).write(f"ATTACHMENT / {message}")
            return
        except OSError as error:
            self.query_one("#console", RichLog).write(f"ATTACHMENT / {error}")
            return
        if resolved not in self._attachments:
            self._attachments.append(resolved)
        self._refresh_attachments()
        self.query_one("#console", RichLog).write(
            f"ATTACHED / {resolved.relative_to(self._workspace_root).as_posix()}"
        )

    def _refresh_attachments(self) -> None:
        count = len(self._attachments)
        self.query_one("#attachment-heading", Label).update(f"ATTACHMENTS  /  {count}")
        if not count:
            summary = "No files attached"
        else:
            visible = [
                path.relative_to(self._workspace_root).as_posix()
                for path in self._attachments[:2]
            ]
            if count > 2:
                visible.append(f"+ {count - 2} more")
            summary = "\n".join(visible)
        self.query_one("#attachment-summary", Static).update(summary)

    async def _run_task(self, task: str) -> None:
        log = self.query_one("#console", RichLog)
        status = self.query_one("#runtime-status", Label)
        self._task_phase = "STARTING"
        self._refresh_live_clock()
        try:
            engine, _ = build_engine(
                workspace_root=self._workspace_root,
                progress_callback=self._on_engine_progress,
            )
            result = await engine.run(task)
            self._session_id = result.get("session_id") if isinstance(result, dict) else None
            result_status = result.get("status") if isinstance(result, dict) else None
            if isinstance(result, dict) and result.get("status") == "completed" and "plan" not in result:
                log.write("PI²: X / RESPONSE")
                log.write(str(result.get("result") or result.get("summary") or "No response."))
                self._task_phase = "READY"
            else:
                log.write(f"WORKFLOW RESULT  /  {str(result_status or 'unknown').upper()}")
                if isinstance(result, dict):
                    failed = result.get("failed") or {}
                    for task_id, reason in failed.items():
                        log.write(f"  {task_id}  /  {reason}")
                    log.write(str(result.get("note") or result.get("summary") or "No workflow summary."))
                else:
                    log.write(str(result))
                if result_status == "partial":
                    self._task_phase = "BLOCKED" if result.get("failed") else "PARTIAL"
                elif result_status == "awaiting_verification":
                    self._task_phase = "VERIFY REQUIRED"
                else:
                    self._task_phase = str(result_status or "completed").replace("_", " ").upper()
            self._refresh_session_panel(result if isinstance(result, dict) else None)
            status.update(self._status_text() if self._task_phase == "READY" else self._task_phase)
        except Exception as exc:  # noqa: BLE001
            log.write(f"WORKFLOW BLOCKED  /  {type(exc).__name__}: {exc}")
            self._task_phase = "BLOCKED"
            status.update(self._task_phase)
            self._refresh_session_panel()
        finally:
            self._task_running = False
            self._task_started_at = None
            self._set_task_controls_disabled(False)


def main() -> None:
    Pi2xTUI().run()


if __name__ == "__main__":
    main()
