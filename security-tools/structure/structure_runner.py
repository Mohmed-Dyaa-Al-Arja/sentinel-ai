"""Read-only project structure, duplication, dependency and documentation analysis."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from common import proc
from common.models import Finding, ScanResult, ToolExecution, now

TOOL = "project-structure"
SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build",
    ".next", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "coverage",
    ".idea", ".vscode", "vendor", "target", ".gradle",
}
SOURCE_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".cs",
    ".php", ".rb", ".cpp", ".c", ".h", ".hpp", ".swift", ".kt",
}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_FILES = 100_000


def _walk(root: Path):
    count = 0
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".venv"))
        current_path = Path(current)
        for name in sorted(files):
            p = current_path / name
            try:
                if p.is_symlink() or not p.is_file():
                    continue
                count += 1
                if count > MAX_FILES:
                    return
                yield p
            except OSError:
                continue


def _finding(root: Path, tool: str, title: str, severity: str, path: Path | None = None,
             line: int | None = None, evidence: str = "", recommendation: str = "") -> Finding:
    rel = None
    if path is not None:
        try:
            rel = path.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            rel = str(path)
    return Finding(title=title, severity=severity, source_tool=tool, category="SAST",
                   file_path=rel, line_start=line, description=title,
                   evidence=evidence[:1000], recommendation=recommendation)


def analyze_folder(root: Path) -> list[Finding]:
    """Conservative custom analyzer: no deletion, imports, or source execution."""
    findings: list[Finding] = []
    files = list(_walk(root))
    if len(files) >= MAX_FILES:
        findings.append(_finding(root, "custom-folder-analyzer",
            f"File traversal reached safety cap ({MAX_FILES})", "INFO",
            evidence="Analysis was capped to avoid unbounded traversal."))

    by_hash: dict[str, list[Path]] = defaultdict(list)
    empty_dirs = []
    for current, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".venv")]
        if Path(current) != root and not dirs and not names:
            empty_dirs.append(Path(current))
    for p in files:
        try:
            stat = p.stat()
            if stat.st_size == 0 and p.suffix.lower() in SOURCE_EXTS:
                findings.append(_finding(root, "custom-folder-analyzer",
                    "Empty source file", "LOW", p,
                    recommendation="Remove it if accidental, or add the intended implementation."))
            if stat.st_size > MAX_FILE_BYTES and p.suffix.lower() in SOURCE_EXTS:
                findings.append(_finding(root, "custom-folder-analyzer",
                    "Large source file (>2 MiB)", "LOW", p,
                    evidence=f"{stat.st_size} bytes",
                    recommendation="Consider splitting large modules into focused components."))
            if p.name.lower() in {"desktop.ini", "thumbs.db", ".ds_store"}:
                findings.append(_finding(root, "custom-folder-analyzer",
                    "Operating-system metadata inside project", "INFO", p,
                    recommendation="Exclude local OS metadata from version control."))
            if stat.st_size <= MAX_FILE_BYTES and stat.st_size > 0:
                h = hashlib.sha256()
                with p.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(65536), b""):
                        h.update(chunk)
                by_hash[h.hexdigest()].append(p)
        except OSError:
            continue

    for group in by_hash.values():
        if len(group) > 1:
            paths = sorted(group)
            for duplicate in paths[1:]:
                findings.append(_finding(root, "custom-folder-analyzer",
                    "Exact duplicate file content", "LOW", duplicate,
                    evidence="Same SHA-256 content as: " + ", ".join(
                        x.relative_to(root).as_posix() for x in paths[:5]),
                    recommendation="Review whether the duplicate should be consolidated."))

    for d in empty_dirs[:100]:
        findings.append(_finding(root, "custom-folder-analyzer",
            "Empty directory", "INFO", d,
            recommendation="Remove it if it is not an intentional placeholder."))

    # Flag common generated/vendor folders only when they are tracked as project content.
    for p in files:
        if p.name in {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock",
                      "Pipfile.lock", "uv.lock", "Cargo.lock", "go.sum"}:
            continue
        if p.name.lower() in {"readme", "license", "changelog", "contributing"} and not p.suffix:
            continue
        if p.suffix.lower() in {".pyc", ".pyo"}:
            findings.append(_finding(root, "custom-folder-analyzer",
                "Compiled Python artifact in source tree", "LOW", p,
                recommendation="Exclude __pycache__ and compiled Python files via .gitignore."))

    return findings


def _binary(name: str) -> str | None:
    return shutil.which(name)


def _has(root: Path, names: tuple[str, ...]) -> bool:
    return any((root / n).exists() for n in names)


def _tools(root: Path) -> list[tuple[str, list[str], str, str]]:
    """Return (name, command, parser, output-file-mode)."""
    specs = []
    if _binary("jscpd") and any(p.suffix.lower() in SOURCE_EXTS for p in _walk(root)):
        specs.append(("jscpd", [_binary("jscpd"), str(root), "--reporters", "json",
                               "--output", tempfile.mkdtemp(prefix="sentinel-jscpd-")],
                      "jscpd", "jscpd"))
    if _binary("vulture") and any(p.suffix == ".py" for p in _walk(root)):
        specs.append(("vulture", [_binary("vulture"), str(root), "--min-confidence", "80"],
                      "vulture", ""))
    if _binary("deptry") and _has(root, ("pyproject.toml", "requirements.txt", "setup.py")):
        deptry_report = tempfile.mktemp(prefix="sentinel-deptry-", suffix=".json")
        specs.append(("deptry", [_binary("deptry"), str(root), "--json-output", deptry_report],
                      "deptry", deptry_report))
    if _binary("depcheck") and (root / "package.json").exists():
        specs.append(("depcheck", [_binary("depcheck"), str(root), "--json"],
                      "depcheck", ""))
    if _binary("knip") and (root / "package.json").exists():
        specs.append(("knip", [_binary("knip"), "--directory", str(root), "--reporter", "json"],
                      "knip", ""))
    if _binary("madge") and any(p.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"} for p in _walk(root)):
        specs.append(("madge", [_binary("madge"), "--json", str(root)],
                      "madge", ""))
    if _binary("depcruise") and any(p.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"} for p in _walk(root)):
        specs.append(("dependency-cruiser", [_binary("depcruise"), "--output-type", "json", str(root)],
                      "depcruise", ""))
    if _binary("cloc"):
        specs.append(("cloc", [_binary("cloc"), "--json", "--quiet", str(root)], "cloc", ""))
    if _binary("tokei"):
        specs.append(("tokei", [_binary("tokei"), "--output", "json", str(root)], "tokei", ""))
    if _binary("yamllint") and any(p.suffix.lower() in {".yaml", ".yml"} for p in _walk(root)):
        specs.append(("yamllint", [_binary("yamllint"), "-f", "parsable", str(root)],
                      "yamllint", ""))
    if _binary("markdownlint") and any(p.suffix.lower() in {".md", ".markdown"} for p in _walk(root)):
        specs.append(("markdownlint", [_binary("markdownlint"), "--json", str(root)],
                      "markdownlint", ""))
    schemas = [p for p in _walk(root) if p.name.endswith((".schema.json", ".schema.yaml", ".schema.yml"))]
    json_files = [p for p in _walk(root) if p.suffix.lower() == ".json" and p not in schemas]
    if _binary("check-jsonschema") and schemas and json_files:
        # Use one schema only when its filename clearly describes the instance set.
        schema = next((s for s in schemas if "config" in s.name.lower()), schemas[0])
        specs.append(("check-jsonschema", [_binary("check-jsonschema"), "--schemafile", str(schema),
                                            *[str(p) for p in json_files[:200]]],
                      "check-jsonschema", ""))
    return specs


def _parse(root: Path, name: str, stdout: str, stderr: str) -> list[Finding]:
    findings: list[Finding] = []
    def add(title, path=None, line=None, evidence="", severity="LOW"):
        findings.append(_finding(root, name, str(title), severity,
                                 Path(path) if path else None, line, str(evidence)))
    if name in {"depcheck", "knip", "deptry", "check-jsonschema"}:
        try:
            data = json.loads(stdout or "{}")
        except json.JSONDecodeError:
            data = None
        if name == "depcheck" and isinstance(data, dict):
            for dep in data.get("dependencies", []):
                add(f"Unused npm dependency: {dep}", root / "package.json", evidence=dep)
            for dep in data.get("devDependencies", []):
                add(f"Unused npm devDependency: {dep}", root / "package.json", evidence=dep)
            for dep in data.get("missing", []):
                add(f"Missing npm dependency: {dep}", root / "package.json", evidence=dep, severity="MEDIUM")
        elif name == "knip" and isinstance(data, dict):
            for key in ("files", "dependencies", "devDependencies", "unlisted", "binaries", "exports", "types"):
                for item in data.get(key, []) if isinstance(data.get(key, []), list) else []:
                    if isinstance(item, dict):
                        add(f"Knip {key}: {item.get('name') or item.get('file') or item.get('symbol')}",
                            item.get("file"), item.get("line"), item)
                    else:
                        add(f"Knip {key}: {item}", evidence=item)
        elif name == "deptry":
            if isinstance(data, list):
                for item in data:
                    add(f"Dependency issue {item.get('error')}: {item.get('dependency')}",
                        item.get("module"), item.get("line"), item)
        elif name == "check-jsonschema":
            # check-jsonschema reports validation diagnostics as human-readable text.
            for line in (stdout + "\\n" + stderr).splitlines():
                if line.strip() and ("failed" in line.lower() or "error" in line.lower()
                                     or "does not match" in line.lower()):
                    add("JSON schema validation error", evidence=line, severity="MEDIUM")
    elif name in {"madge"}:
        try:
            data = json.loads(stdout or "{}")
            if isinstance(data, dict):
                for source, targets in data.items():
                    if targets is None:
                        add("Unresolved module dependency", source, evidence="Madge could not resolve imports.")
        except json.JSONDecodeError:
            pass
    elif name == "depcruise":
        try:
            data = json.loads(stdout or "{}")
            for item in data.get("modules", []):
                for violation in item.get("rules", []):
                    add(f"Dependency rule violation: {violation.get('name')}",
                        item.get("source"), evidence=violation)
        except (json.JSONDecodeError, AttributeError):
            pass
    elif name in {"cloc", "tokei"}:
        try:
            data = json.loads(stdout or "{}")
            total = data.get("SUM", data.get("Total", {})) if isinstance(data, dict) else {}
            if total:
                add(f"Project metrics: {total.get('nFiles', total.get('files', 'n/a'))} files; "
                    f"{total.get('code', total.get('code_lines', 'n/a'))} code lines",
                    severity="INFO", evidence=total)
        except json.JSONDecodeError:
            pass
    elif name == "jscpd":
        # jscpd writes a report file under --output; caller handles report path separately.
        pass
    elif name == "vulture":
        for line in stdout.splitlines():
            m = re.match(r"^(.*?):(\d+):\s*(.*)$", line)
            if m:
                add("Potential dead Python code: " + m.group(3), m.group(1), int(m.group(2)), line)
    elif name == "yamllint":
        for line in (stdout + "\n" + stderr).splitlines():
            m = re.match(r"^(.*?):(\d+):(\d+):\s*\[(\w+)\]\s*(.*)$", line)
            if m:
                add("YAML lint: " + m.group(5), m.group(1), int(m.group(2)), line,
                    "MEDIUM" if m.group(4) == "error" else "LOW")
    elif name == "markdownlint":
        try:
            data = json.loads(stdout or "[]")
            if isinstance(data, list):
                for item in data:
                    add("Markdown lint: " + str(item.get("ruleDescription") or item.get("ruleNames") or "issue"),
                        item.get("fileName"), item.get("lineNumber"), item)
            elif isinstance(data, dict):
                for file, items in data.items():
                    for item in items:
                        add("Markdown lint: " + str(item.get("ruleDescription") or item.get("ruleNames") or "issue"),
                            file, item.get("lineNumber"), item)
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass
    return findings


def scan(project_path: str, scan_id: str, timeout: int = 180, **_) -> ScanResult:
    started = now()
    root = Path(project_path).resolve()
    result = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    if not root.is_dir():
        result.tool_executions.append(ToolExecution(TOOL, "failed", "project_path is not a directory",
                                                    0, "invalid project path", started, now()))
        return result

    # dupeGuru is a desktop GUI application, not a supported headless scanner.
    # Do not install or launch its GUI in the container; the built-in analyzer covers exact duplicates.
    result.tool_executions.append(ToolExecution(
        "dupeGuru", "skipped",
        "dupeGuru is a desktop GUI application and has no supported headless CLI integration; "
        "exact duplicate files are checked by Custom Folder Analyzer.", 0, None, started, now()))

    custom_start = now()
    try:
        custom = analyze_folder(root)
        result.findings.extend(custom)
        result.tool_executions.append(ToolExecution("custom-folder-analyzer", "success",
            f"Read-only folder analysis completed; {len(custom)} finding(s)", len(custom),
            None, custom_start, now()))
    except Exception as exc:
        result.tool_executions.append(ToolExecution("custom-folder-analyzer", "failed",
            "Custom folder analysis failed", 0, str(exc)[:500], custom_start, now()))

    specs = _tools(root)
    names = [x[0] for x in specs]
    applicable = [
        ("jscpd", any(p.suffix.lower() in SOURCE_EXTS for p in _walk(root))),
        ("vulture", any(p.suffix == ".py" for p in _walk(root))),
        ("deptry", _has(root, ("pyproject.toml", "requirements.txt", "setup.py"))),
        ("depcheck", (root / "package.json").exists()),
        ("knip", (root / "package.json").exists()),
        ("madge", any(p.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"} for p in _walk(root))),
        ("dependency-cruiser", any(p.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"} for p in _walk(root))),
        ("cloc", True), ("tokei", True),
        ("check-jsonschema", any(p.name.endswith((".schema.json", ".schema.yaml", ".schema.yml")) for p in _walk(root))),
        ("yamllint", any(p.suffix.lower() in {".yaml", ".yml"} for p in _walk(root))),
        ("markdownlint", any(p.suffix.lower() in {".md", ".markdown"} for p in _walk(root))),
    ]
    by_name = {x[0]: x for x in specs}
    for name, applies in applicable:
        t0 = now()
        if not applies:
            result.tool_executions.append(ToolExecution(name, "skipped",
                "Not applicable: required source files or project manifest were not detected.",
                0, None, t0, now()))
            continue
        if name not in by_name:
            reason = "Required CLI is not installed."
            if name == "check-jsonschema":
                reason = "No compatible JSON schema and JSON instance files were found, or CLI is missing."
            result.tool_executions.append(ToolExecution(name, "skipped", reason, 0, None, t0, now()))
            continue
        _, cmd, parser, mode = by_name[name]
        try:
            completed = proc.run(cmd, timeout=timeout, scan_id=scan_id)
            stdout, stderr = completed.stdout or "", completed.stderr or ""
            if parser == "deptry" and mode:
                report_path = Path(mode)
                if report_path.exists():
                    stdout = report_path.read_text(encoding="utf-8", errors="replace")
                    report_path.unlink(missing_ok=True)
            if parser == "jscpd":
                report_dir = Path(cmd[cmd.index("--output") + 1])
                report = report_dir / "jscpd-report.json"
                if report.exists():
                    data = json.loads(report.read_text(encoding="utf-8"))
                    for item in data.get("duplicates", []):
                        first = item.get("firstFile", {})
                        second = item.get("secondFile", {})
                        path = second.get("name") or second.get("path")
                        result.findings.append(_finding(root, name, "Duplicated code block",
                            "LOW", Path(path) if path else None, second.get("start"),
                            json.dumps({"first": first, "second": second})[:1000],
                            "Consider extracting the repeated logic into a shared function or module."))
                shutil.rmtree(report_dir, ignore_errors=True)
                found = [f for f in result.findings if f.source_tool == name]
            else:
                found = _parse(root, name, stdout, stderr)
                result.findings.extend(found)
            # Lint/dead-code tools may return 1 when findings exist.
            if completed.returncode not in (0, 1, 2) and not found:
                raise RuntimeError(f"exit code {completed.returncode}: {(stderr or stdout)[:300]}")
            result.tool_executions.append(ToolExecution(name, "success",
                f"Completed; {len(found)} finding(s)", len(found), None, t0, now()))
        except subprocess.TimeoutExpired:
            result.tool_executions.append(ToolExecution(name, "timeout",
                f"{name} exceeded {timeout}s", 0, "timeout", t0, now()))
        except Exception as exc:
            result.tool_executions.append(ToolExecution(name, "failed",
                f"{name} failed", 0, str(exc)[:500], t0, now()))

    result.findings.sort(key=lambda f: (f.severity, f.file_path or "", f.line_start or 0))
    return result
