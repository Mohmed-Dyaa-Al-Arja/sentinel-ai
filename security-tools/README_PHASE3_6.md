# Phase 3.6 — Database, SQL & Migration Testing

## Install
Copy the `security-tools/` folder contents into the existing repository's `security-tools/` folder, replacing only the listed files. Rebuild the agent image.

## Files in this patch
- `security-tools/database/__init__.py`
- `security-tools/database/database_runner.py`
- `security-tools/database/README.md`
- `security-tools/tests/test_database_tools.py`
- `security-tools/orchestrator.py`
- `security-tools/requirements.txt`

## Run
`database` / `db` / `database_testing` profile runs the database runner only. The `full` profile includes it.

## Important
The runner is read-only by design: SQLFluff lint, SQLGlot parse, Alembic offline SQL generation, Flyway/Liquibase validate, pgTAP tests, Testcontainers tests, Great Expectations, Soda and dbt tests when project assets and configuration exist. It does not apply migrations or mutate schemas. External DB hosts are blocked by default.

Optional system CLIs not installed by Python dependencies: SQLCheck, pgTAP (`pg_prove`), Flyway, Liquibase. The runner reports these as skipped rather than pretending they ran.
