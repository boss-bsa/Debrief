"""
Summarization service using OpenAI GPT or OpenRouter.
Converts meeting transcripts into structured bilingual recaps (Thai + English).
"""

import json
import logging
import re

from openai import AsyncOpenAI

from app.config import (
    OPENAI_API_KEY, GPT_MODEL, MAX_TRANSCRIPT_CHUNK_CHARS,
    OPENROUTER_API_BASE, OPENROUTER_DEFAULT_MODEL,
)
from app.models import RecapResult, ActionItem, NextMeeting, BilingualRecapResult, DiscussionPoint

logger = logging.getLogger(__name__)

SUMMARIZATION_PROMPT_TH = """คุณคือ Business Analyst มืออาชีพ

ให้สรุปการประชุมจาก transcript นี้เป็นภาษาไทย โดย:

* ใช้ bullet point
* concise และชัดเจน
* แยก Decision ออกจาก Discussion
* Action Items ต้องมี:

  * Owner
  * Task
  * Due Date (ถ้าไม่มีให้ infer จาก context)

Output ต้องอยู่ใน format JSON เท่านั้น (ไม่ต้องมี markdown code block):

{{
  "meeting_title": "...",
  "objective": "...",
  "attendees": ["...", "..."],
  "agenda": ["...", "..."],
  "key_discussion": ["...", "..."],
  "discussion_detail": [
    {{
      "topic": "หัวข้อประเด็นสนทนา",
      "detail": "คำอธิบายรายละเอียดเชิงลึกของประเด็นนี้",
      "speaker": "ชื่อผู้พูด (ถ้าระบุได้ ถ้าไม่ได้ให้ใส่ค่าว่าง)",
      "supporting_points": ["ข้อความสนับสนุน 1", "ข้อความสนับสนุน 2"]
    }}
  ],
  "decisions": ["...", "..."],
  "action_items": [
    {{"owner": "...", "task": "...", "due_date": "..."}}
  ],
  "open_issues": ["...", "..."],
  "next_meeting": {{
    "date": "...",
    "time": "...",
    "location": "...",
    "agenda": "..."
  }},
  "references": ["...", "..."]
}}

หมายเหตุ:
- meeting_title: ชื่อเรื่องหรือหัวข้อหลักของการประชุม
- attendees: รายชื่อผู้เข้าร่วมประชุม (ถ้าระบุใน transcript)
- agenda: วาระการประชุม (ถ้าระบุใน transcript)
- key_discussion: สรุปประเด็นสนทนาสำคัญแบบสั้น (bullet point)
- discussion_detail: รายละเอียดเชิงลึกของแต่ละประเด็นสนทนา โดยแต่ละประเด็นต้องมี topic (หัวข้อ), detail (คำอธิบายเชิงลึก), speaker (ผู้พูด ถ้าระบุได้), supporting_points (ข้อความหรือเหตุผลสนับสนุน)
- next_meeting: รายละเอียดการประชุมครั้งถัดไป (ถ้าระบุใน transcript ถ้าไม่มีให้ใส่ค่าว่าง)
- references: เอกสารหรือข้อมูลอ้างอิงที่พูดถึง (ถ้ามี)

Transcript:
{transcript}"""

SUMMARIZATION_PROMPT_EN = """You are a professional Business Analyst.

Summarize the meeting from this transcript in English, by:

* Use bullet points
* Concise and clear
* Separate Decisions from Discussion
* Action Items must include:

  * Owner
  * Task
  * Due Date (infer from context if not explicitly stated)

Output must be in JSON format only (no markdown code block):

{{
  "meeting_title": "...",
  "objective": "...",
  "attendees": ["...", "..."],
  "agenda": ["...", "..."],
  "key_discussion": ["...", "..."],
  "discussion_detail": [
    {{
      "topic": "Discussion topic",
      "detail": "In-depth explanation of this discussion point",
      "speaker": "Speaker name (if identifiable, otherwise empty string)",
      "supporting_points": ["Supporting point 1", "Supporting point 2"]
    }}
  ],
  "decisions": ["...", "..."],
  "action_items": [
    {{"owner": "...", "task": "...", "due_date": "..."}}
  ],
  "open_issues": ["...", "..."],
  "next_meeting": {{
    "date": "...",
    "time": "...",
    "location": "...",
    "agenda": "..."
  }},
  "references": ["...", "..."]
}}

Notes:
- meeting_title: The main topic or title of the meeting
- attendees: List of meeting participants (if mentioned in transcript)
- agenda: Meeting agenda items (if mentioned in transcript)
- key_discussion: Brief summary of key discussion points (bullet points)
- discussion_detail: In-depth details for each discussion point, each must have topic (subject), detail (in-depth explanation), speaker (if identifiable), supporting_points (supporting reasons or quotes)
- next_meeting: Details about the next scheduled meeting (if mentioned; use empty strings if not mentioned)
- references: Documents or resources referenced (if any)

Transcript:
{transcript}"""


class Summarizer:
    """Summarize meeting transcripts using OpenAI GPT or OpenRouter. Supports bilingual output (Thai + English)."""

    def __init__(
        self,
        api_key: str | None = None,
        provider: str = "openai",
        model: str | None = None,
    ):
        self.provider = provider

        if provider == "openrouter":
            self.client = AsyncOpenAI(
                api_key=api_key,
                base_url=OPENROUTER_API_BASE,
            )
            self.model = model or OPENROUTER_DEFAULT_MODEL
        else:
            # OpenAI
            key = api_key or OPENAI_API_KEY
            self.client = AsyncOpenAI(api_key=key)
            self.model = model or GPT_MODEL

    async def summarize_bilingual(self, transcript: str, on_progress=None) -> BilingualRecapResult:
        """
        Summarize a meeting transcript into both Thai and English structured recaps.

        Args:
            transcript: The meeting transcript text.
            on_progress: Optional callback(progress: int) for progress updates (0-100).

        Returns:
            BilingualRecapResult with both Thai (th) and English (en) RecapResult.

        Raises:
            RuntimeError: If summarization fails for both languages.
        """
        if not transcript or not transcript.strip():
            raise RuntimeError("Cannot summarize empty transcript")

        recap_th = None
        recap_en = None
        errors = []

        # Generate Thai recap
        try:
            logger.info("Generating Thai recap...")
            if on_progress:
                on_progress(10)
            recap_th = await self._summarize_in_language(transcript, "th")
            if on_progress:
                on_progress(50)
        except Exception as e:
            logger.error(f"Thai summarization error: {e}")
            errors.append(f"Thai: {str(e)}")

        # Generate English recap
        try:
            logger.info("Generating English recap...")
            if on_progress:
                on_progress(55)
            recap_en = await self._summarize_in_language(transcript, "en")
            if on_progress:
                on_progress(95)
        except Exception as e:
            logger.error(f"English summarization error: {e}")
            errors.append(f"English: {str(e)}")

        if not recap_th and not recap_en:
            raise RuntimeError(f"Both language summarizations failed: {'; '.join(errors)}")

        if on_progress:
            on_progress(100)

        return BilingualRecapResult(th=recap_th, en=recap_en)

    async def summarize(self, transcript: str) -> RecapResult:
        """
        Summarize a meeting transcript into a structured recap (Thai, backward compatible).

        Args:
            transcript: The meeting transcript text.

        Returns:
            RecapResult with structured summary.

        Raises:
            RuntimeError: If summarization fails.
        """
        if not transcript or not transcript.strip():
            raise RuntimeError("Cannot summarize empty transcript")

        return await self._summarize_in_language(transcript, "th")

    async def _summarize_in_language(self, transcript: str, language: str = "th") -> RecapResult:
        """
        Summarize a transcript in the specified language.

        Args:
            transcript: The meeting transcript text.
            language: 'th' for Thai, 'en' for English.

        Returns:
            RecapResult with structured summary.
        """
        if len(transcript) > MAX_TRANSCRIPT_CHUNK_CHARS:
            logger.info(f"Transcript is long ({len(transcript)} chars), using chunked summarization for {language}")
            return await self._chunked_summarize(transcript, language)

        return await self._single_summarize(transcript, language)

    async def _single_summarize(self, transcript: str, language: str = "th") -> RecapResult:
        """Summarize a single transcript chunk in the specified language."""
        if language == "en":
            prompt = SUMMARIZATION_PROMPT_EN.format(transcript=transcript)
            system_msg = "You are a professional Business Analyst who summarizes meetings clearly and concisely. Respond in JSON only."
        else:
            prompt = SUMMARIZATION_PROMPT_TH.format(transcript=transcript)
            system_msg = "คุณคือ Business Analyst มืออาชีพ ที่สรุปการประชุมได้ชัดเจนและกระชับ ตอบกลับเป็น JSON เท่านั้น"

        try:
            kwargs = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.3,
                "max_tokens": 2000,
            }

            # Only add response_format for OpenAI (OpenRouter may not support it on all models)
            if self.provider == "openai":
                kwargs["response_format"] = {"type": "json_object"}

            response = await self.client.chat.completions.create(**kwargs)

            content = response.choices[0].message.content.strip()
            return self._parse_response(content)

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Summarization error ({language}): {e}")

            # Detect OpenRouter connection errors
            if self.provider == "openrouter":
                if any(code in error_msg for code in ["500", "502", "503", "504"]) or \
                   "connection" in error_msg.lower() or "timeout" in error_msg.lower() or \
                   "connect" in error_msg.lower():
                    raise RuntimeError("ไม่สามารถเชื่อมต่อ OpenRouter ได้")

            raise RuntimeError(f"Summarization failed ({language}): {error_msg}")

    async def _chunked_summarize(self, transcript: str, language: str = "th") -> RecapResult:
        """
        Summarize a long transcript by chunking, summarizing each chunk,
        then combining the summaries.
        """
        chunks = self._split_transcript(transcript)
        logger.info(f"Split transcript into {len(chunks)} chunks for {language}")

        # Summarize each chunk
        chunk_summaries: list[str] = []
        for i, chunk in enumerate(chunks):
            logger.info(f"Summarizing chunk {i + 1}/{len(chunks)} ({language})")
            try:
                if language == "en":
                    partial_prompt = f"""Summarize this part of the meeting concisely, including:
- Meeting title/topic
- Main objective
- Attendees (if mentioned)
- Agenda items (if mentioned)
- Key discussion points
- Decisions made
- Action Items (Owner - Task - Due Date)
- Open issues
- Next meeting details (if mentioned)
- References (if mentioned)

Answer concisely:

{chunk}"""
                    system_content = "Summarize the meeting concisely and clearly in English"
                else:
                    partial_prompt = f"""สรุปส่วนนี้ของการประชุมอย่างกระชับ โดยระบุ:
- ชื่อเรื่อง/หัวข้อการประชุม
- จุดประสงค์หลัก
- ผู้เข้าร่วมประชุม (ถ้าระบุ)
- วาระการประชุม (ถ้าระบุ)
- ประเด็นสนทนาสำคัญ
- ข้อตัดสินใจ
- Action Items (Owner - Task - Due Date)
- ประเด็นที่ยังไม่ได้ข้อสรุป
- การประชุมครั้งถัดไป (ถ้าระบุ)
- เอกสารอ้างอิง (ถ้ามี)

ตอบเป็นข้อความกระชับ:

{chunk}"""
                    system_content = "สรุปการประชุมอย่างกระชับและชัดเจน"

                response = await self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_content},
                        {"role": "user", "content": partial_prompt},
                    ],
                    temperature=0.3,
                    max_tokens=1000,
                )

                summary = response.choices[0].message.content.strip()
                chunk_summaries.append(summary)

            except Exception as e:
                logger.warning(f"Failed to summarize chunk {i + 1} ({language}): {e}")
                continue

        if not chunk_summaries:
            raise RuntimeError(f"Failed to summarize all transcript chunks ({language})")

        # Combine and create final summary
        combined_summary = "\n\n---\n\n".join(chunk_summaries)
        logger.info(f"Creating final combined summary ({language})")

        if language == "en":
            final_prompt = SUMMARIZATION_PROMPT_EN.format(transcript=combined_summary)
            system_msg = "You are a professional Business Analyst who summarizes meetings clearly and concisely. Respond in JSON only. Combine all parts into one unified summary."
        else:
            final_prompt = SUMMARIZATION_PROMPT_TH.format(transcript=combined_summary)
            system_msg = "คุณคือ Business Analyst มืออาชีพ ที่สรุปการประชุมได้ชัดเจนและกระชับ ตอบกลับเป็น JSON เท่านั้น รวมสรุปจากทุกส่วนให้เป็นหนึ่งเดียว"

        try:
            kwargs = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": final_prompt},
                ],
                "temperature": 0.3,
                "max_tokens": 2000,
            }

            if self.provider == "openai":
                kwargs["response_format"] = {"type": "json_object"}

            response = await self.client.chat.completions.create(**kwargs)

            content = response.choices[0].message.content.strip()
            return self._parse_response(content)

        except Exception as e:
            logger.error(f"Final summarization error ({language}): {e}")
            raise RuntimeError(f"Final summarization failed ({language}): {str(e)}")

    def _split_transcript(self, transcript: str) -> list[str]:
        """Split transcript into chunks that fit within token limits."""
        chunks = []
        # Split by paragraphs first, then by character limit
        paragraphs = transcript.split("\n\n")
        current_chunk = ""

        for para in paragraphs:
            if len(current_chunk) + len(para) + 2 > MAX_TRANSCRIPT_CHUNK_CHARS:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = para
            else:
                current_chunk += "\n\n" + para if current_chunk else para

        if current_chunk.strip():
            chunks.append(current_chunk.strip())

        return chunks

    def _parse_response(self, content: str) -> RecapResult:
        """Parse the LLM response into a RecapResult model."""
        try:
            # Clean up response - remove markdown code blocks if present
            cleaned = re.sub(r"```json\s*", "", content)
            cleaned = re.sub(r"```\s*", "", cleaned)
            cleaned = cleaned.strip()

            data = json.loads(cleaned)

            # Parse action items
            action_items = []
            for item in data.get("action_items", []):
                if isinstance(item, dict):
                    action_items.append(
                        ActionItem(
                            owner=item.get("owner", "TBD"),
                            task=item.get("task", ""),
                            due_date=item.get("due_date", "TBD"),
                        )
                    )
                elif isinstance(item, str):
                    # Try to parse "Owner - Task - Due Date" format
                    parts = [p.strip() for p in item.split(" - ")]
                    if len(parts) >= 3:
                        action_items.append(
                            ActionItem(owner=parts[0], task=parts[1], due_date=parts[2])
                        )
                    elif len(parts) == 2:
                        action_items.append(
                            ActionItem(owner=parts[0], task=parts[1], due_date="TBD")
                        )
                    else:
                        action_items.append(
                            ActionItem(owner="TBD", task=item, due_date="TBD")
                        )

            # Parse discussion_detail
            discussion_detail = []
            for item in data.get("discussion_detail", []):
                if isinstance(item, dict):
                    discussion_detail.append(
                        DiscussionPoint(
                            topic=item.get("topic", ""),
                            detail=item.get("detail", ""),
                            speaker=item.get("speaker", ""),
                            supporting_points=item.get("supporting_points", []),
                        )
                    )
                elif isinstance(item, str):
                    discussion_detail.append(
                        DiscussionPoint(topic=item, detail="", speaker="", supporting_points=[])
                    )

            # Parse next_meeting
            next_meeting = None
            nm_data = data.get("next_meeting")
            if nm_data and isinstance(nm_data, dict):
                next_meeting = NextMeeting(
                    date=nm_data.get("date", ""),
                    time=nm_data.get("time", ""),
                    location=nm_data.get("location", ""),
                    agenda=nm_data.get("agenda", ""),
                )

            return RecapResult(
                meeting_title=data.get("meeting_title", ""),
                objective=data.get("objective", ""),
                attendees=data.get("attendees", []),
                agenda=data.get("agenda", []),
                key_discussion=data.get("key_discussion", []),
                discussion_detail=discussion_detail,
                decisions=data.get("decisions", []),
                action_items=action_items,
                open_issues=data.get("open_issues", []),
                next_meeting=next_meeting,
                references=data.get("references", []),
            )

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}\nContent: {content[:500]}")
            # Attempt to extract structured data from plain text
            return self._fallback_parse(content)
        except Exception as e:
            logger.error(f"Error parsing response: {e}")
            return self._fallback_parse(content)

    def _fallback_parse(self, content: str) -> RecapResult:
        """Fallback parser when JSON parsing fails."""
        result = RecapResult()

        # Try to extract sections using regex
        sections = {
            "meeting_title": r"(?:Meeting Title|ชื่อการประชุม)\s*[:：]\s*(.+?)(?=(?:Objective|จุดประสงค์|Key Discussion|Attendees|$))",
            "objective": r"(?:Objective|จุดประสงค์)\s*[:：]\s*(.+?)(?=(?:Attendees|Key Discussion|Decisions|Action Items|Open Issues|$))",
            "attendees": r"(?:Attendees|ผู้เข้าร่วม)\s*[:：]\s*(.+?)(?=(?:Agenda|Key Discussion|Decisions|Action Items|Open Issues|$))",
            "agenda": r"(?:Agenda|วาระ)\s*[:：]\s*(.+?)(?=(?:Key Discussion|Decisions|Action Items|Open Issues|$))",
            "key_discussion": r"(?:Key Discussion|ประเด็นสนทนา)\s*[:：]\s*(.+?)(?=(?:Discussion Detail|รายละเอียดประเด็นสนทนา|Decisions|Action Items|Open Issues|$))",
            "discussion_detail": r"(?:Discussion Detail|รายละเอียดประเด็นสนทนา)\s*[:：]\s*(.+?)(?=(?:Decisions|Action Items|Open Issues|$))",
            "decisions": r"(?:Decisions|ข้อตัดสินใจ)\s*[:：]\s*(.+?)(?=(?:Action Items|Open Issues|$))",
            "action_items": r"(?:Action Items|สิ่งที่ต้องทำ)\s*[:：]\s*(.+?)(?=(?:Open Issues|Next Meeting|$))",
            "open_issues": r"(?:Open Issues|ประเด็นเปิด)\s*[:：]\s*(.+?)(?=(?:Next Meeting|References|$))",
            "references": r"(?:References|เอกสารอ้างอิง)\s*[:：]\s*(.+?)$",
        }

        for key, pattern in sections.items():
            match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
            if match:
                text = match.group(1).strip()
                bullets = [b.strip().lstrip("*-• ") for b in text.split("\n") if b.strip()]
                if key in ("meeting_title", "objective"):
                    setattr(result, key, text.split("\n")[0].strip())
                elif key == "action_items":
                    for bullet in bullets:
                        parts = [p.strip() for p in bullet.split(" - ")]
                        if len(parts) >= 3:
                            result.action_items.append(
                                ActionItem(owner=parts[0], task=parts[1], due_date=parts[2])
                            )
                        else:
                            result.action_items.append(
                                ActionItem(owner="TBD", task=bullet, due_date="TBD")
                            )
                elif key == "discussion_detail":
                    for bullet in bullets:
                        result.discussion_detail.append(
                            DiscussionPoint(topic=bullet, detail="", speaker="", supporting_points=[])
                        )
                else:
                    setattr(result, key, bullets)

        return result
