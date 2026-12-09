# Sentinel AI — Database, SQL & Migration Testing (Phase 3.6)

The `database-testing` runner is available through orchestrator profiles `database` and `db`, and is included in `full`.

## Checks
- SQLFluff: read-only lint of discovered `.sql` files.
- SQLGlot: parse SQL files, using `DATABASE_DIALECT` when configured.
- SQLCheck: optional external CLI; skipped explicitly when absent.
- Alembic: offline `upgrade head --sql` validation (does not apply migrations).
- Flyway / Liquibase: `validate` only when project config and CLI are present.
- pgTAP: `pg_prove` only for explicitly named database test SQL and an allowed local `DATABASE_URL`.
- Testcontainers: only explicitly scoped Python DB tests under database/db test paths that import Testcontainers.
- Great Expectations, Soda Core, dbt tests: run only when matching project configuration, CLI, and (where needed) an allow-listed DB URL exist.
- Custom Sentinel checks: duplicate Alembic revision IDs and obvious f-string SQL interpolation in migrations.

## Safety
No auto-fix, migration apply, schema write, seed, truncate, or destructive database operation is performed. DB-backed commands require `DATABASE_URL`; loopback hosts are allowed by default. Add remote hosts only via `DATABASE_TEST_ALLOWED_HOSTS` after explicit authorization. Never put credentials in source control. Project `.env` files are not loaded by this runner.

## Tool availability
SQLFluff, SQLGlot, Alembic, Testcontainers, Great Expectations, Soda Core and dbt are Python dependencies in the agent image. SQLCheck, pgTAP (`pg_prove`), Flyway and Liquibase are optional system CLIs and are reported as skipped unless installed. pgTAP additionally requires the pgTAP extension to be installed in the target PostgreSQL database.
