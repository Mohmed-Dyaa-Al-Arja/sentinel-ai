# Backend / MCP stabilization patch

## Changes
- Hardened the Backend → Agent API contract:
  - validates the `/agent/run` response and requires a non-empty `run_id`
  - validates run status and result collection shapes while polling
  - rejects unknown statuses rather than allowing them to look like successful scans
- Hardened scan completion in the backend:
  - only `completed` and `cancelled` are accepted as successful terminal states
  - invalid terminal responses now fail the scan instead of being persisted as completed
- Bounded the MCP diagnostic result cache to the latest 256 scan IDs and protected it with a lock.
  - This cache remains process-local and is not presented as durable persistence.
- Fixed Agent API tests to isolate `AGENT_API_KEY` and `AGENT_ALLOWED_ROOT` from host/container environment variables. Production authentication and path restrictions were not weakened.

## Validation
- `python -m compileall -q agent-mcp backend security-tools` — passed.
- `security-tools`: `79 passed, 2 skipped`.
- Agent MCP tests could not be collected in this environment because `fastmcp` is not installed.
- Backend tests could not be collected in this environment because `bcrypt` is not installed.
- Docker is unavailable in this execution environment, so Docker image builds and service-level integration tests were not run.

## Scope
- No frontend, dashboard, CSS, icons, or UI files were modified.
- The root `.env` and local SQLite database were excluded from this archive. Keep credentials in your local `.env`; do not share it.
