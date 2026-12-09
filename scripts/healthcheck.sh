#!/usr/bin/env sh
# Sentinel AI health check: frontend -> backend -> agent.
#
#   sh scripts/healthcheck.sh            # Docker stack (default when docker compose works here)
#   sh scripts/healthcheck.sh --dev      # local dev servers (vite on :5173)
#
# Overrides: FRONTEND_URL, BACKEND_URL, AGENT_URL. Every hop says which mode it used.
set -u

MODE=auto
case "${1:-}" in
  --dev|dev)       MODE=dev ;;
  --docker|docker) MODE=docker ;;
  ""|--auto)       MODE=auto ;;
  *) printf 'usage: %s [--dev|--docker]\n' "$0"; exit 2 ;;
esac
[ "${DEV:-0}" = "1" ] && MODE=dev

fail=0
say()  { printf '%s\n' "$1"; }
ok()   { printf '  OK    %s\n' "$1"; }
bad()  { printf '  FAIL  %s\n' "$1"; fail=1; }
warn() { printf '  WARN  %s\n' "$1"; }
note() { printf '        %s\n' "$1"; }

# compose v2 ("docker compose") or the older standalone "docker-compose"
DC=""
if command -v docker >/dev/null 2>&1 && docker compose ps >/dev/null 2>&1; then
  DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1 && docker-compose ps >/dev/null 2>&1; then
  DC="docker-compose"
fi
have_docker=0
[ -n "$DC" ] && have_docker=1
if [ "$MODE" = auto ]; then
  if [ "$have_docker" = 1 ]; then MODE=docker; else MODE=dev; fi
fi
if [ "$MODE" = docker ] && [ "$have_docker" = 0 ]; then
  say "docker compose is not usable in this folder (is Docker running and is this the repo root?)"
  say "for local dev servers run: sh scripts/healthcheck.sh --dev"
  exit 2
fi

published_port() {  # service container_port -> host port (empty when not published)
  $DC port "$1" "$2" 2>/dev/null | head -n1 | sed 's/.*://'
}

if [ "$MODE" = docker ]; then
  # In docker mode the published ports are the truth: an inherited FRONTEND_URL (often :5173 from
  # .env or an old shell) must never override what compose actually exposes.
  fp=$(published_port frontend 80);  [ -n "$fp" ] || fp=3000
  bp=$(published_port backend 8000); [ -n "$bp" ] || bp=8000
  IGNORED=""
  if [ -n "${FRONTEND_URL:-}" ] && [ "$FRONTEND_URL" != "http://localhost:$fp" ]; then
    IGNORED="ignoring FRONTEND_URL=$FRONTEND_URL; compose publishes the frontend on :$fp"
  fi
  if [ -n "${BACKEND_URL:-}" ] && [ "$BACKEND_URL" != "http://localhost:$bp" ]; then
    IGNORED="$IGNORED${IGNORED:+; }ignoring BACKEND_URL=$BACKEND_URL; compose publishes the backend on :$bp"
  fi
  FRONTEND_URL="http://localhost:$fp"
  BACKEND_URL="http://localhost:$bp"
else
  FRONTEND_URL="${FRONTEND_URL:-http://localhost:5173}"
  BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"
  AGENT_URL="${AGENT_URL:-http://localhost:9000}"
fi

say "Sentinel AI health check"
say "------------------------"
if [ "$MODE" = docker ]; then
  say "mode: docker (containers in this compose project)"
  [ -z "${IGNORED:-}" ] || note "$IGNORED"
else
  say "mode: dev (local servers)"
fi

if [ "$MODE" = docker ]; then
  running=$($DC ps --services --filter status=running 2>/dev/null | tr '\n' ' ')
  if [ -z "$running" ]; then  # older compose: fall back to listing every service it knows
    running=$($DC ps --services 2>/dev/null | tr '\n' ' ')
    note "state filter not supported by this compose version; listed services only"
  fi
  for svc in db backend agent frontend; do
    case " $running " in
      *" $svc "*) ok "container $svc up" ;;
      *)          bad "container $svc is not running ($DC ps / $DC logs $svc)" ;;
    esac
  done
  unhealthy=$($DC ps --format '{{.Service}} {{.Health}}' 2>/dev/null | grep -i 'unhealthy' | tr '\n' ' ')
  [ -z "$unhealthy" ] || bad "unhealthy container(s): $unhealthy"
fi

# 1. frontend over HTTP
if code=$(curl -fsS -o /dev/null -w '%{http_code}' --max-time 10 "$FRONTEND_URL/" 2>/dev/null); then
  ok "frontend $FRONTEND_URL (HTTP $code)"
else
  bad "frontend $FRONTEND_URL does not answer (Docker: port 3000 published by the frontend service)"
fi

# 2. frontend -> backend through the proxy the browser uses
body=$(curl -fsS --max-time 10 "$FRONTEND_URL/health" 2>/dev/null)
case "$body" in
  *'"status"'*) ok "frontend -> backend proxy /health -> $body" ;;
  "")           if [ "$MODE" = docker ]; then bad "frontend -> backend proxy /health: no answer (nginx proxy_pass / backend down)"; else note "proxy check skipped in dev mode (vite has no /health proxy)"; fi ;;
  *)            if [ "$MODE" = docker ]; then bad "frontend -> backend proxy /health returned non-backend content (nginx is not proxying /health)"; else note "proxy check skipped in dev mode (vite serves the app shell on /health)"; fi ;;
esac

# 3. backend
if body=$(curl -fsS --max-time 10 "$BACKEND_URL/health" 2>/dev/null); then
  ok "backend $BACKEND_URL/health -> $body"
else
  bad "backend $BACKEND_URL/health does not answer (docker compose logs backend)"
fi

# 4. agent: published port when there is one, otherwise from inside the containers
if [ "$MODE" = docker ]; then
  out=$($DC exec -T backend python -c "import os,urllib.request;print(urllib.request.urlopen(os.environ.get('AGENT_URL','http://agent:9000').rstrip('/')+'/health',timeout=5).read().decode())" 2>/dev/null)
  case "$out" in
    *'"status"'*) ok "backend -> agent $out (checked inside the backend container; the agent port is not published)" ;;
    *)            bad "backend cannot reach the agent (check AGENT_URL and AGENT_API_KEY in .env, then docker compose logs agent)" ;;
  esac
  fe=$($DC exec -T backend printenv FRONTEND_URL 2>/dev/null | tr -d '\r')
  case "$fe" in
    ""|"http://localhost:$fp"|"http://127.0.0.1:$fp") ;;
    *) warn "the backend's FRONTEND_URL is $fe but the frontend is published on :$fp - Google sign-in would redirect there. Set FRONTEND_URL=http://localhost:$fp in .env and run: docker compose up -d backend" ;;
  esac
  tools=$($DC exec -T agent python -c "import os,json,urllib.request
req=urllib.request.Request('http://127.0.0.1:9000/agent/tools',headers={'x-agent-key':os.environ.get('AGENT_API_KEY','')})
print(urllib.request.urlopen(req,timeout=15).read().decode())" 2>/dev/null)
  case "$tools" in
    *'"tools"'*)
      ok "agent tools: $(printf '%s' "$tools" | python3 -c "import sys,json;d=json.load(sys.stdin);print(', '.join(f"{t['tool']}={'ok' if t['installed'] else 'MISSING'}" for t in d['tools']))" 2>/dev/null || printf 'inventory returned')" ;;
    *) note "tool inventory unavailable (older agent image): rebuild the agent to see it" ;;
  esac
  code=$($DC exec -T agent python -c "import urllib.request,urllib.error
try:
    urllib.request.urlopen('http://127.0.0.1:9000/agent/run', data=b'{}', timeout=5)
    print(200)
except urllib.error.HTTPError as e:
    print(e.code)
except Exception:
    print(0)" 2>/dev/null | tr -d '\r')
  case "$code" in
    401|403|422) ok "agent API live inside its container and requires its key (HTTP $code without one)" ;;
    0|"")        bad "agent API did not answer inside its container (docker compose logs agent)" ;;
    *)           bad "agent API answered HTTP $code without a key: AGENT_API_KEY is probably empty in .env" ;;
  esac
else
  if body=$(curl -fsS --max-time 10 "$AGENT_URL/health" 2>/dev/null); then
    ok "agent $AGENT_URL/health -> $body"
  else
    bad "agent $AGENT_URL/health does not answer (start it, or use the Docker mode)"
  fi
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 -X POST "$AGENT_URL/agent/run" -H 'content-type: application/json' -d '{}' 2>/dev/null)
  case "$code" in
    401|403|422) ok "agent API live and requires its key (HTTP $code without one)" ;;
    000)         bad "agent API did not answer (docker compose logs agent)" ;;
    *)           bad "agent API answered HTTP $code without a key: AGENT_API_KEY is probably unset" ;;
  esac
fi

say "------------------------"
if [ "$fail" -eq 0 ]; then
  say "All checks passed."
else
  say "Some checks failed (see FAIL lines above)."
fi
exit "$fail"
