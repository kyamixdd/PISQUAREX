"""Report verification evidence without inferring success from agent claims."""
import json
import os
from pathlib import Path

from ...core.verification import VerificationLedger, VerificationRecord


def execute(args) -> int:
    session_file = (
        Path(os.getenv("PI2X_WORKSPACE", ".")).expanduser().resolve()
        / ".pi2x"
        / "sessions"
        / f"{args.session_id}.json"
    )
    if not session_file.is_file():
        raise FileNotFoundError(f"Session not found: {args.session_id}")

    payload = json.loads(session_file.read_text(encoding="utf-8")).get("payload", {})
    plan = payload.get("plan", {})
    requirements = payload.get("requirements") or plan.get("requirements", [])
    ledger = VerificationLedger()
    for index, requirement in enumerate(requirements, 1):
        requirement_id = str(requirement.get("id", f"REQ-{index:03d}"))
        acceptance_criteria = requirement.get("acceptance_criteria", [])
        criterion_parts = [
            str(requirement.get(
                "statement",
                requirement.get("criterion", requirement.get("description", "")),
            )),
            *(str(item) for item in acceptance_criteria),
        ]
        criterion = "; ".join(part for part in criterion_parts if part)
        ledger.add(VerificationRecord(requirement_id, criterion))

    report = ledger.summary()
    report["requirements"] = [
        {
            "requirement_id": record.requirement_id,
            "criterion": record.criterion,
            "state": record.state.value,
            "evidence": record.evidence,
            "notes": record.notes,
        }
        for record in ledger.records
    ]
    print(json.dumps(report, indent=2))
    print("Independent evidence is absent; release remains NOT_VERIFIED.")
    return 0
