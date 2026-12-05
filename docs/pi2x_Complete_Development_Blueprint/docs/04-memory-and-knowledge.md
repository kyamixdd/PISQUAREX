# 4. Persistent Memory and Shared Knowledge

Every permanent and dynamic agent has its own persistent memory namespace and professional work history, tied to its permanent Agent ID. Principle coordinates but does not replace personal memories.

## Six categories
1. **Identity:** role, expertise, capabilities, instructions, permissions and config versions.
2. **Episodic:** previous tasks, decisions, tool usage, actions and outcomes.
3. **Semantic:** stable technical knowledge, concepts, verified facts and project information.
4. **Procedural:** successful workflows, debugging techniques and implementation patterns.
5. **Failure:** unsuccessful approaches, error patterns, causes and lessons.
6. **Evolution:** capability changes, evaluations, benchmarks and improvements.

## Work-history record
Every meaningful completed, failed or interrupted task records:
- Unique record ID; agent, task, project and session IDs.
- Objective and assigned responsibility.
- Initial findings, actions and tools used.
- Relevant files and decisions.
- Successful/failed approaches and errors.
- Changes implemented and tests performed.
- Verification evidence and final outcome.
- Duration and model/token usage where available.
- Lessons learned.

Possible outcomes: `VERIFIED`, `PARTIALLY_VERIFIED`, `FAILED`, `INTERRUPTED`, `NOT_VERIFIED`.

## Shared knowledge
Personal memory is private by default. Agents can publish relevant verified lessons to a shared network. Preserve source agent/task/project, evidence, provenance, creation and verification dates, scope, confidence and review/expiry status. Do not publish every raw log or treat unverified assertions as facts.

## Retrieval
Before work, identify project/task context; retrieve relevant personal and permitted shared memory; check source, timestamp and verification; validate stale claims against actual repository state; include only relevant context; record outcomes. Never load all memories into every model prompt.

## Storage
Start with SQLite as source of truth, full-text indexing (e.g. FTS5), optional local vector index, relational links, JSON/Markdown export, versioned backups and integrity checks. Add graph storage only when demonstrated relationship-query needs justify it.

## Parameters vs memory
Model parameters are learned weights. Memory records, embeddings and knowledge-graph relationships are separate. Billions of records are not billions of model parameters. Local memory can reduce repeated context and calls, but does not replace model reasoning or change model weights. Measure retrieval quality, latency, storage and token savings.

## Governance
Memory must be persistent, searchable, versioned, traceable, deduplicated, relevance-ranked, correctable, invalidatable, recoverable and permission-controlled. Avoid credentials, private keys and unnecessary sensitive information. Protect trusted instructions from untrusted repository/tool content.

## Acceptance
All permanent and dynamic agents have separate namespaces; work survives restarts; relevant memories are retrieved; shared knowledge has provenance; archived agents retain memory; reactivated agents recover experience; retrieval, backups, corruption recovery and token savings are tested.
