import io
import re

from sqlalchemy.orm import Session

from app.models import Report, Scan

LIMITS = ("Advisory analysis only. Findings are potential issues and are not proven exploitable. "
          "The platform does not modify code or run exploits.")
SEV = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]


_ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


def _clean_report_text(value: object) -> str:
    """Remove terminal escape sequences and XML-illegal characters from report content."""
    text = _ANSI_ESCAPE_RE.sub("", str(value or ""))
    cleaned = []
    for char in text:
        code = ord(char)
        # XML 1.0 permits TAB, LF, CR and the standard Unicode scalar ranges only.
        if code in (0x09, 0x0A, 0x0D) or (
            0x20 <= code <= 0xD7FF
            or 0xE000 <= code <= 0xFFFD
            or 0x10000 <= code <= 0x10FFFF
        ):
            cleaned.append(char)
    return "".join(cleaned)


def project_scan_findings(scan: Scan) -> list:
    """Return only findings whose scan AND project agree with this scan context.

    The database stores both identifiers for efficient filtering. Checking both here
    prevents a malformed or legacy row from crossing project boundaries in reports.
    """
    return [
        finding for finding in scan.findings
        if finding.scan_id == scan.id and finding.project_id == scan.project_id
    ]


def summarize(scan: Scan) -> dict:
    summary = {key.lower(): 0 for key in SEV}
    for finding in project_scan_findings(scan):
        severity = str(finding.severity).upper()
        if severity in SEV:
            summary[severity.lower()] += 1
    return summary


def create_report(db: Session, scan: Scan) -> Report:
    r = Report(scan_id=scan.id, summary=summarize(scan))
    db.add(r)
    return r


def executive_summary(scan: Scan, summary: dict) -> str:
    total = sum(summary.values())
    if total == 0:
        return "No potential issues were reported by the tools that ran."
    top = next((k for k in SEV if summary.get(k.lower())), "INFO")
    return (f"{total} potential issue(s) found. Highest severity: {top}. "
            f"Critical {summary['critical']}, High {summary['high']}, Medium {summary['medium']}, "
            f"Low {summary['low']}, Info {summary['info']}.")


def build_report_dict(scan: Scan, report: Report) -> dict:
    fs = sorted(project_scan_findings(scan), key=lambda f: SEV.index(f.severity) if f.severity in SEV else 9)
    # Recompute from the scoped finding set instead of trusting a potentially stale
    # summary snapshot created before project isolation was enforced.
    scoped_summary = {key.lower(): 0 for key in SEV}
    for finding in fs:
        severity = str(finding.severity).upper()
        if severity in SEV:
            scoped_summary[severity.lower()] += 1
    return {
        "id": report.id, "scan_id": scan.id, "project_id": scan.project_id,
        "project_name": getattr(scan.project, "name", None),
        "generated_at": report.generated_at,
        "executive_summary": executive_summary(scan, scoped_summary),
        "summary": scoped_summary,
        "tool_coverage": tool_coverage(scan),
        "findings": [{"id": str(f.id), "title": f.title, "severity": f.severity, "source_tool": f.source_tool,
                      "category": f.category, "file_path": f.file_path, "line_start": f.line_start,
                      "evidence": f.evidence, "description": f.description, "cwe": f.cwe, "cve": f.cve,
                      "recommendation": f.recommendation} for f in fs],
        "tool_executions": [{"tool_name": t.tool_name, "status": t.status, "findings_count": t.findings_count,
                             "error_message": t.error_message} for t in scan.tool_executions],
        "limitations": LIMITS,
    }


def _pdf_arabic(value: object) -> str:
    """Shape Arabic and apply the Unicode bidi algorithm for ReportLab's canvas."""
    import arabic_reshaper
    from bidi.algorithm import get_display
    from xml.sax.saxutils import escape

    return escape(get_display(arabic_reshaper.reshape(_clean_report_text(value))))


def render_pdf(d: dict, lang: str = "en") -> bytes:
    """Render a structured PDF report in the requested language (Arabic RTL or English LTR)."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )
    from xml.sax.saxutils import escape

    ar = str(lang).lower().startswith("ar")
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    font_name = "Helvetica"
    if ar:
        # Installed by the backend image; fail clearly rather than producing garbled Arabic.
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        pdfmetrics.registerFont(TTFont("SentinelArabic", font_path))
        font_name = "SentinelArabic"

    align = TA_RIGHT if ar else TA_LEFT

    def txt(value: object) -> str:
        return _pdf_arabic(value) if ar else escape(_clean_report_text(value))

    title_style = ParagraphStyle(
        "SentinelTitle", parent=styles["Title"], fontName=font_name,
        fontSize=18, leading=24, alignment=align, spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "SentinelBody", parent=styles["BodyText"], fontName=font_name,
        fontSize=9, leading=14, alignment=align, spaceAfter=5,
    )
    heading_style = ParagraphStyle(
        "SentinelHeading", parent=styles["Heading2"], fontName=font_name,
        fontSize=12, leading=17, alignment=align, spaceBefore=10, spaceAfter=5,
    )
    small_style = ParagraphStyle(
        "SentinelSmall", parent=body_style, fontSize=8, leading=11,
    )

    labels = ({
        "title": "Sentinel AI — تقرير التقييم الأمني",
        "prepared": "أُعِدّ بواسطة Sentinel AI",
        "project": "المشروع", "scan": "الفحص", "date": "تاريخ الإصدار",
        "summary": "الملخص التنفيذي", "severity": "الخطورة", "count": "عدد النتائج",
        "scope": "نطاق الفحص وتغطية الأدوات", "tool": "الأداة", "status": "الحالة",
        "findings": "النتائج", "none": "لم تُسجّل نتائج في هذا الفحص.",
        "where": "الموضع", "evidence": "الدليل", "description": "التفاصيل التقنية",
        "fix": "التوصية بالإصلاح", "limits": "حدود التقرير",
        "ran": "عملت ووجدت نتائج", "empty": "عملت ولم تجد نتائج",
        "failed": "فشلت أو انتهت مهلتها", "skipped": "تم تخطيها / غير منطبقة",
        "sev": {"CRITICAL": "حرجة", "HIGH": "عالية", "MEDIUM": "متوسطة",
                "LOW": "منخفضة", "INFO": "معلوماتية"},
    } if ar else {
        "title": "Sentinel AI — Security Assessment Report",
        "prepared": "Prepared by Sentinel AI automated assessment",
        "project": "Project", "scan": "Scan", "date": "Generated",
        "summary": "Executive summary", "severity": "Severity", "count": "Findings",
        "scope": "Scan scope and tool coverage", "tool": "Tool", "status": "Status",
        "findings": "Findings", "none": "No findings were reported by this scan.",
        "where": "Location", "evidence": "Evidence", "description": "Technical details",
        "fix": "Recommended remediation", "limits": "Limitations",
        "ran": "Ran and reported findings", "empty": "Ran with no findings",
        "failed": "Failed or timed out", "skipped": "Skipped / not applicable",
        "sev": {"CRITICAL": "Critical", "HIGH": "High", "MEDIUM": "Medium",
                "LOW": "Low", "INFO": "Informational"},
    })

    def para(value: object, style=body_style) -> Paragraph:
        return Paragraph(txt(value), style)

    story = [
        para(labels["title"], title_style),
        para(labels["prepared"], small_style),
        para(f'{labels["project"]}: {d.get("project_name") or "—"}    |    '
             f'{labels["scan"]}: {str(d.get("scan_id"))[:8]}    |    '
             f'{labels["date"]}: {str(d.get("generated_at"))[:19]}', small_style),
        Spacer(1, 5 * mm),
        para(labels["summary"], heading_style),
        para(d.get("executive_summary") if not ar else _arabic_summary(d.get("summary") or {}), body_style),
    ]

    counts = d.get("summary") or {}
    summary_rows = [[labels["severity"], labels["count"]]]
    for key in SEV:
        summary_rows.append([labels["sev"][key], str(counts.get(key.lower(), 0))])
    summary_rows.append(["الإجمالي" if ar else "Total", str(sum(counts.values()))])
    summary_table = Table(
        [[para(cell, small_style) for cell in row] for row in summary_rows],
        colWidths=[115 * mm, 35 * mm], repeatRows=1, hAlign="RIGHT" if ar else "LEFT",
    )
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123447")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fafc")),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT" if ar else "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [summary_table, para(labels["scope"], heading_style)]

    coverage = d.get("tool_coverage") or {}
    coverage_rows = [[labels["tool"], labels["status"], labels["count"]]]
    for bucket, status_label in (
        ("ran", labels["ran"]), ("found_nothing", labels["empty"]),
        ("skipped", labels["skipped"]), ("failed", labels["failed"])
    ):
        for row in coverage.get(bucket, []):
            reason = f' — {row["reason"]}' if bucket in ("failed", "skipped") and row.get("reason") else ""
            coverage_rows.append([
                para(row.get("label") or row.get("tool") or "", small_style),
                para(status_label + reason, small_style),
                para(str(row.get("findings", 0)), small_style),
            ])
    if len(coverage_rows) == 1:
        coverage_rows.append([para("—", small_style)] * 3)
    coverage_table = Table(
        coverage_rows, colWidths=[48 * mm, 82 * mm, 20 * mm],
        repeatRows=1, hAlign="RIGHT" if ar else "LEFT",
    )
    coverage_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123447")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT" if ar else "LEFT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(coverage_table)

    story.append(para(labels["findings"], heading_style))
    if not d.get("findings"):
        story.append(para(labels["none"], body_style))
    for index, finding in enumerate(d.get("findings", []), 1):
        severity = labels["sev"].get(str(finding.get("severity", "")).upper(), finding.get("severity", ""))
        heading = (f'{index}. [{severity}] {finding.get("title", "")}' if not ar
                   else f'[{severity}] {finding.get("title", "")}')
        detail = [para(heading, body_style)]
        location = finding.get("file_path") or ""
        if finding.get("line_start"):
            location += f':{finding["line_start"]}'
        if location:
            detail.append(para(f'{labels["where"]}: {location}', small_style))
        if finding.get("description"):
            detail.append(para(f'{labels["description"]}: {finding["description"]}', body_style))
        if finding.get("evidence"):
            detail.append(para(f'{labels["evidence"]}: {finding["evidence"]}', small_style))
        if finding.get("recommendation"):
            detail.append(para(f'{labels["fix"]}: {finding["recommendation"]}', body_style))
        story.append(KeepTogether(detail))
        story.append(Spacer(1, 3 * mm))

    story += [Spacer(1, 4 * mm), para(labels["limits"], heading_style),
              para(d.get("limitations", ""), small_style)]
    SimpleDocTemplate(
        buf, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=labels["title"], author="Sentinel AI",
    ).build(story)
    return buf.getvalue()


def _arabic_summary(summary: dict) -> str:
    total = sum(summary.values())
    if not total:
        return "لم تُبلّغ الأدوات التي نُفذت عن أي نتائج."
    return (
        f'تم رصد {total} نتيجة محتملة. '
        f'حرجة {summary.get("critical", 0)}، عالية {summary.get("high", 0)}، '
        f'متوسطة {summary.get("medium", 0)}، منخفضة {summary.get("low", 0)}، '
        f'معلوماتية {summary.get("info", 0)}.'
    )


# --- tool coverage: "found nothing" must be distinguishable from "did not run" -----------------

TOOL_LABEL = {"semgrep": "semgrep", "osv": "osv (dependency advisories)", "gitleaks": "gitleaks",
              "codeql": "codeql", "upload-guard": "upload guard", "builtin-sast": "built-in SAST",
              "builtin-deps": "built-in dependency check", "builtin-secrets": "built-in secret check"}


def tool_coverage(scan: Scan) -> dict:
    """Keep findings, clean runs, skipped checks and real execution failures distinct."""
    ran, empty, failed, skipped = [], [], [], []
    for t in scan.tool_executions:
        row = {"tool": t.tool_name, "label": TOOL_LABEL.get(t.tool_name, t.tool_name), "status": t.status,
               "findings": t.findings_count or 0, "reason": t.error_message or t.reason}
        if t.status in ("skipped", "not_installed", "unavailable"):
            skipped.append(row)
        elif t.status in ("failed", "error", "timeout"):
            failed.append(row)
        elif (t.findings_count or 0) == 0:
            empty.append(row)
        else:
            ran.append(row)
    return {
        "ran": ran, "found_nothing": empty, "failed": failed, "skipped": skipped,
        "summary": (f"{len(ran)} tool(s) reported findings, {len(empty)} ran and found nothing, "
                    f"{len(skipped)} skipped, {len(failed)} failed or timed out."),
    }


# --- CSV --------------------------------------------------------------------------------------

def render_csv(d: dict) -> bytes:
    import csv
    import io as _io

    buf = _io.StringIO()
    w = csv.writer(buf)
    w.writerow(["severity", "tool", "category", "title", "file", "line", "evidence", "fix", "cwe", "cve"])
    for f in d["findings"]:
        w.writerow([f["severity"], f["source_tool"], f["category"], f["title"], f.get("file_path") or "",
                    f.get("line_start") or "", f.get("evidence") or "", f.get("recommendation") or "",
                    f.get("cwe") or "", f.get("cve") or ""])
    return buf.getvalue().encode("utf-8-sig")  # BOM so Excel opens Arabic and accents correctly


# --- DOCX -------------------------------------------------------------------------------------

T = {
    "en": {
        "sev": {"CRITICAL": "Critical", "HIGH": "High", "MEDIUM": "Medium", "LOW": "Low", "INFO": "Info"},
        "title": "Sentinel AI — Security Assessment Report",
        "prepared": "Prepared by: Sentinel AI automated assessment",
        "project": "Project", "scan": "Scan", "date": "Generated",
        "summary": "Summary", "severity": "Severity", "count": "Findings", "total": "Total",
        "scope": "Scope and tools", "tool": "Tool", "status": "Status", "found": "Findings",
        "findings": "Findings", "problem": "Problem", "where": "Where", "evidence": "Evidence",
        "fix": "How to fix", "recommendation": "Recommendation", "none": "No findings to report.",
        "limits": "Limitations", "ran": "ran, reported findings", "empty": "ran, found nothing",
        "failed": "failed or timed out", "skipped": "skipped / not applicable",
        "prio": {"CRITICAL": "Fix before any deployment. Treat as blocking.",
                 "HIGH": "Fix in the current cycle, before the next release.",
                 "MEDIUM": "Schedule a fix in the next iteration.",
                 "LOW": "Fix when convenient; track it.",
                 "INFO": "Informational: review and decide."},
    },
    "ar": {
        "sev": {"CRITICAL": "حرجة", "HIGH": "عالية", "MEDIUM": "متوسطة", "LOW": "منخفضة", "INFO": "معلوماتية"},
        "title": "Sentinel AI — تقرير تقييم أمني",
        "prepared": "أُعِدّ بواسطة: تقييم Sentinel AI الآلي",
        "project": "المشروع", "scan": "الفحص", "date": "تاريخ الإصدار",
        "summary": "الملخص", "severity": "الخطورة", "count": "عدد النتائج", "total": "الإجمالي",
        "scope": "النطاق والأدوات", "tool": "الأداة", "status": "الحالة", "found": "النتائج",
        "findings": "النتائج", "problem": "المشكلة", "where": "الموضع", "evidence": "الدليل",
        "fix": "طريقة الإصلاح", "recommendation": "التوصية", "none": "لا توجد نتائج لعرضها.",
        "limits": "حدود التقرير", "ran": "عملت ووجدت نتائج", "empty": "عملت ولم تجد شيئاً",
        "failed": "فشلت أو انتهت مهلتها", "skipped": "تم تخطيها / غير منطبقة",
        "tpl": {
            "SAST": {
                "problem": "نمط برمجي غير آمن في {file}{line}، رصده {tool}. الكود يمرّر مدخلات غير موثوقة إلى عملية حساسة دون تحقّق كافٍ.",
                "impact": "قد يستغل مهاجم هذه المدخلات لتنفيذ أوامر أو قراءة بيانات لا يُفترض أن يصل إليها.",
                "fix": "تحقّق من المدخلات وقيّدها، واستخدم البديل الآمن الذي تقترحه الأداة، وأضف اختباراً يغطي الحالة.",
                "rec": "راجع الكود المحيط بهذا السطر قبل الإصدار القادم، وأضف قاعدة ثابتة في مراجعة الكود تمنع تكرار النمط.",
            },
            "SCA": {
                "problem": "حزمة تابعة بإصدار يحمل ثغرة معروفة، رصدها {tool}. الثغرة مسجّلة تحت {cve}.",
                "impact": "استغلال الثغرة يعتمد على مسار الاستخدام داخل التطبيق، وقد يسمح بتنفيذ كود أو تعطيل الخدمة أو كشف بيانات.",
                "fix": "ارفع الحزمة إلى إصدار مُصلح، وثبّت الإصدارات في ملف الاعتماديات، وأعد بناء الصور بعد الترقية.",
                "rec": "أضف فحصاً دورياً للاعتماديات في خط النشر، وراجع بقية الحزم القديمة في نفس الملف.",
            },
            "SECRETS": {
                "problem": "ملف أو قيمة تُستخدم لحفظ بيانات دخول في {file}{line}، رصدها {tool}.",
                "impact": "أي تسريب لهذه القيمة يمنح وصولاً مباشراً إلى الخدمة المرتبطة بها، ولا يمكن سحبه بعد نشره في مستودع.",
                "fix": "بدّل القيمة من مزوّدها فوراً، وأزلها من المستودع ومن تاريخ git، واقرأها من متغيّرات البيئة أو مدير أسرار.",
                "rec": "اعتبر القيمة مكشوفة حتى لو حُذفت لاحقاً، وأضف فحص الأسرار إلى خط النشر قبل الدمج.",
            },
            "CONFIG": {
                "problem": "إعداد غير آمن في {file}{line}، رصده {tool}.",
                "impact": "الإعداد الضعيف يوسّع سطح الهجوم أو يقلّل الحماية المتوقعة من الخدمة.",
                "fix": "طبّق الإعداد الآمن المقترح من الأداة، وأعد نشر الخدمة بعد التغيير.",
                "rec": "راجع الإعدادات ضمن قائمة تحقّق النشر، وثبّتها في قوالب البنية التحتية.",
            },
            "DAST": {
                "problem": "سلوك غير آمن ظهر أثناء الفحص الديناميكي للموقع في {file}{line}، رصده {tool}.",
                "impact": "قد يسمح هذا السلوك بتجاوز حماية أو كشف بيانات عند استغلاله من متصفح عادي.",
                "fix": "راجع الإعداد على الخادم وطبّق التصحيح المقترح، ثم أعد الفحص للتأكد.",
                "rec": "أعد الفحص بعد كل تغيير على الخدمة، ووثّق الاستثناءات المقبولة صراحة.",
            },
            "DEFAULT": {
                "problem": "نتيجة أمنية في {file}{line}، رصدها {tool}.",
                "impact": "تحتاج مراجعة بشرية لتحديد أثرها الفعلي على هذا التطبيق.",
                "fix": "راجع النتيجة وطبّق التصحيح المقترح من الأداة.",
                "rec": "أضف النتيجة إلى قائمة المتابعة وحدّد مسؤولاً لها.",
            },
        },
        "technical": "تفصيل تقني",
        "prio": {"CRITICAL": "أصلحها قبل أي نشر. تُعدّ مانعة للإصدار.",
                 "HIGH": "أصلحها في الدورة الحالية وقبل الإصدار القادم.",
                 "MEDIUM": "جدول إصلاحها في الدورة القادمة.",
                 "LOW": "أصلحها عند الإمكان مع متابعتها.",
                 "INFO": "معلومة: راجعها وقرر."},
    },
}


def _docx_rtl(paragraph, size: float | None = None, bold: bool = False, font: str = "Arial") -> None:
    """Make a paragraph right-to-left with an Arabic-capable font (Word honours w:bidi + w:rtl)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    pPr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    pPr.append(bidi)
    for run in paragraph.runs:
        run.font.name = font
        run.font.size = Pt(size or 11)
        run.bold = bold
        rPr = run._element.get_or_add_rPr()
        rtl = OxmlElement("w:rtl")
        rPr.append(rtl)
        rfonts = OxmlElement("w:rFonts")
        rfonts.set(qn("w:cs"), font)
        rfonts.set(qn("w:ascii"), font)
        rfonts.set(qn("w:hAnsi"), font)
        rPr.append(rfonts)


def render_docx(d: dict, lang: str = "en") -> bytes:
    """Client-ready Word report. Arabic is real RTL: bidi paragraphs, w:rtl runs, Arabic font."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ar = str(lang).lower().startswith("ar")
    t = T["ar" if ar else "en"]
    font = "Arial" if ar else "Calibri"
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.7)
        section.right_margin = Inches(0.7)
    style = doc.styles["Normal"]
    style.font.name = font
    style.font.size = Pt(11)

    def para(text: str, size: float = 11, bold: bool = False, align_right: bool = False, color=None):
        p = doc.add_paragraph()
        p.add_run(_clean_report_text(text))
        if ar or align_right:
            _docx_rtl(p, size, bold, font)
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        else:
            for r in p.runs:
                r.font.name = font
                r.font.size = Pt(size)
                r.bold = bold
        if color:
            for r in p.runs:
                r.font.color.rgb = RGBColor(*color)
        return p

    para(t["title"], 20, True)
    para(t["prepared"], 10)
    meta = f'{t["project"]}: {d.get("project_name") or "—"}   |   {t["scan"]}: {str(d.get("scan_id"))[:8]}   |   {t["date"]}: {str(d.get("generated_at"))[:19]}'
    para(meta, 10)

    para(t["summary"], 14, True)
    counts0 = d["summary"]
    total0 = sum(counts0.values())
    if ar:
        if total0 == 0:
            summary_text = "لم تُبلّغ الأدوات التي عملت عن أي نتائج."
        else:
            top = next((k for k in SEV if counts0.get(k.lower())), "INFO")
            summary_text = (f"تم رصد {total0} نتيجة محتملة. أعلى خطورة: {t['sev'][top]}. "
                            f"حرجة {counts0.get('critical', 0)}، عالية {counts0.get('high', 0)}، "
                            f"متوسطة {counts0.get('medium', 0)}، منخفضة {counts0.get('low', 0)}، "
                            f"معلوماتية {counts0.get('info', 0)}.")
    else:
        summary_text = d["executive_summary"]
    para(summary_text, 11)
    counts = d["summary"]
    rows = ([(t["severity"], t["count"])] + [(t["sev"][k] if ar else k, str(counts.get(k.lower(), 0))) for k in SEV]
            + [(t["total"], str(sum(counts.values())))])
    table = doc.add_table(rows=0, cols=2)
    table.style = "Light Grid Accent 1"
    if ar:
        table.alignment = WD_TABLE_ALIGNMENT.RIGHT
        table._tbl.tblPr.append(OxmlElement("w:bidiVisual"))
    for a, b in rows:
        cells = table.add_row().cells
        for i, val in enumerate((a, b)):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.add_run(_clean_report_text(val))
            if ar:
                _docx_rtl(p, 10, a == t["severity"] or a == t["total"])
            else:
                for r in p.runs:
                    r.font.size = Pt(10)

    para(t["scope"], 14, True)
    cov = d.get("tool_coverage") or {"ran": [], "found_nothing": [], "failed": []}
    tt = doc.add_table(rows=1, cols=3)
    tt.style = "Light Grid Accent 1"
    if ar:
        tt.alignment = WD_TABLE_ALIGNMENT.RIGHT
        tt._tbl.tblPr.append(OxmlElement("w:bidiVisual"))
    for i, h in enumerate((t["tool"], t["status"], t["found"])):
        cell = tt.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        p.add_run(h)
        if ar:
            _docx_rtl(p, 10, True)
    for bucket, label in (("ran", t["ran"]), ("found_nothing", t["empty"]),
                          ("skipped", t["skipped"]), ("failed", t["failed"])):
        for row in cov.get(bucket, []):
            cells = tt.add_row().cells
            cells[0].text = _clean_report_text(row.get("label") or row["tool"])
            cells[1].text = _clean_report_text(label + (f" — {row['reason']}" if bucket in ("failed", "skipped") and row.get("reason") else ""))
            cells[2].text = _clean_report_text(str(row.get("findings", 0)))
            if ar:
                for c in cells:
                    for p in c.paragraphs:
                        _docx_rtl(p, 10)
    if ar:
        para(f"{len(cov.get('ran', []))} أداة أبلغت عن نتائج، "
             f"{len(cov.get('found_nothing', []))} عملت ولم تجد شيئاً، "
             f"{len(cov.get('skipped', []))} تم تخطيها، "
             f"{len(cov.get('failed', []))} فشلت أو انتهت مهلتها.", 10)
    elif cov.get("summary"):
        para(cov["summary"], 10)

    para(t["findings"], 14, True)
    if not d["findings"]:
        para(t["none"], 11)
    for n, f in enumerate(d["findings"], 1):
        sev_label = t["sev"].get(f["severity"], f["severity"]) if ar else f["severity"]
        head = f'• [{sev_label}] {f["title"]}' if ar else f'{n}. [{sev_label}] {f["title"]}'
        para(head, 12, True)
        loc = f.get("file_path") or ""
        if f.get("line_start"):
            loc += f':{f["line_start"]}'
        if loc:
            para(f'{t["where"]}: {loc}', 10)
        # Keep scanner-provided technical text verbatim. Translate report structure and labels,
        # but never invent impact or remediation claims that the scanner did not return.
        if f.get("description"):
            para(f'{t["problem"]}: {f["description"]}', 10)
        if f.get("evidence"):
            para(f'{t["evidence"]}: {f["evidence"]}', 9)
        if f.get("recommendation"):
            para(f'{t["fix"]}: {f["recommendation"]}', 10)
        para(f'{t["recommendation"]}: {t["prio"].get(f["severity"], "")}', 10)

    para(t["limits"], 12, True)
    para(d["limitations"], 9)

    import io as _io
    buf = _io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
