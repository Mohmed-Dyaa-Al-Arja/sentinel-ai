# Sentinel AI Backend

FastAPI + PostgreSQL + Alembic. Built to the Person 2 plan and the MVP ERD.

## Run (Docker, from repo root)
```bash
export JWT_SECRET=$(openssl rand -hex 32)
docker compose up --build        # Postgres + backend, migrations run on start
```
Swagger: http://localhost:8000/docs  |  Health: http://localhost:8000/health

## Run (local)
```bash
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r ../security-tools/requirements.txt
cp .env.example .env          # DATABASE_URL, JWT_SECRET, ...
alembic upgrade head
uvicorn app.main:app --reload
```
Tests: `pytest -v` (unit tests use SQLite and a built-in analyzer; `test_security_tools_integration.py` runs the real tools and needs internet + semgrep).

## API (`/api/v1`)
| Method | Path | Purpose |
|---|---|---|
| POST | /auth/register, /auth/login | account, JWT |
| GET | /auth/me | current user |
| POST | /projects | create project (optional source) |
| POST | /projects/upload | ZIP upload (multipart: name, file) |
| GET | /projects, /projects/{id} | list, detail |
| POST | /scans | start scan, returns `scan_id` at once (`quick` / `full` / `code_only`) |
| GET | /scans/{id} | status, current_step, progress, selected_tools, tool_executions, report_id |
| GET | /scans/{id}/findings | filters: severity, tool, category; page, page_size |
| GET | /findings/{id} | finding detail |
| GET | /reports/{id}, /reports/by-scan/{scan_id} | executive summary + findings |
| GET | /reports/{id}/export?format=json\|pdf | export |
| GET | /health | health check |

Scan lifecycle: `queued -> running -> completed | failed`. Users only see their own data (others get 404).

## What runs a scan
1. `AGENT_URL` set: Person 3's agent (`POST /agent/run`, poll `GET /agent/runs/{id}`).
2. else `security-tools/` found (or `SECURITY_TOOLS_DIR`): Semgrep + OSV.dev + Gitleaks (+ NVD enrichment, CodeQL on `full`).
3. else a small built-in analyzer (labelled `builtin-*`).

## Security
ZIP uploads: size/file-count/unzipped-size limits, zip-slip and symlink protection, files stored non-executable and never run. bcrypt passwords, JWT, secrets via `.env` only, tokens/passwords redacted from logs, secret findings always masked. Findings are advisory ("potential"); the platform never modifies code or runs exploits.
