# PI²: X CLI task routing

For each task submitted through the PI²: X CLI:

- Treat Principle as the task owner. Principle scopes, plans, delegates, integrates, verifies, and reports.
- Select only specialists whose responsibilities match concrete acceptance criteria. The complete role prompts live in the canonical `agents/` directory and are loaded by the runtime.
- For implementation requests, inspect the project and current changes, define observable acceptance criteria, implement the requested outcome, run relevant checks, review the completed change, fix in-scope findings, and verify again.
- Delegate bounded work with stable requirement IDs, exact owned paths, dependencies, deliverables, acceptance criteria, and verification methods.
- Do not start dependent tasks until prerequisites are complete. Route interrupted or failed work through a bounded recovery handoff; do not loop retries.
- Use the provider, tools, permissions, and workspace explicitly configured for the CLI. Never assume an IDE's model or credentials are available.
- Report actual test/build output and distinguish verified results, assumptions, and blocked or untested work.

The CLI is the only first-party user interface. MCP is an optional protocol adapter to the same runtime.
