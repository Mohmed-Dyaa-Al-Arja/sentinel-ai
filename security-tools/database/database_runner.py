"""Database, SQL, migration and data-quality checks for Sentinel AI.

Only project-local assets are inspected. Database-backed checks require an explicit
DATABASE_URL; only localhost/loopback targets are accepted by default.
"""
from __future__ import annotations
import os, re, shutil, json, subprocess
from pathlib import Path
from urllib.parse import urlparse
from common import proc
from common.models import Finding, ScanResult, ToolExecution, now

TOOL = "database-testing"
IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build", ".next", ".pytest_cache", ".tox", ".nox", "target", ".mypy_cache", ".ruff_cache"}
SQL_SUFFIXES = {".sql"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

def _walk(root: Path):
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in IGNORED and not (Path(base)/d).is_symlink()]
        for name in files:
            p=Path(base)/name
            if not p.is_symlink(): yield p

def _exec(result, name, status, reason, count=0, error=None, started=None):
    result.tool_executions.append(ToolExecution(name,status,reason,count,error,started or now(),now()))

def _finding(name, title, severity="MEDIUM", path=None, evidence="", recommendation="Review the SQL, migration, or data-quality failure."):
    result_category = "SAST" if name in {"sqlfluff","sqlglot","sqlcheck","migration-structure"} else "DAST"
    return Finding(title=title,severity=severity,source_tool=TOOL,category=result_category,
        file_path=str(path) if path else None,description=f"Database check reported by {name}.",
        evidence=str(evidence)[:3000],recommendation=recommendation)

def _run(result, root, name, cmd, timeout=180, cwd=None):
    started=now()
    try:
        p=proc.run(cmd,timeout=timeout,scan_id=result.scan_id,cwd=str(cwd or root))
        out=(p.stdout or "") + (("\n"+p.stderr) if p.stderr else "")
        if p.returncode:
            result.findings.append(_finding(name,f"{name} reported database issues",path=None,evidence=f"exit_code={p.returncode}\n{out}"))
            _exec(result,name,"findings",f"Command exited with code {p.returncode}.",1,started=started)
        else: _exec(result,name,"success","Command completed successfully.",started=started)
        return p
    except subprocess.TimeoutExpired:
        _exec(result,name,"timeout","Command exceeded the configured timeout.",error="timeout",started=started)
    except Exception as exc:
        _exec(result,name,"failed","Database check could not run.",error=str(exc)[:1000],started=started)
    return None

def _db_url_allowed():
    value=os.environ.get("DATABASE_URL","").strip()
    if not value: return False, "DATABASE_URL is not configured."
    parsed=urlparse(value.replace("postgresql+psycopg2://","postgresql://",1).replace("postgresql+psycopg://","postgresql://",1))
    allowed=LOCAL_HOSTS | {x.strip().lower() for x in os.environ.get("DATABASE_TEST_ALLOWED_HOSTS","").split(",") if x.strip()}
    if parsed.scheme not in {"postgres","postgresql","mysql","mariadb","sqlite"}:
        return False,"DATABASE_URL uses an unsupported database scheme."
    if parsed.scheme=="sqlite": return True,""
    if not parsed.hostname or parsed.hostname.lower() not in allowed:
        return False,"Database host is not allow-listed; set DATABASE_TEST_ALLOWED_HOSTS explicitly to authorize it."
    return True,""

def _sql_files(files):
    return [p for p in files if p.suffix.lower() in SQL_SUFFIXES and p.stat().st_size <= 2_000_000]

def _migration_files(files):
    return [p for p in files if p.suffix==".py" and ("versions" in p.parts or "migration" in str(p.parent).lower())]

def _custom_migration_checks(result, migrations):
    seen={}
    for p in migrations:
        try: raw=p.read_text(encoding="utf-8",errors="ignore")
        except OSError: continue
        rev=re.search(r"(?m)^\s*revision\s*=\s*['\"]([^'\"]+)",raw)
        down=re.search(r"(?m)^\s*down_revision\s*=\s*(['\"])(.*?)\1",raw)
        if rev:
            if rev.group(1) in seen:
                result.findings.append(_finding("migration-structure","Duplicate Alembic revision identifier","HIGH",p,rev.group(1)))
            seen[rev.group(1)]=p
        if "op.execute(" in raw and re.search(r"(?i)op\.execute\(\s*f['\"]",raw):
            result.findings.append(_finding("migration-structure","Dynamic SQL interpolation in migration","HIGH",p,"op.execute(f-string)","Use bound parameters or fixed SQL; avoid interpolating untrusted values."))
    _exec(result,"migration-structure","findings" if any(f.source_tool==TOOL and "migration" in f.description.lower() for f in result.findings) else "success",
          "Checked Alembic revision identifiers and obvious dynamic SQL patterns.",sum(1 for f in result.findings if "migration" in f.description.lower()))

def scan(project_path: str, scan_id: str, timeout: int=240, **_) -> ScanResult:
    root=Path(project_path).resolve(); result=ScanResult(scan_id=scan_id,selected_tools=[TOOL])
    if not root.is_dir():
        _exec(result,TOOL,"failed","Project path is not a directory.",error="invalid project path"); return result
    files=list(_walk(root)); sql_files=_sql_files(files); migrations=_migration_files(files)
    # SQLFluff: lint only; never auto-fix or modify project files.
    sqlfluff=shutil.which("sqlfluff")
    if sql_files and sqlfluff:
        _run(result,root,"sqlfluff",[sqlfluff,"lint","--format","json",*[str(p) for p in sql_files]],timeout)
    else: _exec(result,"sqlfluff","skipped","No SQL files detected." if not sql_files else "SQLFluff CLI is not installed.")
    # SQLGlot parses SQL files using a dialect inferred from project config or DATABASE_DIALECT.
    if sql_files:
        try:
            import sqlglot
            dialect=os.environ.get("DATABASE_DIALECT") or ("postgres" if any("postgres" in p.name.lower() for p in files if p.name in {"alembic.ini","dbt_project.yml"}) else None)
            errors=[]
            for p in sql_files:
                try: sqlglot.parse(p.read_text(encoding="utf-8",errors="ignore"),read=dialect)
                except Exception as exc: errors.append((p,str(exc)))
            for p,msg in errors: result.findings.append(_finding("sqlglot","SQL parsing error",path=p,evidence=msg))
            _exec(result,"sqlglot","findings" if errors else "success",f"Parsed {len(sql_files)} SQL file(s).",len(errors))
        except ImportError: _exec(result,"sqlglot","skipped","sqlglot Python package is not installed.")
    else: _exec(result,"sqlglot","skipped","No SQL files detected.")
    sqlcheck=shutil.which("sqlcheck")
    if sql_files and sqlcheck:
        for p in sql_files: _run(result,root,"sqlcheck",[sqlcheck,str(p)],timeout)
    else: _exec(result,"sqlcheck","skipped","No SQL files detected." if not sql_files else "SQLCheck CLI is not installed; install it separately to enable this optional analyzer.")
    _custom_migration_checks(result,migrations)

    # Alembic offline SQL generation validates migration chain without connecting or applying changes.
    alembic_cfg=next((p for p in files if p.name=="alembic.ini"),None)
    if alembic_cfg:
        alembic=shutil.which("alembic")
        if alembic:
            _run(result,root,"alembic",[alembic,"-c",str(alembic_cfg),"upgrade","head","--sql"],timeout,cwd=alembic_cfg.parent)
        else: _exec(result,"alembic","skipped","Alembic CLI is not installed in the agent image.")
    else: _exec(result,"alembic","skipped","No alembic.ini detected.")

    flyway_cfg=next((p for p in files if p.name.lower() in {"flyway.toml","flyway.conf"}),None)
    flyway=shutil.which("flyway")
    if flyway_cfg and flyway: _run(result,root,"flyway",[flyway,"-configFiles="+str(flyway_cfg),"validate"],timeout,cwd=flyway_cfg.parent)
    else: _exec(result,"flyway","skipped","Flyway config/CLI not both available.")
    liquibase_cfg=next((p for p in files if p.name.lower() in {"liquibase.properties","changelog-master.yaml","changelog-master.yml","db.changelog-master.yaml","db.changelog-master.xml"}),None)
    liquibase=shutil.which("liquibase")
    if liquibase_cfg and liquibase: _run(result,root,"liquibase",[liquibase,"--defaults-file="+str(liquibase_cfg),"validate"],timeout,cwd=liquibase_cfg.parent)
    else: _exec(result,"liquibase","skipped","Liquibase changelog/config and CLI not both available.")

    # pgTAP needs an explicit local database and pg_prove. No schema changes are applied.
    pgtap_files=[p for p in sql_files if "pgtap" in p.name.lower() or "database" in p.parts and "test" in str(p).lower()]
    allowed,why=_db_url_allowed()
    pg_prove=shutil.which("pg_prove")
    if pgtap_files and allowed and pg_prove:
        for p in pgtap_files: _run(result,root,"pgtap",[pg_prove,str(p)],timeout)
    else: _exec(result,"pgtap","skipped",why if not allowed else ("pgTAP test SQL detected but pg_prove is unavailable." if pgtap_files else "No pgTAP test SQL detected."))

    # Testcontainers: run only explicitly named DB integration tests, never infer arbitrary tests.
    db_tests=[p for p in files if p.suffix==".py" and ("test" in p.name.lower()) and ("database" in str(p).lower() or "db" in p.parts)]
    tc_import=any("testcontainers" in p.read_text(encoding="utf-8",errors="ignore") for p in db_tests if p.stat().st_size<1_000_000)
    pytest=shutil.which("pytest")
    if db_tests and tc_import and pytest:
        _run(result,root,"testcontainers",[pytest,"-q",*[str(p) for p in db_tests]],timeout)
    else: _exec(result,"testcontainers","skipped","No explicitly scoped Testcontainers database tests or pytest CLI detected.")

    # Great Expectations, Soda and dbt are project-driven; execute only when their project assets exist.
    gx_cfg=any(p.name in {"great_expectations.yml","great_expectations.yaml"} for p in files)
    gx=shutil.which("great_expectations")
    if gx_cfg and gx: _run(result,root,"great-expectations",[gx,"checkpoint","run"],timeout)
    else: _exec(result,"great-expectations","skipped","Great Expectations config/CLI not both available.")
    soda_cfg=any(p.name in {"configuration.yml","configuration.yaml"} and "soda" in str(p.parent).lower() for p in files)
    soda=shutil.which("soda")
    if soda_cfg and soda and allowed: _run(result,root,"soda-core",[soda,"scan","-d",os.environ.get("SODA_DATA_SOURCE","default"),"-c",str(next(p for p in files if p.name in {"configuration.yml","configuration.yaml"} and "soda" in str(p.parent).lower())),str(root)],timeout)
    else: _exec(result,"soda-core","skipped","Soda config/CLI and an allow-listed DATABASE_URL are required.")
    dbt_cfg=next((p for p in files if p.name=="dbt_project.yml"),None); dbt=shutil.which("dbt")
    if dbt_cfg and dbt and allowed: _run(result,root,"dbt-tests",[dbt,"test","--project-dir",str(dbt_cfg.parent)],timeout,cwd=dbt_cfg.parent)
    else: _exec(result,"dbt-tests","skipped","dbt project/CLI and an allow-listed DATABASE_URL are required.")

    if not result.tool_executions: _exec(result,TOOL,"skipped","No database assets or compatible tools detected.")
    return result
