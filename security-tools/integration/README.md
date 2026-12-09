# Phase 3.4 — Integration & E2E Testing

The `integration` profile runs only test commands explicitly configured by the scanned project.
It is read-only with respect to source files and uses bounded, cancellable subprocesses.

## Supported integrations

- **Playwright**: detected from `playwright` / `@playwright/test` or a Playwright config; invokes the project-local `playwright test` binary.
- **Cypress**: detected from the `cypress` dependency or config; invokes the project-local `cypress run` binary.
- **Supertest**: a Node.js test library, not a CLI. It is attributed as exercised only when `test:integration`, `test:integ`, or `integration` is configured and runs.
- **Pact**: contract tests are run only through `test:contract`, `test:pact`, or `contract` project scripts. Pact is a library/framework, not a universal standalone test command.
- **Testcontainers**: a library exercised by the project's integration suite. The runner does not create containers itself or silently assume Docker access.

## Project scripts

Recommended `package.json` scripts:

```json
{
  "scripts": {
    "test:integration": "jest tests/integration --runInBand",
    "test:e2e": "playwright test",
    "test:contract": "jest tests/contracts --runInBand"
  }
}
```

Install the relevant libraries in the target project and commit the matching lockfile/configuration. For Playwright, install the browser required by the project in its own test image/environment. For Cypress, install its binary in the project test environment. The Sentinel scanner image does not download browser bundles or start arbitrary application services.

## Profiles

- `integration` / `e2e`: runs this adapter only.
- `full`: includes this adapter after the existing security, quality, structure and unit-testing adapters.

A configured tool without a local binary, script, or usable test environment is reported as `skipped`, not as a pass. Failed commands become normalized findings. Timeouts and process cancellation use the shared process runner.
