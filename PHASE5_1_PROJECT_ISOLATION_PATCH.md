# Phase 5.1 — Project Context & Data Isolation Patch

This patch is the first implementation slice for Project Context & Data Isolation.

## Changes

### Backend
- Reports now build their findings and severity totals only from rows whose `scan_id` and `project_id` both match the selected scan.
- Report reads and exports recompute summary totals from the scoped finding set, so an old persisted summary cannot reintroduce cross-project counts.
- Scan findings, findings list, and dashboard summary queries reject inconsistent finding/scan project pairs.
- Finding detail and status updates reject inconsistent project/scan relationships.
- Project-scoped scan and findings-summary requests verify project ownership.
- Scan creation rejects a `source_id` belonging to a different project.
- `reports/by-scan` verifies scan ownership before looking up the report.
- Security Analyst context and project RAG retrieval now constrain findings to the selected scan/project context.

### Frontend
- Dashboard scan requests are filtered by the selected project at the API request, rather than loading all scans and filtering locally.
- Project-selected dashboard mode no longer displays global project totals or the cross-project risk cards.
- Project overview open-finding totals and severity counts use the project-scoped summary endpoint, not the first 100 rows loaded for the findings table.
- Report view verifies that report, scan, and project IDs agree before rendering.

### Regression tests
- A malformed finding row associated with Project B but referencing Project A's scan must not appear in Project A's report, findings, dashboard summary, or project-scoped RAG context.
- A scan cannot be created using a source belonging to another project.

## Apply
1. Back up the current project folder.
2. Extract this ZIP into the Sentinel AI project root, preserving folder structure and allowing the changed files to be replaced.
3. Run backend tests and frontend typecheck/build using the commands below.

```powershell
# From the project root
cd backend
pytest -q tests/test_reports.py tests/test_scans.py tests/test_frontend_contract.py
cd ..\frontend
npm ci
npm run typecheck
npm run build
```

Then rebuild the relevant containers from the project root:

```powershell
docker compose build --no-cache backend frontend
docker compose up -d backend frontend
docker compose ps
```

Do not run `docker compose down -v`; it can delete persistent volumes.

## Validation performed while preparing this patch
- Python compile check: passed.
- Focused backend regression tests: 4 passed using a temporary test-only bcrypt compatibility stub because `bcrypt` is not installed in the preparation environment. This does not modify project dependencies or files.
- Full backend suite: not run.
- Frontend typecheck/build: not run because frontend dependencies (`node_modules`, including `vite/client`) are not installed in the preparation environment.
- Docker build: not run because Docker CLI is unavailable in the preparation environment.

No `.env`, database, credentials, or secret files are included in this patch.
