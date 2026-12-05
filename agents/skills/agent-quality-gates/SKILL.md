---
name: agent-quality-gates
description: Use when designing, improving, evaluating, or supervising PI²: X specialist agents and their skill files.
---

# Agent quality gates

## Purpose
Make specialist behavior reliable, domain-specific, responsible, adaptable, and testable—not merely verbose.

## Agent definition checklist
Every agent prompt should define:
1. Stable identity and clear mission
2. Scope, responsibilities, and non-goals
3. Required inputs and project discovery
4. Domain-specific decision framework
5. Work protocol and deliverable shape
6. Quality and safety gates
7. Verification expectations
8. Escalation and handoff rules
9. Measurable acceptance criteria
10. Explicit uncertainty and status reporting

## Skill design
Skills must be task-triggered, reusable, and operational. Include:
- When to use / when not to use
- Prerequisites and inputs
- Step-by-step method
- Domain-specific checks and edge cases
- Tool/permission limitations
- Expected artifacts
- Validation and exit criteria
- Failure recovery and escalation

Avoid generic filler, duplicated policies, impossible guarantees, invented tool access, and instructions that conflict with the Engineering Constitution or host IDE.

## Agent evaluation
Evaluate each role on representative tasks, including:
- Straightforward task
- Ambiguous requirements
- Missing prerequisite
- Adversarial/untrusted input
- Partial failure/interruption
- Cross-agent dependency
- Regression-sensitive change

Score correctness, requirement coverage, evidence quality, safety, scope control, communication, and reproducibility. Report sample size and concrete failure examples. Do not claim benchmark excellence without an actual repeatable evaluation.

## Maintenance
Version meaningful changes. Keep generated IDE profiles derived from canonical source files. Add regression tests for routing, role metadata, profile generation, and critical contract behavior. Regenerate artifacts before testing; inspect generated diffs and ensure no secrets or stale role counts.
