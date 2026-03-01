"""
Flash Navigator — Google Cloud Speech-to-Text Streaming Client
================================================================
Streams Opus/WebM audio chunks from the browser's MediaRecorder to
Google Cloud Speech-to-Text v2 for real-time transcription.

The browser sends audio as `audio/webm;codecs=opus` blobs — Google STT v2
supports WEBM_OPUS natively, so no transcoding is needed.
"""

from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator, Callable, Optional

from google.cloud.speech_v2 import SpeechAsyncClient
from google.cloud.speech_v2.types import cloud_speech

from app.utils.config import Settings, get_settings

logger = logging.getLogger("flash_navigator.audio.stt")


class STTStream:
    """Manages a streaming STT session using Google Cloud Speech-to-Text v2.

    Usage:
        stt = STTStream(settings, on_transcript=callback)
        await stt.start()
        await stt.feed_audio(chunk)  # call repeatedly with WebM/Opus chunks
        await stt.feed_audio(chunk)
        transcript = await stt.stop()  # finalize and get full transcript
    """

    def __init__(
        self,
        settings: Settings | None = None,
        on_transcript: Callable[[str, bool], None] | None = None,
    ) -> None:
        """
        Args:
            settings: App settings (GCP project, language, etc.).
            on_transcript: Callback(text, is_final) called on each STT result.
        """
        self._settings = settings or get_settings()
        self._on_transcript = on_transcript
        self._client: Optional[SpeechAsyncClient] = None
        self._audio_queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._stream_task: Optional[asyncio.Task] = None
        self._final_transcript: str = ""
        self._is_running = False

    async def start(self) -> None:
        """Initialize the STT client and start the streaming recognition."""
        self._client = SpeechAsyncClient()
        self._audio_queue = asyncio.Queue()
        self._final_transcript = ""
        self._is_running = True
        self._stream_task = asyncio.create_task(self._run_stream())
        logger.info("STT stream started (lang=%s)", self._settings.stt_language_code)

    async def feed_audio(self, chunk: bytes) -> None:
        """Feed a WebM/Opus audio chunk into the STT stream.

        Args:
            chunk: Raw bytes from MediaRecorder's `dataavailable` event.
        """
        if self._is_running:
            await self._audio_queue.put(chunk)

    async def stop(self) -> str:
        """Stop the STT stream and return the final transcript.

        Returns:
            The complete transcribed text.
        """
        self._is_running = False
        await self._audio_queue.put(None)  # sentinel to end the generator

        if self._stream_task:
            try:
                await asyncio.wait_for(self._stream_task, timeout=10.0)
            except asyncio.TimeoutError:
                logger.warning("STT stream task timed out during stop")
                self._stream_task.cancel()

        logger.info("STT stream stopped — transcript: '%s'", self._final_transcript[:100])
        return self._final_transcript

    async def _run_stream(self) -> None:
        """Run the streaming recognition in a background task."""
        try:
            project = self._settings.gcp_project_id
            location = self._settings.gcp_location
            recognizer = f"projects/{project}/locations/{location}/recognizers/_"

            # Build the streaming config
            recognition_config = cloud_speech.RecognitionConfig(
                auto_decoding_config=cloud_speech.AutoDetectDecodingConfig(),
                language_codes=[self._settings.stt_language_code],
                model="long",  # best for varied audio
            )
            streaming_config = cloud_speech.StreamingRecognitionConfig(
                config=recognition_config,
                streaming_features=cloud_speech.StreamingRecognitionFeatures(
                    interim_results=True,  # get partial transcripts for responsiveness
                ),
            )

            # First request carries the config, subsequent ones carry audio
            config_request = cloud_speech.StreamingRecognizeRequest(
                recognizer=recognizer,
                streaming_config=streaming_config,
            )

            async def request_generator() -> AsyncIterator[cloud_speech.StreamingRecognizeRequest]:
                """Yields the config request, then audio chunks."""
                yield config_request
                while True:
                    chunk = await self._audio_queue.get()
                    if chunk is None:
                        break  # sentinel — stream is ending
                    yield cloud_speech.StreamingRecognizeRequest(audio=chunk)

            # Start the bidirectional stream
            responses = await self._client.streaming_recognize(
                requests=request_generator()
            )

            # Process responses
            async for response in responses:
                for result in response.results:
                    if not result.alternatives:
                        continue
                    transcript = result.alternatives[0].transcript
                    is_final = result.is_final

                    if is_final:
                        self._final_transcript += transcript + " "

                    if self._on_transcript:
                        self._on_transcript(transcript, is_final)

                    logger.debug(
                        "STT %s: '%s'",
                        "FINAL" if is_final else "interim",
                        transcript[:80],
                    )

        except Exception as e:
            logger.error("STT stream error: %s", e, exc_info=True)

    @property
    def is_running(self) -> bool:
        return self._is_running
