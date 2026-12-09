Sentinel AI - Phase 3.3 Unit Testing & Code Coverage Patch

Included:
- security-tools/testing/testing_runner.py and package init
- security-tools/tests/test_testing_tools.py
- security-tools/common/proc.py (adds optional cwd support)
- security-tools/common/models.py (documents findings execution status)
- security-tools/orchestrator.py (testing profile and full profile integration)
- security-tools/requirements.txt (coverage, mutmut, hypothesis, tox, nox)
- agent-mcp/Dockerfile (global Jest, Vitest, Stryker CLI and runners)
- security-tools/testing/README.md

Apply from the repository root, preserving the directory structure. Overwrite the listed files.
Then rebuild the agent image:
  docker compose up -d --build agent

Run backend scanner tests:
  docker compose exec agent sh -lc "cd /app/security-tools && pytest -v"

Verify profile registration:
  docker compose exec agent sh -lc "cd /app/security-tools && python -c 'import orchestrator; print([m.TOOL for m in orchestrator.PROFILES["testing"]]); print([m.TOOL for m in orchestrator.PROFILES["full"]])'"

Notes:
- This patch does not include or modify .env files or the frontend.
- Jest/Vitest run only when declared/configured in the target project and a CLI is available.
- Mutmut and Stryker run only when an explicit project config is detected.
- Hypothesis is a pytest library, not a standalone CLI.
- Tox/Nox run only when tox.ini/noxfile.py exists.
- Tests execute code from the scanned project. Use isolated, resource-limited containers.
- Local unit tests on the patch workspace: 42 passed, 2 skipped.
