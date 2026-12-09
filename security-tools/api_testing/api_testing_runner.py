"""API test runner for Postman/Newman, Bruno, REST Assured, Dredd, Schemathesis and ZAP.

Only explicitly configured test assets are executed. Dynamic HTTP tests require an
explicit API_BASE_URL whose host is localhost or in API_TEST_ALLOWED_TARGETS.
ZAP API integration is passive-only; this runner never starts an active scan.
"""
from __future__ import annotations
import json, os, shutil, subprocess
from pathlib import Path
from urllib.parse import urlparse
from common import proc
from common.models import Finding, ScanResult, ToolExecution, now

TOOL = "api-testing"
IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build", ".next", ".pytest_cache", ".tox", ".nox", "target", ".gradle", "coverage"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
OPENAPI_NAMES = {"openapi.json", "openapi.yaml", "openapi.yml", "swagger.json", "swagger.yaml", "swagger.yml"}

def _walk(root: Path):
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in IGNORED and not (Path(base) / d).is_symlink()]
        for name in files:
            p = Path(base) / name
            if not p.is_symlink(): yield p

def _execution(result, name, status, reason, count=0, error=None, started=None):
    result.tool_executions.append(ToolExecution(name, status, reason, count, error, started or now(), now()))

def _finding(name, output):
    return Finding(title=f"{name} API tests failed", severity="HIGH", source_tool=TOOL, category="DAST",
        description="A configured API test or contract check failed.", evidence=output[-3000:],
        recommendation="Review the failing API assertion, contract mismatch, or server response.")

def _allowed_target(value):
    if not value: return None
    parsed = urlparse(value)
    allowed = LOCAL_HOSTS | {x.strip().lower() for x in os.environ.get("API_TEST_ALLOWED_TARGETS", "").split(",") if x.strip()}
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.hostname.lower() not in allowed: return None
    return value.rstrip("/")

def _run(result, root, name, cmd, timeout):
    started = now()
    try:
        completed = proc.run(cmd, timeout=timeout, scan_id=result.scan_id, cwd=str(root))
        output = (completed.stdout or "") + ("\n" + completed.stderr if completed.stderr else "")
        if completed.returncode:
            result.findings.append(_finding(name, f"exit_code={completed.returncode}\n{output}"))
            _execution(result, name, "findings", f"Command exited with code {completed.returncode}.", 1, started=started)
        else: _execution(result, name, "success", "Configured API test command completed successfully.", started=started)
        return completed
    except subprocess.TimeoutExpired:
        _execution(result, name, "timeout", f"Command exceeded {timeout}s.", error="timeout", started=started)
    except Exception as exc:
        _execution(result, name, "failed", "API test command could not run.", error=str(exc)[:1000], started=started)
    return None

def _manifest(root):
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
        return {**data.get("dependencies", {}), **data.get("devDependencies", {})}, data.get("scripts", {})
    except (OSError, json.JSONDecodeError, AttributeError, TypeError): return {}, {}

def _openapi_files(files):
    found = []
    for p in files:
        if p.name.lower() in OPENAPI_NAMES: found.append(p)
        elif p.suffix.lower() in {".json", ".yaml", ".yml"} and p.stat().st_size <= 5_000_000:
            try:
                raw = p.read_text(encoding="utf-8", errors="ignore")[:200_000]
                if '"openapi"' in raw or "openapi:" in raw or '"swagger"' in raw or "swagger:" in raw: found.append(p)
            except OSError: pass
    return sorted(set(found))

def _collection_files(files):
    out = []
    for p in files:
        if p.suffix.lower() != ".json" or p.stat().st_size > 10_000_000: continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("info"), dict) and isinstance(data.get("item"), list): out.append(p)
        except (OSError, json.JSONDecodeError): pass
    return out

def _bruno_dirs(files):
    return sorted({p.parent for p in files if p.name.lower() in {"bruno.json", "collection.bru"}})

def _java_rest_assured(root, files):
    pom, gradle_file, gradle_kts = root / "pom.xml", root / "build.gradle", root / "build.gradle.kts"
    declared = False
    if pom.exists():
        try: declared = "rest-assured" in pom.read_text(encoding="utf-8", errors="ignore").lower()
        except OSError: pass
        tests = any("test" in p.parts and p.suffix == ".java" for p in files)
        mvnw = root / "mvnw"
        if declared and tests and (mvnw.exists() or shutil.which("mvn")):
            return True, [str(mvnw) if mvnw.exists() else shutil.which("mvn"), "-B", "-DskipTests=false", "test"]
    if gradle_file.exists() or gradle_kts.exists():
        build = gradle_file if gradle_file.exists() else gradle_kts
        try: declared = "rest-assured" in build.read_text(encoding="utf-8", errors="ignore").lower()
        except OSError: pass
        tests = any("test" in p.parts and p.suffix == ".java" for p in files)
        wrapper, binary = root / "gradlew", shutil.which("gradle")
        if declared and tests and (wrapper.exists() or binary): return True, [str(wrapper) if wrapper.exists() else binary, "test", "--no-daemon"]
    return declared, None

def scan(project_path: str, scan_id: str, timeout: int = 300, **_) -> ScanResult:
    root = Path(project_path).resolve(); result = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    if not root.is_dir():
        _execution(result, TOOL, "failed", "Project path is not a directory.", error="invalid project path"); return result
    files = list(_walk(root)); target = _allowed_target(os.environ.get("API_BASE_URL"))
    collections, bruno_dirs, openapi = _collection_files(files), _bruno_dirs(files), _openapi_files(files)
    apib = next((p for p in files if p.suffix.lower() == ".apib"), None); executed = False

    newman = shutil.which("newman")
    if collections:
        if not target: _execution(result, "postman-newman", "skipped", "Postman collection found, but API_BASE_URL is missing or not allow-listed.")
        elif not newman: _execution(result, "postman-newman", "skipped", "Postman collection found, but Newman CLI is not installed.")
        else:
            for collection in collections: _run(result, root, "postman-newman", [newman, "run", str(collection), "--env-var", f"baseUrl={target}"], timeout)
            executed = True
    else: _execution(result, "postman-newman", "skipped", "No Postman collection JSON detected.")

    bru = shutil.which("bru")
    if bruno_dirs:
        if not target: _execution(result, "bruno-cli", "skipped", "Bruno collection found, but API_BASE_URL is missing or not allow-listed.")
        elif not bru: _execution(result, "bruno-cli", "skipped", "Bruno collection found, but Bruno CLI is not installed.")
        else:
            for folder in bruno_dirs: _run(result, root, "bruno-cli", [bru, "run", str(folder), "--env-var", f"baseUrl={target}"], timeout)
            executed = True
    else: _execution(result, "bruno-cli", "skipped", "No Bruno collection detected.")

    dredd = shutil.which("dredd")
    if apib:
        if not target: _execution(result, "dredd", "skipped", "API Blueprint found, but API_BASE_URL is missing or not allow-listed.")
        elif not dredd: _execution(result, "dredd", "skipped", "API Blueprint found, but Dredd CLI is not installed.")
        else: _run(result, root, "dredd", [dredd, str(apib), target], timeout); executed = True
    else: _execution(result, "dredd", "skipped", "No .apib API Blueprint detected.")

    st = shutil.which("st") or shutil.which("schemathesis")
    if openapi:
        if not target: _execution(result, "schemathesis", "skipped", "OpenAPI/Swagger schema found, but API_BASE_URL is missing or not allow-listed.")
        elif not st: _execution(result, "schemathesis", "skipped", "OpenAPI/Swagger schema found, but Schemathesis CLI is not installed.")
        else:
            for schema in openapi: _run(result, root, "schemathesis", [st, "run", str(schema), "--url", target], timeout)
            executed = True
    else: _execution(result, "schemathesis", "skipped", "No OpenAPI/Swagger schema detected.")

    rest_declared, rest_cmd = _java_rest_assured(root, files)
    if rest_cmd: _run(result, root, "rest-assured", rest_cmd, timeout); executed = True
    elif rest_declared: _execution(result, "rest-assured", "skipped", "REST Assured is declared, but Maven/Gradle and Java API test sources are not both available.")
    else: _execution(result, "rest-assured", "skipped", "REST Assured dependency not detected.")

    zap_api, spec_url = os.environ.get("ZAP_API_URL"), os.environ.get("ZAP_OPENAPI_URL")
    if zap_api and spec_url:
        if not target: _execution(result, "zap-api-passive", "skipped", "ZAP API scan requires an explicitly allow-listed API_BASE_URL.")
        else:
            try:
                from zap.zap_client import ZapClient, check_target
                check_target(target); check_target(spec_url)
                findings = ZapClient(base=zap_api).scan_openapi_passive(target, spec_url, max_seconds=min(timeout, 180))
                result.findings.extend(findings)
                _execution(result, "zap-api-passive", "findings" if findings else "success", f"ZAP OpenAPI passive scan completed; {len(findings)} alert(s).", len(findings)); executed = True
            except Exception as exc: _execution(result, "zap-api-passive", "failed", "ZAP API passive scan could not complete.", error=str(exc)[:1000])
    else: _execution(result, "zap-api-passive", "skipped", "Set ZAP_API_URL and ZAP_OPENAPI_URL to enable the passive OpenAPI scan.")

    if not executed and not any(x.status in {"failed", "timeout", "findings"} for x in result.tool_executions):
        _execution(result, TOOL, "skipped", "No configured API test assets were executable in this project.")
    return result
