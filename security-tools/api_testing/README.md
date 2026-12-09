# API Testing Runner (Phase 3.5)

Profile names: `api` and `api_testing`. The `full` profile includes this runner.

## Detection and execution

- **Postman/Newman**: recognizes Postman Collection v2 JSON (`info` + `item`) and runs `newman run`.
- **Bruno CLI**: recognizes `bruno.json` / `collection.bru` and runs `bru run`.
- **REST Assured**: a Java library, not a CLI. Runs Maven `test` or Gradle `test` only when the build declares REST Assured and Java test sources exist.
- **Dredd**: runs only when an `.apib` API Blueprint exists.
- **Schemathesis**: runs against detected OpenAPI/Swagger JSON/YAML schemas.
- **OWASP ZAP**: imports an explicitly configured OpenAPI URL, spiders the allow-listed API, and collects passive alerts. This runner does not invoke ZAP Active Scan.

HTTP-based tools require `API_BASE_URL`. By default only `localhost`, `127.0.0.1`, and `::1` are allowed. Add additional explicitly authorized hostnames to `API_TEST_ALLOWED_TARGETS` (comma-separated). ZAP additionally requires `ZAP_API_URL` and `ZAP_OPENAPI_URL`; both the API target and schema URL must pass the existing `ZAP_ALLOWED_TARGETS` check.

The runner never guesses a remote target from a collection or schema. Missing configuration or tools are reported as `skipped`, not clean. Non-zero test exits become unified DAST findings. Timeouts and tool errors are recorded independently so one adapter does not prevent the others from running.

## Safety

- No automatic Active Scan. Do not enable or call Active Scan through this runner.
- Only run API tests against systems you own or are explicitly authorized to test.
- Collection/environment files may contain credentials. Do not commit secrets; use environment variables and sanitized test data.
- The runner passes only `baseUrl` as an environment override and does not print configured environment values.
