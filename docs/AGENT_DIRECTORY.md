# Agent Directory

PI²: X's team consists of **Principle, its engineering director, and 62 registered specialist roles**. Principle's runtime prompt is `agents/BOSS.md`. Specialist prompts are individual markdown files in `agents/`; the Python registry loads these files directly.

The roster is organized into the following broad capability areas:

- Product discovery, requirements, architecture, and technical leadership.
- Frontend, backend, API, database, desktop, mobile, web, and game development.
- DevOps, cloud architecture, build/release, and developer experience.
- Unit, integration, end-to-end, test architecture, QA, and accessibility.
- Security, privacy, identity/access, supply-chain security, and incident response.
- Performance, reliability, observability, and database migrations.
- AI engineering, machine learning, quantitative research, public markets, crypto markets, and financial software.
- Technical research, documentation, localization, open-source maintenance, recovery, and project structure.

## Source of truth

The role markdown files under `agents/` define each specialist's mission, boundaries, instructions, and deliverables. The Engineering Constitution and operational skills provide shared rules. These files are the canonical runtime source; the VS Code bridge does not create or synchronize IDE-specific agent copies.

The exact registered IDs and display names are maintained by the files and can be inspected with:

```bash
pi2x agents list
pi2x agents show <agent_id>
```

## Adding or changing a specialist

1. Add or edit the specialist's markdown file under `agents/`.
2. Give the file a stable snake_case filename; this becomes the specialist ID.
3. Include a clear role heading and mission.
4. Define scope, inputs, responsibilities, constraints, expected artifacts, and verification expectations.
5. Avoid duplicating another specialist's entire remit.
6. Add or update registry/quality tests where the change affects runtime behavior.
7. Update this directory if capability areas or the roster count change.

Principle selects specialists based on task needs. Registered roles are capabilities, not independent background processes.
