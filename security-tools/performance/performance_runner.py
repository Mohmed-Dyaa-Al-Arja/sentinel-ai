
from __future__ import annotations
import csv, json, os, shutil, subprocess, tempfile, time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

TOOL_NAMES = ("k6", "locust", "artillery")
DEFAULT_TIMEOUT = 180
MAX_VUS = 100
MAX_DURATION_SECONDS = 300

@dataclass
class PerformanceMetrics:
    requests: int = 0
    failures: int = 0
    error_rate: float = 0.0
    throughput_rps: float = 0.0
    latency_avg_ms: float | None = None
    latency_p50_ms: float | None = None
    latency_p90_ms: float | None = None
    latency_p95_ms: float | None = None
    latency_p99_ms: float | None = None
    latency_max_ms: float | None = None

@dataclass
class PerformanceResult:
    tool: str
    status: str
    target_url: str
    duration_seconds: float
    metrics: PerformanceMetrics = field(default_factory=PerformanceMetrics)
    started_at: float = 0.0
    finished_at: float = 0.0
    error: str | None = None
    raw_summary: dict[str, Any] = field(default_factory=dict)
    def to_dict(self): return asdict(self)

def validate_target(target_url: str) -> str:
    parsed = urlparse(target_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("target_url must be an absolute http(s) URL")
    host = parsed.hostname.lower().rstrip(".")
    allowed = {"localhost", "127.0.0.1", "::1"}
    extra = {x.strip().lower() for x in os.getenv("PERFORMANCE_ALLOWED_HOSTS", "").split(",") if x.strip()}
    if host not in allowed | extra:
        raise ValueError("Performance tests are restricted to loopback targets; configure PERFORMANCE_ALLOWED_HOSTS only for authorized test hosts")
    if parsed.username or parsed.password: raise ValueError("Credentials in target_url are not allowed")
    return target_url.rstrip("/")

def _number(value):
    try:
        n = float(value)
        return n if n == n and abs(n) != float("inf") else None
    except (TypeError, ValueError): return None

def _percentile(metrics, *keys):
    for key in keys:
        val = _number(metrics.get(key))
        if val is not None: return val
    return None

def parse_k6_summary(data):
    m = data.get("metrics", {})
    duration = m.get("http_req_duration", {}).get("values", {})
    reqs = m.get("http_reqs", {}).get("values", {})
    failed = m.get("http_req_failed", {}).get("values", {})
    count = int(_number(reqs.get("count")) or 0)
    rate = _number(failed.get("rate")) or 0.0
    return PerformanceMetrics(requests=count, failures=round(count*rate), error_rate=rate,
        throughput_rps=_number(reqs.get("rate")) or 0.0, latency_avg_ms=_number(duration.get("avg")),
        latency_p50_ms=_percentile(duration,"med"), latency_p90_ms=_percentile(duration,"p(90)"),
        latency_p95_ms=_percentile(duration,"p(95)"), latency_p99_ms=_percentile(duration,"p(99)"),
        latency_max_ms=_number(duration.get("max")))

def parse_locust_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f: rows=list(csv.DictReader(f))
    row=next((r for r in rows if r.get("Name")=="Aggregated"), rows[-1] if rows else {})
    count=int(_number(row.get("Request Count")) or 0); failures=int(_number(row.get("Failure Count")) or 0)
    return PerformanceMetrics(requests=count, failures=failures, error_rate=failures/count if count else 0.0,
        throughput_rps=_number(row.get("Requests/s")) or 0.0, latency_avg_ms=_number(row.get("Average Response Time")),
        latency_p50_ms=_number(row.get("50%")), latency_p90_ms=_number(row.get("90%")),
        latency_p95_ms=_number(row.get("95%")), latency_p99_ms=_number(row.get("99%")),
        latency_max_ms=_number(row.get("Max Response Time")))

def parse_artillery_report(data):
    aggregate=data.get("aggregate",data); counters=aggregate.get("counters",{}); summaries=aggregate.get("summaries",{})
    reqs=_number(counters.get("http.requests")) or 0; failures=_number(counters.get("http.errors")) or 0
    latency=summaries.get("http.response_time",{})
    if not isinstance(latency,dict): latency={}
    return PerformanceMetrics(requests=int(reqs), failures=int(failures), error_rate=failures/reqs if reqs else 0.0,
        throughput_rps=_number(counters.get("http.request_rate")) or 0.0,
        latency_avg_ms=_number(latency.get("mean")), latency_p50_ms=_percentile(latency,"p50","median"),
        latency_p90_ms=_number(latency.get("p90")), latency_p95_ms=_number(latency.get("p95")),
        latency_p99_ms=_number(latency.get("p99")), latency_max_ms=_number(latency.get("max")))

def _run(cmd, timeout):
    return subprocess.run(cmd,capture_output=True,text=True,timeout=timeout,shell=False,check=False)

def _base_result(tool,target):
    return PerformanceResult(tool=tool,status="failed",target_url=target,duration_seconds=0.0,started_at=time.time())

def run_k6(target_url,vus,duration,timeout):
    result=_base_result("k6",target_url); binary=shutil.which("k6")
    if not binary: result.error="k6 CLI is not installed"; return result
    script='''import http from "k6/http";
import { check, sleep } from "k6";
export const options = { vus: Number(__ENV.VUS || 1), duration: __ENV.DURATION || "10s" };
export default function () {
  const response = http.get(__ENV.BASE_URL, { timeout: "10s" });
  check(response, { "status is below 500": (r) => r.status < 500 });
  sleep(0.1);
}
'''
    with tempfile.TemporaryDirectory(prefix="sentinel-k6-") as tmp:
        sp=Path(tmp)/"test.js"; summary=Path(tmp)/"summary.json"; sp.write_text(script,encoding="utf-8")
        start=time.monotonic()
        p=_run([binary,"run","--quiet","--summary-export",str(summary),"-e",f"BASE_URL={target_url}",
                "-e",f"VUS={vus}","-e",f"DURATION={duration}s",str(sp)],timeout)
        result.duration_seconds=round(time.monotonic()-start,3)
        if p.returncode==0 and summary.exists():
            data=json.loads(summary.read_text(encoding="utf-8")); result.metrics=parse_k6_summary(data)
            result.raw_summary=data; result.status="success"
        else: result.error=(p.stderr or p.stdout or f"k6 exited {p.returncode}")[-2000:]
    result.finished_at=time.time(); return result

def run_locust(target_url,vus,duration,timeout):
    result=_base_result("locust",target_url); binary=shutil.which("locust")
    if not binary: result.error="Locust CLI is not installed"; return result
    script='''from locust import HttpUser, task, between
class SentinelUser(HttpUser):
    wait_time = between(0.1, 0.2)
    @task
    def index(self):
        self.client.get("/", name="GET /")
'''
    with tempfile.TemporaryDirectory(prefix="sentinel-locust-") as tmp:
        sp=Path(tmp)/"locustfile.py"; prefix=Path(tmp)/"stats"; sp.write_text(script,encoding="utf-8")
        start=time.monotonic()
        p=_run([binary,"-f",str(sp),"--headless","-u",str(vus),"-r",str(max(1,min(vus,10))),
                "-t",f"{duration}s","--host",target_url,"--csv",str(prefix),"--only-summary"],timeout)
        result.duration_seconds=round(time.monotonic()-start,3); stats=Path(f"{prefix}_stats.csv")
        if p.returncode==0 and stats.exists():
            result.metrics=parse_locust_csv(stats); result.raw_summary={"stdout":p.stdout[-4000:]}; result.status="success"
        else: result.error=(p.stderr or p.stdout or f"Locust exited {p.returncode}")[-2000:]
    result.finished_at=time.time(); return result

def run_artillery(target_url,vus,duration,timeout):
    result=_base_result("artillery",target_url); binary=shutil.which("artillery")
    if not binary: result.error="Artillery CLI is not installed"; return result
    config={"config":{"target":target_url,"phases":[{"duration":duration,"arrivalRate":max(1,vus)}]},
            "scenarios":[{"name":"Sentinel baseline","flow":[{"get":{"url":"/"}}]}]}
    with tempfile.TemporaryDirectory(prefix="sentinel-artillery-") as tmp:
        cp=Path(tmp)/"config.json"; rp=Path(tmp)/"report.json"; cp.write_text(json.dumps(config),encoding="utf-8")
        start=time.monotonic(); p=_run([binary,"run","--output",str(rp),str(cp)],timeout)
        result.duration_seconds=round(time.monotonic()-start,3)
        if p.returncode==0 and rp.exists():
            data=json.loads(rp.read_text(encoding="utf-8")); result.metrics=parse_artillery_report(data)
            result.raw_summary=data; result.status="success"
        else: result.error=(p.stderr or p.stdout or f"Artillery exited {p.returncode}")[-2000:]
    result.finished_at=time.time(); return result

def run_performance_test(tool,target_url,vus=1,duration=10,timeout=DEFAULT_TIMEOUT):
    target=validate_target(target_url)
    if tool not in TOOL_NAMES: raise ValueError(f"tool must be one of: {', '.join(TOOL_NAMES)}")
    if not isinstance(vus,int) or isinstance(vus,bool) or not 1<=vus<=MAX_VUS: raise ValueError(f"vus must be between 1 and {MAX_VUS}")
    if not isinstance(duration,int) or isinstance(duration,bool) or not 1<=duration<=MAX_DURATION_SECONDS: raise ValueError(f"duration must be between 1 and {MAX_DURATION_SECONDS} seconds")
    if not isinstance(timeout,int) or timeout<duration or timeout>3600: raise ValueError("timeout must be >= duration and <= 3600 seconds")
    try:
        result = {"k6":run_k6,"locust":run_locust,"artillery":run_artillery}[tool](target,vus,duration,timeout)
    except subprocess.TimeoutExpired:
        result = _base_result(tool, target)
        result.status = "timeout"
        result.error = f"{tool} exceeded the {timeout}s execution timeout"
        result.finished_at = time.time()
    return result.to_dict()

def performance_tools_status():
    return {name:{"available":bool(shutil.which(name)),"path":shutil.which(name) or "",
                  "status":"ready" if shutil.which(name) else "missing"} for name in TOOL_NAMES}

def self_test():
    """Verify each installed executable can start and report its version."""
    report = {}
    for name in TOOL_NAMES:
        binary = shutil.which(name)
        if not binary:
            report[name] = {"status":"missing", "version":None, "error":f"{name} CLI is not installed"}
            continue
        try:
            proc = subprocess.run([binary, "--version"], capture_output=True, text=True,
                                  timeout=15, shell=False, check=False)
            output = (proc.stdout or proc.stderr).strip().splitlines()
            report[name] = {"status":"ready" if proc.returncode == 0 else "failed",
                            "version":output[0][:200] if output else None,
                            "error":None if proc.returncode == 0 else (proc.stderr or proc.stdout)[-1000:]}
        except (OSError, subprocess.TimeoutExpired) as exc:
            report[name] = {"status":"failed", "version":None, "error":str(exc)[:1000]}
    return report
