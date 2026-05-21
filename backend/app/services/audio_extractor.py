"""
Audio extraction service using FFmpeg.
Converts video files (.mp4, .mov) to audio (.mp3).
"""

import asyncio
import logging
import os
from pathlib import Path

from app.config import FFMPEG_PATH, AUDIO_DIR

logger = logging.getLogger(__name__)


class AudioExtractor:
    """Extract audio from video files using FFmpeg."""

    def __init__(self, ffmpeg_path: str = FFMPEG_PATH):
        self.ffmpeg_path = ffmpeg_path

    async def extract(
        self,
        video_path: str,
        output_format: str = "mp3",
        bitrate: str = "192k",
    ) -> str:
        """
        Extract audio from a video file.

        Args:
            video_path: Path to the input video file.
            output_format: Audio output format (mp3 or wav).
            bitrate: Audio bitrate for compression.

        Returns:
            Path to the extracted audio file.

        Raises:
            FileNotFoundError: If video file doesn't exist.
            RuntimeError: If FFmpeg extraction fails.
        """
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        # Generate output path
        output_filename = f"{video_path.stem}.{output_format}"
        output_path = AUDIO_DIR / output_filename

        # Build FFmpeg command
        cmd = [
            self.ffmpeg_path,
            "-i", str(video_path),
            "-vn",  # No video
            "-acodec", "libmp3lame" if output_format == "mp3" else "pcm_s16le",
            "-ab", bitrate,
            "-ar", "44100",
            "-ac", "1",  # Mono channel to save space
            "-y",  # Overwrite output
            str(output_path),
        ]

        logger.info(f"Extracting audio: {' '.join(cmd)}")

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                error_msg = stderr.decode("utf-8", errors="replace").strip()
                logger.error(f"FFmpeg error: {error_msg}")

                # Check if the file has no audio stream
                if "does not contain any stream" in error_msg or "no audio" in error_msg.lower():
                    raise RuntimeError("Video file contains no audio stream")

                raise RuntimeError(f"FFmpeg extraction failed: {error_msg[:500]}")

            if not output_path.exists() or output_path.stat().st_size == 0:
                raise RuntimeError("Audio extraction produced empty output file")

            logger.info(f"Audio extracted successfully: {output_path}")
            return str(output_path)

        except FileNotFoundError:
            raise RuntimeError(
                f"FFmpeg not found at '{self.ffmpeg_path}'. "
                "Please install FFmpeg and ensure it's in your PATH."
            )

    async def get_duration(self, audio_path: str) -> float:
        """Get duration of audio file in seconds using ffprobe."""
        cmd = [
            self.ffmpeg_path.replace("ffmpeg", "ffprobe"),
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            audio_path,
        ]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await process.communicate()

            if process.returncode == 0:
                return float(stdout.decode().strip())
        except Exception as e:
            logger.warning(f"Could not get audio duration: {e}")

        return 0.0

    async def split_audio(
        self,
        audio_path: str,
        segment_duration: int = 600,  # 10 minutes
    ) -> list[str]:
        """
        Split long audio files into segments for processing.

        Args:
            audio_path: Path to the audio file.
            segment_duration: Duration of each segment in seconds.

        Returns:
            List of paths to audio segments.
        """
        audio_path = Path(audio_path)
        total_duration = await self.get_duration(str(audio_path))

        if total_duration <= segment_duration:
            return [str(audio_path)]

        segments = []
        num_segments = int(total_duration / segment_duration) + 1

        for i in range(num_segments):
            start_time = i * segment_duration
            output_filename = f"{audio_path.stem}_part{i}.{audio_path.suffix[1:]}"
            output_path = AUDIO_DIR / output_filename

            cmd = [
                self.ffmpeg_path,
                "-i", str(audio_path),
                "-ss", str(start_time),
                "-t", str(segment_duration),
                "-acodec", "copy",
                "-y",
                str(output_path),
            ]

            try:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                await process.communicate()

                if output_path.exists() and output_path.stat().st_size > 0:
                    segments.append(str(output_path))
            except Exception as e:
                logger.error(f"Error splitting audio segment {i}: {e}")

        return segments if segments else [str(audio_path)]
