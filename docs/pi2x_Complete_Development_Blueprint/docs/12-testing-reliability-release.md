# 12. Testing, Monitoring, Reliability and Release

## Test categories
Unit, integration, system, agent behavior, memory persistence/retrieval, provider adapters, tool permissions/execution, TUI, browser E2E, optional desktop E2E, regression, performance/resource, security, packaging and installation.

## Evidence standard
Distinguish `IMPLEMENTED`, `PASS`, `FAIL`, `NOT_TESTED`, `NOT_VERIFIED`, `NOT_SUPPORTED` and `BLOCKED`. Record command/test ID, environment, timestamp, output and evidence. A green suite does not prove every product requirement.

## Monitoring
Application health; agent activity/failures; task progress; provider health; CPU/RAM/VRAM/disk where available; tool/connection health; queue/retry rates; database integrity; test outcomes; token/cost usage.

## Recovery
Handle application restart, provider outage, interrupted tasks, agent failure, invalid config, memory corruption, network loss and tool errors. Use durable checkpoints and resume from verified state rather than blindly repeating actions.

## Release
Clean install; upgrade/migration tests; documented uninstall; supported-OS verification; CLI smoke tests; TUI startup/navigation; local provider test; memory persistence/recovery; agent registry/lifecycle; security review; documentation, known limitations and release notes.
