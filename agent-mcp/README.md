# agent-mcp (Person 3)

MCP server exposing the security tools, and a LangGraph agent that profiles a project, plans which tools to run (with a reason for each), calls them through MCP, merges and ranks results, and explains them.

```
POST /agent/run  -> profiler -> planner -> executor (MCP) -> normalizer -> risk_analyzer -> recommender
```

## Run
```bash
pip install -r requirements.txt            # also needs gitleaks binary (see ../security-tools/README.md)
cp .env.example .env
uvicorn api.main:app --port 9000           # Agent API for the backend
python -m mcp_server.server                # MCP server over stdio (for any MCP client)
npx @modelcontextprotocol/inspector python -m mcp_server.server   # MCP Inspector
pytest -v
```
Connect the backend: set `AGENT_URL=http://localhost:9000` (and the same `AGENT_API_KEY` on both sides).

## MCP tools
| Tool | Input | Output |
|---|---|---|
| scan_code | project_path, scan_id | Semgrep findings + execution status |
| scan_dependencies | project_path, scan_id | OSV.dev findings |
| scan_secrets | project_path, scan_id | masked Gitleaks findings |
| scan_web_app | target_url, scan_id | ZAP alerts. Localhost or `ZAP_ALLOWED_TARGETS` only, else `skipped` |
| get_scan_results | scan_id | all stored tool outputs |
| lookup_cve | cve_id | NVD description, CVSS, references |

## Agent API
- `POST /agent/run` `{project_id, scan_id, project_path, scan_profile: quick|full|code_only, target_url?}` -> `{run_id}`
- `GET /agent/runs/{run_id}` -> `status, current_step, progress, selected_tools, tool_executions[], findings[], risk_summary, decision_log[]`
- Optional `X-Agent-Key` header (`AGENT_API_KEY`), optional `AGENT_ALLOWED_ROOT` to restrict scannable paths.

## Decisions and honesty rules
- `decision_log` records why each tool was picked, whether it succeeded, why findings were ranked as they are.
- The planner picks tools from the project profile (languages, manifests, frameworks), not a fixed list. A failing tool never stops the others.
- Risk analysis uses severity, a CVSS score only when a tool/NVD supplied one, and evidence. It never invents CVE or CVSS.
- Every explanation states its confidence and that findings are potential issues, not proven exploits. No code is modified, no exploit is run.

## LLM (optional, off by default)
Set `LLM_PROVIDER` to `openai`, `anthropic`, `deepseek` or `gemini` and that provider's API key. Without a key the deterministic rules run, so everything works offline. The LLM only rewrites explanations of HIGH/CRITICAL findings and planner reasons, and receives sanitized metadata only (title, severity, tool, file, line, CWE). Never source code or secret values. If the LLM call fails, the rule-based text is used.
