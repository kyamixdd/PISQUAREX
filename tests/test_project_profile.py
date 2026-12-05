import json

from pi2x.memory import ProjectMemory
from pi2x.workspace import Workspace


def test_profile_discovers_manifests_and_refreshes_in_place(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("app = True\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_app.py").write_text("def test_it(): pass\n", encoding="utf-8")
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[project]\nname="profile-demo"\ndependencies=["fastapi>=0.1", "pytest>=8"]\n'
        '[build-system]\nrequires=["setuptools"]\nbuild-backend="setuptools.build_meta"\n'
        '[tool.ruff]\nline-length=88\n',
        encoding="utf-8",
    )
    memory = ProjectMemory(tmp_path)
    workspace = Workspace(tmp_path)

    first = memory.refresh_project_profile(workspace)

    assert first["profile"]["project"] == "profile-demo"
    assert first["profile"]["frameworks"] == ["FastAPI", "pytest"]
    assert "python -m pytest" in first["profile"]["build_and_test_commands"]
    assert "python -m build" in first["profile"]["build_and_test_commands"]
    assert "src" in first["profile"]["top_level_layout"]

    pyproject.write_text(
        '[project]\nname="profile-demo"\ndependencies=["flask>=3"]\n',
        encoding="utf-8",
    )
    second = memory.refresh_project_profile(workspace)
    stored = memory.retriever.get_by_id(first["memory_id"])

    assert second["updated"] is True
    assert second["memory_id"] == first["memory_id"]
    assert "Flask" in json.loads(stored.content)["frameworks"]
    assert "FastAPI" not in json.loads(stored.content)["frameworks"]


def test_unchanged_project_profile_avoids_recursive_rescan(tmp_path, monkeypatch):
    import pi2x.memory as memory_module

    memory = ProjectMemory(tmp_path)
    workspace = Workspace(tmp_path)
    original = memory_module.discover_project_profile
    calls = []

    def count_scan(current_workspace):
        calls.append(True)
        return original(current_workspace)

    monkeypatch.setattr(memory_module, "discover_project_profile", count_scan)
    first = memory.refresh_project_profile(workspace)
    second = memory.refresh_project_profile(workspace)

    assert len(calls) == 1
    assert second["profile"] == first["profile"]
    assert second["memory_id"] == first["memory_id"]
    assert second["updated"] is False


def test_agent_retrieval_excludes_outdated_memory(tmp_path):
    memory = ProjectMemory(tmp_path)
    outdated = memory.agent_memory.remember_agent(
        "backend_engineer", "The database uses MongoDB", category="semantic",
    )
    memory.update_memory(outdated["id"], status="outdated")
    current = memory.agent_memory.remember_agent(
        "backend_engineer", "The database uses PostgreSQL", category="semantic",
        status="verified",
    )

    results = memory.agent_memory.retrieve_for_agent(
        "backend_engineer", "database", include_shared=False
    )

    ids = {record["id"] for record in results}
    assert current["id"] in ids
    assert outdated["id"] not in ids