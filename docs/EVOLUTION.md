# Evolution Core

PI²: X's Evolution Core is the set of subsystems that let the runtime learn from its own work, measure itself, and improve only through reviewed, reversible changes. It does not modify itself automatically: every promotion requires benchmark evidence and explicit human consent.

## The seven engines

1. **Persistent Local Memory Engine** (`src/pi2x/memory/`): SQLite storage (WAL, FTS5) at `.pi2x/memory.db`. Unique IDs, content-hash deduplication, category/status metadata (verified / unverified / assumption / historical / outdated / archived), versioned supersession chains, relational knowledge edges, integrity checks and backup. The legacy JSONL journal is migrated automatically and kept as a read-only backup. Retrieval uses bounded FTS5 lexical search by default and blends it with persisted vectors when a loopback Ollama embedding model is configured. Existing records can be batch reindexed. Explicitly published verified memories can be shared across projects through `PI2X_GLOBAL_MEMORY_PATH`; private notes remain project-local. The full database is never loaded into a model context.
2. **Experience and Knowledge Engine** (`src/pi2x/evolution/experience.py`): every workflow records objectives, plans, per-task tool usage, evidence, errors, duration, and model usage into `work_history`. Agent-reported PASS maps to `NOT_VERIFIED`; only command-backed evidence upgrades to `PARTIALLY_VERIFIED`. Failures are stored as `failure`-category lessons.
3. **Performance Evaluation Engine** (`src/pi2x/evolution/evaluation.py`): `pi2x evolution benchmark [name]` executes the versioned deterministic `selftest:v1` suite: store integrity, checkpoint roundtrip, no-match retrieval, known-note retrieval, proposal lifecycle, agent metrics, model-call ledger, and work-history persistence. It runs without a provider. Each run stores per-case scores and a unique run ID. `pi2x evolution baseline [--run-id ID]` pins a fully passing run; incomplete runs cannot become baselines. Later runs report their delta; a negative delta marks a regression that blocks promotion. This suite verifies core subsystem health, while provider-backed reasoning, coding, debugging, testing, memory quality and autonomy remain in `evals/` and require explicit provider/evidence runs.
4. **Self-Improvement Engine** (`src/pi2x/evolution/proposals.py`): improvement proposals move through `draft → experimenting → evaluated → review → promoted | rejected`, with every transition validated. Experimenting requires a measurable objective, a baseline reference, and a rollback snapshot. Promotion requires `PI2X_EVOLUTION_CONSENT=I_APPROVE_PROMOTION` in the environment — the human approval gate.
5. **Agent Evolution System** (`src/pi2x/evolution/metrics.py`): per-agent pass rates, recovery usage, tool errors, durations, and token totals are aggregated per day. `pi2x agents stats` shows them; the planner can consult them to prefer reliable specialists. New roles (`memory_engineer`, `evolution_engineer`, `agent_creator`, `model_specialist`) support evolution work.
6. **Research and Experimentation System** (`src/pi2x/evolution/experiments.py`): experiments run in sandbox directories under `.pi2x/experiments/<proposal>/`. Writes are contained to the sandbox by path checks; cleanup is recorded. Sandbox code never executes in the live runtime.
7. **Model Routing and Optimization System** (`src/pi2x/providers/routing.py`): `RoutingProvider` dispatches calls by purpose (plan/task/recovery) to a lightweight delegate (`PI2X_CHAT_LIGHT_*`) or the default. Routing rules are env-configured JSON. Without configuration it is a transparent pass-through. Every model call is recorded with latency, tokens, and an estimated/actual flag in the `model_calls` ledger; `pi2x evolution status` summarizes usage.

## Safety rules

- No untested self-modification: changes deploy only through the promotion gate.
- Promotion requires human consent and a non-negative benchmark delta.
- Rollback is always available: `pi2x evolution rollback <version_id>` restores a snapshot (and snapshots the current state first, so rollback is itself reversible).
- Experiments never touch the user's workspace.
- Memory stores no credentials; secrets are redacted at write time.

## Commands

```bash
pi2x memory search <query> [--category --status --limit]
pi2x memory show <id>
pi2x memory stats
pi2x memory migrate
pi2x memory reindex [--limit N]  # requires local Ollama embeddings
pi2x memory publish <id> --agent <agent_id> [--task <task_id>]
pi2x memory unpublish <id> --agent <agent_id>
pi2x agents stats
pi2x evolution create <title> <target> <objective> [--baseline-ref <ref>] [--rollback-ref <version-id>]
pi2x evolution experiment <proposal-id> [--benchmark-json <json>] [--cleanup]
pi2x evolution benchmark [selftest]
pi2x evolution baseline [--run-id ID]  # only fully passing runs
pi2x evolution status
pi2x evolution proposals [--state]
pi2x evolution show <id>
pi2x evolution review <id>
pi2x evolution promote <id>   # requires PI2X_EVOLUTION_CONSENT
pi2x evolution reject <id>
pi2x evolution rollback <version_id>
```
