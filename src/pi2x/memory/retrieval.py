"""Retrieval interface for the memory engine.

FTS5 lexical retrieval today; the Retriever protocol lets a vector/embedding
retriever be added later without re-architecting callers.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import math
import os
import re
import time
from collections.abc import Sequence
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .models import MemoryRecord

_LOGGER = logging.getLogger(__name__)
MAX_SEMANTIC_CANDIDATES = 5000
MAX_EMBEDDING_BATCH = 32


class EmbeddingProvider(Protocol):
    model_id: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class OllamaEmbeddingProvider:
    """Use a loopback Ollama embedding model without downloading model files."""

    def __init__(self, base_url: str, model: str, timeout: float = 10.0):
        parsed = urlsplit(base_url)
        hostname = (parsed.hostname or "").casefold()
        try:
            is_loopback = hostname == "localhost" or ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            is_loopback = hostname == "localhost"
        if parsed.scheme not in {"http", "https"} or not is_loopback or parsed.username or parsed.password:
            raise ValueError("Embedding endpoints must use loopback HTTP(S) without embedded credentials")
        if not model.strip():
            raise ValueError("PI2X_EMBEDDING_MODEL must not be empty")
        self.endpoint = f"{base_url.rstrip('/')}/api/embed"
        self.model = model.strip()
        self.model_id = f"ollama:{self.model}"
        self.timeout = max(0.1, min(float(timeout), 60.0))

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        payload = json.dumps({"model": self.model, "input": list(texts)}).encode("utf-8")
        request = Request(
            self.endpoint,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read(4 * 1024 * 1024 + 1)
        except HTTPError as exc:
            exc.close()
            raise RuntimeError(f"Local embedding endpoint returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError("Could not reach the configured local embedding endpoint") from exc
        if len(body) > 4 * 1024 * 1024:
            raise RuntimeError("Local embedding response exceeded 4 MiB")
        try:
            data = json.loads(body)
            vectors = data["embeddings"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise RuntimeError("Local embedding endpoint returned an invalid response") from exc
        return _validate_vectors(vectors, len(texts))


def configured_embedding_provider() -> EmbeddingProvider | None:
    model = os.getenv("PI2X_EMBEDDING_MODEL", "").strip()
    endpoint = os.getenv("PI2X_EMBEDDING_BASE_URL", "http://127.0.0.1:11434").strip()
    if not model:
        return None
    return OllamaEmbeddingProvider(endpoint, model)


def _validate_vectors(vectors, expected_count: int) -> list[list[float]]:
    if not isinstance(vectors, list) or len(vectors) != expected_count:
        raise RuntimeError("Embedding provider returned an unexpected vector count")
    output = []
    dimension = None
    for vector in vectors:
        if not isinstance(vector, list) or not vector:
            raise RuntimeError("Embedding provider returned an empty vector")
        current = [float(value) for value in vector]
        if any(not math.isfinite(value) for value in current):
            raise RuntimeError("Embedding provider returned a non-finite value")
        if dimension is None:
            dimension = len(current)
        elif len(current) != dimension:
            raise RuntimeError("Embedding provider returned inconsistent vector dimensions")
        output.append(current)
    return output


class HybridRetriever:
    """Combine FTS5 with persisted local embeddings when an embedder is configured."""

    def __init__(self, store, lexical: FTS5Retriever, embedder: EmbeddingProvider):
        self.store = store
        self.lexical = lexical
        self.embedder = embedder

    def index_record(self, memory_id: str, content: str) -> None:
        vector = self.embedder.embed([content])[0]
        self.store.execute_write(
            """INSERT INTO memory_embeddings(memory_id, model_id, vector, updated_at)
               VALUES (?,?,?,?) ON CONFLICT(memory_id) DO UPDATE SET
               model_id=excluded.model_id, vector=excluded.vector,
               updated_at=excluded.updated_at""",
            (memory_id, self.embedder.model_id, json.dumps(vector), time.time()),
        )

    def reindex(self, limit: int = MAX_SEMANTIC_CANDIDATES) -> int:
        limit = max(1, min(int(limit), MAX_SEMANTIC_CANDIDATES))
        rows = self.store.execute(
            """SELECT m.id, m.content FROM memories m
               LEFT JOIN memory_embeddings e ON e.memory_id=m.id AND e.model_id=?
               WHERE e.memory_id IS NULL ORDER BY m.updated_at DESC LIMIT ?""",
            (self.embedder.model_id, limit),
        )
        indexed = 0
        for start in range(0, len(rows), MAX_EMBEDDING_BATCH):
            batch = rows[start:start + MAX_EMBEDDING_BATCH]
            vectors = self.embedder.embed([row["content"] for row in batch])
            self.store.executemany_write(
                """INSERT INTO memory_embeddings(memory_id, model_id, vector, updated_at)
                   VALUES (?,?,?,?) ON CONFLICT(memory_id) DO UPDATE SET
                   model_id=excluded.model_id, vector=excluded.vector,
                   updated_at=excluded.updated_at""",
                [
                    (row["id"], self.embedder.model_id, json.dumps(vector), time.time())
                    for row, vector in zip(batch, vectors)
                ],
            )
            indexed += len(batch)
        return indexed

    def retrieve(
        self,
        query: str,
        limit: int = 8,
        category: str | None = None,
        status: str | None = None,
        agent_id: str | None = None,
        visibility: str | None = None,
    ) -> list[MemoryRecord]:
        limit = max(1, min(int(limit), 30))
        lexical = self.lexical.retrieve(
            query, limit=limit * 2, category=category, status=status,
            agent_id=agent_id, visibility=visibility,
        )
        try:
            query_vector = self.embedder.embed([query])[0]
            conditions = ["e.model_id=?"]
            params: list[Any] = [self.embedder.model_id]
            for column, value in (
                ("category", category), ("status", status),
                ("agent_id", agent_id), ("visibility", visibility),
            ):
                if value is not None:
                    conditions.append(f"m.{column}=?")
                    params.append(value)
            params.append(MAX_SEMANTIC_CANDIDATES)
            rows = self.store.execute(
                f"""SELECT m.*, e.vector FROM memory_embeddings e
                    JOIN memories m ON m.id=e.memory_id
                    WHERE {' AND '.join(conditions)}
                    ORDER BY e.updated_at DESC LIMIT ?""",
                tuple(params),
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("Semantic memory query failed; using lexical results: %s", exc)
            return lexical[:limit]

        lexical_rank = {record.id: index for index, record in enumerate(lexical)}
        scored: list[tuple[float, MemoryRecord]] = []
        for row in rows:
            try:
                vector = json.loads(row["vector"])
                cosine = _cosine_similarity(query_vector, vector)
            except (json.JSONDecodeError, TypeError, ValueError, ZeroDivisionError):
                continue
            semantic_score = max(0.0, min(1.0, (cosine + 1.0) / 2.0))
            rank = lexical_rank.get(row["id"])
            lexical_score = 0.0 if rank is None else 1.0 / (1.0 + rank)
            score = semantic_score * 0.8 + lexical_score * 0.2
            scored.append((score, _row_to_record(row)))
        semantic_ids = {record.id for _, record in scored}
        scored.extend(
            (0.2 / (1 + lexical_rank[record.id]), record)
            for record in lexical if record.id not in semantic_ids
        )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [record for _, record in scored[:limit]]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        raise ValueError("Embedding vector dimensions do not match")
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)


def _fts_escape(query: str) -> str:
    """Convert a user query into a safe FTS5 phrase query."""
    words = re.findall(r"[\w-]{2,}", query)
    if not words:
        return '""'
    return " OR ".join(f'"{w}"' for w in words[:16])


class Retriever(Protocol):
    def retrieve(
        self,
        query: str,
        limit: int = 8,
        category: str | None = None,
        status: str | None = None,
        agent_id: str | None = None,
        visibility: str | None = None,
    ) -> list[MemoryRecord]: ...


class FTS5Retriever:
    """Lexical retrieval over the memories FTS index.

    Scoring blends bm25 relevance (negated: lower is better in SQLite),
    explicit importance, and recency so important recent notes surface.
    """

    def __init__(self, store):
        self.store = store

    def retrieve(
        self,
        query: str,
        limit: int = 8,
        category: str | None = None,
        status: str | None = None,
        agent_id: str | None = None,
        visibility: str | None = None,
    ) -> list[MemoryRecord]:
        limit = max(1, min(int(limit), 30))
        match = _fts_escape(query)
        conditions = ["memories_fts MATCH ?"]
        params: list[Any] = [match]
        if category:
            conditions.append("memories.category = ?")
            params.append(category)
        if status:
            conditions.append("memories.status = ?")
            params.append(status)
        if agent_id:
            conditions.append("memories.agent_id = ?")
            params.append(agent_id)
        if visibility:
            conditions.append("memories.visibility = ?")
            params.append(visibility)
        where = " AND ".join(conditions)
        params.append(limit * 4)
        try:
            rows = self.store.execute(
                f"""
                SELECT memories.*,
                       bm25(memories_fts) AS rank
                FROM memories_fts
                JOIN memories ON memories.rowid = memories_fts.rowid
                WHERE {where}
                ORDER BY rank
                LIMIT ?
                """,
                tuple(params),
            )
        except Exception:  # noqa: BLE001 - malformed FTS queries degrade to empty
            return []

        now_ts = time.time()
        scored: list[tuple[float, MemoryRecord]] = []
        for row in rows:
            rec = _row_to_record(row)
            age_days = max(0.0, (now_ts - rec.updated_at) / 86400)
            recency_bonus = 1.0 / (1.0 + age_days / 30)
            # bm25: smaller (more negative) = more relevant
            relevance = -float(row["rank"]) if row["rank"] is not None else 0
            score = relevance * 3 + rec.importance * 1.2 + recency_bonus
            scored.append((score, rec))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [rec for _, rec in scored[:limit]]

    def get_by_id(self, memory_id: str) -> MemoryRecord | None:
        rows = self.store.execute(
            "SELECT * FROM memories WHERE id=?", (memory_id,)
        )
        return _row_to_record(rows[0]) if rows else None

    def list_records(self, limit: int = 200) -> list[MemoryRecord]:
        limit = max(1, min(int(limit), 1000))
        rows = self.store.execute(
            "SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        )
        return [_row_to_record(row) for row in rows]


def _row_to_record(row) -> MemoryRecord:
    return MemoryRecord(
        id=row["id"],
        content=row["content"],
        category=row["category"],
        status=row["status"],
        importance=int(row["importance"]),
        tags=json.loads(row["tags"]),
        source=row["source"],
        agent_id=row["agent_id"],
        project=row["project"],
        version=int(row["version"]),
        superseded_by=row["superseded_by"],
        visibility=row["visibility"] if "visibility" in row.keys() else "private",  # noqa: SIM118
        published_from_task=(
            row["published_from_task"]
            if "published_from_task" in row.keys() else ""  # noqa: SIM118
        ),
        published_at=row["published_at"] if "published_at" in row.keys() else None,  # noqa: SIM118
        created_at=float(row["created_at"]),
        updated_at=float(row["updated_at"]),
    )
