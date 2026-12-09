"""Understand the project WITHOUT running any of its code: file extensions, manifests, framework hints."""
import json
from pathlib import Path

SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
LANG = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
        ".java": "Java", ".go": "Go", ".php": "PHP", ".rb": "Ruby", ".cs": "C#"}
MANIFESTS = {"requirements.txt": "PyPI", "package-lock.json": "npm", "package.json": "npm", "pyproject.toml": "PyPI",
             "pom.xml": "Maven", "go.mod": "Go"}
WEB_HINTS = ("flask", "django", "fastapi", "express", "next", "react", "koa", "spring")


def profile_project(root: str) -> dict:
    base = Path(root)
    langs: dict[str, int] = {}
    manifests, hints, n = [], set(), 0
    for p in base.rglob("*"):
        if not p.is_file() or set(p.relative_to(base).parts) & SKIP:
            continue
        n += 1
        if p.suffix in LANG:
            langs[LANG[p.suffix]] = langs.get(LANG[p.suffix], 0) + 1
        if p.name in MANIFESTS:
            manifests.append({"file": str(p.relative_to(base)), "ecosystem": MANIFESTS[p.name]})
            try:
                txt = p.read_text(errors="ignore").lower()
                if p.name == "package.json":
                    txt = " ".join(json.loads(txt).get("dependencies", {}).keys()) if txt.strip() else ""
                hints |= {h for h in WEB_HINTS if h in txt}
            except (OSError, ValueError):
                pass
    app_type = "web_application" if hints else ("library_or_script" if langs else "unknown")
    return {"file_count": n, "languages": dict(sorted(langs.items(), key=lambda x: -x[1])),
            "manifests": manifests, "frameworks": sorted(hints), "app_type": app_type}


def profiler(state):
    prof = profile_project(state["repo_path"])
    log = state.get("decision_log", []) + [{"step": "profiler", "decision": "profile built",
                                            "reason": f"{prof['file_count']} files, languages {list(prof['languages'])}, "
                                                      f"{len(prof['manifests'])} manifest(s), app type {prof['app_type']}"}]
    return {"project_profile": prof, "decision_log": log, "current_step": "profiling"}
