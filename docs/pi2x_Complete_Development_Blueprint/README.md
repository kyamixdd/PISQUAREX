# PI²: X — Complete Development Blueprint

**Status:** Proposed target architecture and development plan; not implementation evidence.

This package consolidates the PI²: X project concept discussed in the planning conversation: an autonomous, local-first, provider-independent CLI coding agent with a Textual TUI command center, specialist workforce, dynamic agent lifecycle, persistent individual memory, shared verified knowledge, controlled self-evolution, engineering tools, testing, integrations and release criteria.

## Contents
- `docs/01-product-concept.md` — mission, product principles and scope
- `docs/02-autonomous-engineering.md` — Principle, planning, delegation and execution loop
- `docs/03-agent-workforce.md` — all 50 permanent agents and dynamic lifecycle
- `docs/04-memory-and-knowledge.md` — six memory categories, work history and shared knowledge
- `docs/05-evolution-core.md` — measured self-improvement
- `docs/06-models-and-providers.md` — local/cloud provider independence
- `docs/07-tools-integrations-mcp.md` — tools, connections, browser, desktop and MCP
- `docs/08-repository-architecture.md` — repository tree and source modules
- `docs/09-configuration.md` — configuration structure and examples
- `docs/10-tui-and-cli.md` — CLI and Textual TUI
- `docs/11-security-and-permissions.md` — permissions and safety boundaries
- `docs/12-testing-reliability-release.md` — QA, recovery and release
- `docs/13-development-roadmap.md` — staged implementation plan
- `docs/14-acceptance-criteria.md` — definition of done
- `docs/15-architecture-decisions.md` — decisions and open engineering questions
- `diagrams/` — Mermaid diagrams
- `schemas/` — illustrative record and configuration examples

## Core principles
1. Principle coordinates; specialist agents execute.
2. Every agent has a persistent identity, personal memory namespace and work history.
3. Agents share verified knowledge with provenance.
4. Evolution is benchmarked, isolated, versioned, reviewed and reversible.
5. CLI remains the command center; Textual TUI is its operational interface.
6. Local models are first-class; providers are interchangeable.
7. Execution is evidence-backed, permission-controlled and resource-aware.
8. Unverified work is marked `NOT_VERIFIED`.
9. No uncontrolled concurrent edits, destructive operations or unbounded loops.
10. Real-money and irreversible external actions are not autonomous defaults.

**Before implementation:** inspect the actual repository, branch, open changes, tests, packaging and existing TUI. Preserve working architecture and prompts. This blueprint describes a target, not the current repository state.
