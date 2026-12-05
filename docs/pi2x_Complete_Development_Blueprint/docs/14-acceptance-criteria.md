# 14. Definition of Done

PI²: X is not production-ready merely because it can answer questions or generate code.

| Area | Completion requirement |
|---|---|
| Core | Reliable startup, shutdown and recovery |
| CLI | Primary commands work and are documented |
| TUI | Functional terminal control center |
| Workforce | 50 permanent identities registered and evaluable |
| Dynamic agents | Create, reuse, archive and reactivate |
| Agent memory | Separate persistent namespaces |
| Work history | Traceable records with evidence |
| Shared knowledge | Verified exchange with provenance |
| Models | Provider abstraction and reliable local provider |
| Orchestration | Reliable multi-agent execution |
| Tools | Safe filesystem, terminal, Git and test operations |
| Testing | Repeatable automated validation |
| Browser/desktop | Actual interaction where configured/supported |
| Evolution | Measured and reversible improvements |
| MCP | Optional permission-controlled integrations |
| Security | No uncontrolled access or permission escalation |
| Recovery | Restart, checkpoint and restore validation |
| Packaging | Clean install and upgrade validation |
| Documentation | User and developer documentation |

## Agent criteria
Stable IDs/roles; individual persistent memory; dynamic namespaces; Agent Creator searches existing/archived agents; archival/reactivation preserves identity and experience; central permission enforcement; traceable work records; performance claims supported by evidence.

## Memory criteria
Persistence across restart; relevant bounded retrieval; stale record validation; provenance; backup/restore and integrity; sensitive-data controls; measured retrieval quality and token savings.

## Evolution criteria
Baselines; isolated experiments; regression/safety tests; versioned changes; independent review; tested rollback; no silent production policy changes.

## Release statuses
`PASS`, `FAIL`, `PARTIAL`, `NOT_VERIFIED`, `NOT_SUPPORTED`, `BLOCKED`. A file/class/prompt/screen existing does not prove the requirement is complete.
