"""
Process router - handles video processing pipeline.
"""

import logging

from fastapi import APIRouter, HTTPException, BackgroundTasks

from app.models import ProcessRequest, ProcessResponse, ErrorResponse, ProcessingStatus, ReprocessRequest
from app.services.processor import Processor
from app.config import UPLOAD_DIR, AUDIO_DIR

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory tracking of processing status
processing_jobs: dict[str, dict] = {}


def _validate_api_keys(api_key: str, provider: str, openai_key: str | None, groq_key: str | None) -> None:
    """Validate API key format matches the selected provider."""
    is_openrouter_key = api_key.startswith("sk-or-")
    is_openai_key = api_key.startswith("sk-") and not is_openrouter_key

    if provider == "openai":
        if is_openrouter_key:
            raise HTTPException(
                status_code=400,
                detail="An OpenRouter API key (sk-or-...) was provided for the OpenAI provider. "
                       "Please use an OpenAI API key (sk-proj-... or sk-...) or switch the provider to OpenRouter.",
            )
        if not is_openai_key:
            raise HTTPException(
                status_code=400,
                detail="The API key format doesn't match the OpenAI provider. "
                       "OpenAI keys typically start with 'sk-'. Please check your API key.",
            )
    elif provider == "openrouter":
        if not is_openrouter_key:
            raise HTTPException(
                status_code=400,
                detail="The API key format doesn't match the OpenRouter provider. "
                       "OpenRouter keys start with 'sk-or-'. Please check your API key.",
            )
        # When using OpenRouter, need either a Groq key (preferred, free) or OpenAI key for transcription
        has_groq = groq_key and groq_key.strip()
        has_openai = openai_key and openai_key.strip()
        if not has_groq and not has_openai:
            raise HTTPException(
                status_code=400,
                detail="When using OpenRouter, a Groq API key (free, recommended) or OpenAI API key is required "
                       "for Whisper transcription. Please provide a Groq key in the 'Groq Key (for Whisper)' field. "
                       "Get a free key at https://console.groq.com",
            )
        if has_groq and not groq_key.strip().startswith("gsk_"):
            raise HTTPException(
                status_code=400,
                detail="The Groq API key format is invalid. Groq keys start with 'gsk_'. "
                       "Please check your key at https://console.groq.com",
            )
        if has_openai and openai_key.strip().startswith("sk-or-"):
            raise HTTPException(
                status_code=400,
                detail="The OpenAI key for Whisper transcription appears to be an OpenRouter key. "
                       "Whisper requires a valid OpenAI API key (sk-proj-... or sk-...). "
                       "Alternatively, use a free Groq key instead.",
            )


@router.post(
    "/process",
    response_model=ProcessResponse,
    responses={404: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
)
async def process_video(request: ProcessRequest, background_tasks: BackgroundTasks):
    """
    Start processing a previously uploaded video.

    The processing pipeline:
    1. Extract audio from video
    2. Transcribe audio to text
    3. Summarize transcript into structured recap

    Processing runs asynchronously. Use GET /api/result/{file_id} to check status.
    """
    file_id = request.file_id
    api_key = request.api_key
    provider = request.provider or "openai"
    model = request.model
    openai_key = request.openai_key
    groq_key = request.groq_key

    # Validate API key format matches provider
    _validate_api_keys(api_key, provider, openai_key, groq_key)

    # Check if file exists
    video_exists = any(
        (UPLOAD_DIR / f"{file_id}{ext}").exists() for ext in [".mp4", ".mov"]
    )
    if not video_exists:
        raise HTTPException(status_code=404, detail=f"Video file not found for id: {file_id}")

    # Check if already processing
    if file_id in processing_jobs:
        existing = processing_jobs[file_id]
        if existing.get("status") in [
            ProcessingStatus.EXTRACTING_AUDIO,
            ProcessingStatus.TRANSCRIBING,
            ProcessingStatus.SUMMARIZING,
        ]:
            raise HTTPException(
                status_code=400,
                detail=f"File {file_id} is already being processed. Current status: {existing['status']}",
            )

    # Initialize processing status
    initial_result = {
        "file_id": file_id,
        "status": ProcessingStatus.UPLOADED,
        "recap": None,
        "transcript": None,
        "error": None,
        "progress": 0,
        "created_at": None,
        "completed_at": None,
    }
    processing_jobs[file_id] = initial_result

    # Start background processing with API config
    background_tasks.add_task(
        _run_processing, file_id, api_key, provider, model, openai_key, groq_key
    )

    return ProcessResponse(
        file_id=file_id,
        status=ProcessingStatus.UPLOADED,
        message="Processing started. Use GET /api/result/{file_id} to check progress.",
    )


async def _run_processing(
    file_id: str,
    api_key: str,
    provider: str = "openai",
    model: str | None = None,
    openai_key: str | None = None,
    groq_key: str | None = None,
):
    """Background task to run the processing pipeline."""
    processor = Processor(
        api_key=api_key,
        provider=provider,
        model=model,
        openai_key=openai_key,
        groq_key=groq_key,
    )
    try:
        result = await processor.process(file_id)
        processing_jobs[file_id] = result
    except Exception as e:
        logger.error(f"Processing failed for {file_id}: {e}")
        processing_jobs[file_id] = {
            "file_id": file_id,
            "status": ProcessingStatus.FAILED,
            "recap": None,
            "transcript": None,
            "error": f"Unexpected error: {str(e)}",
            "progress": 0,
            "created_at": None,
            "completed_at": None,
        }


@router.post(
    "/reprocess/{file_id}",
    response_model=ProcessResponse,
    responses={404: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
)
async def reprocess_video(file_id: str, request: ReprocessRequest, background_tasks: BackgroundTasks):
    """
    Re-process a previously uploaded video with a different model.

    Skips upload and audio extraction. Optionally re-transcribes if
    the transcription provider changed. Always re-summarizes.

    Processing runs asynchronously. Use GET /api/result/{file_id} to check status.
    """
    api_key = request.api_key
    provider = request.provider or "openai"
    model = request.model
    openai_key = request.openai_key
    groq_key = request.groq_key
    re_transcribe = request.re_transcribe

    # Validate API key format matches provider
    _validate_api_keys(api_key, provider, openai_key, groq_key)

    # Check if file has been processed before
    existing = Processor.get_result(file_id)
    if not existing and file_id not in processing_jobs:
        raise HTTPException(status_code=404, detail=f"No existing result found for id: {file_id}")

    # If re-transcribing, check that audio file exists
    if re_transcribe:
        audio_exists = (AUDIO_DIR / f"{file_id}.mp3").exists()
        if not audio_exists:
            raise HTTPException(
                status_code=404,
                detail=f"Audio file not found for re-transcription: {file_id}. "
                       "Disable re-transcribe to use the existing transcript.",
            )

    # Check if already processing
    if file_id in processing_jobs:
        existing_job = processing_jobs[file_id]
        if existing_job.get("status") in [
            ProcessingStatus.EXTRACTING_AUDIO,
            ProcessingStatus.TRANSCRIBING,
            ProcessingStatus.SUMMARIZING,
        ]:
            raise HTTPException(
                status_code=400,
                detail=f"File {file_id} is already being processed. Current status: {existing_job['status']}",
            )

    # Initialize re-processing status
    initial_result = {
        "file_id": file_id,
        "status": ProcessingStatus.UPLOADED,
        "recap": None,
        "recap_th": None,
        "recap_en": None,
        "transcript": existing.get("transcript") if existing else None,
        "error": None,
        "progress": 0,
        "created_at": existing.get("created_at") if existing else None,
        "completed_at": None,
    }
    processing_jobs[file_id] = initial_result

    # Start background re-processing
    background_tasks.add_task(
        _run_reprocessing, file_id, api_key, provider, model, openai_key, groq_key, re_transcribe
    )

    return ProcessResponse(
        file_id=file_id,
        status=ProcessingStatus.UPLOADED,
        message="Re-processing started. Use GET /api/result/{file_id} to check progress.",
    )


async def _run_reprocessing(
    file_id: str,
    api_key: str,
    provider: str = "openai",
    model: str | None = None,
    openai_key: str | None = None,
    groq_key: str | None = None,
    re_transcribe: bool = False,
):
    """Background task to run the re-processing pipeline."""
    processor = Processor(
        api_key=api_key,
        provider=provider,
        model=model,
        openai_key=openai_key,
        groq_key=groq_key,
    )
    try:
        result = await processor.reprocess(file_id, re_transcribe=re_transcribe)
        processing_jobs[file_id] = result
    except Exception as e:
        logger.error(f"Re-processing failed for {file_id}: {e}")
        processing_jobs[file_id] = {
            "file_id": file_id,
            "status": ProcessingStatus.FAILED,
            "recap": None,
            "transcript": None,
            "error": f"Unexpected error: {str(e)}",
            "progress": 0,
            "created_at": None,
            "completed_at": None,
        }
