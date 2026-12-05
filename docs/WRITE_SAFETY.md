# Workspace Write Safety

PI²: X's Python runtime refuses workspace writes unless both the project configuration and process-level consent flags permit them. The TUI does not bypass these checks.

## Enable writes intentionally

1. Set `write_enabled = true` under `[team]` in `config/team.toml`.
2. Set `[security].permission_level = "workspace-editing"` or explicitly override it in the process environment.
3. In the process environment used to launch PI²: X, set:
   - `PI2X_WRITES_ENABLED=true`
   - `PI2X_WRITES_CONSENT=I_ALLOW_WORKSPACE_WRITES`
4. Inspect the proposed patch with `workspace_preview_write` before invoking `workspace_write`.
5. Use `workspace_rollback` with the returned `backup_id` to restore a previous file version when safe.

The runtime permission levels are `read-only`, `workspace-editing`, `extended-execution`, and `privileged`. `PI2X_PERMISSION_LEVEL` can raise or lower the configured level for one process. Workspace writes still require their separate consent flags. Command execution requires `extended-execution` plus `PI2X_COMMANDS_ENABLED=true` and `PI2X_COMMANDS_CONSENT=I_ALLOW_WORKSPACE_COMMANDS`.

Writes use a sibling temporary file and atomic replacement. Replaced files are backed up under `.pi2x/backups/` with a JSON manifest and SHA-256 hashes. Rollback verifies the current target hash and backup hash; it refuses to overwrite a file that has changed since the recorded write. Newly created files are removed on rollback. Backup metadata is hidden from normal workspace file listing.

## Keep other permissions separate

Command execution remains disabled unless the permission level, `PI2X_COMMANDS_ENABLED=true`, and `PI2X_COMMANDS_CONSENT=I_ALLOW_WORKSPACE_COMMANDS` all permit it.

Desktop GUI automation remains disabled unless `extended-execution`, `PI2X_GUI_ENABLED=true`, and `PI2X_GUI_CONSENT=I_ALLOW_LOCAL_GUI_AUTOMATION` are present. It also requires the optional desktop dependencies.

Browser automation remains disabled unless `[security].browser_enabled = true`, permission is `extended-execution`, and `PI2X_BROWSER_CONSENT=I_ALLOW_BROWSER_AUTOMATION` is set. Non-loopback origins also require the network policy and exact origin allowlist.

Do not enable write, command, or GUI permissions for untrusted workspaces or prompts. These consent flags are safeguards, not an OS sandbox.

## Recovery limitations

Backups are local recovery aids, not a substitute for version control. Keep Git commits or other external backups for important work. Rollback is conservative: if the target changed after the write, restore it manually after review rather than forcing rollback.
