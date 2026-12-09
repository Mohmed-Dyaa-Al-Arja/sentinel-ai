"""Render the shared report blocks to HTML, Word and PDF (Arabic RTL or English)."""
import io
from html import escape

from app.services.report_ai import blocks
from app.services.report_service import _clean_report_text as clean, _docx_rtl

SIZE = {"title": 18, "h": 14, "h3": 12, "p": 11, "small": 9, "link": 10}


def to_html(c: dict) -> bytes:
    tag = {"title": "h1", "h": "h2", "h3": "h3", "p": "p", "small": "small"}
    body = "".join(f"<p><a href='{escape(t[1])}'>{escape(t[0])}</a></p>" if s == "link"
                   else f"<{tag[s]} dir='auto'>{escape(clean(t))}</{tag[s]}>" for s, t in blocks(c))
    return (f"<!doctype html><html dir='{'rtl' if c['ar'] else 'ltr'}'><meta charset='utf-8'><style>"
            "body{font-family:Arial,sans-serif;max-width:820px;margin:24px auto;padding:0 16px;color:#111;background:#fff;"
            "line-height:1.7;overflow-wrap:anywhere}small{display:block;color:#555}h2{color:#123447;border-bottom:1px solid #ccc}"
            f"</style>{body}</html>").encode("utf-8")


def _docx_link(paragraph, label: str, url: str) -> None:
    from docx.opc.constants import RELATIONSHIP_TYPE
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
    run = paragraph.add_run(label)
    props = run._element.get_or_add_rPr()
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "1155CC")
    props.append(color)
    run.underline = True
    link.append(run._element)
    paragraph._p.append(link)


def to_docx(c: dict) -> bytes:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    for style, text in blocks(c):
        if style == "link":
            _docx_link(doc.add_paragraph(), text[0], text[1])
            continue
        level = {"title": 0, "h": 1, "h3": 2}.get(style)
        p = doc.add_paragraph() if level is None else doc.add_heading(level=level)
        run = p.add_run(clean(text))
        if style == "small":
            run.font.size = Pt(9)
        if c["ar"]:
            _docx_rtl(p, SIZE[style], level is not None)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def to_pdf(c: dict) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    font, shape = "Helvetica", lambda s: s
    if c["ar"]:
        import arabic_reshaper
        from bidi.algorithm import get_display

        pdfmetrics.registerFont(TTFont("SentinelArabic", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
        font = "SentinelArabic"

        def shape(s):
            return get_display(arabic_reshaper.reshape(s), base_dir="R")
    buf = io.BytesIO()
    width, height = A4
    margin = 54
    pdf = canvas.Canvas(buf, pagesize=A4)
    y = height - margin
    for style, text in blocks(c):
        url = None
        if style == "link":
            text, url = text
        size = SIZE[style]
        y -= size * (0.9 if style.startswith("h") else 0.25)
        lines, line = [], ""
        for word in clean(text).split():
            while pdfmetrics.stringWidth(word, font, size) > width - 2 * margin:  # a very long path
                lines, word, line = lines + ([line] if line else []) + [word[:60]], word[60:], ""
            trial = f"{line} {word}".strip()
            if line and pdfmetrics.stringWidth(shape(trial), font, size) > width - 2 * margin:
                lines.append(line)
                line = word
            else:
                line = trial
        # wrap first, then apply bidi per line, otherwise Arabic lines come out in reverse order
        for ln in lines + [line]:
            if y < margin + size:
                pdf.showPage()
                y = height - margin
            pdf.setFont(font, size)
            pdf.setFillColorRGB(*((0.07, 0.33, 0.8) if url else (0, 0, 0)))
            # English-only lines stay left to right, so punctuation and paths are not reordered
            rtl = c["ar"] and any("\u0600" <= ch <= "\u06ff" for ch in ln)
            drawn = shape(ln) if rtl else ln
            x = width - margin - pdf.stringWidth(drawn, font, size) if rtl else margin
            pdf.drawString(x, y, drawn)
            if url:
                pdf.linkURL(url, (x, y - 2, x + pdf.stringWidth(drawn, font, size), y + size), relative=0)
            y -= size * 1.55
    pdf.save()
    return buf.getvalue()
