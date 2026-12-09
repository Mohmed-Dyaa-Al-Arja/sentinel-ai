"""Built-in lightweight analyzer (stand-in when no Agent service is configured).

Static text inspection only. It never executes project files. Findings are
labelled as *potential* issues; secrets are always masked.
"""
import re
from datetime import datetime, timezone
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
MAX_FILE = 1_000_000
CODE_EXT = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".php", ".rb", ".go"}

SECRET_RULES = [
    ("AWS access key ID", re.compile(r"AKIA[0-9A-Z]{16}"), "HIGH"),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"), "CRITICAL"),
    ("Hardcoded credential assignment",
     re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token)\b\s*[=:]\s*['\"]([^'\"\s]{6,})['\"]"), "HIGH"),
]
SAST_RULES = [
    ("Use of eval()", re.compile(r"\beval\s*\("), "MEDIUM", "CWE-95",
     "Avoid eval on dynamic data; use safe parsers such as ast.literal_eval or json."),
    ("Possible SQL built from string concatenation/format",
     re.compile(r"(?i)(execute|query)\s*\(\s*(f['\"].*(select|insert|update|delete)|['\"].*(select|insert|update|delete).*['\"]\s*(\+|%))"),
     "HIGH", "CWE-89", "Use parameterized queries instead of building SQL strings."),
    ("subprocess/os.system with shell", re.compile(r"(os\.system\(|shell\s*=\s*True)"), "MEDIUM", "CWE-78",
     "Pass argument lists without shell=True and validate inputs."),
]


def mask(v: str) -> str:
    return v[:2] + "*" * 6 if len(v) > 4 else "****"


def _files(root: Path):
    for p in root.rglob("*"):
        if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS) and p.stat().st_size <= MAX_FILE:
            yield p


def _fid(tool, rule, path, line):
    return f"{tool}:{rule}:{path}:{line}".replace(" ", "_")[:190]


def _scan_secrets(root: Path):
    out = []
    for p in _files(root):
        try:
            lines = p.read_text(errors="ignore").splitlines()
        except OSError:
            continue
        rel = str(p.relative_to(root))
        for i, line in enumerate(lines, 1):
            for title, rx, sev in SECRET_RULES:
                m = rx.search(line)
                if m:
                    val = m.group(m.lastindex) if m.lastindex else m.group(0)
                    out.append({
                        "id": _fid("secrets", title, rel, i), "title": f"Potential secret: {title}",
                        "severity": sev, "source_tool": "builtin-secrets", "category": "SECRETS",
                        "cwe": "CWE-798", "cve": None, "cvss": None, "file_path": rel,
                        "line_start": i, "line_end": i,
                        "description": "A value that looks like a credential is stored in source. Needs manual confirmation.",
                        "evidence": f"matched value (masked): {mask(val)}",
                        "recommendation": "Remove it from the repo, rotate it, and load it from environment variables.",
                        "references": ["https://cwe.mitre.org/data/definitions/798.html"]})
    return out


def _scan_code(root: Path):
    out = []
    for p in _files(root):
        if p.suffix not in CODE_EXT:
            continue
        try:
            lines = p.read_text(errors="ignore").splitlines()
        except OSError:
            continue
        rel = str(p.relative_to(root))
        for i, line in enumerate(lines, 1):
            for title, rx, sev, cwe, rec in SAST_RULES:
                if rx.search(line):
                    out.append({
                        "id": _fid("sast", title, rel, i), "title": f"Potential issue: {title}",
                        "severity": sev, "source_tool": "builtin-sast", "category": "SAST",
                        "cwe": cwe, "cve": None, "cvss": None, "file_path": rel,
                        "line_start": i, "line_end": i,
                        "description": "Pattern match only (not a proven vulnerability). Review the code path.",
                        "evidence": line.strip()[:200], "recommendation": rec, "references": []})
    return out


def _scan_deps(root: Path):
    out = []
    for p in _files(root):
        if p.name != "requirements.txt":
            continue
        rel = str(p.relative_to(root))
        for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
            s = line.strip()
            if s and not s.startswith(("#", "-")) and "==" not in s:
                out.append({
                    "id": _fid("deps", "unpinned", rel, i), "title": f"Unpinned dependency: {s.split('[')[0][:60]}",
                    "severity": "INFO", "source_tool": "builtin-deps", "category": "SCA",
                    "cwe": None, "cve": None, "cvss": None, "file_path": rel, "line_start": i, "line_end": i,
                    "description": "Version is not pinned, so vulnerability checks and builds are not reproducible. No CVE lookup was done.",
                    "evidence": s, "recommendation": "Pin exact versions and run OSV.dev checks.", "references": []})
    return out


TOOLS = {
    "code": ("builtin-sast", _scan_code, "Source files detected; scan for risky code patterns."),
    "dependencies": ("builtin-deps", _scan_deps, "Check dependency manifests for unpinned versions."),
    "secrets": ("builtin-secrets", _scan_secrets, "Look for hardcoded credentials (values masked)."),
}


def analyze(project_path: str, scan_profile: str, progress, should_cancel=None) -> dict:
    root = Path(project_path)
    if not root.is_dir():
        raise FileNotFoundError("Project files not found")
    names = ["secrets", "dependencies"] if scan_profile == "quick" else list(TOOLS)
    if scan_profile == "code_only":
        names = ["code", "secrets"]
    progress("planning", 10, [TOOLS[n][0] for n in names])
    findings, execs, cancelled = [], [], False
    for k, n in enumerate(names):
        tool, fn, why = TOOLS[n]
        if should_cancel and should_cancel():
            cancelled = True
            execs += [{"tool_name": TOOLS[r][0], "status": "skipped", "reason": "cancelled by the user",
                       "findings_count": 0, "error_message": None, "started_at": None, "finished_at": None}
                      for r in names[k:]]
            break
        progress(f"running {tool}", 20 + int(70 * k / len(names)), [TOOLS[x][0] for x in names])
        t0 = datetime.now(timezone.utc)
        try:
            res = fn(root)
            findings += res
            st, err = "success", None
        except Exception:  # one tool failing must not fail the scan
            res, st, err = [], "failed", "Tool failed while scanning"
        execs.append({"tool_name": tool, "status": st, "reason": why, "findings_count": len(res),
                      "error_message": err, "started_at": t0, "finished_at": datetime.now(timezone.utc)})
    seen, uniq = set(), []
    for f in findings:
        if f["id"] not in seen:
            seen.add(f["id"])
            uniq.append(f)
    return {"status": "cancelled" if cancelled else "completed", "selected_tools": [TOOLS[n][0] for n in names],
            "tool_executions": execs, "findings": uniq}
