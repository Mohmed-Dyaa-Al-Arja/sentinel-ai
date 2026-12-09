import csv
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from performance import performance_runner as pr


def test_validate_target_allows_loopback_and_rejects_remote():
    assert pr.validate_target("http://localhost:8000/health") == "http://localhost:8000/health"
    with pytest.raises(ValueError, match="loopback"):
        pr.validate_target("https://example.com")
    with pytest.raises(ValueError, match="absolute"):
        pr.validate_target("localhost:8000")


def test_validate_target_rejects_embedded_credentials():
    with pytest.raises(ValueError, match="Credentials"):
        pr.validate_target("http://user:pass@localhost:8000")


def test_limits_are_enforced_before_execution(monkeypatch):
    monkeypatch.setattr(pr, "run_k6", lambda *args: pytest.fail("must not execute"))
    with pytest.raises(ValueError, match="vus"):
        pr.run_performance_test("k6", "http://localhost", vus=101)
    with pytest.raises(ValueError, match="duration"):
        pr.run_performance_test("k6", "http://localhost", duration=301)


def test_k6_summary_normalization():
    metrics = pr.parse_k6_summary({"metrics": {
        "http_req_duration": {"values": {"avg": 12, "med": 10, "p(90)": 20, "p(95)": 25, "p(99)": 30, "max": 40}},
        "http_reqs": {"values": {"count": 100, "rate": 10}},
        "http_req_failed": {"values": {"rate": 0.02}},
    }})
    assert metrics.requests == 100
    assert metrics.failures == 2
    assert metrics.error_rate == 0.02
    assert metrics.latency_p95_ms == 25


def test_locust_csv_normalization(tmp_path):
    path = tmp_path / "stats.csv"
    path.write_text(
        "Name,Request Count,Failure Count,Average Response Time,Requests/s,50%,90%,95%,99%,Max Response Time\n"
        "Aggregated,200,4,15.5,20,12,25,30,45,80\n", encoding="utf-8")
    metrics = pr.parse_locust_csv(path)
    assert metrics.requests == 200 and metrics.failures == 4
    assert metrics.error_rate == 0.02 and metrics.latency_p99_ms == 45


def test_artillery_json_normalization():
    metrics = pr.parse_artillery_report({"aggregate": {
        "counters": {"http.requests": 50, "http.errors": 1, "http.request_rate": 5},
        "summaries": {"http.response_time": {"mean": 14, "median": 12, "p90": 21, "p95": 25, "p99": 35, "max": 50}}
    }})
    assert metrics.requests == 50 and metrics.failures == 1
    assert metrics.latency_p95_ms == 25


@pytest.mark.parametrize("tool", ["k6", "locust", "artillery"])
def test_missing_cli_is_reported_not_passed(monkeypatch, tool):
    monkeypatch.setattr(pr.shutil, "which", lambda _: None)
    result = pr.run_performance_test(tool, "http://localhost", duration=1, timeout=2)
    assert result["status"] == "failed"
    assert "not installed" in result["error"]


def test_timeout_is_normalized(monkeypatch):
    monkeypatch.setattr(pr.shutil, "which", lambda _: "/usr/bin/k6")
    monkeypatch.setattr(pr, "_run", lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("k6", 2)))
    result = pr.run_performance_test("k6", "http://localhost", duration=1, timeout=2)
    assert result["status"] == "timeout"


def test_self_test_reports_missing_tools(monkeypatch):
    monkeypatch.setattr(pr.shutil, "which", lambda _: None)
    report = pr.self_test()
    assert all(item["status"] == "missing" for item in report.values())


@pytest.mark.parametrize("tool", ["k6", "locust", "artillery"])
def test_each_adapter_executes_and_normalizes_success(tmp_path, monkeypatch, tool):
    monkeypatch.setattr(pr.shutil, "which", lambda name: f"/fake/{name}")
    def fake_run(cmd, timeout):
        if tool == "k6":
            summary = Path(cmd[cmd.index("--summary-export") + 1])
            summary.write_text(json.dumps({"metrics": {
                "http_req_duration": {"values": {"avg": 8, "med": 7, "p(90)": 12, "p(95)": 15, "p(99)": 20, "max": 25}},
                "http_reqs": {"values": {"count": 10, "rate": 2}},
                "http_req_failed": {"values": {"rate": 0.1}}
            }}), encoding="utf-8")
        elif tool == "locust":
            prefix = Path(cmd[cmd.index("--csv") + 1])
            Path(f"{prefix}_stats.csv").write_text(
                "Name,Request Count,Failure Count,Average Response Time,Requests/s,50%,90%,95%,99%,Max Response Time\n"
                "Aggregated,10,1,8,2,7,12,15,20,25\n", encoding="utf-8")
        else:
            report = Path(cmd[cmd.index("--output") + 1])
            report.write_text(json.dumps({"aggregate": {
                "counters": {"http.requests": 10, "http.errors": 1, "http.request_rate": 2},
                "summaries": {"http.response_time": {"mean": 8, "median": 7, "p90": 12, "p95": 15, "p99": 20, "max": 25}}
            }}), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")
    monkeypatch.setattr(pr, "_run", fake_run)
    result = pr.run_performance_test(tool, "http://localhost:8000", vus=2, duration=1, timeout=5)
    assert result["status"] == "success"
    assert result["metrics"]["requests"] == 10
    assert result["metrics"]["failures"] == 1
    assert result["metrics"]["latency_p95_ms"] == 15
