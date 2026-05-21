"""
Main processing orchestrator.
Coordinates audio extraction, transcription, and summarization.
"""

import json
import logging
from datetime import datetime
from pathlib import Path

from app.config import UPLOAD_DIR, AUDIO_DIR, RESULT_DIR
from app.models import ProcessingStatus, RecapResult
from app.services.audio_extractor import AudioExtractor
from app.services.transcriber import Transcriber
from app.services.summarizer import Summarizer

logger = logging.getLogger(__name__)


class Processor:
    """Orchestrate the full meeting recap pipeline."""

    def __init__(
        self,
        api_key: str | None = None,
        provider: str = "openai",
        model: str | None = None,
        openai_key: str | None = None,
        groq_key: str | None = None,
    ):
        self.audio_extractor = AudioExtractor()

        # Determine transcription provider and key
        if provider == "openrouter":
            # For OpenRouter: prefer Groq (free) for transcription, fall back to OpenAI key
            if groq_key and groq_key.strip():
                self.transcriber = Transcriber(provider="groq", groq_key=groq_key.strip())
            elif openai_key and openai_key.strip():
                self.transcriber = Transcriber(api_key=openai_key.strip())
            else:
                # No transcription key provided - will fail at transcription time
                self.transcriber = Transcriber(provider="groq", groq_key="")
        else:
            # OpenAI provider: use the same key for both
            whisper_key = openai_key or api_key
            self.transcriber = Transcriber(api_key=whisper_key)

        self.summarizer = Summarizer(api_key=api_key, provider=provider, model=model)

    async def process(self, file_id: str) -> dict:
        """
        Run the full processing pipeline for a given file_id.

        Steps:
        1. Extract audio from video
        2. Transcribe audio to text
        3. Summarize transcript into structured recap

        Args:
            file_id: Unique identifier for the uploaded file.

        Returns:
            Dict with processing result including status, recap, and transcript.
        """
        result = {
            "file_id": file_id,
            "status": ProcessingStatus.UPLOADED,
            "recap": None,
            "transcript": None,
            "error": None,
            "progress": 0,
            "created_at": datetime.now().isoformat(),
            "completed_at": None,
        }

        # Find the uploaded video file
        video_path = self._find_video(file_id)
        if not video_path:
            result["status"] = ProcessingStatus.FAILED
            result["error"] = f"Video file not found for id: {file_id}"
            self._save_result(file_id, result)
            return result

        # Step 1: Extract audio
        result["status"] = ProcessingStatus.EXTRACTING_AUDIO
        result["progress"] = 0
        self._save_result(file_id, result)

        try:
            audio_path = await self.audio_extractor.extract(str(video_path))
            logger.info(f"Audio extracted: {audio_path}")
        except RuntimeError as e:
            error_msg = str(e)
            if "no audio stream" in error_msg.lower():
                result["status"] = ProcessingStatus.FAILED
                result["error"] = "Video file contains no audio. Please upload a video with sound."
            else:
                result["status"] = ProcessingStatus.FAILED
                result["error"] = f"Audio extraction failed: {error_msg}"
            self._save_result(file_id, result)
            return result
        except Exception as e:
            result["status"] = ProcessingStatus.FAILED
            result["error"] = f"Audio extraction error: {str(e)}"
            self._save_result(file_id, result)
            return result

        # Step 2: Transcribe
        result["status"] = ProcessingStatus.TRANSCRIBING
        result["progress"] = 0
        self._save_result(file_id, result)

        try:
            transcript = await self.transcriber.transcribe(
                audio_path,
                on_progress=lambda p: self._update_progress(file_id, result, p),
            )
            result["transcript"] = transcript
            result["progress"] = 100
            logger.info(f"Transcription complete: {len(transcript)} chars")
        except RuntimeError as e:
            error_msg = str(e)
            if "empty result" in error_msg.lower() or "silent" in error_msg.lower():
                result["status"] = ProcessingStatus.FAILED
                result["error"] = "Could not transcribe audio. The video may have no speech or the audio is unclear."
            else:
                result["status"] = ProcessingStatus.FAILED
                result["error"] = f"Transcription failed: {error_msg}"
            self._save_result(file_id, result)
            return result
        except Exception as e:
            result["status"] = ProcessingStatus.FAILED
            result["error"] = f"Transcription error: {str(e)}"
            self._save_result(file_id, result)
            return result

        # Step 3: Summarize (Bilingual - Thai + English)
        result["status"] = ProcessingStatus.SUMMARIZING
        result["progress"] = 0
        self._save_result(file_id, result)

        try:
            bilingual_recap = await self.summarizer.summarize_bilingual(
                transcript,
                on_progress=lambda p: self._update_progress(file_id, result, p),
            )
            # Store both language versions
            if bilingual_recap.th:
                result["recap_th"] = bilingual_recap.th.model_dump()
                # Keep backward compatibility: default recap is Thai
                result["recap"] = bilingual_recap.th.model_dump()
            if bilingual_recap.en:
                result["recap_en"] = bilingual_recap.en.model_dump()
                # If Thai failed but English succeeded, use English as default
                if not bilingual_recap.th:
                    result["recap"] = bilingual_recap.en.model_dump()
            result["progress"] = 100
            logger.info("Bilingual summarization complete (TH + EN)")
        except Exception as e:
            result["status"] = ProcessingStatus.FAILED
            result["error"] = f"Summarization failed: {str(e)}"
            self._save_result(file_id, result)
            return result

        # Success
        result["status"] = ProcessingStatus.COMPLETED
        result["progress"] = 100
        result["completed_at"] = datetime.now().isoformat()
        self._save_result(file_id, result)

        logger.info(f"Processing complete for file_id: {file_id}")
        return result

    async def reprocess(
        self,
        file_id: str,
        re_transcribe: bool = False,
    ) -> dict:
        """
        Re-process an already uploaded file, typically with a different model.

        Skips upload and audio extraction. Optionally re-transcribes if
        the transcription provider changed. Always re-summarizes.

        Args:
            file_id: Unique identifier for the previously uploaded file.
            re_transcribe: Whether to re-run transcription.

        Returns:
            Dict with processing result.
        """
        # Load existing result to get transcript
        existing = self.get_result(file_id)
        if not existing:
            return {
                "file_id": file_id,
                "status": ProcessingStatus.FAILED,
                "recap": None,
                "transcript": None,
                "error": f"No existing result found for id: {file_id}",
                "progress": 0,
                "created_at": None,
                "completed_at": None,
            }

        result = {
            "file_id": file_id,
            "status": ProcessingStatus.UPLOADED,
            "recap": None,
            "recap_th": None,
            "recap_en": None,
            "transcript": existing.get("transcript"),
            "error": None,
            "progress": 0,
            "created_at": existing.get("created_at", datetime.now().isoformat()),
            "completed_at": None,
        }

        # Find existing audio file
        audio_path = self._find_audio(file_id)

        if re_transcribe:
            if not audio_path:
                result["status"] = ProcessingStatus.FAILED
                result["error"] = f"Audio file not found for re-transcription: {file_id}"
                self._save_result(file_id, result)
                return result

            # Re-transcribe
            result["status"] = ProcessingStatus.TRANSCRIBING
            result["progress"] = 0
            self._save_result(file_id, result)

            try:
                transcript = await self.transcriber.transcribe(
                    str(audio_path),
                    on_progress=lambda p: self._update_progress(file_id, result, p),
                )
                result["transcript"] = transcript
                result["progress"] = 100
                logger.info(f"Re-transcription complete: {len(transcript)} chars")
            except Exception as e:
                error_msg = str(e)
                result["status"] = ProcessingStatus.FAILED
                result["error"] = f"Re-transcription failed: {error_msg}"
                self._save_result(file_id, result)
                return result
        else:
            # Use existing transcript
            transcript = existing.get("transcript")
            if not transcript:
                result["status"] = ProcessingStatus.FAILED
                result["error"] = "No existing transcript found. Enable re-transcribe option."
                self._save_result(file_id, result)
                return result

        # Re-summarize
        result["status"] = ProcessingStatus.SUMMARIZING
        result["progress"] = 0
        self._save_result(file_id, result)

        try:
            bilingual_recap = await self.summarizer.summarize_bilingual(
                transcript,
                on_progress=lambda p: self._update_progress(file_id, result, p),
            )
            if bilingual_recap.th:
                result["recap_th"] = bilingual_recap.th.model_dump()
                result["recap"] = bilingual_recap.th.model_dump()
            if bilingual_recap.en:
                result["recap_en"] = bilingual_recap.en.model_dump()
                if not bilingual_recap.th:
                    result["recap"] = bilingual_recap.en.model_dump()
            result["progress"] = 100
            logger.info("Re-summarization complete (TH + EN)")
        except Exception as e:
            result["status"] = ProcessingStatus.FAILED
            result["error"] = f"Re-summarization failed: {str(e)}"
            self._save_result(file_id, result)
            return result

        # Success
        result["status"] = ProcessingStatus.COMPLETED
        result["progress"] = 100
        result["completed_at"] = datetime.now().isoformat()
        self._save_result(file_id, result)

        logger.info(f"Re-processing complete for file_id: {file_id}")
        return result

    def _find_video(self, file_id: str) -> Path | None:
        """Find the video file for a given file_id."""
        for ext in [".mp4", ".mov"]:
            path = UPLOAD_DIR / f"{file_id}{ext}"
            if path.exists():
                return path
        return None

    def _find_audio(self, file_id: str) -> Path | None:
        """Find the audio file for a given file_id."""
        audio_path = AUDIO_DIR / f"{file_id}.mp3"
        if audio_path.exists():
            return audio_path
        return None

    def _update_progress(self, file_id: str, result: dict, progress: int) -> None:
        """Update progress for a processing step and save."""
        result["progress"] = min(max(progress, 0), 100)
        self._save_result(file_id, result)

    def _save_result(self, file_id: str, result: dict) -> None:
        """Save processing result to disk."""
        result_path = RESULT_DIR / f"{file_id}.json"
        try:
            with open(result_path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save result for {file_id}: {e}")

    @staticmethod
    def get_result(file_id: str) -> dict | None:
        """Load processing result from disk."""
        result_path = RESULT_DIR / f"{file_id}.json"
        if not result_path.exists():
            return None

        try:
            with open(result_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load result for {file_id}: {e}")
            return None
