# Sentinel AI — Frontend follow-up notes

These are the next UI tasks after the scan-pipeline and AI reliability fixes. Keep existing screens and flows; extend them without removing current functionality.

## Scan tool selection
- Show the complete tool catalogue returned by the Agent, including optional tools.
- Let the user select/deselect tools before starting a scan; send the selected tool IDs to the backend/Agent.
- Clearly distinguish `Not Applicable`, `Skipped by User`, `Unavailable`, `Failed`, `Timed Out`, `Ran — No Findings`, and `Ran — Findings`.
- Every skipped/unavailable tool must show its actual reason, e.g. no Python files, no `package.json`, no dependency manifest, unsupported project type, missing executable, missing target URL, or excluded by the user. Never show a generic “Skipped” if a reason is available.
- Show tool duration, finding count, and a readable error detail for failures. Keep the activity feed useful during long scans.

## Scan completion and partial results
- If a scan fails after collecting findings, show the partial findings and the partial report, with a clear “Incomplete scan” label.
- Show the failure stage and a concise actionable reason; don't imply the Agent is offline when the actual error is a timeout or provider failure.
- Make progress reflect actual pipeline stages. Do not show 100% until the scan is complete.

## AI report experience
- Present an AI executive summary, prioritized risks, evidence-backed finding explanations, remediation roadmap, tool coverage, and explicit limitations.
- Keep raw scanner findings accessible. AI may explain and group them, but must not change severity, CVE/CVSS, evidence, source tool, or finding identity.
- Add report-scoped Q&A. Answers must retrieve from the complete report and all findings, not only a short preview. Show which findings/evidence support an answer and say when the report does not contain the answer.
- Preserve Arabic RTL and English LTR layouts and allow PDF/DOCX/JSON export.

## UX quality
- Add loading, empty, unavailable, failed, and retry states.
- Keep tool filters/search usable for large scans; avoid rendering all findings as one huge block.
- Keep existing responsive behavior and accessibility labels.
