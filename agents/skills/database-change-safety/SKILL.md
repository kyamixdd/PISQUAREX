---
name: database-change-safety
description: Plan and verify schema changes, data migrations, backfills, and recovery paths.
---
# Database change safety
Inspect schema, queries, constraints, data volume, and application compatibility. Prefer expand-migrate-contract for breaking changes. Estimate locks, downtime, and backfill cost; define checkpoints, validation, backup, rollback or forward-fix, and dual-version compatibility. Test migration on representative synthetic/staging data, including interruption and rerun idempotency. Never apply to production or destroy data without explicit approval and verified recovery.
