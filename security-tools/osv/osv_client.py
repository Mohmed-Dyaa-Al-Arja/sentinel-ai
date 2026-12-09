"""OSV.dev dependency scan: parse manifests (requirements.txt, package-lock.json) and query the OSV API."""
import json
import re
from pathlib import Path

import httpx

from common.exceptions import ToolError, ToolTimeout
from common.models import Finding, ScanResult, ToolExecution, now
from common.normalize import normalize_severity

TOOL = "osv"
API = "https://api.osv.dev/v1"
SKIP = {"node_modules", ".git", "venv", ".venv", "__pycache__"}
_REQ = re.compile(r"^\s*([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*==\s*([A-Za-z0-9_.\-+!]+)")


def find_manifests(root: Path) -> list[Path]:
    out = []
    for p in root.rglob("*"):
        if p.is_file() and p.name in ("requirements.txt", "package-lock.json") and not (set(p.relative_to(root).parts) & SKIP):
            out.append(p)
    return out


def parse_manifest(path: Path) -> list[dict]:
    deps = []
    if path.name == "requirements.txt":
        for i, line in enumerate(path.read_text(errors="ignore").splitlines(), 1):
            m = _REQ.match(line)
            if m:
                deps.append({"name": m.group(1), "version": m.group(2), "ecosystem": "PyPI", "line": i})
    else:
        try:
            data = json.loads(path.read_text(errors="ignore"))
        except json.JSONDecodeError as e:
            raise ToolError(f"invalid package-lock.json: {path.name}") from e
        if not isinstance(data, dict):
            raise ToolError(f"invalid package-lock.json structure: {path.name}")
        for key, meta in (data.get("packages") or {}).items():
            if key.startswith("node_modules/") and meta.get("version"):
                deps.append({"name": key.split("node_modules/")[-1], "version": meta["version"], "ecosystem": "npm", "line": None})
        if not deps:
            for name, meta in (data.get("dependencies") or {}).items():
                if meta.get("version"):
                    deps.append({"name": name, "version": meta["version"], "ecosystem": "npm", "line": None})
    return deps


def _query(client: httpx.Client, deps: list[dict]) -> list[list[str]]:
    ids = []
    for i in range(0, len(deps), 500):
        chunk = deps[i:i + 500]
        r = client.post(f"{API}/querybatch", json={"queries": [
            {"package": {"name": d["name"], "ecosystem": d["ecosystem"]}, "version": d["version"]} for d in chunk]})
        r.raise_for_status()
        ids += [[v["id"] for v in res.get("vulns", [])] for res in r.json()["results"]]
    return ids


def _severity(vuln: dict) -> tuple[str, str | None]:
    sev = (vuln.get("database_specific") or {}).get("severity")
    vec = next((s.get("score") for s in vuln.get("severity", []) if s.get("type", "").startswith("CVSS")), None)
    return normalize_severity(sev, "MEDIUM"), vec


def _run_detailed(project_path: str, scan_id: str, timeout: int = 30) -> tuple[list[Finding], int, int]:
    """Return findings, manifest count and parsed dependency count."""
    root = Path(project_path).resolve()
    if not root.is_dir():
        raise ToolError("project_path is not a directory")
    manifests = find_manifests(root)
    parsed = [(mf, parse_manifest(mf)) for mf in manifests]
    dependency_count = sum(len(deps) for _, deps in parsed)
    findings: list[Finding] = []
    if not dependency_count:
        return findings, len(manifests), 0

    try:
        with httpx.Client(timeout=timeout) as client:
            for mf, deps in parsed:
                if not deps:
                    continue
                hits = _query(client, deps)
                rel = str(mf.relative_to(root))
                cache: dict[str, dict] = {}
                for dep, vuln_ids in zip(deps, hits):
                    for vuln_id in vuln_ids:
                        if vuln_id not in cache:
                            response = client.get(f"{API}/vulns/{vuln_id}")
                            response.raise_for_status()
                            cache[vuln_id] = response.json()
                        findings.append(_to_finding(cache[vuln_id], dep, rel))
    except httpx.TimeoutException as e:
        raise ToolTimeout("OSV.dev request timed out") from e
    except httpx.HTTPError as e:
        raise ToolError("OSV.dev API unreachable or returned an error") from e
    except (KeyError, TypeError, ValueError) as e:
        raise ToolError("OSV.dev returned an invalid response") from e
    return findings, len(manifests), dependency_count


def run(project_path: str, scan_id: str, timeout: int = 30) -> tuple[list[Finding], int]:
    """Backward-compatible runner: findings and number of manifest files discovered."""
    findings, manifest_count, _ = _run_detailed(project_path, scan_id, timeout)
    return findings, manifest_count


def _to_finding(v: dict, dep: dict, rel: str) -> Finding:
    sev, vec = _severity(v)
    aliases = v.get("aliases", [])
    cve = next((a for a in aliases if a.startswith("CVE-")), v["id"] if v["id"].startswith("CVE-") else None)
    cwes = (v.get("database_specific") or {}).get("cwe_ids") or []
    fixed = sorted({e["fixed"] for a in v.get("affected", []) for r in a.get("ranges", []) for e in r.get("events", []) if "fixed" in e})
    return Finding(
        title=f"Vulnerable dependency {dep['name']} {dep['version']}: {v.get('summary') or v['id']}",
        severity=sev, source_tool=TOOL, category="SCA", cwe=cwes[0] if cwes else None, cve=cve, cvss=vec,
        file_path=rel, line_start=dep["line"], line_end=dep["line"],
        description=(v.get("details") or v.get("summary") or "")[:600],
        evidence=f"{dep['ecosystem']}:{dep['name']}=={dep['version']} matches {v['id']}",
        recommendation=(f"Upgrade {dep['name']} to a fixed version: {', '.join(fixed[:5])}." if fixed
                        else f"Check {v['id']} for a patched release of {dep['name']}."),
        references=[r["url"] for r in v.get("references", [])][:5] or [f"https://osv.dev/{v['id']}"])


def scan(project_path: str, scan_id: str, **kw) -> ScanResult:
    t0 = now()
    res = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    try:
        res.findings, manifest_count, dependency_count = _run_detailed(project_path, scan_id, **kw)
        if manifest_count == 0:
            status = "skipped"
            reason = "Not applicable: no supported dependency manifests found (requirements.txt or package-lock.json)"
        elif dependency_count == 0:
            status = "skipped"
            reason = f"Not scanned: found {manifest_count} manifest(s), but no pinned dependencies supported by the parser"
        elif res.findings:
            status = "success"
            reason = f"Checked {dependency_count} dependencies from {manifest_count} manifest(s); vulnerabilities found"
        else:
            status = "success"
            reason = f"Checked {dependency_count} dependencies from {manifest_count} manifest(s); no known vulnerabilities returned by OSV.dev"
        res.tool_executions.append(ToolExecution(TOOL, status, reason, len(res.findings), None, t0, now()))
    except ToolError as e:
        status = "timeout" if isinstance(e, ToolTimeout) else "failed"
        res.tool_executions.append(ToolExecution(TOOL, status, "Dependency check", 0, str(e), t0, now()))
    return res
