# 3. Agent Workforce and Lifecycle

## Workforce model
50 permanent specialist identities: 25 Base and 25 Additional, plus dynamic specialists for genuine capability gaps. These are identities/roles loaded by a shared runtime, not 50 separately running models.

## 25 Base Agents
| ID | Agent | Responsibility |
|---|---|---|
| PI2X-BASE-001 | Principle | Central orchestration |
| MUR-BASE-002 | Architect | System architecture |
| MUR-BASE-003 | Project Analyst | Repository intelligence |
| MUR-BASE-004 | Planner | Task decomposition |
| MUR-BASE-005 | Frontend Engineer | Frontend implementation |
| MUR-BASE-006 | Backend Engineer | Backend implementation |
| MUR-BASE-007 | Database Engineer | Data architecture |
| MUR-BASE-008 | Full-Stack Engineer | Cross-stack implementation |
| MUR-BASE-009 | QA Engineer | Quality assurance |
| MUR-BASE-010 | Debugger | Fault investigation |
| MUR-BASE-011 | Code Reviewer | Code review |
| MUR-BASE-012 | Security Engineer | Security assessment |
| MUR-BASE-013 | DevOps Engineer | Deployment and operations |
| MUR-BASE-014 | Performance Engineer | Optimization |
| MUR-BASE-015 | Documentation Engineer | Documentation |
| MUR-BASE-016 | Researcher | Technical research |
| MUR-BASE-017 | Memory Engineer | Memory infrastructure |
| MUR-BASE-018 | Evolution Engineer | Self-improvement |
| MUR-BASE-019 | Agent Creator | Dynamic agent lifecycle |
| MUR-BASE-020 | Tool Engineer | Tool development |
| MUR-BASE-021 | Model Specialist | Model configuration |
| MUR-BASE-022 | Automation Engineer | Workflow automation |
| MUR-BASE-023 | Integration Engineer | External integrations |
| MUR-BASE-024 | Release Manager | Release management |
| MUR-BASE-025 | Independent Auditor | Independent verification |

## 25 Additional Agents
| ID | Agent | Responsibility |
|---|---|---|
| MUR-ADD-026 | Python Specialist | Python |
| MUR-ADD-027 | JavaScript Specialist | JavaScript |
| MUR-ADD-028 | TypeScript Specialist | TypeScript |
| MUR-ADD-029 | Rust Specialist | Rust |
| MUR-ADD-030 | C/C++ Specialist | Systems programming |
| MUR-ADD-031 | Java Specialist | Java |
| MUR-ADD-032 | C#/.NET Specialist | .NET |
| MUR-ADD-033 | Go Specialist | Go |
| MUR-ADD-034 | PHP Specialist | PHP |
| MUR-ADD-035 | SQL Specialist | SQL |
| MUR-ADD-036 | AI/ML Engineer | Machine learning |
| MUR-ADD-037 | LLM Research Specialist | LLM research |
| MUR-ADD-038 | Data Scientist | Data analysis |
| MUR-ADD-039 | Algorithm Specialist | Algorithms |
| MUR-ADD-040 | Game Development Specialist | Game engineering |
| MUR-ADD-041 | UI/UX Specialist | Interface design |
| MUR-ADD-042 | Accessibility Specialist | Accessibility |
| MUR-ADD-043 | Network Engineer | Networking |
| MUR-ADD-044 | Cloud Architect | Cloud architecture |
| MUR-ADD-045 | Infrastructure Specialist | Infrastructure |
| MUR-ADD-046 | Reverse Engineering Specialist | Authorized reverse engineering |
| MUR-ADD-047 | Cryptography Specialist | Cryptography |
| MUR-ADD-048 | Localization Specialist | Localization |
| MUR-ADD-049 | Technical Writer | Technical writing |
| MUR-ADD-050 | Reliability Engineer | Reliability engineering |

## Agent Creator — Base 019
Before creating an agent, search all 50 permanent agents, active dynamic agents, archived agents, templates and skills. Reuse/adapt a suitable agent; create only for a genuine capability gap. Assign a stable unique ID, role, scope, instructions, skills, tools, explicit permissions, memory namespace, model preferences, evaluation criteria and configuration version. Agent Creator cannot bypass global policy or create agents to evade denied permissions.

## Dynamic Agent Lifecycle Manager (DALM)
States: `AVAILABLE`, `ACTIVE`, `BUSY`, `PAUSED`, `EVALUATING`, `ARCHIVED`, `REACTIVATING`, `DISABLED`, `FAILED`.

Archive preserves identity, memory references, instructions, skills, work history, performance, versions and reason. Reactivation preserves ID, versions changed configuration, validates and evaluates before assignment. Example IDs: `MUR-BASE-019`, `MUR-ADD-026`, `MUR-DYN-000001`.

No arbitrary product-level cap on dynamic identities is required, but active concurrency, storage and compute must be bounded.

## CLI
```bash
pi2x agents list
pi2x agents inspect MUR-BASE-019
pi2x agents create
pi2x agents archive MUR-DYN-000001
pi2x agents restore MUR-DYN-000001
pi2x agents evaluate MUR-DYN-000001
pi2x agents history
```

Evaluate by task quality, reliability, safety, efficiency and evidence, not just task count or self-reported confidence.
