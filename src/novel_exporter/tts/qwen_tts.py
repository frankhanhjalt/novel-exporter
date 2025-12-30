"""Qwen TTS integration for audio generation."""

import asyncio
import base64
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator, Callable, Literal

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from ..config import settings
from ..utils.text_utils import prepare_for_tts, split_text_for_tts


@dataclass
class TTSConfig:
    """Configuration for TTS generation."""

    voice: str = "Cherry"
    language: Literal[
        "Chinese", "English", "Japanese", "Korean",
        "French", "German", "Spanish", "Italian",
        "Portuguese", "Russian", "Auto"
    ] = "Chinese"
    model: str = "qwen3-tts-flash"
    stream: bool = False
    sample_rate: int = 24000
    chunk_size: int = 500  # Max chars per TTS request


# Available voices for qwen3-tts-flash
AVAILABLE_VOICES = [
    # Female voices
    "Cherry", "Serena", "Jennifer", "Katerina", "Ethan",
    # Male voices
    "Ryan", "Elias",
    # Regional/dialect voices
    "Jada",  # Shanghai
    "Dylan",  # Beijing
    "Sunny",  # Sichuan
    "Rocky",  # Cantonese
    "Lily",  # Northeastern
    "Luna",  # Taiwanese
]


@dataclass
class TTSResult:
    """Result of TTS generation."""

    audio_url: str | None = None
    audio_data: bytes | None = None
    duration_seconds: float = 0.0
    text: str = ""
    metadata: dict = field(default_factory=dict)


class QwenTTS:
    """Qwen TTS client for audio generation.

    Uses DashScope API for Qwen TTS models.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        config: TTSConfig | None = None,
    ):
        """Initialize TTS client.

        Args:
            api_key: DashScope API key
            base_url: API base URL
            config: TTS configuration
        """
        self.api_key = api_key or settings.dashscope_api_key
        self.base_url = base_url or settings.dashscope_base_url
        self.config = config or TTSConfig()

        self._endpoint = f"{self.base_url}/services/aigc/multimodal-generation/generation"

    def _get_headers(self) -> dict[str, str]:
        """Get API request headers."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
    )
    async def generate_speech(self, text: str) -> TTSResult:
        """Generate speech from text.

        Args:
            text: Text to convert to speech (max 600 chars)

        Returns:
            TTSResult with audio URL or data
        """
        if len(text) > 600:
            text = text[:600]

        payload = {
            "model": self.config.model,
            "input": {
                "text": text,
            },
            "parameters": {
                "voice": self.config.voice,
                "language_type": self.config.language,
            },
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                self._endpoint,
                headers=self._get_headers(),
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        # Extract audio URL from response
        output = data.get("output", {})
        audio_info = output.get("audio", {})

        return TTSResult(
            audio_url=audio_info.get("url"),
            text=text,
            metadata={
                "model": self.config.model,
                "voice": self.config.voice,
                "expires_at": audio_info.get("expires_at"),
            },
        )

    async def generate_speech_stream(self, text: str) -> AsyncIterator[bytes]:
        """Generate speech with streaming output.

        Args:
            text: Text to convert to speech

        Yields:
            Audio data chunks (PCM format)
        """
        if len(text) > 600:
            text = text[:600]

        payload = {
            "model": self.config.model,
            "input": {
                "text": text,
            },
            "parameters": {
                "voice": self.config.voice,
                "language_type": self.config.language,
            },
            "stream": True,
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST",
                self._endpoint,
                headers=self._get_headers(),
                json=payload,
            ) as response:
                response.raise_for_status()
                async for chunk in response.aiter_bytes():
                    yield chunk

    async def download_audio(self, audio_url: str) -> bytes:
        """Download audio from URL.

        Args:
            audio_url: URL to download

        Returns:
            Audio data as bytes
        """
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(audio_url)
            response.raise_for_status()
            return response.content

    async def generate_chapter_audio(
        self,
        text: str,
        output_path: Path,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> Path:
        """Generate audio for a full chapter.

        Splits text into chunks and combines audio.

        Args:
            text: Full chapter text
            output_path: Path to save audio file
            progress_callback: Optional callback for progress updates

        Returns:
            Path to saved audio file
        """
        # Prepare text for TTS
        text = prepare_for_tts(text)

        # Split into chunks
        chunks = list(split_text_for_tts(text, self.config.chunk_size))
        total_chunks = len(chunks)

        audio_parts = []

        for i, chunk in enumerate(chunks):
            result = await self.generate_speech(chunk)

            if result.audio_url:
                audio_data = await self.download_audio(result.audio_url)
                audio_parts.append(audio_data)

            if progress_callback:
                progress_callback(i + 1, total_chunks)

            # Rate limiting
            await asyncio.sleep(0.5)

        # Combine audio (simple concatenation for WAV)
        combined = self._combine_wav_files(audio_parts)

        # Save to file
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'wb') as f:
            f.write(combined)

        return output_path

    def _combine_wav_files(self, audio_parts: list[bytes]) -> bytes:
        """Combine multiple WAV audio parts.

        Args:
            audio_parts: List of WAV audio data

        Returns:
            Combined WAV audio
        """
        if not audio_parts:
            return b''

        if len(audio_parts) == 1:
            return audio_parts[0]

        # Simple concatenation - extract PCM data and rebuild WAV
        # This is a simplified implementation
        # For production, use a proper audio library

        combined_pcm = b''
        header = None

        for part in audio_parts:
            if len(part) < 44:  # WAV header is 44 bytes
                continue

            if header is None:
                header = bytearray(part[:44])

            # Extract PCM data (skip header)
            combined_pcm += part[44:]

        if header is None:
            return audio_parts[0] if audio_parts else b''

        # Update header with new size
        data_size = len(combined_pcm)
        file_size = data_size + 36

        # Update file size (bytes 4-7)
        header[4:8] = file_size.to_bytes(4, 'little')
        # Update data size (bytes 40-43)
        header[40:44] = data_size.to_bytes(4, 'little')

        return bytes(header) + combined_pcm

    async def batch_generate(
        self,
        texts: list[str],
        output_dir: Path,
        prefix: str = "audio",
        concurrency: int = 3,
    ) -> list[Path]:
        """Generate audio for multiple texts.

        Args:
            texts: List of texts to convert
            output_dir: Directory to save audio files
            prefix: Filename prefix
            concurrency: Number of concurrent generations

        Returns:
            List of saved audio file paths
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        semaphore = asyncio.Semaphore(concurrency)
        results = []

        async def generate_one(idx: int, text: str) -> Path | None:
            async with semaphore:
                try:
                    output_path = output_dir / f"{prefix}_{idx:04d}.wav"
                    return await self.generate_chapter_audio(text, output_path)
                except Exception as e:
                    print(f"Failed to generate audio {idx}: {e}")
                    return None

        tasks = [generate_one(i, text) for i, text in enumerate(texts)]
        paths = await asyncio.gather(*tasks)

        return [p for p in paths if p is not None]


def list_available_voices() -> list[str]:
    """Get list of available TTS voices."""
    return AVAILABLE_VOICES.copy()
