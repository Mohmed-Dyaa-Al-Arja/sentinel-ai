"""Rank findings from severity, CVSS (only when a tool/NVD supplied it) and evidence. Never invents CVE/CVSS."""
import re

W = {"CRITICAL": 100, "HIGH": 70, "MEDIUM": 40, "LOW": 15, "INFO": 3}


def score(f: dict) -> tuple[int, str]:
    s, why = W.get(f["severity"], 3), [f"severity {f['severity']}"]
    m = re.fullmatch(r"\d+(\.\d+)?", str(f.get("cvss") or ""))
    if m:
        s += int(float(f["cvss"]) * 2)
        why.append(f"CVSS {f['cvss']} (from tool/NVD)")
    if f.get("category") == "SECRETS":
        s += 10
        why.append("credential exposure")
    if f.get("evidence"):
        s += 3
        why.append("has evidence")
    else:
        why.append("no evidence captured")
    return s, ", ".join(why)


def risk_analyzer(state):
    fs = state.get("findings", [])
    scored = []
    for f in fs:
        s, why = score(f)
        scored.append((s, why, f))
    scored.sort(key=lambda x: -x[0])
    top = [{"id": f["id"], "title": f["title"][:80], "risk_score": s, "why": why} for s, why, f in scored[:5]]
    summ = {k.lower(): 0 for k in W}
    for f in fs:
        summ[f["severity"].lower()] += 1
    log = state.get("decision_log", []) + [{"step": "risk_analyzer", "decision": f"ranked {len(fs)} findings",
                                            "reason": "; ".join(f"{t['title'][:40]} = {t['risk_score']} ({t['why']})" for t in top[:3]) or "nothing to rank"}]
    return {"findings": [f for _, _, f in scored], "risk_summary": {"counts": summ, "top_risks": top},
            "decision_log": log, "current_step": "analyzing"}
