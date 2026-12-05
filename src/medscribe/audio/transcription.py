"""Injectable audio transcription with a Whisper-compatible OpenRouter adapter."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from medscribe.schemas import Line, Speaker, Transcript

DEFAULT_TRANSCRIPTION_MODEL = "openai/whisper-1"
DEFAULT_MAX_AUDIO_BYTES = 25 * 1024 * 1024
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
VALID_SPEAKERS = frozenset({"doctor", "patient", "unclear"})


class TranscriptionError(ValueError):
    """Raised when an audio upload or provider response cannot be transcribed."""


@dataclass(frozen=True)
class TranscriptionConfig:
    """Runtime settings for transcription."""

    model: str = DEFAULT_TRANSCRIPTION_MODEL
    max_audio_bytes: int = DEFAULT_MAX_AUDIO_BYTES

    def __post_init__(self) -> None:
        if not self.model.strip():
            raise ValueError("transcription model must not be empty")
        if self.max_audio_bytes <= 0:
            raise ValueError("max_audio_bytes must be positive")


class AudioTranscriber(Protocol):
    """A provider that turns uploaded audio bytes into a structured transcript."""

    def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str | None = None,
    ) -> Transcript: ...


class TranscriptionService:
    """Validates upload size and delegates transcription to an injectable provider."""

    def __init__(
        self, transcriber: AudioTranscriber, config: TranscriptionConfig | None = None
    ) -> None:
        self.transcriber = transcriber
        self.config = config or TranscriptionConfig()

    def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "consultation.wav",
        content_type: str | None = "audio/wav",
    ) -> Transcript:
        _validate_audio(audio, self.config.max_audio_bytes)
        transcript = self.transcriber.transcribe(
            audio,
            filename=filename,
            content_type=content_type,
        )
        return _validate_transcript(transcript)


class OpenRouterWhisperTranscriber:
    """Transcribe through OpenRouter's OpenAI-compatible audio endpoint."""

    def __init__(
        self,
        config: TranscriptionConfig | None = None,
        *,
        api_key: str | None = None,
        base_url: str = OPENROUTER_BASE_URL,
        client: Any | None = None,
    ) -> None:
        self.config = config or TranscriptionConfig()
        if client is None:
            from openai import OpenAI

            key = api_key or os.environ.get("OPENROUTER_API_KEY")
            if not key:
                raise RuntimeError("Set OPENROUTER_API_KEY to use audio transcription")
            client = OpenAI(base_url=base_url, api_key=key)
        self.client = client

    @classmethod
    def from_env(cls, config: TranscriptionConfig | None = None) -> OpenRouterWhisperTranscriber:
        """Create a provider using optional model and upload-limit environment settings."""
        selected = config or TranscriptionConfig(
            model=os.environ.get("MEDSCRIBE_TRANSCRIPTION_MODEL", DEFAULT_TRANSCRIPTION_MODEL),
            max_audio_bytes=int(
                os.environ.get("MEDSCRIBE_MAX_AUDIO_BYTES", str(DEFAULT_MAX_AUDIO_BYTES))
            ),
        )
        return cls(selected)

    def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str | None = None,
    ) -> Transcript:
        _validate_audio(audio, self.config.max_audio_bytes)
        file_upload = (filename, audio, content_type) if content_type else (filename, audio)
        response = self.client.audio.transcriptions.create(
            model=self.config.model,
            file=file_upload,
            response_format="verbose_json",
        )
        return _transcript_from_response(response)


def _validate_audio(audio: bytes, max_audio_bytes: int) -> None:
    if not isinstance(audio, bytes) or not audio:
        raise TranscriptionError("audio upload must contain bytes")
    if len(audio) > max_audio_bytes:
        raise TranscriptionError(f"audio upload exceeds the {max_audio_bytes}-byte limit")


def _validate_transcript(transcript: Transcript) -> Transcript:
    if not isinstance(transcript, Transcript):
        raise TranscriptionError("transcriber returned no valid transcript")
    if not transcript.lines or not any(line.text.strip() for line in transcript.lines):
        raise TranscriptionError("transcriber returned an empty transcript")
    return transcript


def _transcript_from_response(response: Any) -> Transcript:
    text = _response_value(response, "text")
    segments = _response_value(response, "segments")
    lines: list[Line] = []
    if isinstance(segments, list):
        for segment in segments:
            segment_text = _response_value(segment, "text")
            if not isinstance(segment_text, str) or not segment_text.strip():
                continue
            lines.append(
                Line(
                    id=f"u{len(lines) + 1:02d}",
                    speaker=_validated_speaker(_response_value(segment, "speaker")),
                    text=segment_text.strip(),
                )
            )
    if not lines and isinstance(text, str) and text.strip():
        lines.append(Line(id="u01", speaker="unclear", text=text.strip()))
    return _validate_transcript(Transcript(lines=lines))


def _response_value(value: Any, key: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(key)
    return getattr(value, key, None)


def _validated_speaker(value: Any) -> Speaker:
    if isinstance(value, str) and value in VALID_SPEAKERS:
        return value  # type: ignore[return-value]
    return "unclear"
