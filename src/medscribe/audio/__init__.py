"""Audio transcription interfaces and providers."""

from medscribe.audio.transcription import (
    AudioTranscriber,
    OpenRouterWhisperTranscriber,
    TranscriptionConfig,
    TranscriptionError,
    TranscriptionService,
)

__all__ = [
    "AudioTranscriber",
    "OpenRouterWhisperTranscriber",
    "TranscriptionConfig",
    "TranscriptionError",
    "TranscriptionService",
]
