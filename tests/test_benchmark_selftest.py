"""Benchmark runner tests (evaluation engine #3)."""
import pytest


def test_selftest_passes_on_clean_memory(tmp_path):
    """Deterministic memory-store integrity test must pass on fresh workspace."""
    from pi2x.evolution.evaluation import BenchmarkRunner
    from pi2x.memory import ProjectMemory

    memory = ProjectMemory(tmp_path)
    runner = BenchmarkRunner(memory)
    result = runner.run("selftest")
    assert result.passed == result.total, f"passed {result.passed} / {result.total}"
    assert result.overall == 1.0


def test_baseline_regression_detection(tmp_path):
    """A stored baseline flags a worse run as regression."""
    from pi2x.evolution.evaluation import BenchmarkRunner
    from pi2x.memory import ProjectMemory

    memory = ProjectMemory(tmp_path)
    runner = BenchmarkRunner(memory)
    good = runner.run("selftest")
    assert good.overall == 1.0
    runner.set_baseline()
    # Baseline comparison on a subsequent equal run: no regression
    again = runner.run("selftest")
    assert again.vs_baseline_delta == 0.0 and not again.regression


def test_benchmark_records_run(tmp_path):
    """Each run creates a benchmark_runs row."""
    from pi2x.evolution.evaluation import BenchmarkRunner
    from pi2x.memory import ProjectMemory

    memory = ProjectMemory(tmp_path)
    runner = BenchmarkRunner(memory)
    result = runner.run("selftest")
    rows = memory.store.execute("SELECT * FROM benchmark_runs")
    assert rows and rows[0]["benchmark_id"].startswith("selftest")
    assert float(rows[0]["overall"]) == pytest.approx(result.overall, 0.01)


def test_baseline_refuses_incomplete_benchmark_run(tmp_path):
    from pi2x.evolution.evaluation import BenchmarkRunner
    from pi2x.memory import ProjectMemory

    memory = ProjectMemory(tmp_path)
    runner = BenchmarkRunner(memory)
    result = runner.run("selftest")
    memory.store.execute_write(
        "UPDATE benchmark_runs SET passed=passed-1 WHERE id=?",
        (result.run_id,),
    )

    with pytest.raises(ValueError, match="fully passing"):
        runner.set_baseline(result.run_id)
    assert memory.store.get_meta("benchmark_baseline:selftest") is None


def test_repeated_selftests_do_not_accumulate_probe_memories(tmp_path):
    from pi2x.evolution.evaluation import BenchmarkRunner
    from pi2x.memory import ProjectMemory

    memory = ProjectMemory(tmp_path)
    runner = BenchmarkRunner(memory)
    assert runner.run("selftest").overall == 1.0
    assert runner.run("selftest").overall == 1.0

    probes = [
        record for record in memory.records()
        if "pi2x-benchmark-selftest-probe" in record["content"]
    ]
    assert len(probes) == 1