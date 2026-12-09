# Phase 3.7 — Performance Tools (Part 1)

This part adds the execution adapters only. Backend persistence, Quality Score calculation,
and Dashboard integration are intentionally deferred to the next parts.

## Included tools

- **k6** — JavaScript scenario generated in a temporary directory; JSON summary export.
- **Locust** — Python scenario generated in a temporary directory; CSV statistics export.
- **Artillery** — JSON scenario generated in a temporary directory; JSON report export. Its `vus` input is mapped to Artillery `arrivalRate` (new virtual users per second), not a fixed concurrent-user count.

All three adapters normalize their measurements to the same fields:
`requests`, `failures`, `error_rate`, `throughput_rps`, average latency, p50, p90,
p95, p99, and max latency.

## Safety limits

- HTTP(S) targets only.
- Loopback hosts are always allowed.
- Additional hosts must be explicitly listed in `PERFORMANCE_ALLOWED_HOSTS`.
- Docker Compose defaults that allowlist to the internal `backend` and `frontend` service names.
- Maximum 100 virtual users and 300 seconds per run.
- No shell execution; each CLI is invoked as an argument list.
- Generated scenario files are temporary and automatically removed.

Only run load tests against systems you own or are explicitly authorized to test.
Start with low VU counts and short durations. Do not interpret one million total requests
as one million concurrent users.

## Docker installation

The Agent image installs k6 from the official k6 Debian repository, Locust from
`security-tools/requirements.txt`, and Artillery 2 from npm.

Rebuild and start the Agent container from the repository root:

```powershell
docker compose build agent
docker compose up -d agent
```

## Verify the tools in Docker

```powershell
docker compose exec agent python -c "import sys; sys.path.insert(0, '/app/security-tools'); from performance.performance_runner import self_test; import json; print(json.dumps(self_test(), indent=2))"
```

Expected result: all three tools report `ready` and include their CLI versions.

## Run adapter unit tests in Docker

```powershell
docker compose exec -w /app/security-tools agent python -m pytest -q tests/test_performance_tools.py
```

## Run one small smoke test

The following targets the Backend service from inside the Compose network:

```powershell
docker compose exec agent python -c "import sys; sys.path.insert(0, '/app/security-tools'); from performance.performance_runner import run_performance_test; print(run_performance_test('k6', 'http://backend:8000/health', vus=1, duration=3, timeout=30))"
```

Repeat with `locust` and `artillery` after the k6 run succeeds. This smoke test is intentionally
small; it verifies execution and report parsing, not capacity.

## Python tests outside Docker

From the repository root:

```powershell
$env:PYTHONPATH = "security-tools"
python -m pytest -q security-tools/tests/test_performance_tools.py
```
