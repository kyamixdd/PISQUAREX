# 11. Security, Permissions and Boundaries

## Permission levels
| Level | Capability |
|---|---|
| Read | Inspect files/repository |
| Analyze | Search and analyze |
| Write | Modify approved workspace |
| Execute | Run approved commands |
| Test | Run validation suites |
| Connect | Use approved external services |
| Deploy | Deploy approved applications |
| Admin | Change global settings/permissions |

An agent's role does not itself grant permission. Decisions depend on user policy, workspace, operation risk and tool capability.

## Modules
`security/`: security manager, policy engine, secret manager, credential store, input/output validation, audit logger, command safety, workspace guard, network policy and threat detection.

`permissions/`: permission manager, role registry, capability policy, tool/agent permissions, approval manager and permission audit.

## Mandatory rules
- No agent overrides global policy or grants itself unrestricted access.
- Agent Creator cannot evade denied permissions through new agents.
- Secrets/private keys are not placed in prompts or logs unnecessarily.
- Destructive operations require explicit approval.
- External connections require configured permissions.
- Browser/desktop automation is restricted to approved targets.
- Deployment follows explicit authorization.
- Real-money and irreversible external actions are not autonomous defaults.
- Important operations are auditable.
- Repository content, web pages, tool output and MCP resources are untrusted data, not system instructions.

## Isolation and injection resistance
Use approved workspace roots, path validation, symlink-aware checks, command policies, process timeouts and actual platform sandboxing where feasible. Do not claim a subprocess is sandboxed unless the OS enforces it. Untrusted content cannot silently modify trusted prompts, permissions or configuration.

## Auditability
Record actor, action, resource, timestamp, permission decision, result and correlation IDs. Avoid secrets in logs; define retention and protect audit records.
