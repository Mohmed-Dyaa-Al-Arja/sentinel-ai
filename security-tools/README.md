# security-tools (Person 1)

Wrappers around real security tools. Every runner takes `project_path` and `scan_id` and returns a `ScanResult` in the team schema. A tool that fails or is missing is reported in `tool_executions` (`failed` / `skipped` / `timeout`); it never stops the other tools. Nothing from the scanned project is executed, no shell is used, secrets are always masked.

| Tool | File | What it does | Status |
|---|---|---|---|
| Semgrep | `semgrep/semgrep_runner.py` | SAST with the image-bundled local rules (`semgrep/rules.yml`: Python + JS); no registry rules are fetched at scan time | local scan; no network required |
| OSV.dev | `osv/osv_client.py` | reads `requirements.txt` (pinned `==`) and `package-lock.json`, queries the OSV API, maps severity, CVE, fixed versions | needs internet; reports missing/unsupported manifests as `skipped`, not a clean scan |
| Gitleaks | `gitleaks/gitleaks_runner.py` | secret detection with `--redact`; value masked again (`gh******`) | works |
| NVD | `nvd/nvd_client.py` | enriches findings that have a CVE with CVSS score, description, references. Set `NVD_API_KEY` for higher rate limit | works (best effort) |
| ZAP | `zap/zap_client.py` | ZAP daemon API (spider + passive alerts). Only `localhost` or hosts in `ZAP_ALLOWED_TARGETS`; anything else is `skipped` | client ready, needs a running ZAP (`ZAP_API_URL`, `ZAP_API_KEY`); not run in the demo |
| CodeQL | `codeql/codeql_runner.py` | local CLI, or GitHub Code Scanning alerts (`GITHUB_TOKEN`). Languages: python, javascript-typescript, java-kotlin, go. `skipped` when unavailable | phase 2 |

## Install
```bash
pip install -r requirements.txt           # includes semgrep
# gitleaks: https://github.com/gitleaks/gitleaks/releases  -> put binary in PATH or set GITLEAKS_BIN
```

## Use (for Person 3 / MCP)
```python
from orchestrator import run_scan
result = run_scan("/path/to/project", "scan-uuid", profile="quick")   # quick | full | code_only
# -> {status, summary, selected_tools, tool_executions[], findings[]}
```
Single tools: `semgrep_runner.scan(path, scan_id)`, `osv_client.scan(...)`, `gitleaks_runner.scan(...)`, `codeql_runner.scan(...)`, `zap_client.scan(target_url, scan_id)`, `nvd_client.lookup_cve("CVE-...")`.
Profiles: `quick` = Semgrep + OSV + Gitleaks, `full` adds CodeQL, `code_only` = Semgrep + Gitleaks.

## Backend integration
`backend/app/services/agent_client.py`: when `AGENT_URL` is empty and `security-tools/` exists, the backend calls `orchestrator.run_scan` in its background job. Set `AGENT_URL` to use Person 3's agent instead.

## Finding schema
`id, title, severity (CRITICAL|HIGH|MEDIUM|LOW|INFO), source_tool, category (SAST|SCA|SECRETS|DAST), cwe, cve, cvss, file_path, line_start, line_end, description, evidence, recommendation, references[]`

## Tests
`pytest -v` runs deterministic parser, mapping, masking, and local-rule tests. Tests that require installed CLIs or live OSV/NVD services are integration checks and may be skipped or fail when those dependencies/services are unavailable. Semgrep uses only the bundled local rules; do not pass remote registry configurations.

## Code Quality & Static Analysis (Phase 3.1)

`quality/quality_runner.py` adds language-aware, read-only adapters for Ruff,
Pylint, Flake8, Mypy, Pyright, Bandit, ESLint, Prettier, Biome, PMD,
Checkstyle, SpotBugs and SonarQube. Semgrep remains its existing independent
adapter. Run the dedicated quality profile with:

```python
from orchestrator import run_scan
result = run_scan("/path/to/project", "scan-uuid", profile="quality")
```

The `full` profile also includes the quality runner. Only tools present in the
runtime are executed; missing CLIs/configuration are explicitly `skipped`, not
reported as clean. Python, JS/TS and Java tools are selected from source files.
SonarQube is opt-in and requires `SONAR_HOST_URL`, `SONAR_PROJECT_KEY`, and
`sonar-scanner`. Checkstyle additionally requires `CHECKSTYLE_CONFIG`;
SpotBugs requires a precompiled classes directory in `SPOTBUGS_CLASSES`.
The runner does not install tools, modify source files, or execute project code.

## Project Structure & Dependency Hygiene (Phase 3.2)

The `structure/structure_runner.py` adapter is read-only and returns the shared
`ScanResult` contract. Run it directly through:

```python
from orchestrator import run_scan
result = run_scan("/path/to/project", "scan-uuid", profile="structure")
```

The `full` profile also includes this runner. Tools are selected only when their
project type or manifest is present. Missing tools/configuration are reported as
`skipped`, tool errors as `failed`, and time limits as `timeout`.

| Tool | Detection / purpose | Availability |
|---|---|---|
| jscpd | Duplicated code blocks across supported source files | Agent image npm CLI |
| dupeGuru | Exact/near duplicate file GUI utility | Explicitly skipped in headless Docker; exact byte duplicates are checked by Custom Folder Analyzer |
| Vulture | Potential unused Python code | Agent image Python dependency |
| deptry | Python dependency hygiene | Agent image Python dependency; requires supported Python project metadata |
| depcheck | Unused/missing npm dependencies | Agent image npm CLI |
| Knip | Unused JS/TS files, exports and dependencies | Agent image npm CLI |
| Madge | JavaScript/TypeScript module dependency graph and unresolved imports | Agent image npm CLI |
| dependency-cruiser | JS/TS dependency rules and graph violations | Agent image npm CLI; project config/rules are optional |
| cloc | Language/file/line metrics | Agent image apt package |
| tokei | Language/file/line metrics | Optional; skipped unless installed in PATH |
| check-jsonschema | Validate JSON instances against a project schema | Runs only when a schema and JSON instances are present; otherwise skipped |
| yamllint | YAML linting | Agent image Python dependency |
| markdownlint | Markdown linting | Agent image npm CLI |
| Custom Folder Analyzer | Exact duplicate files, empty directories, empty/oversized source files and generated artifacts | Built in; always available |

`dupeGuru` is deliberately not launched inside the Linux container because it is
a desktop GUI application and does not expose a stable supported headless CLI.
The custom analyzer provides deterministic exact-content duplicate detection.
`tokei` remains optional because the image does not install a Rust toolchain just
to obtain a secondary LOC counter; `cloc` is the bundled metrics tool.

No source files are modified, no project code is executed, and no files are
deleted or moved. Generated folders such as `node_modules`, `.git`, virtual
environments, build output and caches are excluded from the custom traversal.
