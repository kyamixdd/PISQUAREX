# TUI Guide

PI²: X's Textual terminal interface is the primary interactive entry point. It provides a keyboard-first command center for launching workflows and navigating the specialist directory.

## Launch

```bash
pi2x
pi2x tui
pi2x-tui
```

The first command opens the TUI when no subcommand is supplied. Direct CLI commands remain available for scripted use.

## Visual system

The interface uses a compact command-center layout: a narrow left navigation rail, a central conversation workspace, and a fixed composer with attachment controls alongside the prompt. Surfaces are near-black, primary text is warm ivory, secondary text is muted grey, and controls remain compact and predictable. The layout emphasizes the current engineering task instead of a dashboard grid.

## Main layout

- **Sidebar:** new-task control, agent search/discovery, provider/settings/analytics actions, and session status.
- **Session header:** current workspace/session label, workspace selector, and specialist/runtime status.
- **Conversation area:** workflow messages, evidence, and result output.
- **Task composer:** a focusable prompt field with adjacent file/folder attachment controls and a clear action.
- **Footer:** workspace path and keyboard hints.

## Sidebar actions

| Entry | Current behavior |
|---|---|
| New task | Clears the activity console and focuses the task composer |
| Agents | Opens the registered specialist directory |
| Search | Searches specialist names and role IDs |
| Discover | Opens the specialist directory |
| Provider setup | Selects an OpenAI-compatible endpoint or a model available through the VS Code bridge |
| Settings | Opens editable workspace, workflow, execution, safety, integration, and provider settings |
| Analytics | Prints Python/platform, specialist count, workspace, and provider diagnostics |
| Workspace | Opens a directory path as the active project workspace |
| Attach file/folder | Adds an existing path inside the active workspace to task context |

Search and category-filter actions are not currently exposed in the visible sidebar. Use `pi2x agents list` and `pi2x agents show <agent_id>` for direct specialist lookup.

## Keyboard controls

- Arrow keys: navigate focused controls using Textual's standard widget navigation.
- Enter: submit the task input or activate a focused control.
- `Ctrl+N` or the New task button: start a fresh task view and focus the composer.
- `Ctrl+A`: open the specialist/workforce directory.
- `Q` or `Ctrl+C`: exit the main TUI.
- Escape: focus the task composer; modal screens may use Escape to close.

## Submitting a task

1. Launch the TUI and choose **Workspace** if the project directory is not already active.
2. Optionally add files or folders beside the prompt. Enter workspace-relative paths or absolute paths inside the active workspace.
3. Enter the task for Principle and press Enter.
4. Read progress and results in the activity console. **Clear** removes the current attachment list; **New task** clears it automatically.

A workflow requires a configured provider. Attached paths are passed as workspace-relative task context; the runtime still enforces the active workspace boundary. Workspace writes, command execution, and desktop automation remain governed by their independent configuration and consent gates. The TUI does not grant additional permissions.

## Specialist directory

The Agent Index and Discover entries open the registered directory. Search and Filter prompt for text, then display matching specialist names and IDs in the activity console. Use the direct CLI for the full role prompt:

```bash
pi2x agents list
pi2x agents show <agent_id>
```

## Current limitations

Analytics is a read-only diagnostic view, not live telemetry. TUI settings are saved to a user-level JSON file and override matching project TOML values without rewriting the project configuration. Capability consent defaults require a separate confirmation, then apply to future CLI runs unless the process environment overrides them. Permission levels, allowlists, configured integrations, and optional dependencies still apply. Attachments are selected by entering paths rather than browsing through a native file dialog. The interface does not include an integrated file editor or visual workflow graph. Session history is shown in the sidebar as the active task view; launch direct CLI commands for durable session listing and restoration.

The interface has mount and interaction smoke tests in `tests/test_tui.py`, including 80x24 and 120x42 terminal sizes. Textual testing proves widget mounting and keyboard/button behavior; it does not replace manual visual verification across operating systems and terminal emulator configurations.

## Related documentation

- [User manual](USER_MANUAL.md)
- [Team architecture](TEAM_ARCHITECTURE.md)
- [Verification protocol](VERIFICATION_PROTOCOL.md)
- [Desktop testing](DESKTOP_TESTING.md)
