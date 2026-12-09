#!/usr/bin/env bash
# Run the whole stack without Docker: Postgres + backend + agent + front end.
# Requires: a reachable PostgreSQL, python deps for backend/ and agent-mcp/,
# semgrep and gitleaks on PATH, and `npm install` already run in frontend/.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg2://sentinel:sentinel@127.0.0.1:5432/sentinel}"
export JWT_SECRET="${JWT_SECRET:-dev-secret-change-me}"
export STORAGE_DIR="${STORAGE_DIR:-$ROOT/.storage}"
export AGENT_API_KEY="${AGENT_API_KEY:-dev-agent-key}"
export AGENT_URL="${AGENT_URL:-http://127.0.0.1:9000}"
export SECURITY_TOOLS_DIR="$ROOT/security-tools"

mkdir -p "$STORAGE_DIR"
(cd "$ROOT/backend" && python3 -m alembic upgrade head)

(cd "$ROOT/backend" && python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
BACK=$!
(cd "$ROOT/agent-mcp" && AGENT_ALLOWED_ROOT="$STORAGE_DIR" python3 -m uvicorn api.main:app --host 127.0.0.1 --port 9000) &
AGENT=$!
trap 'kill $BACK $AGENT 2>/dev/null || true' EXIT

sleep 2
(cd "$ROOT/frontend" && npm run dev)
