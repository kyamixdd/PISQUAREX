"""Permanent roster classification tests (AC1: load 50 permanent defs)."""
from pi2x.lifecycle.roster import (
    ADDITIONAL_AGENTS,
    BASE_AGENTS,
    EXTENSION_AGENTS,
    ROSTER,
    mur_id_for,
)
from pi2x.registry import AgentRegistry


def test_class_sizes_match_directive():
    assert len(BASE_AGENTS) == 25
    assert len(ADDITIONAL_AGENTS) == 25
    assert len(EXTENSION_AGENTS) >= 7  # 12 extensions beyond the required 50
    # 50 permanent roles minimum from Base + Additional alone.
    assert len(set(BASE_AGENTS) | set(ADDITIONAL_AGENTS)) == 50


def test_roster_covers_full_registry(tmp_path):
    registry = AgentRegistry(tmp_path / "unused")
    # Use the real agents dir via the package root.
    from pathlib import Path

    agents_dir = Path(__file__).resolve().parents[1] / "agents"
    registry = AgentRegistry(agents_dir)
    assert set(registry.ids()) == set(ROSTER)
    assert len(ROSTER) == 62


def test_mur_ids_unique_and_valid():
    mur_ids = [entry["mur_id"] for entry in ROSTER.values()]
    assert len(mur_ids) == len(set(mur_ids))
    for entry in ROSTER.values():
        mur_id = entry["mur_id"]
        assert mur_id.startswith(("MUR-BASE-", "MUR-ADD-", "MUR-EXT-"))
        number = int(mur_id.rsplit("-", 1)[-1])
        assert 1 <= number <= 62


def test_mur_id_numbering_sequence():
    assert mur_id_for("solution_architect") == "MUR-BASE-001"
    assert mur_id_for("build_release_verifier") == "MUR-BASE-025"
    assert mur_id_for("cloud_architect") == "MUR-ADD-026"
    assert mur_id_for("android_application_specialist") == "MUR-ADD-050"
    assert mur_id_for("ios_application_specialist") == "MUR-EXT-051"


def test_mur_id_for_unknown_returns_none():
    assert mur_id_for("nonexistent_role") is None
