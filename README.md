# Sentinel AI

<p align="center">
  <img src="docs/assets/sentinel-hero.svg" alt="Sentinel AI — AI-powered code security platform" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/Mohmed-Dyaa-Al-Arja/sentinel-ai"><img src="https://img.shields.io/badge/Project-Sentinel%20AI-0b7285?style=for-the-badge&logo=shield&logoColor=white" alt="Sentinel AI"/></a>
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React"/>
  <img src="https://img.shields.io/badge/FastAPI-API-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker"/>
</p>

<p align="center">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=18&duration=2600&pause=650&color=58DDE3&center=true&vCenter=true&width=780&lines=Inspect+code.+Understand+risk.;Unify+security+and+quality+signals.;Turn+findings+into+prioritized+fixes." alt="Animated Sentinel AI tagline"/>
</p>

<p align="center">
  <strong>Inspect code. Understand risk. Prioritize fixes.</strong><br/>
  An AI-assisted platform for code security, dependency risk, secrets detection, and software quality.
</p>

---

## Contents

- [What is Sentinel AI?](#-what-is-sentinel-ai)
- [Why it matters](#-why-it-matters)
- [Core capabilities](#-core-capabilities)
- [How it works](#-how-it-works)
- [Architecture](#-architecture)
- [Technology stack](#-technology-stack)
- [Scanning profiles and tools](#-scanning-profiles-and-tools)
- [Findings and risk model](#-findings-and-risk-model)
- [Security and privacy](#-security-and-privacy)
- [Quick start](#-quick-start)
- [Configuration](#-configuration)
- [Repository structure](#-repository-structure)
- [API overview](#-api-overview)
- [Known boundaries](#-known-boundaries)
- [Development and testing](#-development-and-testing)
- [Roadmap](#-roadmap)
- [Contributing](#-contributing)

## 🛡️ What is Sentinel AI?

**Sentinel AI** is a web platform that brings code-security and software-quality analysis into one workflow. A developer uploads a project as a ZIP archive; Sentinel AI validates and extracts the archive, identifies the project type, runs relevant analysis tools, and consolidates their output into a consistent findings model.

Instead of switching between separate command-line tools and disconnected reports, users get one place to review vulnerabilities, exposed secrets, dependency risks, code-quality issues, project-structure signals, and test-related results.

An optional **LangGraph-powered AI agent** helps profile the project, plan relevant tool execution, interpret findings, assess risk, and recommend remediation. The AI layer is an assistant to the analysis workflow—not an authority that can override scanner evidence or security policy.

> **Important:** Sentinel AI is an analysis and prioritization platform. A finding is a signal that should be reviewed in context; it is not, by itself, proof that a system is exploitable.

## 🎯 Why it matters

Security tools are powerful, but their output is fragmented. Different tools use different formats, severities, file references, and assumptions. Large reports can bury the issues that deserve attention first.

Sentinel AI aims to solve that workflow problem:

- **One workflow:** coordinate multiple scanners from a single project upload.
- **One findings format:** normalize results so they can be filtered, compared, and reported consistently.
- **Clear execution status:** distinguish clean results from skipped, failed, or timed-out tools.
- **Actionable prioritization:** group important findings and explain why they matter.
- **Accessible explanations:** provide AI-assisted explanations and remediation guidance, including Arabic-oriented product experiences.
- **Team workflows:** support user accounts, project membership, roles, and audit-related administration.

## ✨ Core capabilities

| Capability | What it does |
|---|---|
| Project intake | Accepts ZIP project archives and applies extraction and size safeguards |
| SAST | Detects potentially insecure code patterns |
| SCA | Checks supported dependency manifests against known vulnerability data |
| Secret detection | Finds exposed tokens, credentials, and other secret-like values |
| Code quality | Runs language-aware linting, type, and maintainability checks where available |
| Structure analysis | Reports repository metrics, duplication, empty/generated files, and dependency signals |
| Testing checks | Integrates supported test, API, integration, and performance runners |
| AI agent | Profiles projects, plans tools, analyzes risk, and prepares recommendations |
| AI assistants | Provides platform guidance and scan-result explanations |
| Reports | Exposes scan data for PDF, DOCX, and JSON reporting workflows |
| Team and administration | Provides membership, role, account, and audit-related features |

## 🔄 How it works

<p align="center">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=16&duration=2200&pause=500&color=67E8D9&center=true&vCenter=true&width=720&lines=01+%E2%86%92+Upload+ZIP;02+%E2%86%92+Profile+the+project;03+%E2%86%92+Run+relevant+scanners;04+%E2%86%92+Normalize+and+rank;05+%E2%86%92+Explain+and+export" alt="Animated scan workflow"/>
</p>

1. **Upload** — the user submits a ZIP archive.
2. **Validate** — the backend checks archive paths, file counts, and size limits before extraction.
3. **Profile** — project files and manifests are inspected to identify relevant languages and frameworks.
4. **Plan** — the agent selects applicable scanners when the agent workflow is enabled.
5. **Execute** — scanner adapters run and return structured results.
6. **Normalize** — outputs are mapped into a unified finding format and duplicates are handled.
7. **Analyze** — risk signals and available vulnerability metadata are used to prioritize findings.
8. **Review** — users inspect findings, statuses, evidence, and suggested remediation.
9. **Export** — scan data can be used in report outputs.

## 🧩 Architecture

The platform is separated into a web frontend, backend API, scanner/orchestration layer, and agent/MCP service, supported by PostgreSQL and persistent storage.

```mermaid
flowchart TB
    U[Developer / Team] --> UI[React + TypeScript UI]
    UI <--> API[FastAPI Backend]
    API <--> DB[(PostgreSQL)]
    API <--> STORE[(Project & Report Storage)]
    API --> ROUTE{Execution path}
    ROUTE -->|Agent configured| AG[LangGraph Agent]
    ROUTE -->|Fallback| ORCH[Scanner Orchestrator]
    AG --> PROF[Project Profiler]
    PROF --> PLAN[Tool Planner]
    PLAN --> EXEC[Tool Executor]
    EXEC <--> MCP[FastMCP / MCP Server]
    MCP --> SCAN[Security & Quality Tools]
    ORCH --> SCAN
    SCAN --> NORM[Finding Normalizer]
    NORM --> RISK[Risk Analysis & Recommendations]
    RISK --> API
```

### Main services

| Service / directory | Responsibility |
|---|---|
| `frontend/` | React application, navigation, project and scan views, findings, settings, assistants, reports, and team screens |
| `backend/` | FastAPI endpoints, authentication, persistence, uploads, scan lifecycle, findings, reports, settings, and administration |
| `security-tools/` | Scanner adapters, tool orchestration, common finding models, and execution status |
| `agent-mcp/` | LangGraph workflow, agent API, MCP server, planning, execution, risk analysis, and recommendations |
| `docs/` | System design, implementation notes, diagrams, and phase documentation |

### Agent workflow

```mermaid
flowchart LR
    A[Project Profile] --> B[Planner]
    B --> C[Executor]
    C --> D[MCP Tools]
    D --> E[Normalizer]
    E --> F[Risk Analyzer]
    F --> G[Recommender]
    G --> H[Prioritized Findings]
```

The agent workflow is implemented as specialized nodes: **Profiler, Planner, Executor, Normalizer, Risk Analyzer, and Recommender**. The MCP layer exposes tool capabilities through a standard interface. Depending on configuration, the backend can use the agent service, the local scanner orchestrator, or a limited built-in fallback. The active path must be confirmed from runtime configuration.

## 🧰 Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, React Router |
| Backend | Python 3.11, FastAPI, Pydantic, Uvicorn |
| Persistence | PostgreSQL, SQLAlchemy, Alembic |
| Agent orchestration | LangGraph |
| Tool interoperability | FastMCP / Model Context Protocol |
| HTTP integrations | HTTPX |
| Containers | Docker, Docker Compose |
| Web serving | Nginx |
| AI providers | OpenAI, Gemini, Anthropic Claude, DeepSeek; local/provider options depend on configuration |
| Reporting | ReportLab, python-docx, JSON |

## 🔍 Scanning profiles and tools

The repository contains integrations across multiple analysis categories. The exact tools that run depend on the project contents, runtime image, installed CLIs, configuration, and external service availability.

### Security analysis

| Category | Tool / service | Purpose |
|---|---|---|
| SAST | Semgrep | Pattern-based static code security analysis |
| Python security | Bandit | Python-specific security checks |
| SCA | OSV.dev | Known vulnerabilities in supported dependencies |
| Secrets | Gitleaks | Detect exposed credentials and tokens |
| Deep analysis | CodeQL | Optional deeper code analysis when configured |
| DAST | OWASP ZAP | Dynamic testing when a ZAP service and explicitly allowed target are configured |
| Vulnerability context | NVD | CVE metadata and CVSS enrichment where available |

### Quality, testing, and repository analysis

- **Python:** Ruff, Pylint, Flake8, Mypy, Pyright, Vulture, deptry.
- **JavaScript / TypeScript:** ESLint, Prettier, Biome, depcheck, Knip, Madge, dependency-cruiser.
- **Java:** PMD, Checkstyle, SpotBugs when the required runtime and configuration are available.
- **Testing and API:** pytest, coverage, Hypothesis, Schemathesis, tox, nox, and supported test runners.
- **Performance:** Locust and configured performance runners.
- **Repository hygiene:** jscpd, cloc/tokei, YAML/Markdown/JSON validators, duplicate-file and folder analysis.

### Profiles

The orchestrator defines profiles such as:

| Profile | Intended scope |
|---|---|
| `quick` | Core security checks such as Semgrep, OSV.dev, and Gitleaks |
| `full` | Broader security, quality, structure, testing, integration, API, and database checks |
| `code_only` | Code-focused security checks |
| `quality` | Code-quality and type-analysis checks |
| `structure` | Repository structure and dependency hygiene |
| `testing` | Testing-related checks |
| `integration` / `e2e` | Integration checks |
| `api` / `api_testing` | API testing |
| `database` / `db` | Database-related checks |

A profile is a selection policy, not a promise that every tool will execute. Unsupported tools and inapplicable checks should be marked **skipped**, not counted as clean.

## 📊 Findings and risk model

The normalized finding model can include:

- Title, identifier, and severity: `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, or `INFO`.
- Source tool and category.
- CWE / CVE identifiers when supported by evidence.
- CVSS score when supplied by a scanner or enrichment source.
- File path and line range where applicable.
- Description, evidence, references, and remediation guidance.

Tool execution status is tracked separately from finding count. Outcomes can include `success`, `failed`, `skipped`, or `timeout`. A skipped scanner is not a clean scan.

## 🔐 Security and privacy

The repository includes safeguards intended to reduce risk during project intake and analysis:

- ZIP extraction validation, including path traversal protections and configurable archive limits.
- Project files are treated as analysis input; scanner workflows are designed for read-only inspection.
- Secret output is redacted, with additional masking in finding normalization.
- Authentication uses password hashing and JWT-based sessions.
- User AI-provider credentials use application encryption functionality.
- Project and scan access is scoped through ownership and membership logic.
- Sensitive values should be excluded from logs and repository commits.

**Security is a deployment responsibility too.** Before exposing an instance publicly:

- Replace all development/default credentials and secrets.
- Generate unique strong values for `JWT_SECRET`, `AGENT_API_KEY`, and the PostgreSQL password.
- Keep PostgreSQL and internal service ports private.
- Configure HTTPS, secure proxy headers, and restrictive CORS origins.
- Restrict any dynamic scanner to explicitly authorized targets.
- Back up the database and project storage.
- Never commit `.env`, API keys, OAuth secrets, or administrator passwords.

> Only upload source code you own or are authorized to assess. Review the security and privacy implications before sending project metadata to an external AI provider.

## 🚀 Quick start

### Prerequisites

- Docker Desktop with Docker Compose v2, or Docker Engine with the Compose plugin.
- Git.
- An AI provider key only if AI-powered explanations are required.

### 1. Clone the repository

```bash
git clone https://github.com/Mohmed-Dyaa-Al-Arja/sentinel-ai.git
cd sentinel-ai
```

### 2. Create your local environment file

Linux / macOS:

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` locally and set strong secrets. Never commit this file.

### 3. Build and start the services

```bash
docker compose up --build
```

In the development Compose configuration, the main local endpoints are expected to be:

| Service | Local address |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| OpenAPI docs | http://localhost:8000/docs |
| Health endpoint | http://localhost:8000/health |

Check the active Compose port mappings if your local configuration differs.

### 4. Inspect status and logs

```bash
docker compose ps
docker compose logs -f --tail=100
```

### 5. Stop services

```bash
docker compose down
```

This keeps named volumes. Avoid `docker compose down -v` unless you intentionally want to delete persistent database and project data.

## ⚙️ Configuration

Use the root `.env.example` as the configuration reference. Common settings include:

| Variable | Purpose |
|---|---|
| `JWT_SECRET` | Authentication token signing secret |
| `AGENT_API_KEY` | Shared backend/agent authentication key |
| `AGENT_URL` | Agent API address |
| `LLM_PROVIDER`, `LLM_MODEL` | Default AI provider and model |
| `LLM_API_KEY` | Optional generic provider key |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`, `GEMINI_API_KEY` | Provider credentials |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Optional initial administrator account |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional Google OAuth configuration |
| `FRONTEND_URL`, `CORS_ORIGINS` | Browser URL and allowed origins |
| `MAX_UPLOAD_MB`, `MAX_UNZIPPED_MB`, `MAX_ZIP_FILES` | Archive upload limits |
| `NVD_API_KEY` | Optional NVD rate-limit enhancement |
| `ZAP_API_URL`, `ZAP_API_KEY`, `ZAP_ALLOWED_TARGETS` | Optional OWASP ZAP integration |

Check the relevant component documentation for additional tool-specific settings.

## 🗂️ Repository structure

```text
sentinel-ai/
├── agent-mcp/
│   ├── agent/
│   │   ├── nodes/              # Profiler, planner, executor, normalizer, risk, recommender
│   │   └── prompts/
│   ├── api/                    # Agent HTTP API
│   └── mcp_server/             # MCP server and scanner tools
├── backend/
│   ├── alembic/                # Database migrations
│   └── app/
│       ├── api/v1/endpoints/   # REST API routes
│       ├── core/               # Configuration, auth, crypto, logging
│       ├── models/             # Database models
│       ├── schemas/             # Pydantic schemas
│       └── services/            # Application services
├── frontend/
│   └── src/                    # React application
├── security-tools/
│   ├── semgrep/ osv/ gitleaks/ nvd/
│   ├── quality/ structure/ testing/
│   ├── integration/ api_testing/ database/
│   └── performance/ zap/ codeql/
├── docs/                       # Design, diagrams, and implementation notes
├── docker-compose.yml
└── README.md
```

## 🔌 API overview

The backend API is organized under `/api/v1`. Endpoint groups cover:

- Authentication and current-user information.
- Project upload and project management.
- Scan lifecycle, status, cancellation, and findings.
- Finding details and status updates.
- Report retrieval and export.
- AI-provider settings and assistant conversations.
- Team membership and administration.
- System and runtime status.

For exact request and response schemas, run the backend and open **http://localhost:8000/docs**.

## ⚠️ Known boundaries

- Scanner coverage depends on languages, manifests, installed CLIs, and service configuration.
- OSV.dev and NVD integrations require network access and are subject to upstream availability and limits.
- CodeQL is optional and may be skipped if its CLI or configuration is unavailable.
- OWASP ZAP requires a running service and an explicitly permitted target.
- Some test, database, integration, and performance checks require project-specific setup.
- AI-provider access is optional; fallback behavior depends on the active execution path.
- A successful scan does not prove the absence of vulnerabilities.
- The development Compose file is not, by itself, a hardened production deployment.

## 🧪 Development and testing

### Frontend

```bash
cd frontend
npm install
npm run dev
npm run typecheck
npm run build
```

### Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

A reachable PostgreSQL database and valid `DATABASE_URL` are required.

### Security tools

```bash
cd security-tools
pip install -r requirements.txt
pytest -v
```

### Agent and MCP service

See `agent-mcp/README.md` for agent-specific setup, environment variables, and test instructions.

## 🧭 Roadmap

The project direction includes:

- Expanding scanner coverage while keeping tool status explicit.
- Improving evidence quality, deduplication, and risk explanations.
- Strengthening project isolation and safe execution boundaries.
- Improving Arabic/English reporting and assistant experiences.
- Increasing automated test coverage across backend, frontend, scanners, and agent workflows.
- Hardening deployment, observability, and backup procedures.

The roadmap is descriptive; check the implementation and project documentation before assuming a planned capability is already enabled.

## 🤝 Contributing

1. Open an issue describing the bug, security concern, or proposed improvement.
2. Keep changes scoped and include tests for behavior changes.
3. Update documentation and diagrams when architecture or API behavior changes.
4. Never include secrets, private source archives, or real customer code in commits.
5. Clearly label optional integrations and skipped checks.

---

<p align="center">
  <strong>Sentinel AI</strong><br/>
  <sub>Inspect your code. Understand the risks. Fix what matters.</sub>
</p>
