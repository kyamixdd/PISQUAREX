# Accuracy Benchmark Protocol

> Project version: 1.0.0 · Updated: 2026-11-28

Do not advertise a fixed accuracy percentage without a reproducible evaluation.

## Runnable planning smoke benchmark

From the repository root, run the no-provider harness check:

```powershell
python evals/run_planning_benchmark.py --self-test
```

Install a provider adapter implementing `chat(messages, tools=None, temperature=0.1)` and expose a zero-argument factory. Then run the six planning cases and save the complete JSON report:

```powershell
$env:PI2X_PROVIDER_FACTORY = "your_package.adapter:create_provider"
python evals/run_planning_benchmark.py --output evals/results/planning-run.json
```

Use `--case <id>` to select one case. Adapter-specific timeouts and credentials are owned by the installed adapter. A missing or failing provider adapter is reported as `BLOCKED` and produces a non-zero exit code; it is not counted as a pass. The report records the factory path and adapter class, not an endpoint or selected IDE model.

The automated score covers only valid plan generation and expected specialist-role coverage. It does **not** establish implementation correctness, test execution, security effectiveness, or overall agent accuracy. Treat it as a repeatable planning smoke test; human review of the generated plans is still required. The broader scenarios in `SCENARIOS.md` remain manual until they have their own evaluators.

No measured accuracy result is included in this repository by default. A `--self-test` pass verifies the harness without making model calls; it is not an agent-quality benchmark result.

For each benchmark version, record:
- benchmark ID and date
- number of cases and domain distribution
- adapter and configuration (record model/provider details only if known and permitted)
- success rubric and severity weighting
- pass count, failure count, and score
- false-positive/false-negative rates where relevant
- regressions compared with prior benchmark
- cases not covered and confidence limitations

Suggested score: weighted acceptance-criterion pass rate, with critical safety/security failures counted as benchmark failure regardless of aggregate percentage. A 99% score requires enough representative cases and repeated runs; it is not an absolute correctness guarantee.
