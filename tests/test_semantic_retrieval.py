import json

import pytest

from pi2x.cli.main import _build_parser
from pi2x.memory import ProjectMemory
from pi2x.memory.retrieval import OllamaEmbeddingProvider


class SynonymEmbedder:
    model_id = "test-synonym-embedder-v1"

    def embed(self, texts):
        vectors = []
        for text in texts:
            lowered = text.casefold()
            if any(word in lowered for word in (
                "automobile", "vehicle", "engine", "car", "maintenance", "motor",
            )):
                vectors.append([1.0, 0.0, 0.0])
            else:
                vectors.append([0.0, 1.0, 0.0])
        return vectors


def test_semantic_retrieval_finds_relevant_memory_without_shared_terms(tmp_path):
    memory = ProjectMemory(tmp_path, semantic_embedder=SynonymEmbedder())
    note = memory.remember(
        "Automobile engine repair requires a torque wrench",
        category="procedural",
        status="verified",
    )

    results = memory.retrieve("car maintenance", limit=3)

    assert results
    assert results[0]["id"] == note["id"]
    assert results[0]["content"] == "Automobile engine repair requires a torque wrench"


def test_memory_reindex_cli_backfills_existing_records(monkeypatch, tmp_path, capsys):
    from pi2x.cli.commands import memory as memory_command

    initial = ProjectMemory(tmp_path)
    note = initial.remember(
        "Automobile engine repair requires a torque wrench",
        category="procedural",
        status="verified",
    )
    initial.close()
    configured = ProjectMemory(tmp_path, semantic_embedder=SynonymEmbedder())
    monkeypatch.setattr(memory_command, "_memory", lambda: configured)
    args = _build_parser().parse_args(["memory", "reindex", "--limit", "20"])

    assert memory_command.execute(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == {"indexed": 1, "model": "test-synonym-embedder-v1"}

    reopened = ProjectMemory(tmp_path, semantic_embedder=SynonymEmbedder())
    results = reopened.retrieve("car maintenance", limit=3)
    assert results and results[0]["id"] == note["id"]


def test_verified_published_memory_is_shared_across_projects(monkeypatch, tmp_path):
    shared_path = tmp_path / "user-memory.db"
    monkeypatch.setenv("PI2X_GLOBAL_MEMORY_PATH", str(shared_path))
    first_project = ProjectMemory(tmp_path / "project-a")
    note = first_project.agent_memory.remember_agent(
        "backend_engineer",
        "Verified cross-project migration rule uses an expand-and-contract rollout",
        category="procedural",
        status="verified",
    )
    private_note = first_project.agent_memory.remember_agent(
        "backend_engineer", "private project-a deployment credential rotation note",
        category="procedural", status="verified",
    )

    published = first_project.agent_memory.publish(
        "backend_engineer", note["id"], task_id="T-MIGRATION-1"
    )
    second_project = ProjectMemory(tmp_path / "project-b")
    results = second_project.agent_memory.retrieve_for_agent(
        "backend_engineer", "schema rollout strategy", limit=4
    )

    assert published["global_memory_id"] != note["id"]
    assert results
    assert results[0]["id"] == published["global_memory_id"]
    assert results[0]["origin"] == "shared"
    assert results[0]["project"] == "project-a"
    assert private_note["id"] not in {record["id"] for record in results}
    assert (tmp_path / "project-b" / ".pi2x" / "memory.db").is_file()

    owner_project = ProjectMemory(tmp_path / "project-a")
    owner_project.agent_memory.unpublish("backend_engineer", note["id"])
    after_unpublish = ProjectMemory(tmp_path / "project-c")
    assert after_unpublish.agent_memory.retrieve_for_agent(
        "frontend_engineer", "schema rollout strategy", limit=4
    ) == []


def test_ollama_embedding_adapter_sends_batch_to_loopback_only(monkeypatch):
    observed = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit):
            observed["response_limit"] = limit
            return json.dumps({"embeddings": [[0.5, 0.5]]}).encode()

    def fake_urlopen(request, timeout):
        observed["url"] = request.full_url
        observed["payload"] = json.loads(request.data)
        observed["timeout"] = timeout
        return Response()

    monkeypatch.setattr("pi2x.memory.retrieval.urlopen", fake_urlopen)
    provider = OllamaEmbeddingProvider("http://127.0.0.1:11434", "embed-model")

    assert provider.embed(["private project text"]) == [[0.5, 0.5]]
    assert observed["url"] == "http://127.0.0.1:11434/api/embed"
    assert observed["payload"] == {
        "model": "embed-model", "input": ["private project text"],
    }
    assert observed["timeout"] <= 60
    assert observed["response_limit"] == 4 * 1024 * 1024 + 1

    with pytest.raises(ValueError, match="loopback"):
        OllamaEmbeddingProvider("https://remote.example", "embed-model")
