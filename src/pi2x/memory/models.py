"""Data models for the persistent memory engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

MEMORY_CATEGORIES = (
    "identity", "episodic", "semantic", "procedural",
    "failure", "evolution", "workflow", "note",
)
MEMORY_STATUSES = (
    "active", "verified", "unverified", "assumption",
    "historical", "outdated", "archived",
)
WORK_OUTCOMES = (
    "VERIFIED", "PARTIALLY_VERIFIED", "FAILED", "INTERRUPTED", "NOT_VERIFIED",
)


@dataclass(slots=True)
class MemoryRecord:
    id: str
    content: str
    category: str = "note"
    status: str = "active"
    importance: int = 3
    tags: list[str] = field(default_factory=list)
    source: str = "agent"
    agent_id: str | None = None
    project: str | None = None
    version: int = 1
    superseded_by: str | None = None
    visibility: str = "private"
    published_from_task: str = ""
    published_at: float | None = None
    created_at: float = 0.0
    updated_at: float = 0.0


@dataclass(slots=True)
class WorkHistoryRecord:
    id: str
    session_id: str
    task_id: str
    agent_id: str
    objective: str
    outcome: str = "NOT_VERIFIED"
    requirement_ids: list[str] = field(default_factory=list)
    overall_status: str = ""
    tool_usage: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    errors: str = ""
    lessons: str = ""
    files_changed: list[str] = field(default_factory=list)
    duration_s: float = 0.0
    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    created_at: float = 0.0


@dataclass(slots=True)
class KnowledgeEdge:
    id: str
    subject_id: str
    predicate: str
    object_id: str
    confidence: float = 1.0
    provenance: str = ""
    created_at: float = 0.0
