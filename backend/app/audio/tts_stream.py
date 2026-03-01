"""
Flash Navigator — Google Cloud Text-to-Speech Client
======================================================
Synthesizes action narrations into OGG/Opus audio for streaming back
to the browser.  OGG/Opus is chosen because it plays natively in all
modern browsers without transcoding.
"""

from __future__ import annotations

import logging
from typing import Optional

from google.cloud import texttospeech_v1 as tts

from app.utils.config import Settings, get_settings
from app.utils.retry import with_retry

logger = logging.getLogger("flash_navigator.audio.tts")


class TTSStream:
    """Synthesizes text to OGG/Opus audio bytes using Google Cloud TTS.

    Usage:
        tts_client = TTSStream(settings)
        audio_bytes = await tts_client.synthesize("Clicking the search button.")
        # → OGG/Opus bytes ready for browser playback
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client: Optional[tts.TextToSpeechAsyncClient] = None

    async def _ensure_client(self) -> tts.TextToSpeechAsyncClient:
        """Lazily initialize the TTS client."""
        if self._client is None:
            self._client = tts.TextToSpeechAsyncClient()
            logger.info("TTS client initialized (voice=%s)", self._settings.tts_voice_name)
        return self._client

    @with_retry(max_attempts=2, base_delay=0.5)
    async def synthesize(self, text: str) -> bytes:
        """Convert text to OGG/Opus audio bytes.

        Args:
            text: The narration text to synthesize (should be short — 1–2 sentences).

        Returns:
            OGG/Opus audio bytes ready for browser <audio> playback.
        """
        client = await self._ensure_client()

        # Build the synthesis request
        synthesis_input = tts.SynthesisInput(text=text)

        voice = tts.VoiceSelectionParams(
            language_code=self._settings.stt_language_code,  # reuse language setting
            name=self._settings.tts_voice_name,
        )

        audio_config = tts.AudioConfig(
            audio_encoding=tts.AudioEncoding.OGG_OPUS,
            speaking_rate=self._settings.tts_speaking_rate,
            pitch=0.0,  # neutral
        )

        response = await client.synthesize_speech(
            input=synthesis_input,
            voice=voice,
            audio_config=audio_config,
        )

        audio_bytes = response.audio_content
        logger.info(
            "TTS synthesized: '%s' → %d bytes OGG/Opus",
            text[:60], len(audio_bytes),
        )
        return audio_bytes
