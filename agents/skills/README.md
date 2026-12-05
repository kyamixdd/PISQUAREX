# PI²: X operational skills

These reusable playbooks supplement the canonical role prompts in `agents/*.md`. Principle selects a skill when its trigger matches the task; specialists must follow the Engineering Constitution and CLI runtime permissions first.

## Core workflow
- [PI²: X workflow](pi2x-workflow/SKILL.md) — multi-agent task lifecycle through the CLI
- [Structured delivery](structured-delivery/SKILL.md) — requirements, bounded implementation, verification, handoff
- [Agent quality gates](agent-quality-gates/SKILL.md) — prompt structure, skill design, and repeatable agent evaluation
- [Recovery and handoff](recovery-and-handoff/SKILL.md) — interruption, partial work, safe resume

## Domain playbooks
- [Platform release validation](platform-release-validation/SKILL.md) — desktop, Windows, macOS, iOS, Android packaging and validation
- [Financial systems safety](financial-systems-safety/SKILL.md) — money precision, reconciliation, simulation-first and no unauthorized execution
- [API contract engineering](api-contract-engineering/SKILL.md) — schemas, auth, idempotency, provider boundaries
- [Security threat model](security-threat-model/SKILL.md) — assets, trust boundaries, abuse cases, safe verification
- [Database change safety](database-change-safety/SKILL.md) — migrations, backfills, rollback and recovery
- [Incident response](incident-response/SKILL.md) — triage, containment, restoration, corrective action
- [Model evaluation](model-evaluation/SKILL.md) — representative tasks, adversarial cases, repeatable metrics
- [Open-source release readiness](opensource-release-readiness/SKILL.md) — clean install, licensing, governance, release gates
- [Accessible interface verification](accessible-interface-verification/SKILL.md) — semantics, keyboard, focus, responsive and assistive technology
- [Dependency risk review](dependency-risk-review/SKILL.md) — provenance, advisories, licenses, lockfiles
- [Research evidence](research-evidence/SKILL.md) — source quality, freshness, corroboration, uncertainty

## Maintenance contract
Keep the canonical role prompts and operational skills in `agents/`. The CLI registry loads them directly; there are no generated IDE copies to synchronize. Run the CLI regression suite and agent evaluations after role or runtime changes.
