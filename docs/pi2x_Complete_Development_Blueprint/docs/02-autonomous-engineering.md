# 2. Autonomous Engineering and Orchestration

## Main loop
UNDERSTAND → ANALYZE → PLAN → DELEGATE → EXECUTE → TEST → DEBUG → REPAIR → REVIEW → VERIFY → CONTINUE OR COMPLETE.

1. Receive objective and clarify essential ambiguity.
2. Inspect repository, branch, working tree, project instructions and tests.
3. Map relevant components and dependencies.
4. Decompose the objective into tasks, dependencies, risks and acceptance criteria.
5. Select agents using expertise, availability, permissions, experience and resource budget.
6. Delegate bounded tasks with ownership and expected outputs.
7. Execute in isolated or coordinated workspaces.
8. Run relevant tests and static checks.
9. Diagnose failures and repair root causes.
10. Review changes and independently verify acceptance criteria.
11. Record work history and lessons.
12. Continue if safe work remains; otherwise report completion, blocker or approval requirement.

## Principle
Principle is the central orchestrator, not a universal worker. It interprets objectives, inspects context, builds plans/task graphs, assigns work, tracks dependencies, manages retries/budgets, coordinates integration and requests review and verification. Agent claims are not proof of completion.

## Task contract
Each task has a unique ID, project/session IDs, description, acceptance criteria, priority, risk, dependencies, assigned agent, workspace/file ownership, tools/permissions, time/resource budget, status, checkpoints, test evidence and outcome.

## Delegation contract
Specify objective, scope, repository/branch, files in/out of scope, output format, acceptance criteria, tools, permissions, risks, tests and reporting requirements.

## Concurrency
Start with a modest configurable limit such as 3–5 active workers, then benchmark target hardware. Fifty permanent identities do not imply fifty concurrent model sessions. Use file ownership/path locks, separate Git worktrees where appropriate, dependency-aware scheduling, integration checkpoints and resource-aware limits. Never permit uncoordinated concurrent edits to the same files.

## Continuous execution and stop conditions
Continue ordinary authorized reversible work without repeated unnecessary approval. Pause for missing authority, destructive or irreversible actions, unapproved deployment/publication, credentials/payment/financial actions, security policy changes, conflicting requirements, resource exhaustion, repeated failures without a new diagnostic path or genuine user-dependent blockers. Enforce retries, timeouts, budgets and circuit breakers.

## Completion
Check acceptance criteria, run relevant tests, review changes, independently verify, report limitations and skipped checks, attach evidence and mark unsupported claims `NOT_VERIFIED`.
