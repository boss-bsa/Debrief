"""
Result router - handles fetching processing results and exports.
"""

import io
import json
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models import ResultResponse, ErrorResponse, ProcessingStatus, UpdateRecapRequest
from app.services.processor import Processor
from app.routers.process import processing_jobs

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/result/{file_id}",
    response_model=ResultResponse,
    responses={404: {"model": ErrorResponse}},
)
async def get_result(file_id: str):
    """
    Get the processing result for a given file_id.

    Returns the current status, transcript, and recap (including Thai and English versions) if processing is complete.
    """
    # First check in-memory jobs
    if file_id in processing_jobs:
        result = processing_jobs[file_id]
        return ResultResponse(
            file_id=result.get("file_id", file_id),
            status=result.get("status", ProcessingStatus.UPLOADED),
            recap=result.get("recap"),
            recap_th=result.get("recap_th"),
            recap_en=result.get("recap_en"),
            transcript=result.get("transcript"),
            error=result.get("error"),
            progress=result.get("progress"),
            created_at=result.get("created_at"),
            completed_at=result.get("completed_at"),
        )

    # Then check persisted results
    result = Processor.get_result(file_id)
    if result:
        return ResultResponse(
            file_id=result.get("file_id", file_id),
            status=result.get("status", ProcessingStatus.UPLOADED),
            recap=result.get("recap"),
            recap_th=result.get("recap_th"),
            recap_en=result.get("recap_en"),
            transcript=result.get("transcript"),
            error=result.get("error"),
            progress=result.get("progress"),
            created_at=result.get("created_at"),
            completed_at=result.get("completed_at"),
        )

    raise HTTPException(status_code=404, detail=f"No result found for id: {file_id}")


@router.put(
    "/result/{file_id}",
    response_model=ResultResponse,
    responses={404: {"model": ErrorResponse}},
)
async def update_result(file_id: str, body: UpdateRecapRequest):
    """
    Update the recap data for a given file_id.

    Accepts partial updates — only the fields provided will be overwritten.
    This allows users to edit the AI-generated summary from the frontend.
    """
    # Load existing result
    result = None
    if file_id in processing_jobs:
        result = processing_jobs[file_id]
    else:
        result = Processor.get_result(file_id)

    if not result:
        raise HTTPException(status_code=404, detail=f"No result found for id: {file_id}")

    if result.get("status") != ProcessingStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Cannot edit: processing not yet complete")

    # Apply updates
    updated = False
    if body.recap_th is not None:
        result["recap_th"] = body.recap_th
        # Keep default recap in sync with Thai
        result["recap"] = body.recap_th
        updated = True
    if body.recap_en is not None:
        result["recap_en"] = body.recap_en
        # If Thai was not updated but English was, and there's no Thai recap, set default to English
        if body.recap_th is None and not result.get("recap_th"):
            result["recap"] = body.recap_en
        updated = True

    if updated:
        # Persist to disk using the same logic as Processor._save_result
        from app.config import RESULT_DIR
        result_path = RESULT_DIR / f"{file_id}.json"
        try:
            with open(result_path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save updated result for {file_id}: {e}")
            raise HTTPException(status_code=500, detail="Failed to save changes")
        # Also update in-memory if present
        if file_id in processing_jobs:
            processing_jobs[file_id] = result

    return ResultResponse(
        file_id=result.get("file_id", file_id),
        status=result.get("status", ProcessingStatus.UPLOADED),
        recap=result.get("recap"),
        recap_th=result.get("recap_th"),
        recap_en=result.get("recap_en"),
        transcript=result.get("transcript"),
        error=result.get("error"),
        progress=result.get("progress"),
        created_at=result.get("created_at"),
        completed_at=result.get("completed_at"),
    )


@router.get(
    "/result/{file_id}/download/text",
    responses={404: {"model": ErrorResponse}},
)
async def download_text(file_id: str, lang: str = "both"):
    """Download the recap as a plain text file. lang can be 'th', 'en', or 'both' (default)."""
    result = _get_recap_data(file_id)

    text_content = _format_recap_text(result, lang=lang)
    filename = f"meeting_recap_{file_id[:8]}.txt"

    return StreamingResponse(
        io.BytesIO(text_content.encode("utf-8")),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get(
    "/result/{file_id}/download/pdf",
    responses={404: {"model": ErrorResponse}},
)
async def download_pdf(file_id: str, lang: str = "both"):
    """Download the recap as a PDF file. lang can be 'th', 'en', or 'both' (default)."""
    result = _get_recap_data(file_id)

    try:
        pdf_bytes = _generate_pdf(result, lang=lang)
    except ImportError:
        # Fallback to text if reportlab not installed
        raise HTTPException(
            status_code=501,
            detail="PDF generation requires reportlab. Install with: pip install reportlab",
        )

    filename = f"meeting_recap_{file_id[:8]}.pdf"

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _get_recap_data(file_id: str) -> dict:
    """Get recap data or raise 404."""
    # Check in-memory first
    if file_id in processing_jobs:
        result = processing_jobs[file_id]
        if result.get("status") != ProcessingStatus.COMPLETED:
            raise HTTPException(status_code=400, detail="Processing not yet complete")
        return result

    # Check persisted
    result = Processor.get_result(file_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"No result found for id: {file_id}")

    if result.get("status") != ProcessingStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Processing not yet complete")

    return result


def _format_recap_section(recap: dict, lang_label: str = "") -> list[str]:
    """Format a single recap section as text lines."""
    lines = []

    if lang_label:
        lines.append(f"{'=' * 60}")
        lines.append(f"MEETING RECAP — {lang_label}")
        lines.append("=" * 60)
    else:
        lines.append("=" * 60)
        lines.append("MEETING RECAP")
        lines.append("=" * 60)
    lines.append("")

    # Meeting Title
    meeting_title = recap.get("meeting_title", "")
    if meeting_title:
        lines.append("📌 MEETING TITLE")
        lines.append("-" * 40)
        lines.append(meeting_title)
        lines.append("")

    # Objective
    lines.append("📋 OBJECTIVE")
    lines.append("-" * 40)
    lines.append(recap.get("objective", "N/A"))
    lines.append("")

    # Attendees
    attendees = recap.get("attendees", [])
    if attendees:
        lines.append("👥 ATTENDEES")
        lines.append("-" * 40)
        for item in attendees:
            lines.append(f"  • {item}")
        lines.append("")

    # Agenda
    agenda = recap.get("agenda", [])
    if agenda:
        lines.append("📝 AGENDA")
        lines.append("-" * 40)
        for idx, item in enumerate(agenda, 1):
            lines.append(f"  {idx}. {item}")
        lines.append("")

    # Key Discussion
    lines.append("💬 KEY DISCUSSION")
    lines.append("-" * 40)
    for item in recap.get("key_discussion", []):
        lines.append(f"  • {item}")
    lines.append("")

    # Discussion Detail
    discussion_detail = recap.get("discussion_detail", [])
    if discussion_detail:
        lines.append("🔍 DISCUSSION DETAIL")
        lines.append("-" * 40)
        for item in discussion_detail:
            if isinstance(item, dict):
                topic = item.get("topic", "")
                detail = item.get("detail", "")
                speaker = item.get("speaker", "")
                supporting = item.get("supporting_points", [])
                if topic:
                    lines.append(f"  📌 Topic: {topic}")
                if speaker:
                    lines.append(f"     Speaker: {speaker}")
                if detail:
                    lines.append(f"     Detail: {detail}")
                for sp in supporting:
                    lines.append(f"     → {sp}")
                lines.append("")
            elif isinstance(item, str):
                lines.append(f"  • {item}")
                lines.append("")

    # Decisions
    lines.append("✅ DECISIONS")
    lines.append("-" * 40)
    for item in recap.get("decisions", []):
        lines.append(f"  • {item}")
    lines.append("")

    # Action Items
    lines.append("🎯 ACTION ITEMS")
    lines.append("-" * 40)
    for item in recap.get("action_items", []):
        owner = item.get("owner", "TBD")
        task = item.get("task", "")
        due_date = item.get("due_date", "TBD")
        lines.append(f"  • [{owner}] - {task} - Due: {due_date}")
    lines.append("")

    # Open Issues
    lines.append("❓ OPEN ISSUES")
    lines.append("-" * 40)
    for item in recap.get("open_issues", []):
        lines.append(f"  • {item}")
    lines.append("")

    # Next Meeting
    next_meeting = recap.get("next_meeting")
    if next_meeting and isinstance(next_meeting, dict):
        nm_date = next_meeting.get("date", "")
        nm_time = next_meeting.get("time", "")
        nm_location = next_meeting.get("location", "")
        nm_agenda = next_meeting.get("agenda", "")
        if nm_date or nm_time or nm_location or nm_agenda:
            lines.append("📅 NEXT MEETING")
            lines.append("-" * 40)
            if nm_date:
                lines.append(f"  Date: {nm_date}")
            if nm_time:
                lines.append(f"  Time: {nm_time}")
            if nm_location:
                lines.append(f"  Location: {nm_location}")
            if nm_agenda:
                lines.append(f"  Agenda: {nm_agenda}")
            lines.append("")

    # References
    references = recap.get("references", [])
    if references:
        lines.append("📎 REFERENCES")
        lines.append("-" * 40)
        for item in references:
            lines.append(f"  • {item}")
        lines.append("")

    return lines


def _format_recap_text(result: dict, lang: str = "both") -> str:
    """Format recap data as readable text. lang can be 'th', 'en', or 'both'."""
    lines = []

    if lang == "th":
        recap_th = result.get("recap_th") or result.get("recap", {})
        lines.extend(_format_recap_section(recap_th, "ภาษาไทย (Thai)"))
    elif lang == "en":
        recap_en = result.get("recap_en") or result.get("recap", {})
        lines.extend(_format_recap_section(recap_en, "English"))
    else:
        # Both languages
        recap_th = result.get("recap_th") or result.get("recap", {})
        recap_en = result.get("recap_en")

        lines.extend(_format_recap_section(recap_th, "ภาษาไทย (Thai)"))

        if recap_en:
            lines.append("")
            lines.append("")
            lines.extend(_format_recap_section(recap_en, "English"))

    lines.append("=" * 60)
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("=" * 60)

    return "\n".join(lines)


def _add_recap_to_pdf(elements: list, recap: dict, lang_label: str, styles: dict) -> None:
    """Add a recap section to PDF elements."""
    from reportlab.platypus import HRFlowable, Spacer, Paragraph
    from reportlab.lib.colors import HexColor

    title_style = styles["title"]
    section_style = styles["section"]
    bullet_style = styles["bullet"]
    body_style = styles["body"]
    lang_title_style = styles.get("lang_title")

    # Language label header
    if lang_title_style:
        elements.append(HRFlowable(width="100%", thickness=1, color=HexColor("#cccccc")))
        elements.append(Spacer(1, 12))
        elements.append(Paragraph(lang_label, lang_title_style))
        elements.append(Spacer(1, 8))

    # Meeting Title
    meeting_title = recap.get("meeting_title", "")
    if meeting_title:
        elements.append(Paragraph("📌 Meeting Title", section_style))
        elements.append(Paragraph(meeting_title, body_style))
        elements.append(Spacer(1, 8))

    # Objective
    elements.append(Paragraph("📋 Objective", section_style))
    elements.append(Paragraph(recap.get("objective", "N/A"), body_style))
    elements.append(Spacer(1, 8))

    # Attendees
    attendees = recap.get("attendees", [])
    if attendees:
        elements.append(Paragraph("👥 Attendees", section_style))
        for item in attendees:
            elements.append(Paragraph(f"• {item}", bullet_style))
        elements.append(Spacer(1, 8))

    # Agenda
    agenda = recap.get("agenda", [])
    if agenda:
        elements.append(Paragraph("📝 Agenda", section_style))
        for idx, item in enumerate(agenda, 1):
            elements.append(Paragraph(f"{idx}. {item}", bullet_style))
        elements.append(Spacer(1, 8))

    # Key Discussion
    elements.append(Paragraph("💬 Key Discussion", section_style))
    for item in recap.get("key_discussion", []):
        elements.append(Paragraph(f"• {item}", bullet_style))
    elements.append(Spacer(1, 8))

    # Discussion Detail
    discussion_detail = recap.get("discussion_detail", [])
    if discussion_detail:
        elements.append(Paragraph("🔍 Discussion Detail", section_style))
        for item in discussion_detail:
            if isinstance(item, dict):
                topic = item.get("topic", "")
                detail = item.get("detail", "")
                speaker = item.get("speaker", "")
                supporting = item.get("supporting_points", [])
                if topic:
                    elements.append(Paragraph(f"<b>📌 {topic}</b>", bullet_style))
                if speaker:
                    elements.append(Paragraph(f"Speaker: {speaker}", bullet_style))
                if detail:
                    elements.append(Paragraph(f"Detail: {detail}", bullet_style))
                for sp in supporting:
                    elements.append(Paragraph(f"→ {sp}", bullet_style))
                elements.append(Spacer(1, 4))
            elif isinstance(item, str):
                elements.append(Paragraph(f"• {item}", bullet_style))
        elements.append(Spacer(1, 8))

    # Decisions
    elements.append(Paragraph("✅ Decisions", section_style))
    for item in recap.get("decisions", []):
        elements.append(Paragraph(f"• {item}", bullet_style))
    elements.append(Spacer(1, 8))

    # Action Items
    elements.append(Paragraph("🎯 Action Items", section_style))
    for item in recap.get("action_items", []):
        owner = item.get("owner", "TBD")
        task = item.get("task", "")
        due_date = item.get("due_date", "TBD")
        elements.append(
            Paragraph(f"• <b>[{owner}]</b> - {task} - Due: {due_date}", bullet_style)
        )
    elements.append(Spacer(1, 8))

    # Open Issues
    elements.append(Paragraph("❓ Open Issues", section_style))
    for item in recap.get("open_issues", []):
        elements.append(Paragraph(f"• {item}", bullet_style))
    elements.append(Spacer(1, 8))

    # Next Meeting
    next_meeting = recap.get("next_meeting")
    if next_meeting and isinstance(next_meeting, dict):
        nm_date = next_meeting.get("date", "")
        nm_time = next_meeting.get("time", "")
        nm_location = next_meeting.get("location", "")
        nm_agenda = next_meeting.get("agenda", "")
        if nm_date or nm_time or nm_location or nm_agenda:
            elements.append(Paragraph("📅 Next Meeting", section_style))
            if nm_date:
                elements.append(Paragraph(f"Date: {nm_date}", bullet_style))
            if nm_time:
                elements.append(Paragraph(f"Time: {nm_time}", bullet_style))
            if nm_location:
                elements.append(Paragraph(f"Location: {nm_location}", bullet_style))
            if nm_agenda:
                elements.append(Paragraph(f"Agenda: {nm_agenda}", bullet_style))
            elements.append(Spacer(1, 8))

    # References
    references = recap.get("references", [])
    if references:
        elements.append(Paragraph("📎 References", section_style))
        for item in references:
            elements.append(Paragraph(f"• {item}", bullet_style))
        elements.append(Spacer(1, 8))


def _generate_pdf(result: dict, lang: str = "both") -> bytes:
    """Generate PDF from recap data using reportlab with Thai font support."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor

    # Register Thai fonts
    from app.utils.fonts import register_thai_fonts
    thai_available = register_thai_fonts()

    # Choose font name based on Thai font availability
    font_name = "ThaiFont" if thai_available else "Helvetica"
    font_name_bold = "ThaiFont-Bold" if thai_available else "Helvetica-Bold"

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    styles = getSampleStyleSheet()

    # Custom styles with Thai-compatible font
    pdf_styles = {
        "title": ParagraphStyle(
            "CustomTitle",
            parent=styles["Title"],
            fontName=font_name_bold,
            fontSize=20,
            spaceAfter=20,
            textColor=HexColor("#1a1a2e"),
        ),
        "lang_title": ParagraphStyle(
            "LangTitle",
            parent=styles["Heading1"],
            fontName=font_name_bold,
            fontSize=16,
            spaceBefore=12,
            spaceAfter=8,
            textColor=HexColor("#4338ca"),
        ),
        "section": ParagraphStyle(
            "SectionHeader",
            parent=styles["Heading2"],
            fontName=font_name_bold,
            fontSize=14,
            spaceBefore=16,
            spaceAfter=8,
            textColor=HexColor("#16213e"),
        ),
        "bullet": ParagraphStyle(
            "BulletItem",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=11,
            leftIndent=20,
            spaceBefore=4,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "BodyText",
            parent=styles["Normal"],
            fontName=font_name,
            fontSize=11,
            spaceAfter=8,
        ),
    }

    elements = []

    # Title
    elements.append(Paragraph("Meeting Recap", pdf_styles["title"]))
    elements.append(HRFlowable(width="100%", thickness=2, color=HexColor("#1a1a2e")))
    elements.append(Spacer(1, 10))

    if lang == "th":
        recap_th = result.get("recap_th") or result.get("recap", {})
        _add_recap_to_pdf(elements, recap_th, "🇹🇭 ภาษาไทย (Thai)", pdf_styles)
    elif lang == "en":
        recap_en = result.get("recap_en") or result.get("recap", {})
        _add_recap_to_pdf(elements, recap_en, "🇬🇧 English", pdf_styles)
    else:
        # Both languages
        recap_th = result.get("recap_th") or result.get("recap", {})
        recap_en = result.get("recap_en")

        _add_recap_to_pdf(elements, recap_th, "🇹🇭 ภาษาไทย (Thai)", pdf_styles)

        if recap_en:
            _add_recap_to_pdf(elements, recap_en, "🇬🇧 English", pdf_styles)

    # Footer
    elements.append(Spacer(1, 20))
    elements.append(HRFlowable(width="100%", thickness=1, color=HexColor("#cccccc")))
    elements.append(
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            ParagraphStyle(
                "Footer",
                parent=styles["Normal"],
                fontName=font_name,
                fontSize=9,
                textColor=HexColor("#888888"),
            ),
        )
    )

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()
