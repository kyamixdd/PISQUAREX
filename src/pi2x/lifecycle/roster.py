"""Permanent roster classification: 25 Base, 25 Additional, 12 Extension.

Each of the 62 existing specialist roles keeps its snake_case ID (plans,
tests, and docs depend on them) and gains a dedicated MUR-ID:
MUR-BASE-001..025, MUR-ADD-026..050, MUR-EXT-051..062. The classification
is structural, so it is pinned here in code rather than config.
"""
from __future__ import annotations

# 25 core delivery roles: architecture, implementation, review, testing,
# security, operations — the workforce the Boss relies on for any project.
BASE_AGENTS = (
    "solution_architect",
    "product_analyst",
    "technical_lead",
    "frontend_engineer",
    "backend_engineer",
    "database_engineer",
    "api_design_specialist",
    "api_integrator",
    "mobile_engineer",
    "desktop_engineer",
    "debugging_specialist",
    "code_reviewer",
    "security_engineer",
    "devops_engineer",
    "performance_engineer",
    "documentation_engineer",
    "research_agent",
    "memory_engineer",
    "evolution_engineer",
    "agent_creator",
    "model_specialist",
    "technical_writer",
    "release_manager",
    "qa_analyst",
    "build_release_verifier",
)

# 25 additional domain/language specialists: platform, market, data, and
# quality roles that extend coverage beyond the core.
ADDITIONAL_AGENTS = (
    "cloud_architect",
    "data_engineer",
    "database_migration_specialist",
    "identity_access_specialist",
    "privacy_engineer",
    "reliability_engineer",
    "observability_specialist",
    "incident_response_specialist",
    "supply_chain_security_specialist",
    "payments_engineer",
    "financial_software_specialist",
    "ai_engineering_specialist",
    "ml_engineer",
    "quantitative_research_specialist",
    "public_market_specialist",
    "crypto_market_specialist",
    "unit_test_engineer",
    "integration_test_engineer",
    "e2e_test_engineer",
    "test_architect",
    "accessibility_specialist",
    "ux_researcher",
    "browser_automation_specialist",
    "windows_application_specialist",
    "android_application_specialist",
)

# 12 extension roles: platform-specific, niche, and supporting capabilities
# beyond the directive's required 50.
EXTENSION_AGENTS = (
    "ios_application_specialist",
    "macos_application_specialist",
    "cross_platform_mobile_specialist",
    "web_platform_specialist",
    "game_engine_specialist",
    "open_source_maintainer",
    "localization_specialist",
    "accessibility_auditor",
    "project_structure_maintainer",
    "recovery_specialist",
    "developer_experience_specialist",
    "refactoring_specialist",
)

assert len(BASE_AGENTS) == 25
assert len(ADDITIONAL_AGENTS) == 25
assert len(EXTENSION_AGENTS) == 12

# Lowercase keyword profiles used by gap detection and reuse search.
_SPECIALIZATIONS = {
    "solution_architect": "architecture system design module boundaries adr scalability",
    "project_analyst": "repository analysis inventory codebase understanding debt",
    "technical_lead": "coordination integration standards unblocking review leadership",
    "frontend_engineer": "ui components state design system responsive browser",
    "backend_engineer": "server routes api business logic validation concurrency",
    "database_engineer": "schema sql indexes transactions migrations query plans",
    "api_design_specialist": "api contract versioning compatibility rest graphql",
    "api_integrator": "api client retries timeouts auth pagination error handling",
    "mobile_engineer": "mobile touch responsive offline device ios android",
    "desktop_engineer": "desktop packaging lifecycle ipc os integration installer",
    "debugging_specialist": "debugging root cause reproduction isolation defects",
    "code_reviewer": "code review adversarial correctness quality findings",
    "security_engineer": "security threat model authn authz injection secrets xss",
    "devops_engineer": "ci deployment environments observability rollback hosting",
    "performance_engineer": "performance profiling optimization benchmark latency",
    "documentation_engineer": "documentation readme setup architecture accuracy",
    "research_agent": "research official docs evidence comparison sources",
    "memory_engineer": "memory sqlite fts migration retrieval dedup archival",
    "evolution_engineer": "evolution benchmarks proposals experiments improvement",
    "agent_creator": "agent creation lifecycle roles capability gaps registry",
    "model_specialist": "model routing providers cost tokens local inference",
    "technical_writer": "writing guides manuals documentation clarity",
    "release_manager": "release checklist versioning changelog readiness rollback",
    "qa_analyst": "quality strategy traceability risk test planning",
    "build_release_verifier": "build verification install packaging release gates",
    "cloud_architect": "cloud architecture service boundaries deployment cost",
    "data_engineer": "data ingestion validation pipelines provenance backfill",
    "database_migration_specialist": "database migration rollout backward compatible",
    "identity_access_specialist": "authentication authorization identity access",
    "privacy_engineer": "privacy data minimization retention consent telemetry",
    "reliability_engineer": "reliability failure timeouts retries resilience",
    "observability_specialist": "observability telemetry diagnostics health metrics",
    "incident_response_specialist": "incident triage containment evidence recovery",
    "supply_chain_security_specialist": "dependencies supply chain provenance sbom",
    "payments_engineer": "payments state machines money movement billing",
    "financial_software_specialist": "financial accounting correctness transactions",
    "ai_engineering_specialist": "ai ml engineering pipelines evaluation inference",
    "ml_engineer": "machine learning models datasets evaluation metrics",
    "quantitative_research_specialist": "quantitative backtesting statistics research",
    "public_market_specialist": "public markets equities disclosures analytics",
    "crypto_market_specialist": "crypto exchanges market data defi onchain",
    "unit_test_engineer": "unit tests deterministic boundaries regressions",
    "integration_test_engineer": "integration tests contracts fixtures boundaries",
    "e2e_test_engineer": "end to end tests journeys scenarios persistence",
    "test_architect": "test pyramid strategy seams coverage architecture",
    "accessibility_specialist": "accessibility wcag keyboard focus screen reader",
    "ux_researcher": "usability cognitive load task flow consistency feedback",
    "browser_automation_specialist": "browser automation e2e playwright selectors",
    "windows_application_specialist": "windows win32 winui wpf installer os",
    "android_application_specialist": "android kotlin compose lifecycle play",
    "ios_application_specialist": "ios swift swiftui app store compliance",
    "macos_application_specialist": "macos appkit swiftui signing notarization",
    "cross_platform_mobile_specialist": "cross platform mobile react flutter bridge",
    "web_platform_specialist": "web standards compatibility progressive apis",
    "game_engine_specialist": "game engine runtime performance physics shipping",
    "open_source_maintainer": "open source community contribution maintenance",
    "refactoring_specialist": "refactoring structure behavior preserving cleanup",
}


def _build_roster() -> dict[str, dict]:
    roster: dict[str, dict] = {}
    for index, agent_id in enumerate(BASE_AGENTS, start=1):
        roster[agent_id] = {
            "mur_id": f"MUR-BASE-{index:03d}",
            "agent_class": "base",
            "specialization": _SPECIALIZATIONS.get(agent_id, agent_id.replace("_", " ")),
        }
    for index, agent_id in enumerate(ADDITIONAL_AGENTS, start=len(BASE_AGENTS) + 1):
        roster[agent_id] = {
            "mur_id": f"MUR-ADD-{index:03d}",
            "agent_class": "additional",
            "specialization": _SPECIALIZATIONS.get(agent_id, agent_id.replace("_", " ")),
        }
    for index, agent_id in enumerate(
        EXTENSION_AGENTS, start=len(BASE_AGENTS) + len(ADDITIONAL_AGENTS) + 1
    ):
        roster[agent_id] = {
            "mur_id": f"MUR-EXT-{index:03d}",
            "agent_class": "extension",
            "specialization": _SPECIALIZATIONS.get(agent_id, agent_id.replace("_", " ")),
        }
    return roster


ROSTER = _build_roster()


def mur_id_for(agent_id: str) -> str | None:
    entry = ROSTER.get(agent_id)
    return entry["mur_id"] if entry else None
