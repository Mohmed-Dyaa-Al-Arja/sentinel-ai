from types import SimpleNamespace
from database import database_runner as dr

def states(r): return {x.tool_name:x.status for x in r.tool_executions}

def test_invalid_path(tmp_path):
    r=dr.scan(str(tmp_path/"missing"),"x")
    assert r.tool_executions[0].status=="failed"

def test_empty_project_explicit_skips(tmp_path,monkeypatch):
    monkeypatch.setattr(dr.shutil,"which",lambda _:None)
    r=dr.scan(str(tmp_path),"x")
    s=states(r)
    for name in ("sqlfluff","sqlglot","sqlcheck","alembic","flyway","liquibase","pgtap","testcontainers","great-expectations","soda-core","dbt-tests"):
        assert s[name]=="skipped"

def test_sqlglot_parses_and_reports_invalid_sql(tmp_path,monkeypatch):
    (tmp_path/"schema.sql").write_text("SELECT * FORM users;",encoding="utf-8")
    monkeypatch.setattr(dr.shutil,"which",lambda _:None)
    class Fake:
        @staticmethod
        def parse(sql,read=None):
            if "FORM" in sql: raise ValueError("syntax error")
            return []
    import sys
    monkeypatch.setitem(sys.modules,"sqlglot",Fake)
    r=dr.scan(str(tmp_path),"x")
    assert states(r)["sqlglot"]=="findings"
    assert any("SQL parsing error" in f.title for f in r.findings)

def test_migration_duplicate_revision_and_dynamic_sql(tmp_path,monkeypatch):
    d=tmp_path/"alembic"/"versions"; d.mkdir(parents=True)
    (d/"a.py").write_text("revision = 'same'\\ndown_revision = None\\nop.execute(f'SELECT {x}')")
    (d/"b.py").write_text("revision = 'same'\\ndown_revision = None")
    monkeypatch.setattr(dr.shutil,"which",lambda _:None)
    r=dr.scan(str(tmp_path),"x")
    assert any("Duplicate Alembic" in f.title for f in r.findings)
    assert any("Dynamic SQL" in f.title for f in r.findings)

def test_external_database_host_rejected(monkeypatch):
    monkeypatch.setenv("DATABASE_URL","postgresql://user:pass@db.example.com/app")
    monkeypatch.delenv("DATABASE_TEST_ALLOWED_HOSTS",raising=False)
    ok,reason=dr._db_url_allowed()
    assert not ok and "not allow-listed" in reason

def test_local_database_allowed(monkeypatch):
    monkeypatch.setenv("DATABASE_URL","postgresql://sentinel:sentinel@localhost:5432/sentinel")
    ok,_=dr._db_url_allowed()
    assert ok

def test_alembic_config_is_discovered(tmp_path,monkeypatch):
    (tmp_path/"alembic.ini").write_text("[alembic]\nscript_location = alembic\n")
    monkeypatch.setattr(dr.shutil,"which",lambda name:None)
    r=dr.scan(str(tmp_path),"x")
    assert states(r)["alembic"]=="skipped"
    assert "Alembic CLI" in next(x.reason for x in r.tool_executions if x.tool_name=="alembic")

def test_orchestrator_profiles():
    import orchestrator
    assert orchestrator.PROFILES["database"] == [orchestrator.database_runner]
    assert orchestrator.database_runner in orchestrator.PROFILES["full"]
