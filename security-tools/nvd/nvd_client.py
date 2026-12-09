"""NVD enrichment: add description, CVSS and references to findings that carry a CVE. Best effort."""
import os
import re
import time

import httpx

from common.models import Finding

API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
_CVE = re.compile(r"^CVE-\d{4}-\d{4,}$")


def lookup_cve(cve_id: str, timeout: int = 8) -> dict | None:
    if not _CVE.match(cve_id or ""):
        return None
    headers = {"apiKey": os.environ["NVD_API_KEY"]} if os.environ.get("NVD_API_KEY") else {}
    try:
        r = httpx.get(API, params={"cveId": cve_id}, headers=headers, timeout=timeout)
        r.raise_for_status()
        vulns = r.json().get("vulnerabilities", [])
    except (httpx.HTTPError, ValueError):
        return None
    if not vulns:
        return None
    c = vulns[0]["cve"]
    desc = next((d["value"] for d in c.get("descriptions", []) if d.get("lang") == "en"), "")
    score = sev = None
    for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        if c.get("metrics", {}).get(key):
            m = c["metrics"][key][0]["cvssData"]
            score, sev = m.get("baseScore"), m.get("baseSeverity") or c["metrics"][key][0].get("baseSeverity")
            break
    return {"id": cve_id, "description": desc, "cvss_score": score, "severity": sev,
            "references": [x["url"] for x in c.get("references", [])][:5]}


def enrich(findings: list[Finding], max_lookups: int = 10, delay: float = 0.7) -> int:
    """Enrich up to max_lookups distinct CVEs (NVD rate-limits keyless clients). Returns count enriched."""
    done: dict[str, dict | None] = {}
    n = 0
    for f in findings:
        if not f.cve:
            continue
        if f.cve not in done:
            if len(done) >= max_lookups:
                continue
            done[f.cve] = lookup_cve(f.cve)
            time.sleep(delay)
        info = done[f.cve]
        if info:
            if info["cvss_score"] is not None:
                f.cvss = str(info["cvss_score"])
            if info["description"]:
                f.description = info["description"][:600]
            f.references = sorted(set(f.references) | set(info["references"]))
            n += 1
    return n
