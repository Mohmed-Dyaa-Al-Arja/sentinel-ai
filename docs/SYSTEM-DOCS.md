# Sentinel AI — system documentation

This file is the grounding source for the in-app assistant. It describes what the product does,
every screen, the scan pipeline, roles, reports, the status page, key setup and troubleshooting.
If something is not described here, the assistant must say the documentation does not cover it
instead of inventing an answer.

## What Sentinel AI is

Sentinel AI is a self-hosted security review workspace for code. You upload a project as a ZIP,
the server extracts it and runs static analysis tools on it (no code is executed), and the results
are shown as findings, per-scan history and shareable reports. An optional LLM key adds
AI-written explanations and fix suggestions; everything works without a key.

## Accounts and roles

There are three roles:

- **owner** — the account that created the workspace (or was seeded as the first admin). Can do
  everything an admin can, plus manage members and workspace settings.
- **admin** — sees the Admin area: all users, their role, status and last activity; can suspend or
  reactivate a user, change a role, and read the audit log. Cannot remove the last remaining admin.
- **member** — a normal user. Sees and manages only their own projects, scans, findings and reports.

Everyone signs in at `/login`. The login page has email + password, a "Create an account" link, and
(when the server has Google OAuth configured) a "Continue with Google" button. If Google is not
configured, the button is shown disabled with a short reason instead of failing after a click.

A suspended user can sign in but every API call is refused with a message telling them to contact
the workspace admin.

## Screens

### Overview (dashboard)
The first screen after login. Shows counters for projects, scans, open findings by severity, the
most recent scans with their status and progress, and quick links into the newest findings.
It is a summary only; nothing is edited here.

### Projects
Lists your projects as cards with the number of scans and open findings on each. "New project"
opens an upload panel: a name, an optional description, and a `.zip` of the source. The ZIP is
extracted on the server; the file count, unzipped size and upload size are limited by
`MAX_ZIP_FILES`, `MAX_UNZIPPED_MB` and `MAX_UPLOAD_MB` (defaults 20,000 files, 1024 MB, 512 MB).
Zip the source without `node_modules`, `.git` or build output — those inflate the file count and
are not useful to the scanners. If the archive is rejected, the panel shows the server's exact
reason (too large, too many files, unsafe path) rather than a generic failure.

Files that exist to hold credentials (`.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa*`, `credentials.json`,
`.npmrc`, `.netrc`, keystores and similar) are recognised by name before anything is extracted. They are
never extracted or stored, the archive copy itself is deleted, and the project page lists each one with a
warning to rotate anything real. After a scan each skipped file is also reported as a HIGH finding, so the
risk stays visible without any value ever being copied to the server.

Opening a project shows its sources, its scan history, its findings and a "Start scan" action, plus the
list of secret files that were skipped at upload, if any.

### Scans
Every scan is a row: project, type (quick or full), status (queued, running, completed, failed,
cancelled), progress and the tools that ran. Opening a scan shows each tool as it runs, the
findings found so far, and the error text if it failed. A running scan can be cancelled; the tool
that is running is stopped immediately and the findings collected up to that moment are kept, along
with a partial report.

Quick scan runs the fast checks (secrets, obvious dangerous patterns). Full scan runs every tool
(semgrep rules, secret scanning, dependency and configuration checks) and takes longer.

The finished scan shows tool coverage explicitly: how many tools reported findings, how many ran and
found nothing, and which ones did not complete (with the reason). "No findings" therefore never means
"nothing ran". The Status page and `GET /agent/tools` on the agent report which scanners are installed
in the agent container and their versions.

### Findings
All findings across your projects, filterable by severity (critical, high, medium, low), tool,
project and status (open, triaged, fixed, false positive). Each finding shows the file and line,
the evidence snippet, an explanation, the recommended fix, and its CVE/rule id when the tool
provides one. Changing a finding's status updates the dashboards and reports.

### Reports
A report is created automatically when a scan completes (and a partial one when a scan is
cancelled). It contains the scan summary, the tool list with what each tool found, findings grouped by
severity, and the project metadata. Exports: Word `.docx` (a client-ready document with a summary page,
severity counts, the tools that ran and, per finding, the problem, where it is, the evidence, how to fix
it and a recommendation, in English or Arabic with true right-to-left layout). In Arabic the narrative
is written from the platform's own templates per finding category, with the file, line, tool and CVE
filled in; the scanner's original English text is kept as a secondary "technical detail" line.

### Status
Shows the health of the stack: whether the API is reachable, whether the scan agent is reachable,
which tools are installed (semgrep, gitleaks, and the rest), the version of each service and the
time of the last successful scan. Use it first when something looks broken.

### Admin
Visible to admin and owner only. Lists every account with role, status, created date and last
login; lets an admin suspend or reactivate an account and change roles; and shows the audit log
of sensitive actions (sign-in, role change, suspension, project deletion, key change) with the
actor, the action, the target and the time.

### Members
Lists the accounts in the workspace with role and last activity. The owner can remove a member;
removing a member also removes their projects, scans and reports.

### Settings and API keys
Profile details (name, email, password change), language (English / Arabic, right-to-left),
theme, and the optional personal LLM key. A key is encrypted at rest, never shown again in full,
and used only for that user's scans and assistant answers. There is a "Test key" action that sends
a one-token request to the provider and reports the provider's own error text (bad key, bad model
name, quota). Removing the key returns the workspace to the built-in answers.

### Guided tour and in-app assistant
A short tour points at the main areas on first visit and can be replayed from Settings. The
assistant (the panel button) answers questions about how the product works, in the language the
user picked. It answers from this documentation file; with a key configured the answer is written
by the model, otherwise a built-in scripted answer is used.

## The scan pipeline

1. The frontend uploads the ZIP to the backend (`POST /api/v1/projects/upload`).
2. The backend validates the archive (no absolute paths, no `..` escapes, entry count, size),
   extracts it under the storage volume and creates a project row.
3. "Start scan" creates a scan row (status queued). The backend packages that project's extracted
   source into a ZIP and uploads it over the authenticated internal API to the agent service
   (`AGENT_URL`), along with the scan type and, if the user has one, their LLM key.
4. The agent validates the archive, extracts it into a private directory for that scan, and runs
   the tools in `security-tools/`; the backend polls progress and stores tool executions and findings
   as they arrive. The agent removes the staged source when the run finishes.
5. On completion the backend marks the scan completed and creates the report. On error it marks
   the scan failed and stores the agent's reason.

The services are: `frontend` (nginx + static build, proxies `/api` to the backend), `backend`
(FastAPI + Postgres), `agent` (FastAPI wrapper around the security tools), `db` (Postgres).

## Configuration that matters

- `SECRET_KEY` / `JWT_SECRET` — token signing; changing it signs everyone out.
- `DATABASE_URL` — Postgres connection.
- `STORAGE_DIR` — where uploaded projects are extracted by the backend. The agent receives a
  temporary per-scan source archive over the authenticated internal API; the two services do not
  need a shared filesystem volume.
- `AGENT_URL`, `AGENT_API_KEY` — how the backend reaches the agent. These must match the agent's
  own `AGENT_API_KEY`, or every scan fails with an authentication error.
- `ADMIN_EMAIL`, `ADMIN_PASSWORD` — the seeded admin account created on first start if it does not
  exist. Changing them later does not change an existing account's password.
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` — enable "Continue with Google".
- `MAX_UPLOAD_MB`, `MAX_UNZIPPED_MB`, `MAX_ZIP_FILES` — upload limits, enforced by the backend.
- `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` — optional server-wide provider used when a user has
  no personal key.
- `FRONTEND_URL` — where the browser reaches the app, used for the redirect after Google sign-in.
  On the Docker stack it must be the frontend's published port (`http://localhost:3000`); `:5173`
  is only for `npm run dev`. The health check ignores it and reads the port from compose instead.
- Frontend nginx also caps request bodies (`client_max_body_size`); it must be at least as large as
  `MAX_UPLOAD_MB`, otherwise big uploads are rejected before they reach the backend.

All of these live in the root `.env` file next to `docker-compose.yml`. Compose reads it when a
container is created, so after changing `.env` run `docker compose up -d` (add `--build` when code
changed, not for `.env` alone).

## Troubleshooting

**"Invalid email or password" right after setup.** The seeded admin is created from `ADMIN_EMAIL`
and `ADMIN_PASSWORD` on backend start. If those variables are not passed to the backend container
they are empty and no admin is seeded. Check `docker compose exec backend env | grep -c ADMIN_`
(expect 2), then `docker compose logs backend | grep -i seed`.

**Upload fails.** The message names the cause: `413` means the file is over `MAX_UPLOAD_MB` (or the
nginx body limit), "too many entries" means over `MAX_ZIP_FILES`, "unsafe path" means the archive
contains absolute paths or `..`. Zip the source without `node_modules`, `.git` and build output.

**Every scan fails immediately.** Check `docker compose ps` (agent healthy), that `AGENT_API_KEY`
is identical for backend and agent, and that `AGENT_URL` points at the agent service name. The
backend transfers each project's source archive to the agent, so a shared volume is not required.
The scan's error text includes the agent's rejection reason when the request is invalid.

**Scans are slow.** Full scans run every tool over every file. Excluding `node_modules`, vendored
libraries, minified bundles and test fixtures from the ZIP is the biggest win.

**Reports are empty.** A report is generated from a scan's findings; a scan with no findings
produces an empty report, which is a pass, not an error.

**Forgot the admin password.** Set a new one from the host with the backend's own tooling (or the
documented one-liner using the app's password hashing), then sign in again. There is no email reset
unless SMTP is configured.

## Health check

`sh scripts/healthcheck.sh` checks the whole chain: the four containers, the frontend over HTTP,
the frontend -> backend proxy, the backend -> agent call made from inside the backend container,
and the agent's API refusing a request without its key. It prints one line per hop and exits
non-zero on the first failure. On local dev servers use `sh scripts/healthcheck.sh --dev`
(frontend :5173, backend :8000, agent :9000).
