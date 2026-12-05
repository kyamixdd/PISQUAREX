import json

import pytest

from pi2x.cli.main import _build_parser
from pi2x.evolution.versioning import VersionManager
from pi2x.memory import ProjectMemory


def _run(capsys, monkeypatch, *argv):
    monkeypatch.setattr("sys.argv", ["pi2x", *argv])
    args = _build_parser().parse_args(argv)
    if args.command is None or args.command == "tui":
        return 0
    if args.command == "mcp":
        return 0
    if args.command == "run":
        from pi2x.cli.commands.run import execute
    elif args.command == "agents":
        from pi2x.cli.commands.agents import execute
    elif args.command == "memory":
        from pi2x.cli.commands.memory import execute
    elif args.command == "evolution":
        from pi2x.cli.commands.evolution import execute
    elif args.command == "config":
        from pi2x.cli.commands.config import execute
    elif args.command == "session":
        from pi2x.cli.commands.session import execute
    elif args.command == "verify":
        from pi2x.cli.commands.verify import execute
    else:
        return 0
    return execute(args)


def test_memory_stats_and_search(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    memory = ProjectMemory(tmp_path)
    memory.remember("sqlite migration recipe for schema v2", category="procedural")
    assert _run(capsys, monkeypatch, "memory", "stats") == 0
    out = capsys.readouterr().out
    assert '"total"' in out and '"integrity"' in out
    assert _run(capsys, monkeypatch, "memory", "search", "migration recipe") == 0
    out = capsys.readouterr().out
    assert "sqlite migration recipe" in out


def test_memory_migrate_command(tmp_path, capsys, monkeypatch):
    # Setup: a fresh workspace, no autohook trigger yet.
    state = tmp_path / ".pi2x"
    state.mkdir()
    (state / "memory.jsonl").write_text(
        json.dumps({"id": "z1", "timestamp": 1.0, "category": "note",
                    "importance": 2, "tags": [], "source": "agent",
                    "content": "legacy content"}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    # CLI command explicitly migrates.
    assert _run(capsys, monkeypatch, "memory", "migrate") == 0
    out = capsys.readouterr().out
    assert '"migrated": 1' in out or '"migrated": 0' in out



def test_agents_stats_empty(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    assert _run(capsys, monkeypatch, "agents", "stats") == 0
    assert "no agent metrics" in capsys.readouterr().out


def test_evolution_create_and_isolated_experiment_cli(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))

    assert _run(
        capsys, monkeypatch, "evolution", "create",
        "Improve planning", "agent_prompt:BOSS", "Raise valid-plan rate",
        "--baseline-ref", "selftest:v1", "--rollback-ref", "snap-1",
    ) == 0
    created = json.loads(capsys.readouterr().out)
    proposal_id = created["proposal_id"]

    assert _run(
        capsys, monkeypatch, "evolution", "experiment", proposal_id,
        "--benchmark-json", '[{"kind":"benchmark","overall":1.0}]',
    ) == 0
    experiment = json.loads(capsys.readouterr().out)
    assert experiment["proposal_id"] == proposal_id
    assert experiment["code_executed"] is False
    assert experiment["status"] == "finished"


def test_evolution_promotion_requires_consent(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    monkeypatch.delenv("PI2X_EVOLUTION_CONSENT", raising=False)
    memory = ProjectMemory(tmp_path)
    memory.store.execute_write(
        """INSERT INTO proposals (id, title, target, objective, state,
                                  evidence, created_at)
           VALUES ('p1', 'Improve planning prompt', 'agent_prompt:BOSS',
                   'raise plan validity', 'review', '[]', 1.0)""",
        (),
    )
    with pytest.raises(ValueError, match="Promotion refused"):
        _run(capsys, monkeypatch, "evolution", "promote", "p1")
    monkeypatch.setenv("PI2X_EVOLUTION_CONSENT", "I_APPROVE_PROMOTION")
    assert _run(capsys, monkeypatch, "evolution", "promote", "p1") == 0
    rows = memory.store.execute("SELECT state FROM proposals WHERE id='p1'")
    assert rows[0]["state"] == "promoted"


def test_evolution_promotion_refuses_missing_benchmark_run(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("PI2X_EVOLUTION_CONSENT", "I_APPROVE_PROMOTION")
    memory = ProjectMemory(tmp_path)
    memory.store.execute_write(
        """INSERT INTO proposals (id, title, target, objective, state,
                                  evidence, created_at)
           VALUES ('p-forged', 'Fabricated benchmark', 'agent_prompt:BOSS',
                   'should fail', 'review',
                   '[{"kind":"benchmark","run_id":"missing-run","vs_baseline_delta":0.1}]',
                   1.0)""",
        (),
    )

    with pytest.raises(ValueError, match="run missing-run was not found"):
        _run(capsys, monkeypatch, "evolution", "promote", "p-forged")


def test_evolution_promotion_refuses_negative_benchmark(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("PI2X_EVOLUTION_CONSENT", "I_APPROVE_PROMOTION")
    memory = ProjectMemory(tmp_path)
    memory.store.execute_write(
        """INSERT INTO proposals (id, title, target, objective, state,
                                  evidence, created_at)
           VALUES ('p2', 'Regressed change', 'agent_prompt:BOSS',
                   'should fail', 'review',
                   '[{"kind":"benchmark","vs_baseline_delta":-0.2}]', 1.0)""",
        (),
    )
    with pytest.raises(ValueError, match="negative"):
        _run(capsys, monkeypatch, "evolution", "promote", "p2")


def test_evolution_review_gate_requires_evaluated_state(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    memory = ProjectMemory(tmp_path)
    memory.store.execute_write(
        """INSERT INTO proposals (id, title, target, objective, state,
                                  evidence, created_at)
           VALUES ('p3', 'Draft idea', 'x', 'y', 'draft', '[]', 1.0)""",
        (),
    )
    with pytest.raises(ValueError, match="review"):
        _run(capsys, monkeypatch, "evolution", "review", "p3")


def test_evolution_benchmark_cli_records_versioned_results(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))

    assert _run(capsys, monkeypatch, "evolution", "benchmark") == 0

    report = json.loads(capsys.readouterr().out)
    assert report["benchmark_id"] == "selftest:v1"
    assert report["passed"] == report["total"] == 8
    assert report["regression"] is False
    assert ProjectMemory(tmp_path).store.execute(
        "SELECT COUNT(*) c FROM benchmark_runs"
    )[0]["c"] == 1


def test_evolution_baseline_cli_pins_passing_run(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))

    assert _run(capsys, monkeypatch, "evolution", "benchmark") == 0
    run = json.loads(capsys.readouterr().out)
    assert _run(
        capsys, monkeypatch, "evolution", "baseline", "--run-id", run["run_id"]
    ) == 0

    baseline = json.loads(capsys.readouterr().out)
    assert baseline == {"benchmark_id": "selftest:v1", "baseline": 1.0}
    assert ProjectMemory(tmp_path).store.get_meta("benchmark_baseline:selftest") == "1.0"


def test_version_snapshot_and_rollback(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PI2X_WORKSPACE", str(tmp_path))
    home = tmp_path / "home"
    (home / "config").mkdir(parents=True)
    config = home / "config" / "team.toml"
    config.write_text("[team]\nname = 'v1'\n", encoding="utf-8")
    memory = ProjectMemory(tmp_path)
    manager = VersionManager(memory, home=home)
    v1 = manager.snapshot("config", "team.toml")
    assert manager.versions(key="team.toml")[0]["id"] == v1
    # Mutate live config, then roll back
    config.write_text("[team]\nname = 'v2-broken'\n", encoding="utf-8")
    manager.rollback(v1)
    assert "v1" in config.read_text(encoding="utf-8")
    # Rollback itself snapshotted the broken state first (reversible)
    assert len(manager.versions(key="team.toml")) == 2
