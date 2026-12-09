from pathlib import Path
from types import SimpleNamespace

from structure import structure_runner as sr


def test_custom_folder_analyzer_finds_exact_duplicates_and_empty_dirs(tmp_path):
    (tmp_path / "a.py").write_text("print('hello')\n")
    (tmp_path / "copy.py").write_text("print('hello')\n")
    (tmp_path / "empty").mkdir()
    findings = sr.analyze_folder(tmp_path)
    titles = [f.title for f in findings]
    assert "Exact duplicate file content" in titles
    assert "Empty directory" in titles
    assert all(f.category == "SAST" for f in findings)


def test_custom_folder_analyzer_ignores_generated_folders(tmp_path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "bad.py").write_text("")
    (tmp_path / "app.py").write_text("x = 1\n")
    findings = sr.analyze_folder(tmp_path)
    assert all(f.file_path != "node_modules/bad.py" for f in findings)


def test_invalid_project_path_is_failed(tmp_path):
    result = sr.scan(str(tmp_path / "missing"), "s")
    assert result.tool_executions[0].status == "failed"


def test_dupeguru_is_explicitly_skipped_and_custom_analyzer_runs(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x=1\n")
    monkeypatch.setattr(sr, "_tools", lambda root: [])
    result = sr.scan(str(tmp_path), "s")
    statuses = {x.tool_name: x.status for x in result.tool_executions}
    assert statuses["dupeGuru"] == "skipped"
    assert statuses["custom-folder-analyzer"] == "success"


def test_python_and_js_tools_are_skipped_when_not_installed(monkeypatch, tmp_path):
    (tmp_path / "app.py").write_text("x=1\n")
    (tmp_path / "package.json").write_text('{"name":"fixture"}')
    monkeypatch.setattr(sr, "_binary", lambda name: None)
    result = sr.scan(str(tmp_path), "s")
    statuses = {x.tool_name: x.status for x in result.tool_executions}
    assert statuses["vulture"] == "skipped"
    assert statuses["deptry"] == "skipped"
    assert statuses["depcheck"] == "skipped"
    assert statuses["knip"] == "skipped"


def test_vulture_parser_maps_file_and_line(tmp_path):
    findings = sr._parse(tmp_path, "vulture", "src/app.py:8: unused function 'old_api'", "")
    assert len(findings) == 1
    assert findings[0].file_path == "src/app.py"
    assert findings[0].line_start == 8


def test_yamllint_parser_maps_severity(tmp_path):
    findings = sr._parse(tmp_path, "yamllint",
                         "config.yml:3:2: [error] trailing spaces (trailing-spaces)", "")
    assert len(findings) == 1
    assert findings[0].severity == "MEDIUM"
    assert findings[0].line_start == 3


def test_orchestrator_has_structure_profile():
    import orchestrator
    assert orchestrator.PROFILES["structure"] == [orchestrator.structure_runner]
    assert orchestrator.structure_runner in orchestrator.PROFILES["full"]
