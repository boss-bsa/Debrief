"""
Speech-to-Text service using OpenAI Whisper API or Groq Whisper API.
Supports Thai and English transcription.
"""

import logging
from pathlib import Path

from openai import AsyncOpenAI

from app.config import (
    OPENAI_API_KEY, WHISPER_MODEL,
    GROQ_API_KEY, GROQ_API_BASE, GROQ_WHISPER_MODEL,
)

logger = logging.getLogger(__name__)

# Whisper API has a 25MB file size limit
MAX_WHISPER_FILE_SIZE = 25 * 1024 * 1024  # 25MB


class Transcriber:
    """Transcribe audio files using OpenAI Whisper or Groq Whisper."""

    def __init__(
        self,
        api_key: str | None = None,
        provider: str = "openai",
        groq_key: str | None = None,
    ):
        self.provider = provider

        if provider == "groq":
            key = groq_key or GROQ_API_KEY
            self.client = AsyncOpenAI(
                api_key=key,
                base_url=GROQ_API_BASE,
            )
            self.model = GROQ_WHISPER_MODEL
        else:
            # OpenAI
            key = api_key or OPENAI_API_KEY
            self.client = AsyncOpenAI(api_key=key)
            self.model = WHISPER_MODEL

    async def transcribe(
        self,
        audio_path: str,
        language: str | None = None,
        on_progress=None,
    ) -> str:
        """
        Transcribe an audio file to text.

        Args:
            audio_path: Path to the audio file.
            language: Language hint (e.g., 'th', 'en'). None for auto-detect.
            on_progress: Optional callback(progress: int) for progress updates (0-100).

        Returns:
            Transcribed text.

        Raises:
            FileNotFoundError: If audio file doesn't exist.
            RuntimeError: If transcription fails.
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        file_size = audio_path.stat().st_size
        logger.info(f"Transcribing audio file: {audio_path} ({file_size} bytes)")

        if on_progress:
            on_progress(5)

        # If file is too large for Whisper API, we need to handle it
        if file_size > MAX_WHISPER_FILE_SIZE:
            logger.info("File exceeds Whisper API limit, using chunked transcription")
            return await self._transcribe_large_file(audio_path, language, on_progress)

        try:
            if on_progress:
                on_progress(15)

            with open(audio_path, "rb") as audio_file:
                kwargs = {
                    "model": self.model,
                    "file": audio_file,
                    "response_format": "text",
                    "temperature": 0.2,
                }
                if language:
                    kwargs["language"] = language

                response = await self.client.audio.transcriptions.create(**kwargs)

            if on_progress:
                on_progress(90)

            transcript = response.strip() if isinstance(response, str) else response.text.strip()

            if not transcript:
                raise RuntimeError("Transcription produced empty result - audio may be silent or unclear")

            if on_progress:
                on_progress(100)

            logger.info(f"Transcription complete: {len(transcript)} characters")
            return transcript

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Transcription error: {error_msg}")

            if "audio file is too large" in error_msg.lower():
                return await self._transcribe_large_file(audio_path, language)

            # Provide clear error for Groq connection failures
            if self.provider == "groq":
                if "401" in error_msg or "invalid_api_key" in error_msg or "incorrect api key" in error_msg.lower():
                    raise RuntimeError("ไม่สามารถเชื่อมต่อ Groq ได้ - API key ไม่ถูกต้อง")
                if "429" in error_msg:
                    raise RuntimeError("ไม่สามารถเชื่อมต่อ Groq ได้ - ใช้งานเกินโควต้า กรุณารอสักครู่แล้วลองใหม่")
                if any(code in error_msg for code in ["500", "502", "503", "504"]) or \
                   "connection" in error_msg.lower() or "timeout" in error_msg.lower() or \
                   "connect" in error_msg.lower():
                    raise RuntimeError("ไม่สามารถเชื่อมต่อ Groq ได้")

            # Provide clear error for OpenAI authentication failures
            if "401" in error_msg or "invalid_api_key" in error_msg or "incorrect api key" in error_msg.lower():
                raise RuntimeError(
                    "Whisper transcription failed: Invalid OpenAI API key. "
                    "Please ensure you are using a valid OpenAI API key (starts with 'sk-' or 'sk-proj-'). "
                    "OpenRouter keys (sk-or-...) cannot be used with the Whisper API."
                )

            raise RuntimeError(f"Transcription failed: {error_msg}")

    async def _transcribe_large_file(
        self,
        audio_path: Path,
        language: str | None = None,
        on_progress=None,
    ) -> str:
        """
        Handle transcription of large files by splitting into segments.
        Uses the AudioExtractor to split, then transcribes each part.
        """
        from app.services.audio_extractor import AudioExtractor

        extractor = AudioExtractor()
        segments = await extractor.split_audio(str(audio_path), segment_duration=300)  # 5 min segments

        total_segments = len(segments)
        transcripts = []
        for i, segment_path in enumerate(segments):
            segment_path = Path(segment_path)
            if segment_path.stat().st_size > MAX_WHISPER_FILE_SIZE:
                # Further split if still too large
                sub_segments = await extractor.split_audio(segment_path, segment_duration=120)
                for j, sub_path in enumerate(sub_segments):
                    try:
                        text = await self.transcribe(sub_path, language)
                        transcripts.append(text)
                    except Exception as e:
                        logger.warning(f"Failed to transcribe segment {sub_path}: {e}")
                    if on_progress:
                        progress = int(((i + (j + 1) / len(sub_segments)) / total_segments) * 100)
                        on_progress(progress)
            else:
                try:
                    text = await self.transcribe(segment_path, language)
                    transcripts.append(text)
                except Exception as e:
                    logger.warning(f"Failed to transcribe segment {segment_path}: {e}")
                if on_progress:
                    progress = int(((i + 1) / total_segments) * 100)
                    on_progress(progress)

        full_transcript = "\n\n".join(transcripts)

        if not full_transcript.strip():
            raise RuntimeError("Transcription produced empty result for all segments")

        return full_transcript
