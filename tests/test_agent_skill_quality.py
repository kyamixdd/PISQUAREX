from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / "agents"


def specialist_prompt_files():
    return [
        path
        for path in AGENTS.glob("*.md")
        if path.name != "ENGINEERING_CONSTITUTION.md"
    ]


def test_every_source_agent_has_structured_execution_and_status_contract():
    missing = [
        path.relative_to(ROOT).as_posix()
        for path in specialist_prompt_files()
        if "Specialist craft charter (v2)" not in path.read_text(encoding="utf-8")
        and "Professional execution charter (v2)" not in path.read_text(encoding="utf-8")
    ]
    assert not missing, f"Agent prompts missing structured charter: {missing}"


def test_operational_skills_have_frontmatter_and_usage_description():
    skill_files = list((AGENTS / "skills").rglob("SKILL.md"))
    assert len(skill_files) >= 14
    for path in skill_files:
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\n"), f"Missing frontmatter: {path.relative_to(ROOT)}"
        assert "name:" in text.split("---", 2)[1]
        assert "description:" in text.split("---", 2)[1]
        assert len(text.strip()) > 300, f"Skill too shallow: {path.relative_to(ROOT)}"


def test_specialist_prompts_preserve_required_machine_status():
    for path in specialist_prompt_files():
        text = path.read_text(encoding="utf-8")
        assert "OVERALL_STATUS" in text, f"Missing status contract: {path.relative_to(ROOT)}"
