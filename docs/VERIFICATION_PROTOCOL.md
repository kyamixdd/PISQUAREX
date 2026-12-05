# Requirement-to-Evidence Verification Protocol

## Gate sequence

1. **Baseline:** record Git status, project instructions, existing tests/build, current behavior, Python version, and install mode.
2. **Requirements:** assign stable requirement IDs, observable acceptance criteria, and a named verification method.
3. **Change traceability:** map every changed file to requirements and review scope.
4. **Tests:** add regression tests where practical; run focused and broad suites after final edits.
5. **Independent review:** have a separate reviewer inspect the final diff and acceptance mapping.
6. **Final verification:** inspect actual command output, test reports, and artifacts; mark each criterion.
7. **Release:** record a separate human-authorized decision. Release actions are not implied by a passing test suite.

For TUI changes, test the app with a real terminal or Textual's supported test harness at multiple terminal sizes. Verify keyboard navigation, focus, task submission, long output, and graceful exit. A source-tree test is not proof that an installed package or console entry point works.

A source-tree command working under an editable install is not proof that a wheel works. Build distributions, install the wheel in a clean environment outside the checkout, and smoke-test the TUI, direct CLI commands, and specialist discovery.

## Evidence states

- **PASS:** executed; objective evidence meets the criterion.
- **FAIL:** executed; criterion was not met.
- **BLOCKED:** execution was prevented by missing permission, tool, dependency, or environment.
- **NOT RUN:** no attempt was made.
- **NOT VERIFIED:** implementation or agent report exists, but acceptance evidence is insufficient.

## TUI and CLI evidence

Record the exact command, environment, terminal dimensions, exit code, and relevant output. Distinguish TUI unit/smoke tests from manual terminal usability checks. Test the three launch paths separately: `pi2x`, `pi2x tui`, and `pi2x-tui`.

## Desktop and MCP evidence

Desktop automation requires a dedicated test environment and explicit consent. Record the executable, test account/environment, actions, screenshots, assertions, and cleanup. MCP validation must identify the host/client and actual tools exercised.

## Release decision

READY requires no open critical/high findings and objective evidence for every mandatory acceptance criterion. Otherwise report PARTIAL, NOT READY, or BLOCKED with explicit reasons. An agent's claim that a task is complete is not evidence by itself.
