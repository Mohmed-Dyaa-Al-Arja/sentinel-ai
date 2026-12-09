# Sentinel AI — Phase 3.5 API Testing

From the repository root in PowerShell:

```powershell
docker compose up -d --build agent
docker compose exec agent sh -lc "cd /app/security-tools && pytest -v"
```

Check the installed commands:

```powershell
docker compose exec agent sh -lc 'for t in newman bru dredd st; do command -v "$t" || echo "$t NOT FOUND"; done; python -c "import schemathesis; print(schemathesis.__version__)"'
```

Run the dedicated profile through the existing scan interface with profile `api` (or `api_testing`). The runner uses `API_BASE_URL` only when its hostname is localhost or is listed in `API_TEST_ALLOWED_TARGETS`.

For ZAP passive OpenAPI checks, configure `ZAP_API_URL`, `ZAP_OPENAPI_URL`, `API_BASE_URL`, and the relevant authorized hostnames in `ZAP_ALLOWED_TARGETS`. ZAP must be running with its API enabled. No active scan is started.

Do not place real credentials in Postman collections, Bruno environments, or logs. Use test credentials and environment variables.
