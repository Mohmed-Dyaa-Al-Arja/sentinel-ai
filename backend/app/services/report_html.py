"""Self-contained HTML report (nine sections) built only from one scan's report dict."""
from collections import Counter
from html import escape

TITLES = {
    "en": ["Executive Summary", "Scope & Sources", "Project Metrics", "Findings Categories", "Technical Analysis",
           "Remediation Plan", "Acceptance Criteria", "Data Limitations", "Conclusion"],
    "ar": ["الملخص التنفيذي", "نطاق الفحص ومصادر النتائج", "مؤشرات المشروع", "فئات الملاحظات", "التحليل الفني",
           "خطة المعالجة", "معايير القبول", "القيود ودقة البيانات", "الخلاصة"],
}


def _e(value) -> str:
    return escape(str(value if value not in (None, "") else "—"))


def _table(rows) -> str:
    return "<table>" + "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def render_html(d: dict, lang: str = "en") -> bytes:
    ar = lang == "ar"
    def say(en, arabic):
        return arabic if ar else en
    fs = d["findings"]
    total = len(fs)
    unique = len({(f["title"], f["file_path"], f["line_start"], f["cve"]) for f in fs})
    urgent = sum(f["severity"] in ("CRITICAL", "HIGH") for f in fs)
    tools = d["tool_executions"]
    bad = [t["tool_name"] for t in tools if t["status"] in ("failed", "error", "timeout", "skipped")]
    overview = say(f"{total} potential finding(s), {urgent} of them critical or high.",
                   f"{total} ملاحظة محتملة، منها {urgent} حرجة أو عالية.")
    body = [
        f"<p>{_e(overview)}</p>",
        f"<p>{_e(d['project_name'])} · scan {_e(d['scan_id'])} · {_e(d['generated_at'])}</p>"
        + _table([(t["tool_name"], t["status"], t["findings_count"]) for t in tools]),
        _table([(say("Total", "الإجمالي"), total), (say("Unique", "الفريدة"), unique), *d["summary"].items()]),
        _table(sorted(Counter(f["category"] for f in fs).items())),
        "".join(f"<h3>[{_e(f['severity'])}] {_e(f['title'])}</h3>"
                f"<p dir='ltr'>{_e(f['file_path'])}:{_e(f['line_start'])} · {_e(f['source_tool'])}</p>"
                f"<p>{_e(f['description'])}</p><pre dir='ltr'>{_e(f['evidence'])}</pre>" for f in fs) or "<p>—</p>",
        _table([(f["severity"], f["title"], f["recommendation"]) for f in fs]),
        f"<p>{_e(say('Each critical or high finding is fixed or formally accepted, and a new scan confirms it.', 'كل ملاحظة حرجة أو عالية يتم إصلاحها أو قبولها رسميًا، ويؤكد ذلك فحص جديد.'))}</p>",
        f"<p>{_e(d['limitations'])}</p><p>{_e(say('Duplicates removed before storage are not counted.', 'النتائج المكررة المحذوفة قبل التخزين غير محسوبة.'))}</p>"
        + (f"<p>{_e(say('Incomplete tools', 'أدوات لم تكتمل'))}: {_e(', '.join(bad))}</p>" if bad else ""),
        f"<p>{_e(overview)} {_e(say('This covers only the scan named above.', 'هذا يخص الفحص المذكور أعلاه فقط.'))}</p>",
    ]
    sections = "".join(f"<h2>{i}. {_e(title)}</h2>{content}"
                       for i, (title, content) in enumerate(zip(TITLES["ar" if ar else "en"], body), 1))
    return (f"<!doctype html><html lang='{'ar' if ar else 'en'}' dir='{'rtl' if ar else 'ltr'}'><meta charset='utf-8'>"
            "<style>body{font-family:Arial,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#111;background:#fff}"
            "table{border-collapse:collapse;width:100%}td{border:1px solid #ccc;padding:6px}pre{white-space:pre-wrap}</style>"
            f"<h1>Sentinel AI — {_e(d['project_name'])}</h1>{sections}</html>").encode("utf-8")
