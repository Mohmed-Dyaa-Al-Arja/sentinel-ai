from common.models import SEVERITIES, Finding

_MAP = {"ERROR": "HIGH", "WARNING": "MEDIUM", "MODERATE": "MEDIUM", "NOTE": "LOW", "NONE": "INFO",
        "CRITICAL": "CRITICAL", "HIGH": "HIGH", "MEDIUM": "MEDIUM", "LOW": "LOW", "INFO": "INFO"}


def normalize_severity(raw: str | None, default: str = "MEDIUM") -> str:
    return _MAP.get((raw or "").upper(), default)


def dedupe(findings: list[Finding]) -> list[Finding]:
    """Drop exact repeats (same tool+rule/CVE+file+line). Keep the first, merge references."""
    seen: dict[tuple, Finding] = {}
    for f in findings:
        key = (f.source_tool, f.cve or f.title, f.file_path, f.line_start)
        if key in seen:
            seen[key].references = sorted(set(seen[key].references) | set(f.references))
        else:
            seen[key] = f
    return sorted(seen.values(), key=lambda f: (SEVERITIES.index(f.severity), f.file_path or "", f.line_start or 0))
