#!/bin/sh
set -eu

export STORAGE_DIR="${STORAGE_DIR:-/data/storage}"
export SECURITY_TOOLS_DIR="${SECURITY_TOOLS_DIR:-/app/security-tools}"
export AGENT_URL="${AGENT_URL:-http://127.0.0.1:9000}"
mkdir -p "$STORAGE_DIR"

# Wait briefly for the managed database before applying migrations.
if [ -n "${DATABASE_URL:-}" ]; then
  attempt=0
  until (cd /app/backend && alembic upgrade head); do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 12 ]; then
      echo "Database migrations failed after 12 attempts." >&2
      exit 1
    fi
    echo "Database is not ready; retrying migration ($attempt/12)..."
    sleep 5
  done
fi

(cd /app/backend && exec uvicorn app.main:app --host 127.0.0.1 --port 8000) &
BACKEND_PID=$!
(cd /app/agent-mcp && exec uvicorn api.main:app --host 127.0.0.1 --port 9000) &
AGENT_PID=$!

cleanup() {
  kill "$BACKEND_PID" "$AGENT_PID" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# Do not report the service healthy until both APIs are answering.
attempt=0
until curl -fsS http://127.0.0.1:8000/health >/dev/null && curl -fsS http://127.0.0.1:9000/health >/dev/null; do
  attempt=$((attempt + 1))
  if ! kill -0 "$BACKEND_PID" 2>/dev/null || ! kill -0 "$AGENT_PID" 2>/dev/null || [ "$attempt" -ge 60 ]; then
    echo "Backend or Agent failed to become healthy." >&2
    exit 1
  fi
  sleep 2
done

nginx -g 'daemon off;' &
NGINX_PID=$!
wait -n "$BACKEND_PID" "$AGENT_PID" "$NGINX_PID"
status=$?
exit "$status"
