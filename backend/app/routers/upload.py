"""
Upload router - handles video file uploads.
"""

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.config import UPLOAD_DIR, MAX_FILE_SIZE, ALLOWED_VIDEO_EXTENSIONS, ALLOWED_MIME_TYPES
from app.models import UploadResponse, ErrorResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/upload",
    response_model=UploadResponse,
    responses={400: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
)
async def upload_video(file: UploadFile = File(...)):
    """
    Upload a video file for processing.

    Accepts .mp4 and .mov files up to 2GB.
    Returns a file_id for subsequent processing.
    """
    # Validate file extension
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file format '{file_ext}'. Allowed formats: {', '.join(ALLOWED_VIDEO_EXTENSIONS)}",
        )

    # Validate MIME type if provided
    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid MIME type '{file.content_type}'. Allowed types: {', '.join(ALLOWED_MIME_TYPES)}",
        )

    # Generate unique file ID
    file_id = str(uuid.uuid4())

    # Save file with size check
    output_path = UPLOAD_DIR / f"{file_id}{file_ext}"
    total_size = 0

    try:
        with open(output_path, "wb") as f:
            while chunk := await file.read(1024 * 1024):  # Read in 1MB chunks
                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    # Clean up partial file
                    output_path.unlink(missing_ok=True)
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. Maximum size is {MAX_FILE_SIZE // (1024 * 1024 * 1024)}GB",
                    )

                f.write(chunk)

    except HTTPException:
        raise
    except Exception as e:
        # Clean up on error
        output_path.unlink(missing_ok=True)
        logger.error(f"Upload error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")

    logger.info(f"File uploaded: {file_id} ({total_size} bytes)")

    return UploadResponse(
        file_id=file_id,
        filename=file.filename,
        file_size=total_size,
        message="File uploaded successfully. Use POST /api/process to start processing.",
    )
