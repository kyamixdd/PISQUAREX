---
name: api-contract-engineering
description: Design, integrate, and validate stable APIs and external provider boundaries.
---
# API contract engineering
Document operation semantics, request/response schemas, validation, auth scopes, pagination, rate limits, idempotency, versioning, timeout/retry behavior, and error taxonomy. Validate external payloads at runtime and treat provider responses as untrusted. Add contract tests for success, malformed data, auth failures, rate limits, timeouts, duplicate requests, and schema drift. Keep vendor-specific logic behind adapters. Never invent undocumented endpoints or leak tokens in logs.
