# Sentinel AI

Agentic security platform.

- `backend/` FastAPI + PostgreSQL API (auth, projects, ZIP upload, scans, findings, reports). See `backend/README.md`.
- `security-tools/` Semgrep, OSV.dev, Gitleaks, NVD, ZAP, CodeQL wrappers with a unified finding schema. See `security-tools/README.md`.

- `agent-mcp/` MCP server + LangGraph agent + Agent API. See `agent-mcp/README.md`.

Quick start: `docker compose up --build`, then open http://localhost:8000/docs


Phase 4 assistant implementation and Windows build instructions: see [`PHASE4_BUILD_GUIDE.md`](PHASE4_BUILD_GUIDE.md).
