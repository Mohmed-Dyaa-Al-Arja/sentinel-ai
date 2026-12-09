# Phase 5.2 — Scan History Deletion

## Included changes

- `DELETE /api/v1/scans/{scan_id}` deletes one scan only when it belongs to the authenticated user's project.
- Active scans (`queued`, `running`, or `cancelling`) cannot be deleted. Cancel them and wait for a terminal status first.
- Deleting a scan cascades to its findings, tool executions, and generated report through the existing SQLAlchemy relationships.
- The audit event is retained and records `scan.delete`; audit history itself is never deleted by this action.
- The Scans screen now has a delete action, a confirmation prompt in Arabic/English, loading state, and immediate row removal after a successful response.
- Tests cover successful deletion, dependent data cleanup, audit retention, and cross-user access denial.

## Apply

Copy the files from this patch into the matching paths in your project, replacing those files.
No database migration is required; this uses the existing schema and relationships.

## Verify on Windows PowerShell

```powershell
cd backend
python -m pytest tests/test_scans.py -q
cd ..\frontend
npm ci
npm run typecheck
npm run build
```

The test/build commands above are instructions for your machine. In the patch preparation environment, Python syntax compilation passed, but the backend test run could not start because `bcrypt` is not installed and package downloads are unavailable; the frontend dependencies were also not installed here, so a frontend build was not claimed.

## Owner and competition account safety

The existing backend already protects users with role `owner`: admins cannot demote, suspend, or remove the owner, and only the owner can remove members. The first registered user is assigned `owner`.

This patch deliberately does **not** create a shared global `user123` administrator. In the current schema, `admin` is a deployment-wide staff role with access to all users and the audit area. Giving shared credentials that role would let all competition participants affect the entire workspace. A competition-only admin needs an explicit isolated workspace/tenant boundary before it can safely be enabled. Configure the real owner account through the existing registration/Google sign-in flow and keep its Gmail identity on the owner account.
