# Engineering Quality Scorecard

A release verifier should assess each category using reproducible evidence, not agent confidence.

| Category | Evidence expected |
|---|---|
| Requirement fidelity | Every requirement mapped to implementation, tests, documentation, and acceptance results |
| Correctness | Focused, regression, boundary, and negative tests |
| Integration | API/schema compatibility and cross-module tests |
| Security and privacy | Threat review, authorization checks, secret handling, dependency findings |
| TUI usability | Terminal sizing, keyboard navigation, focus behavior, readable overflow, graceful exit |
| Accessibility | Contrast, keyboard-only operation, screen-reader/terminal compatibility where applicable |
| Reliability | Timeouts, retries, recovery, persistence, graceful failure |
| Performance | Baseline and measured comparison when performance is in scope |
| Maintainability | Diff scope, conventions, types, readable design, no avoidable duplication |
| Delivery | Clean install, reproducible build, documented setup, rollback notes |
| Desktop testing | Consent gates, dedicated test environment, screenshots, asserted user-visible outcomes |

## TUI-specific acceptance

- Launches from `pi2x`, `pi2x tui`, and the `pi2x-tui` entry point.
- Main menu is usable at the documented minimum terminal size and on narrower terminals.
- Keyboard navigation and task submission work without a mouse.
- Agent directory, search, filter, and category views handle empty and large results.
- Provider errors are shown without crashing the interface.
- The TUI does not bypass workspace, command, or desktop consent gates.

## Finding severity

- **Critical:** exploitable security issue, data loss, financial harm, or core system unusable.
- **High:** major requirement failure, severe regression, broken critical workflow, or unsafe authorization.
- **Medium:** important edge-case failure, accessibility gap, significant usability issue.
- **Low:** minor polish, non-blocking documentation, or maintainability issue.

READY requires no open critical/high findings and objective evidence for every critical acceptance criterion. Otherwise report PARTIAL, NOT READY, or BLOCKED with explicit reasons.

Do not claim a TUI, CLI, desktop, or MCP capability is verified solely because its source file exists. Record actual command output, environment, test result, and limitations.
