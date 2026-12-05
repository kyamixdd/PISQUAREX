"""Evolution Core CLI: proposal lifecycle, promotion gate, and status."""
import json
import os
from dataclasses import asdict
from pathlib import Path

from ...evolution.evaluation import BenchmarkRunner
from ...memory import ProjectMemory
from ..output import print_json, print_table


def _memory() -> ProjectMemory:
    root = Path(os.getenv("PI2X_WORKSPACE", ".")).expanduser().resolve()
    return ProjectMemory(root)


PROMOTION_CONSENT_ENV = "PI2X_EVOLUTION_CONSENT"
PROMOTION_CONSENT_VALUE = "I_APPROVE_PROMOTION"


def _proposal(memory, proposal_id):
    rows = memory.store.execute(
        "SELECT * FROM proposals WHERE id=?", (proposal_id,)
    )
    if not rows:
        raise KeyError(f"Proposal not found: {proposal_id}")
    return rows[0]


def execute(args) -> int:
    memory = _memory()
    try:
        return _execute(args, memory)
    finally:
        memory.close()


def _execute(args, memory: ProjectMemory) -> int:
    action = getattr(args, "evolution_command", None) or "status"

    if action == "benchmark":
        runner = BenchmarkRunner(memory)
        result = runner.run(getattr(args, "name", "selftest"))
        print_json(asdict(result))
        return 0 if result.passed == result.total and not result.regression else 1

    if action == "baseline":
        runner = BenchmarkRunner(memory)
        baseline = runner.set_baseline(getattr(args, "run_id", None))
        print_json({"benchmark_id": "selftest:v1", "baseline": baseline})
        return 0

    if action == "status":
        proposals = memory.store.execute(
            "SELECT state, COUNT(*) c FROM proposals GROUP BY state"
        )
        runs = memory.store.execute(
            """SELECT b.name, b.version, COUNT(r.id) runs,
                      MAX(r.created_at) last_run
               FROM benchmarks b LEFT JOIN benchmark_runs r
                 ON r.benchmark_id = b.id
               GROUP BY b.id ORDER BY b.name"""
        )
        print_table([
            ("proposals_by_state",
             json.dumps({row["state"]: row["c"] for row in proposals})),
            ("benchmarks", json.dumps([dict(r) for r in runs])),
            ("model_usage", json.dumps(memory.model_usage_summary())),
        ])
        return 0

    if action == "create":
        from ...evolution.proposals import ProposalManager

        proposal_id = ProposalManager(memory).create(
            args.title,
            args.target,
            args.objective,
            baseline_ref=args.baseline_ref,
            rollback_ref=args.rollback_ref,
        )
        print_json({"proposal_id": proposal_id, "state": "draft"})
        return 0

    if action == "experiment":
        from ...evolution.experiments import IsolatedExperiment
        from ...evolution.proposals import ProposalManager

        proposal = _proposal(memory, args.proposal_id)
        proposal_manager = ProposalManager(memory)
        if proposal["state"] == "draft":
            proposal_manager.transition(args.proposal_id, "experimenting")
        experiment = IsolatedExperiment(memory, args.proposal_id)
        root = experiment.setup()
        if getattr(args, "cleanup", False):
            experiment.cleanup()
            print_json({
                "proposal_id": args.proposal_id,
                "sandbox": str(root),
                "status": "cleaned",
            })
            return 0
        benchmark_results = []
        raw = getattr(args, "benchmark_json", None)
        if raw:
            try:
                benchmark_results = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"benchmark JSON is invalid: {exc.msg}") from exc
            if not isinstance(benchmark_results, list):
                raise ValueError("benchmark JSON must be a list of result objects")
            experiment.finish(benchmark_results)
            proposal_manager.transition(
                args.proposal_id,
                "evaluated",
                evidence=[{"kind": "experiment_benchmark", "results": benchmark_results}],
            )
            proposal_manager.transition(
                args.proposal_id,
                "review",
                evidence=[{"kind": "benchmark", "results": benchmark_results}],
            )
        print_json({
            "proposal_id": args.proposal_id,
            "proposal_state": proposal["state"],
            "sandbox": str(root),
            "status": "finished" if benchmark_results else "running",
            "code_executed": False,
        })
        return 0

    if action == "proposals":
        state = getattr(args, "state", None)
        sql = "SELECT id, title, target, state, created_at FROM proposals"
        params: tuple = ()
        if state:
            sql += " WHERE state=?"
            params = (state,)
        sql += " ORDER BY created_at DESC"
        rows = memory.store.execute(sql, params)
        if not rows:
            print("(no proposals)")
            return 0
        for row in rows:
            print(f"{row['id']}  [{row['state']}]  {row['title']}  ({row['target']})")
        return 0

    if action == "show":
        row = _proposal(memory, args.proposal_id)
        print_json(dict(row))
        return 0

    if action == "review":
        row = _proposal(memory, args.proposal_id)
        if row["state"] != "evaluated":
            raise ValueError(
                f"Only evaluated proposals can enter review (state={row['state']})"
            )
        memory.store.execute_write(
            "UPDATE proposals SET state='review', decided_at=NULL WHERE id=?",
            (args.proposal_id,),
        )
        print(f"Proposal {args.proposal_id} moved to review.")
        print("Evidence:")
        print_json(json.loads(row["evidence"] or "[]"))
        print("Promotion requires explicit human consent:")
        print(f"  set {PROMOTION_CONSENT_ENV}={PROMOTION_CONSENT_VALUE}")
        return 0

    if action == "promote":
        # The human approval gate.
        if os.getenv(PROMOTION_CONSENT_ENV, "") != PROMOTION_CONSENT_VALUE:
            raise ValueError(
                f"Promotion refused: set {PROMOTION_CONSENT_ENV}="
                f"{PROMOTION_CONSENT_VALUE} to approve. Self-modifications are "
                "never promoted automatically."
            )
        row = _proposal(memory, args.proposal_id)
        if row["state"] != "review":
            raise ValueError(
                f"Only proposals in review can be promoted (state={row['state']})"
            )
        evidence = json.loads(row["evidence"] or "[]")
        benchmark = next(
            (e for e in evidence if e.get("kind") == "benchmark"), None
        )
        if benchmark is not None:
            run_id = benchmark.get("run_id")
            if run_id:
                rows = memory.store.execute(
                    """SELECT r.overall, r.passed, r.vs_baseline_delta,
                              b.case_count
                       FROM benchmark_runs r JOIN benchmarks b ON b.id=r.benchmark_id
                       WHERE r.id=? AND r.benchmark_id='selftest:v1'""",
                    (str(run_id),),
                )
                if not rows:
                    raise ValueError(
                        f"Promotion refused: benchmark run {run_id} was not found"
                    )
                row = rows[0]
                if int(row["passed"]) != int(row["case_count"]):
                    raise ValueError(
                        "Promotion refused: benchmark run is not fully passing"
                    )
                stored_delta = float(row["vs_baseline_delta"])
                if stored_delta < 0:
                    raise ValueError(
                        "Promotion refused: benchmark delta is negative "
                        f"({stored_delta}). Reject instead."
                    )
            elif benchmark.get("vs_baseline_delta", 0) < 0:
                raise ValueError(
                    "Promotion refused: benchmark delta is negative "
                    f"({benchmark.get('vs_baseline_delta')}). Reject instead."
                )
        memory.store.execute_write(
            "UPDATE proposals SET state='promoted', decided_at=strftime('%s','now') "
            "WHERE id=?",
            (args.proposal_id,),
        )
        memory.remember(
            f"Promoted proposal {args.proposal_id}: {row['title']} "
            f"(target: {row['target']}). Human approval recorded via "
            f"{PROMOTION_CONSENT_ENV}.",
            category="evolution", importance=5, tags=["promotion", args.proposal_id],
            source="human-approved",
        )
        print(f"Proposal {args.proposal_id} promoted.")
        return 0

    if action == "reject":
        row = _proposal(memory, args.proposal_id)
        if row["state"] in {"promoted"}:
            raise ValueError("Promoted proposals cannot be rejected; roll back instead.")
        memory.store.execute_write(
            "UPDATE proposals SET state='rejected', decided_at=strftime('%s','now') "
            "WHERE id=?",
            (args.proposal_id,),
        )
        print(f"Proposal {args.proposal_id} rejected.")
        return 0

    if action == "rollback":
        from ...evolution.versioning import VersionManager

        manager = VersionManager(memory)
        manager.rollback(args.version_id)
        print(f"Rolled back config version {args.version_id}.")
        return 0

    raise ValueError(f"Unknown evolution action: {action}")
