# Unit Testing & Code Coverage Runner

The `testing` profile runs project-configured test tooling and reports unified `Finding` and
`ToolExecution` records.

- Python: pytest, coverage.py, Hypothesis (through pytest), Mutmut, Tox, Nox.
- JavaScript/TypeScript: Jest, Vitest, Stryker.
- Frameworks are only invoked when their project manifest/configuration is detected.
- Mutmut and Stryker are opt-in and require explicit project configuration because mutation
  runs can be expensive.
- Hypothesis is a Python test library, not a standalone command; it is reported as exercised
  only when project tests reference it and the package is available.
- Tox/Nox are only invoked when `tox.ini` / `noxfile.py` exists.
- Jest/Vitest/Stryker use project-local binaries when available, then scanner-installed CLIs.
- Test commands execute code supplied by the scanned project. Run scans only in an isolated,
  resource-limited container. Timeouts are enforced per tool.
