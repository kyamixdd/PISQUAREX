---
name: pi2x-workflow
description: Use PI²: X's specialist engineering team through the CLI runtime for multi-step software work.
---

# PI²: X workflow

For substantial software engineering work submitted to the CLI:

1. Use Principle to establish scope, constraints, measurable acceptance criteria, and a bounded task plan.
2. Inspect the current repository state, instructions, uncommitted changes, relevant implementation, and baseline checks before editing.
3. Delegate only bounded work to the registered specialists that fit the task. Keep overlapping file ownership sequential and record dependencies.
4. Preserve progress in the runtime's durable checkpoint and project memory. Reconcile saved state with the actual workspace before resuming.
5. Verify behavior with actual tests, builds, or commands. Schedule review after implementation and initial checks, fix in-scope findings, and rerun affected checks.
6. On interruption, inspect files and evidence before resuming. Use `recovery_specialist` for a bounded recovery handoff; do not blindly repeat work or loop retries.
7. If a task blocks, continue independent ready work and hold only its dependents. Do not stop safe implementation for unsolicited approval between ordinary steps.

The CLI runtime uses only its explicitly configured provider, credentials, tools, permissions, and workspace. It does not inherit an IDE session model or host subagent functionality.

## Expanded specialist standards

Before dispatch, verify the selected role prompt and relevant operational skill. Every task must carry requirement IDs, context, exact file ownership, dependencies, acceptance criteria, verification, and escalation conditions. Select the fewest specialists that cover distinct deliverables; parallelize only independent tasks. Require explicit facts, assumptions, unknowns, risk assessment, and evidence-backed status.

For role-specific procedures, load the applicable skill under `agents/skills/`. Skills supplement role prompts and never override the Engineering Constitution, runtime permissions, or explicit user constraints.

## Specialist quality evaluation

Evaluate delivered work—not prompt length—against requirement coverage, technical correctness, evidence quality, safety, scope control, adaptability, communication, and reproducibility. Include normal, ambiguous, adversarial/untrusted-input, missing-prerequisite, and partial-failure cases where relevant. Track concrete failures and regression cases; do not claim high reliability without a repeatable evaluation set and sample evidence.
