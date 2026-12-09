"""Merge results of all tools and remove duplicates by CVE / rule / file / line."""
from mcp_server import _st  # noqa: F401
from common.models import Finding  # noqa: E402
from common.normalize import dedupe  # noqa: E402
from nvd import nvd_client  # noqa: E402


def normalizer(state):
    fs = []
    for out in state.get("tool_results", {}).values():
        for d in out.get("findings", []):
            fs.append(Finding(**d))
    before = len(fs)
    uniq = dedupe(fs)
    enriched = nvd_client.enrich(uniq, max_lookups=5)  # best effort: real CVSS score + description from NVD
    merged = [f.to_dict() for f in uniq]
    log = state.get("decision_log", []) + [{"step": "normalizer", "decision": f"{before} -> {len(merged)} findings",
                                            "reason": f"removed exact duplicates (same tool, rule/CVE, file, line); NVD enriched {enriched} finding(s)"}]
    return {"findings": merged, "decision_log": log, "current_step": "normalizing"}
