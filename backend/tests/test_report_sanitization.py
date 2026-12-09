from app.services.report_service import _clean_report_text, render_docx, render_pdf


def _sample_report():
    return {
        "project_name": "demo",
        "scan_id": "12345678-1234-1234-1234-123456789012",
        "generated_at": "2026-12-08T12:00:00",
        "executive_summary": "1 potential issue found.",
        "summary": {"critical": 0, "high": 1, "medium": 0, "low": 0, "info": 0},
        "tool_coverage": {"ran": [], "found_nothing": [], "skipped": [], "failed": [], "summary": "0 tools"},
        "findings": [{
            "severity": "HIGH", "title": "Unsafe output", "file_path": "src/app.py",
            "line_start": 12, "description": "Description", "evidence": "bad\x00text\x1b[31mRED\x1b[0m",
            "recommendation": "Sanitize output",
        }],
        "limitations": "Advisory only",
    }


def test_report_text_removes_terminal_and_xml_control_characters():
    assert _clean_report_text("a\x00b\x1b[31mRED\x1b[0m") == "abRED"


def test_docx_export_handles_xml_invalid_evidence():
    result = render_docx(_sample_report(), "en")
    assert result.startswith(b"PK")


def test_pdf_export_handles_terminal_escape_sequences():
    result = render_pdf(_sample_report(), "en")
    assert result.startswith(b"%PDF")
