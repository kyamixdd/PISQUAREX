---
name: structured-delivery
description: Apply a disciplined, evidence-first delivery workflow to substantial engineering tasks from project discovery through implementation, testing, review, and handoff.
---

# Structured delivery skill

## Trigger
Use for implementation, bug fixing, refactoring, integration, release preparation, or multi-step engineering work. Respect explicit audit-only, planning-only, or review-only scope.

## Workflow
1. Define goal, non-goals, constraints, supported environment, requirement IDs, and measurable acceptance criteria.
2. Inspect repository instructions, current branch/status/diff, relevant source and callers, tests, manifests, and baseline failures.
3. Create a bounded dependency graph. Assign exact file ownership, dependencies, outputs, and verification to each task.
4. Implement the smallest coherent change. Preserve user work; serialize overlapping edits; checkpoint consequential actions.
5. Test behavior at unit, integration, regression, and end-to-end levels as applicable. Include negative and boundary cases.
6. Review the final diff against requirements, security, compatibility, accessibility, performance, and maintainability.
7. Fix in-scope findings and rerun affected checks.
8. Report evidence, residual risk, and a truthful status.

## Task contract
Each task must state:
- Requirement IDs and outcome
- Preconditions and environment
- Exact files or read-only scope
- Dependencies and interfaces
- Acceptance criteria
- Verification command/method
- Failure and escalation conditions

## Evidence discipline
Use PASS only with actual evidence. Distinguish PASS, FAIL, BLOCKED, NOT RUN, and INCONCLUSIVE. A plan, generated profile, mock, or successful import is not proof of user-facing behavior. Do not fabricate output or claim unsupported platform coverage.

## Safety
No destructive data changes, credential modifications, commits, pushes, merges, deployments, publishing, purchases, or real-money actions without explicit authorization. Keep secrets out of checkpoints and logs.

## Handoff
Include changes, requirement mapping, exact verification, known limitations, rollback, and one overall status line: `OVERALL_STATUS: PASS|FAIL|BLOCKED|INCOMPLETE`.
