"""Explain findings in bounded LLM batches with deterministic fallback.

Only sanitized finding metadata is sent to the provider. The model may write
explanations, but it cannot alter severity, CVE, CVSS, evidence, or identity.
"""
import json
from agent import llm

CONF = {
    "SECRETS": "medium (pattern/entropy match; confirm whether the credential is live)",
    "SCA": "high that the version is affected; exploitability depends on how the library is used",
    "SAST": "low to medium (pattern match; reachability is not verified)",
    "DAST": "medium (passive observation; no exploit was performed)",
}
BATCH_SIZE = 12
LLM_TIMEOUT_SECONDS = 18


def _fallback(f):
    return (
        f"Potential {f.get('category', 'security')} issue reported by {f.get('source_tool', 'a scanner')}. "
        "Verify the evidence and whether the affected code or dependency is reachable, then apply the "
        "scanner's fix guidance. This is not proof of exploitability."
    )


def _explain_batch(batch):
    """Return {finding id: explanation}; malformed/partial output is safely ignored."""
    items = []
    for f in batch:
        items.append({
            "id": str(f.get("id", "")),
            "title": str(f.get("title", ""))[:240],
            "severity": f.get("severity"),
            "tool": f.get("source_tool"),
            "category": f.get("category"),
            "cwe": f.get("cwe"),
            "cve": f.get("cve"),
            "file": str(f.get("file_path") or "")[:240],
            "line": f.get("line_start"),
        })
    system = (
        "You are a security analyst. Explain only the supplied findings. Do not invent facts, "
        "CVE/CVSS values, exploitability, or remediation versions. Return ONLY a JSON array of objects "
        'with keys "id" and "explanation". Each explanation: 1-2 concise sentences, practical fix direction, '
        "and explicit uncertainty. Do not change severity or identifiers."
    )
    raw = llm.complete(system, json.dumps(items, ensure_ascii=False), timeout=LLM_TIMEOUT_SECONDS)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = parsed.get("findings", [])
        if not isinstance(parsed, list):
            return {}
        valid_ids = {str(f.get("id", "")) for f in batch}
        result = {}
        for item in parsed:
            if not isinstance(item, dict):
                continue
            fid, explanation = str(item.get("id", "")), item.get("explanation")
            if fid in valid_ids and isinstance(explanation, str) and explanation.strip():
                result[fid] = explanation.strip()[:700]
        return result
    except (ValueError, TypeError):
        return {}


def recommender(state):
    findings = [dict(f) for f in state.get("findings", [])]
    eligible = [f for f in findings if f.get("severity") in ("CRITICAL", "HIGH")]
    explanations = {}
    llm_batches = 0

    # Bounded calls: a 100-finding scan now makes at most 9 provider requests,
    # rather than 96+ sequential requests that could exceed the backend's deadline.
    if llm.enabled():
        for start in range(0, len(eligible), BATCH_SIZE):
            batch = eligible[start:start + BATCH_SIZE]
            explanations.update(_explain_batch(batch))
            llm_batches += 1

    for f in findings:
        fid = str(f.get("id", ""))
        extra = explanations.get(fid) or _fallback(f)
        confidence = CONF.get(f.get("category"), "unknown; verify against the source evidence")
        f["recommendation"] = " ".join(x for x in (f.get("recommendation"), extra,
            f"Confidence: {confidence}. Potential issue, not a proven vulnerability.") if x).strip()

    log = state.get("decision_log", []) + [{
        "step": "recommender",
        "decision": f"prepared explanations for {len(findings)} findings",
        "reason": (f"LLM processed {len(explanations)} findings in {llm_batches} bounded batch(es); "
                   "deterministic fallback used for the rest" if llm_batches else
                   "deterministic explanations (LLM unavailable or disabled)"),
    }]
    return {"findings": findings, "decision_log": log, "current_step": "recommending"}
