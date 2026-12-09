"""Language-aware, read-only static quality checks.

The runner never installs tools or executes project code. It invokes only locally
installed analyzers, records unavailable/inapplicable tools as skipped, and keeps
one tool failure from interrupting the remaining checks.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from common import proc
from common.exceptions import ToolError, ToolTimeout
from common.models import Finding, ScanResult, ToolExecution, now
from common.normalize import normalize_severity

TOOL = "code-quality"
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", "dist", "build", ".next", "coverage"}
PY_TOOLS = ("ruff", "pylint", "flake8", "mypy", "pyright", "bandit")
JS_TOOLS = ("eslint", "prettier", "biome")
JAVA_TOOLS = ("pmd", "checkstyle", "spotbugs")


def _files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS)]


def detect_languages(root: Path) -> set[str]:
    suffixes = {p.suffix.lower() for p in _files(root)}
    found = set()
    if ".py" in suffixes: found.add("python")
    if suffixes & {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}: found.add("javascript")
    if ".java" in suffixes: found.add("java")
    return found


def _binary(name: str) -> str | None:
    found = shutil.which(name)
    if found: return found
    if name in {"ruff", "pylint", "mypy", "pyright", "bandit"}:
        candidate = Path(sys.executable).with_name(name + (".exe" if os.name == "nt" else ""))
        if candidate.exists(): return str(candidate)
    return None


def _rel(root: Path, raw: str | None) -> str | None:
    if not raw: return None
    p = Path(raw)
    try:
        return str(p.resolve().relative_to(root.resolve()))
    except (ValueError, OSError):
        return raw


def _finding(root: Path, tool: str, title: str, severity: str, path: str | None,
             line: int | None, column: int | None, message: str, rule: str | None = None) -> Finding:
    return Finding(title=(f"{rule}: " if rule else "") + title[:240],
                   severity=normalize_severity(severity, "MEDIUM"), source_tool=tool,
                   category="SAST", file_path=_rel(root, path), line_start=line,
                   description=message[:1200], evidence=(f"rule={rule}; column={column}" if rule or column else ""),
                   recommendation="Review the reported issue and apply the tool's recommended fix.")


def _parse_json(tool: str, data: object, root: Path) -> list[Finding]:
    rows = []
    if tool == "ruff" and isinstance(data, list):
        for x in data:
            loc=x.get("location") or {}; rows.append(_finding(root,tool,x.get("message","Ruff issue"),"MEDIUM",x.get("filename"),loc.get("row"),loc.get("column"),x.get("message",""),x.get("code")))
    elif tool == "pylint" and isinstance(data, list):
        for x in data:
            sev={"fatal":"CRITICAL","error":"HIGH","warning":"MEDIUM","refactor":"LOW","convention":"INFO"}.get(x.get("type"),"MEDIUM")
            rows.append(_finding(root,tool,x.get("message","Pylint issue"),sev,x.get("path"),x.get("line"),x.get("column"),x.get("message",""),x.get("message-id")))
    elif tool == "bandit" and isinstance(data, dict):
        for x in data.get("results",[]):
            rows.append(_finding(root,tool,x.get("test_name","Bandit issue"),x.get("issue_severity","MEDIUM"),x.get("filename"),x.get("line_number"),None,x.get("issue_text",""),x.get("test_id")))
    elif tool == "eslint" and isinstance(data, list):
        for f in data:
            for x in f.get("messages",[]):
                sev={2:"HIGH",1:"MEDIUM",0:"INFO"}.get(x.get("severity"),"MEDIUM")
                rows.append(_finding(root,tool,x.get("message","ESLint issue"),sev,f.get("filePath"),x.get("line"),x.get("column"),x.get("message",""),x.get("ruleId")))
    elif tool == "pyright" and isinstance(data, dict):
        for x in data.get("generalDiagnostics",[]):
            if x.get("rule") in ("reportMissingImports","reportMissingModuleSource"): continue
            r=x.get("range",{}).get("start",{})
            rows.append(_finding(root,tool,x.get("message","Pyright issue"),x.get("severity","error"),x.get("file"),int(r.get("line",0))+1,int(r.get("character",0))+1,x.get("message",""),x.get("rule")))
    elif tool == "biome" and isinstance(data, dict):
        for f in data.get("diagnostics",[]):
            loc=f.get("location",{}); span=loc.get("span",{}); path=loc.get("path",{}).get("file")
            msg=f.get("description", "Biome issue")
            # Biome's JSON span is byte-based; do not invent line numbers.
            rows.append(_finding(root,tool,msg,"MEDIUM",path,None,None,msg,f.get("category")))
    elif tool == "pmd" and isinstance(data, dict):
        for file_entry in data.get("files",[]):
            for v in file_entry.get("violations",[]):
                priority=v.get("priority",3)
                sev={1:"HIGH",2:"MEDIUM",3:"LOW",4:"INFO",5:"INFO"}.get(priority,"MEDIUM")
                msg=v.get("description", "PMD violation")
                rows.append(_finding(root,tool,msg,sev,file_entry.get("filename"),v.get("beginline"),v.get("begincolumn"),msg,v.get("rule")))
    return rows


def _parse_text(tool: str, output: str, root: Path) -> list[Finding]:
    rows=[]
    # mypy/flake8 common `path:line:column: message` formats
    for line in output.splitlines():
        m=re.match(r"^(.*?):(\d+)(?::(\d+))?:\s*(.*)$", line)
        if not m: continue
        path, ln, col, msg=m.groups()
        code = msg.split(":",1)[0] if ":" in msg else None
        rows.append(_finding(root,tool,msg,"MEDIUM",path,int(ln),int(col) if col else None,msg,code))
    return rows


def _commands(root: Path, languages: set[str]) -> list[tuple[str, list[str], str]]:
    cmds=[]
    if "python" in languages:
        if _binary("ruff"): cmds.append(("ruff",[_binary("ruff"),"check","--output-format","json",str(root)],"json"))
        if _binary("pylint"): cmds.append(("pylint",[_binary("pylint"),"--rcfile",os.devnull,"--recursive=y","--disable=import-error,no-name-in-module","--output-format=json",str(root)],"json"))
        if _binary("flake8"): cmds.append(("flake8",[_binary("flake8"),"--format=%(path)s:%(row)d:%(col)d: %(code)s: %(text)s",str(root)],"text"))
        if _binary("mypy"): cmds.append(("mypy",[_binary("mypy"),"--show-column-numbers","--no-error-summary",str(root)],"text"))
        if _binary("pyright"): cmds.append(("pyright",[_binary("pyright"),"--outputjson",str(root)],"json"))
        if _binary("bandit"): cmds.append(("bandit",[_binary("bandit"),"-r",str(root),"-f","json","-q"],"json"))
    if "javascript" in languages:
        if _binary("eslint"): cmds.append(("eslint",[_binary("eslint"),"--format","json",str(root)],"json"))
        if _binary("prettier"): cmds.append(("prettier",[_binary("prettier"),"--check",str(root)],"text"))
        if _binary("biome"): cmds.append(("biome",[_binary("biome"),"check","--reporter=json",str(root)],"json"))
    if "java" in languages:
        if _binary("pmd"): cmds.append(("pmd",[_binary("pmd"),"check","-d",str(root),"-R","category/java/bestpractices.xml","-f","json"],"json"))
        if _binary("checkstyle"):
            cfg=os.getenv("CHECKSTYLE_CONFIG")
            if cfg and Path(cfg).is_file(): cmds.append(("checkstyle",[_binary("checkstyle"),"-f","xml","-c",cfg,str(root)],"xml"))
        # SpotBugs analyzes compiled bytecode, never source trees. Require an explicit classes path.
        classes=os.getenv("SPOTBUGS_CLASSES")
        if classes and Path(classes).is_dir() and _binary("spotbugs"):
            cmds.append(("spotbugs",[_binary("spotbugs"),"-textui","-xml:withMessages",classes],"xml"))
    # SonarScanner is opt-in: it requires a configured server and project key.
    if os.getenv("SONAR_HOST_URL") and os.getenv("SONAR_PROJECT_KEY") and _binary("sonar-scanner"):
        cmds.append(("sonarqube",[_binary("sonar-scanner"),f"-Dsonar.projectKey={os.environ['SONAR_PROJECT_KEY']}",f"-Dsonar.host.url={os.environ['SONAR_HOST_URL']}",f"-Dsonar.sources={root}"],"text"))
    return cmds


def scan(project_path: str, scan_id: str, timeout: int = 180, **_) -> ScanResult:
    start=now(); root=Path(project_path).resolve(); result=ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    if not root.is_dir():
        result.tool_executions.append(ToolExecution(TOOL,"failed","project_path is not a directory",0,"invalid project path",start,now())); return result
    langs=detect_languages(root)
    if not langs:
        result.tool_executions.append(ToolExecution(TOOL,"skipped","No supported Python, JavaScript/TypeScript, or Java source files detected",0,None,start,now())); return result
    specs=_commands(root,langs); by_name={x[0]:x for x in specs}
    applicable=[]
    if "python" in langs: applicable += list(PY_TOOLS)
    if "javascript" in langs: applicable += list(JS_TOOLS)
    if "java" in langs: applicable += list(JAVA_TOOLS)
    applicable.append("sonarqube")
    for name in dict.fromkeys(applicable):
        t0=now()
        if name not in by_name:
            reason="SonarQube requires SONAR_HOST_URL, SONAR_PROJECT_KEY and sonar-scanner" if name=="sonarqube" else f"{name} CLI is not installed or required configuration is missing"
            result.tool_executions.append(ToolExecution(name,"skipped",reason,0,None,t0,now())); continue
        _,cmd,fmt=by_name[name]
        try:
            p=proc.run(cmd,timeout=timeout,scan_id=scan_id)
            output=p.stdout or ""
            if fmt=="json":
                try: findings=_parse_json(name,json.loads(output or "{}"),root)
                except json.JSONDecodeError as exc: raise ToolError(f"{name} returned invalid JSON") from exc
            elif fmt=="xml":
                findings=[]
                try:
                    doc=ET.fromstring(output)
                    for node in doc.iter():
                        if node.tag.lower().endswith(("error","violation","buginstance")):
                            findings.append(_finding(root,name,node.attrib.get("message",node.attrib.get("type",name)),"MEDIUM",node.attrib.get("file"),int(node.attrib["line"]) if node.attrib.get("line","").isdigit() else None,None,ET.tostring(node,encoding="unicode")[:500],node.attrib.get("source")))
                except ET.ParseError: raise ToolError(f"{name} returned invalid XML")
            else:
                findings=_parse_text(name,output+"\n"+(p.stderr or ""),root)
                if name=="prettier" and p.returncode:
                    for ln in (output+p.stderr).splitlines():
                        if "[warn]" in ln: findings.append(_finding(root,name,"File is not formatted","LOW",ln.replace("[warn] ",""),None,None,ln))
            # Ruff, Pylint, ESLint and similar use non-zero to indicate findings.
            if p.returncode not in (0,1,2) and not findings:
                raise ToolError(f"{name} exited with code {p.returncode}: {(p.stderr or output)[:300]}")
            result.findings.extend(findings)
            reason = ("Analysis submitted to SonarQube; server-side issue import is not yet connected" if name == "sonarqube"
                      else f"Completed; {len(findings)} finding(s)")
            result.tool_executions.append(ToolExecution(name,"success",reason,len(findings),None,t0,now()))
        except subprocess.TimeoutExpired:
            result.tool_executions.append(ToolExecution(name,"timeout",f"{name} exceeded {timeout}s",0,"timeout",t0,now()))
        except Exception as exc:
            result.tool_executions.append(ToolExecution(name,"failed",f"{name} failed",0,str(exc)[:500],t0,now()))
    result.findings.sort(key=lambda f: (f.severity, f.file_path or "", f.line_start or 0))
    return result
