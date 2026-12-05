# 7. Tools, Connections, Integrations and MCP

## Connection categories
| Connection | Purpose | Boundary |
|---|---|---|
| Local filesystem | Inspect/modify project files | Workspace-scoped |
| Terminal/shell | Commands and tests | Permission-controlled |
| Git | Version control | Explicit write permissions |
| Python runtime | Tools and tests | Isolated where possible |
| Local model server | Local inference | Local endpoint |
| Cloud model APIs | Remote inference | Credential-controlled |
| Browser automation | Web app testing | Approved targets |
| Desktop automation | Installed app testing | Explicit consent |
| Databases | Inspect/test data | Environment-scoped |
| GitHub | Repositories, issues, PRs, workflows | Authorized scopes |
| CI | Automated verification | Explicit deployment policy |
| MCP | External tools/resources | Per-server permissions |

## Tool runtime
Proposed `tools/` modules: registry, base interface, dispatcher, execution context, permissions, validation, filesystem, terminal, Git, code analysis, testing, browser, desktop, database, documentation and custom tools.

Every execution records caller agent, operation, target resource, permission decision, result, duration and error/evidence.

## Integrations
Proposed `integrations/` modules: integration manager, connection registry/health, credentials; GitHub client/repositories/issues/PRs/workflows; Git operations; browser manager/Playwright adapter/page inspector/test runner; desktop manager/application launcher/screen inspector/input controller; SQLite/Postgres/MySQL connectors; custom integrations.

## Browser and desktop
Browser automation can navigate, inspect, interact, assert and capture evidence for approved test targets. Desktop automation is optional, platform-specific and consent-gated; when supported, it can launch installed apps, inspect visible UI, interact and record evidence. Never promise universal support.

## MCP
MCP manager, client, server registry, connection pool, protocol, tool discovery/adapters, resource/prompt adapters, authentication, permissions and health. MCP is optional. Inspect/register servers before exposing tools and apply per-server permissions.

## Connection lifecycle
`UNCONFIGURED → CONFIGURED → AUTHENTICATING → CONNECTED → DEGRADED / DISCONNECTED`. Store metadata and health, not plaintext secrets. Provide diagnostics and explicit disconnect/revoke.
