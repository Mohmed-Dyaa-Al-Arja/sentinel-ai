"""OWASP ZAP API client. Passive-safe usage: spider + passive alerts, localhost / allow-listed targets only."""
import os
import time
from urllib.parse import urlparse

import httpx

from common.exceptions import ToolError, UnauthorizedTarget
from common.models import Finding, ScanResult, ToolExecution, now
from common.normalize import normalize_severity

TOOL = "zap"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def allowed_hosts() -> set[str]:
    extra = {h.strip() for h in os.environ.get("ZAP_ALLOWED_TARGETS", "").split(",") if h.strip()}
    return LOCAL_HOSTS | extra


def check_target(url: str) -> str:
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise UnauthorizedTarget("target must be an http(s) URL")
    if u.hostname not in allowed_hosts():
        raise UnauthorizedTarget("target is not localhost or in ZAP_ALLOWED_TARGETS (explicit authorization required)")
    return url


class ZapClient:
    def __init__(self, base: str | None = None, api_key: str | None = None, timeout: int = 30):
        self.base = (base or os.environ.get("ZAP_API_URL", "http://127.0.0.1:8090")).rstrip("/")
        self.key = api_key or os.environ.get("ZAP_API_KEY", "")
        self.timeout = timeout

    def _get(self, path: str, **params):
        if self.key:
            params["apikey"] = self.key
        try:
            r = httpx.get(self.base + path, params=params, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise ToolError("ZAP API unreachable or returned an error (is ZAP running as a daemon?)") from e

    def scan(self, target: str, max_seconds: int = 120) -> list[Finding]:
        check_target(target)
        sid = self._get("/JSON/spider/action/scan/", url=target)["scan"]
        end = time.monotonic() + max_seconds
        while time.monotonic() < end:
            if int(self._get("/JSON/spider/view/status/", scanId=sid)["status"]) >= 100:
                break
            time.sleep(2)
        while time.monotonic() < end and int(self._get("/JSON/pscan/view/recordsToScan/")["recordsToScan"]) > 0:
            time.sleep(1)
        alerts = self._get("/JSON/core/view/alerts/", baseurl=target)["alerts"]
        return [self._alert(a) for a in alerts]

    def scan_openapi_passive(self, target: str, spec_url: str, max_seconds: int = 120) -> list[Finding]:
        """Import an allow-listed OpenAPI URL and collect passive ZAP alerts only.

        This method intentionally does not call the active scanner API.
        """
        check_target(target)
        check_target(spec_url)
        self._get("/JSON/openapi/action/importUrl/", url=spec_url, hostOverride=target)
        sid = self._get("/JSON/spider/action/scan/", url=target)["scan"]
        end = time.monotonic() + max_seconds
        while time.monotonic() < end:
            if int(self._get("/JSON/spider/view/status/", scanId=sid)["status"]) >= 100:
                break
            time.sleep(2)
        while time.monotonic() < end and int(self._get("/JSON/pscan/view/recordsToScan/")["recordsToScan"]) > 0:
            time.sleep(1)
        alerts = self._get("/JSON/core/view/alerts/", baseurl=target)["alerts"]
        return [self._alert(a) for a in alerts]

    @staticmethod
    def _alert(a: dict) -> Finding:
        return Finding(
            title=a.get("alert", "ZAP alert"), severity=normalize_severity(a.get("risk"), "INFO"),
            source_tool=TOOL, category="DAST", cwe=f"CWE-{a['cweid']}" if a.get("cweid", "0") not in ("", "0", "-1") else None,
            file_path=a.get("url"), description=(a.get("description") or "")[:500],
            evidence=(a.get("evidence") or a.get("param") or "")[:200],
            recommendation=(a.get("solution") or "")[:400],
            references=[x for x in (a.get("reference") or "").split("\n") if x][:5])


def scan(target_url: str, scan_id: str, **kw) -> ScanResult:
    t0 = now()
    res = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    try:
        res.findings = ZapClient().scan(target_url, **kw)
        count = len(res.findings)
        reason = f"Passive web scan completed; {count} alert(s) detected" if count else "Passive web scan completed; no alerts detected"
        res.tool_executions.append(ToolExecution(TOOL, "success", reason, count, None, t0, now()))
    except ToolError as e:
        st = "skipped" if isinstance(e, UnauthorizedTarget) else "failed"
        res.tool_executions.append(ToolExecution(TOOL, st, "Passive web scan", 0, str(e), t0, now()))
    return res
