# 15. Architecture Decisions and Open Questions

## Decisions
1. **CLI-first, Textual command center:** preserves terminal workflow; no separate web UI as primary product.
2. **Data-driven identities:** 50 agent definitions use a shared runtime.
3. **Stable dynamic IDs:** archive preserves identity/memory; reactivation versions changed config.
4. **Memory is not model weights:** records and embeddings support retrieval, not training new parameters.
5. **SQLite-first:** add vector/graph infrastructure only when measured needs justify it.
6. **Provider adapters:** normalized interfaces; local inference first-class.
7. **Event bus plus authoritative state:** events communicate; durable stores own critical state.
8. **Bounded autonomy:** configured budgets, retries, timeouts, concurrency and approvals.
9. **Isolated evolution:** test, review, version and rollback.
10. **Evidence-backed completion:** implementation, testing and verification are separate.

## Open decisions before implementation
Determine from actual repository and target hardware:
- Python version and supported operating systems.
- CLI framework and Textual version.
- Configuration/schema library.
- Database migration strategy.
- Vector index and embedding model.
- Task queue and event-bus implementation.
- Process isolation strategy per OS.
- Browser and desktop automation support matrix.
- Provider API support and adapter maintenance.
- Packaging/update mechanism.
- Backup encryption and retention.
- Initial concurrency/resource defaults.

Choose dependencies based on maintenance, licensing, platform support, offline capability, footprint and testability—not fashion.
