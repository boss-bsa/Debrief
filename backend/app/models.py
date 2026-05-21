from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


class ProcessingStatus(str, Enum):
    UPLOADED = "uploaded"
    EXTRACTING_AUDIO = "extracting_audio"
    TRANSCRIBING = "transcribing"
    SUMMARIZING = "summarizing"
    COMPLETED = "completed"
    FAILED = "failed"


class UploadResponse(BaseModel):
    file_id: str
    filename: str
    file_size: int
    message: str


class ProcessRequest(BaseModel):
    file_id: str
    api_key: str = Field(..., description="API key for the selected provider")
    provider: str = Field(default="openai", description="Provider: openai or openrouter")
    model: Optional[str] = Field(default=None, description="Model name (auto-filled based on provider)")
    openai_key: Optional[str] = Field(default=None, description="OpenAI key for transcription when using OpenRouter (legacy, prefer groq_key)")
    groq_key: Optional[str] = Field(default=None, description="Groq API key for Whisper transcription when using OpenRouter (free)")


class ActionItem(BaseModel):
    owner: str
    task: str
    due_date: str


class DiscussionPoint(BaseModel):
    """A detailed discussion point with topic, detail, speaker, and supporting points."""
    topic: str = ""
    detail: str = ""
    speaker: str = ""
    supporting_points: list[str] = Field(default_factory=list)


class NextMeeting(BaseModel):
    """Details about the next scheduled meeting."""
    date: str = ""
    time: str = ""
    location: str = ""
    agenda: str = ""


class RecapResult(BaseModel):
    meeting_title: str = ""
    objective: str = ""
    attendees: list[str] = Field(default_factory=list)
    agenda: list[str] = Field(default_factory=list)
    key_discussion: list[str] = Field(default_factory=list)
    discussion_detail: list[DiscussionPoint] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    open_issues: list[str] = Field(default_factory=list)
    next_meeting: Optional[NextMeeting] = None
    references: list[str] = Field(default_factory=list)


class BilingualRecapResult(BaseModel):
    """Recap result with both Thai and English versions."""
    th: Optional[RecapResult] = None
    en: Optional[RecapResult] = None


class ProcessResponse(BaseModel):
    file_id: str
    status: ProcessingStatus
    recap: Optional[RecapResult] = None
    recap_th: Optional[RecapResult] = None
    recap_en: Optional[RecapResult] = None
    transcript: Optional[str] = None
    error: Optional[str] = None
    created_at: Optional[str] = None
    completed_at: Optional[str] = None


class ResultResponse(BaseModel):
    file_id: str
    status: ProcessingStatus
    recap: Optional[RecapResult] = None
    recap_th: Optional[RecapResult] = None
    recap_en: Optional[RecapResult] = None
    transcript: Optional[str] = None
    error: Optional[str] = None
    progress: Optional[int] = Field(default=None, description="Processing progress 0-100 within current step")
    created_at: Optional[str] = None
    completed_at: Optional[str] = None


class UpdateRecapRequest(BaseModel):
    """Request body for updating recap data."""
    recap_th: Optional[dict] = None
    recap_en: Optional[dict] = None


class ReprocessRequest(BaseModel):
    """Request body for re-processing with a different model."""
    api_key: str = Field(..., description="API key for the selected provider")
    provider: str = Field(default="openai", description="Provider: openai or openrouter")
    model: Optional[str] = Field(default=None, description="Model name (auto-filled based on provider)")
    openai_key: Optional[str] = Field(default=None, description="OpenAI key for transcription when using OpenRouter (legacy, prefer groq_key)")
    groq_key: Optional[str] = Field(default=None, description="Groq API key for Whisper transcription when using OpenRouter (free)")
    re_transcribe: bool = Field(default=False, description="Whether to re-transcribe audio (needed if transcription provider changed)")


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
