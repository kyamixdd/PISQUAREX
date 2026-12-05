# 1. Product Concept and Mission

## Product identity
PI²: X is a local-first, provider-independent autonomous CLI coding agent and engineering platform. It should operate as a capable software engineering team inside the user's terminal, with a Textual TUI as its command center. It is more than a chat interface or code generator: it should carry engineering objectives through repository understanding, planning, implementation, testing, debugging, review, verification and documented completion.

## Mission
Given an objective and an authorized workspace, PI²: X should:
- Understand repositories, languages, frameworks, dependencies, architecture and conventions.
- Convert objectives into dependency-aware plans and acceptance criteria.
- Select and delegate work to specialist agents.
- Read and modify authorized files.
- Run approved commands, builds and tests.
- Diagnose failures, repair root causes and verify outcomes.
- Preserve session state and experience across restarts.
- Learn from successes and failures through measured evaluation.
- Continue within configured resource, time, permission and safety limits.

## Product form
- Primary interface: CLI.
- Operational interface: Textual TUI launched from CLI.
- Runtime: modular Python application.
- Storage: local persistent data, initially SQLite-backed.
- Inference: local and cloud providers behind a common abstraction.
- Extensions: tools, integrations and optional MCP servers.
- Automation: browser and optional consent-gated desktop automation.

## Goals
**Engineering autonomy:** complete multi-step work with minimal repeated user intervention, stopping for genuine blockers or approval requirements.

**Specialization:** 50 permanent agent identities plus dynamic specialists when genuine capability gaps exist. This does not mean 50 models must run concurrently.

**Persistent intelligence:** every agent has identity, memory, work history, skills and performance history.

**Controlled evolution:** improve through benchmarks, isolated experiments, review and rollback.

**Provider independence:** local inference is first-class; cloud services are optional.

**Real application testing:** where configured and authorized, test web and installed applications through browser/desktop automation.

## Boundaries and non-goals
- No web UI replacing the terminal-first workflow.
- Memory records and embeddings are not model parameters and do not create new model weights.
- Memory retrieval may reduce repeated context and model calls, but does not replace reasoning.
- MCP is optional.
- Desktop automation is optional, platform-specific and consent-gated.
- Self-evolution is not unrestricted self-modification.
- No agent may override global policy or silently grant itself permissions.
- Real-money transactions and irreversible external actions are not autonomous defaults.

## Operating principles
Evidence over assertion; bounded autonomy; recoverability; separation of source definitions, user configuration and runtime data; preservation of existing working code and prompts.
