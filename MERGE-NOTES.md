# Phase 3.5 merge notes

Apply this patch from the repository root (`D:\sentinel-ai`) and allow existing files to be overwritten:

- `security-tools/api_testing/` — new API testing runner package.
- `security-tools/tests/test_api_testing_tools.py` and `test_zap_api.py` — adapter and ZAP API tests.
- `security-tools/zap/zap_client.py` — adds OpenAPI import + spider + passive-alert collection; no active scan call.
- `security-tools/orchestrator.py` — adds `api` and `api_testing` profiles and includes the runner in `full`.
- `security-tools/requirements.txt` — adds Schemathesis.
- `agent-mcp/Dockerfile` — adds Java/Maven, Newman, Bruno CLI, and Dredd to the Agent image.

The runner is intentionally conservative. API_BASE_URL is accepted only for localhost by default, or for hostnames explicitly listed in API_TEST_ALLOWED_TARGETS. ZAP's existing ZAP_ALLOWED_TARGETS policy also applies to the target and OpenAPI URL. No active ZAP scan is started.

Local validation in the patch workspace: `57 passed, 2 skipped`. This validates Python adapters, parsers, orchestration and safety gates; it does not prove that every external CLI has been exercised against a real API. Validate installed binaries and a deliberately local test API after applying the patch.
