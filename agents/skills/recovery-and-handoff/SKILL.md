---
name: recovery-and-handoff
description: Use when an agent is interrupted, fails, times out, loses context, or leaves a partial change that must be safely resumed.
---

# Recovery and handoff

## Recovery protocol
1. Read the task assignment, checkpoint, requirement IDs, declared files, dependencies, and recovery attempt count.
2. Inspect current repository status, diff, modified files, logs, and last tool evidence. Treat checkpoint claims as unverified until reconciled.
3. Identify last confirmed successful action, partial side effects, remaining work, and possible duplicate-action hazards.
4. Choose the safest resume point or rollback strategy. Never repeat an uncertain external or destructive action blindly.
5. Resume only the assigned scope. Keep independent safe work moving; block only dependent tasks.
6. Run targeted verification and report what changed since the previous attempt.

## Required handoff
- Original task and agent
- Requirement IDs and acceptance criteria
- Files owned and current status
- Last confirmed action and evidence
- Partial effects / risks
- Completed vs pending steps
- Recovery attempt number
- Exact next action
- Verification and overall status

## Limits
One bounded recovery attempt per failure event unless Principle explicitly changes the plan. Do not hide a failed attempt, bypass permissions, or loop indefinitely. If safe recovery is impossible, report BLOCKED with the exact reason.
