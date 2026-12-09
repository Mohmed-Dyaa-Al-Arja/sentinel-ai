# Run Sentinel AI on Windows (Docker)

Every step below is a PowerShell command in the repo folder (the one with `docker-compose.yml`).

## 1. Create `.env`

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste into JWT_SECRET
notepad .env
```

Values that must be set for the Docker stack:

| Variable | Value for Docker | Why |
| --- | --- | --- |
| `JWT_SECRET` | 64-char random hex | signs login tokens |
| `AGENT_API_KEY` | any non-empty string (e.g. `dev-agent-key`) | shared by backend and agent; empty = every scan fails |
| `FRONTEND_URL` | `http://localhost:3000` | compose publishes the frontend on 3000. `http://localhost:5173` is for `npm run dev` only and breaks the redirect after Google sign-in |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | leave as is |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | your admin login | seeded on first backend start, only if the account does not exist yet |
| `AGENT_URL` | empty | empty = the bundled agent container |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | optional | leave empty to keep the Google button disabled |

## 2. Build and start

```powershell
docker compose up -d --build
docker compose ps
```

Expected: `db`, `backend`, `agent`, `frontend`, all `Up`; `db` and `backend` also show `(healthy)`.

## 3. Health check

In Git Bash (right-click the repo folder → "Open Git Bash here"):

```bash
./scripts/healthcheck.sh
```

Or from PowerShell:

```powershell
& "C:\Program Files\Git\bin\sh.exe" scripts/healthcheck.sh
```

Local dev servers instead of Docker: add `--dev` (`:5173` / `:8000` / `:9000`).

Expected:

```
Sentinel AI health check
------------------------
mode: docker (containers in this compose project)
  OK    container db up
  OK    container backend up
  OK    container agent up
  OK    container frontend up
  OK    frontend http://localhost:3000 (HTTP 200)
  OK    frontend -> backend proxy /health -> {"status":"ok"}
  OK    backend http://localhost:8000/health -> {"status":"ok"}
  OK    backend -> agent {"status":"ok"} (checked inside the backend container; the agent port is not published)
  OK    agent API live inside its container and requires its key (HTTP 401 without one)
------------------------
All checks passed.
```

A `WARN` about `FRONTEND_URL` means the backend still has `http://localhost:5173`: set `http://localhost:3000` in `.env`, then `docker compose up -d backend`.

## 4. Sign in

Open `http://localhost:3000/login` and use `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `.env`. They are seeded on the backend's first start.

```powershell
docker compose logs backend | Select-String seed
```

Expected: `seeded owner account <your email> from ADMIN_EMAIL`. No line means the account already existed (the seed is idempotent) or the two variables are empty.

## 5. Create a project and scan it

1. `Projects` → `New project` → name + a `.zip` of the source (no `node_modules`, `.git` or build output) → `Create`.
   Expected: the project page opens and shows the extracted file count.
2. Pick `Quick` or `Full` → `Start scan`.
   Expected: the scan page lists semgrep, osv and gitleaks running, then `Completed` with a findings count and a report.
3. `Findings` shows the findings. The scan page states how many tools reported findings, how many ran
   and found nothing, and which ones did not complete.
4. `Reports` exports Word (.docx, in the app's language, English or Arabic), PDF, CSV and JSON.

If the zip contains credential files (`.env`, `.env.local`, `*.pem`, `id_rsa`, `credentials.json`, …)
they are detected by name and never extracted or stored. The project page lists them with a rotate
warning, and each one becomes a HIGH finding after the scan.

## 6. Confirm the status page

Open `http://localhost:3000/status`.

Expected: `100%`, `6 / 6 required components operational`, and `codeql` / `zap` listed as `Optional` (not counted).

## Common fixes

```powershell
docker compose logs -f backend        # backend errors
docker compose logs -f agent          # tool / scan errors
docker compose up -d backend          # after changing .env (env is read when a container is created)
docker compose down                   # stop, keep data
docker compose down -v                # stop and wipe the database (admin is seeded again on next up)
```
