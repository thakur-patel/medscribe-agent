"""Transcription with speaker turns from an audio-capable chat model (for example Gemini).

Whisper-style endpoints return text without speakers. An audio-input chat model hears the
recording, so it can split turns by voice and tell the clinician from the patient. The output
is a proposal: the doctor reviews and can correct every line before a draft is generated.
"""

from __future__ import annotations

import base64
import json
from pathlib import PurePath
from typing import Any

from medscribe.audio.transcription import (
    TranscriptionError,
    _validate_audio,
    _validate_transcript,
)
from medscribe.schemas import Line, Transcript

DEFAULT_AUDIO_MODEL = "google/gemini-3.1-flash-lite"

# Formats the OpenRouter `input_audio` part accepts, keyed by file extension or MIME subtype.
_FORMATS = {
    "wav": "wav",
    "x-wav": "wav",
    "wave": "wav",
    "mp3": "mp3",
    "mpeg": "mp3",
    "aiff": "aiff",
    "aac": "aac",
    "ogg": "ogg",
    "oga": "ogg",
    "opus": "ogg",
    "flac": "flac",
    "m4a": "m4a",
    "mp4": "m4a",
    "x-m4a": "m4a",
}

_PROMPT = """You are transcribing a recorded outpatient consultation between a doctor and a patient.

Transcribe what is said, word for word, and split it into speaker turns in order.
- Tell the speakers apart by their voices. Start a new turn whenever the speaker changes.
- "doctor" is the clinician (asks about symptoms, examines, diagnoses, prescribes, advises).
  "patient" is the person describing their own symptoms. Use "unclear" only if you cannot tell.
- Do not summarise, correct, translate or add anything that was not said.
- Never guess or invent words. For silence, background noise or audio you cannot make out, return
  an empty list of turns. Only write what you clearly hear.
- Return JSON only."""

_SCHEMA = {
    "type": "object",
    "properties": {
        "turns": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "speaker": {"type": "string", "enum": ["doctor", "patient", "unclear"]},
                    "text": {"type": "string"},
                },
                "required": ["speaker", "text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["turns"],
    "additionalProperties": False,
}


def audio_format(filename: str, content_type: str | None) -> str:
    """Map an upload to a supported `input_audio` format, or raise a clear error."""
    candidates = [PurePath(filename).suffix.lstrip(".").casefold()]
    if content_type:
        candidates.append(content_type.split("/")[-1].split(";")[0].strip().casefold())
    for candidate in candidates:
        if candidate in _FORMATS:
            return _FORMATS[candidate]
    raise TranscriptionError("unsupported audio format; use wav, mp3, m4a, aac, ogg, flac or aiff")


class ChatAudioTranscriber:
    """`client` is an OpenAI-compatible client pointed at OpenRouter."""

    def __init__(
        self, client: Any, model: str = DEFAULT_AUDIO_MODEL, max_audio_bytes: int = 24_000_000
    ):
        self.client = client
        self.model = model
        self.max_audio_bytes = max_audio_bytes

    def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str | None = None,
    ) -> Transcript:
        _validate_audio(audio, self.max_audio_bytes)
        fmt = audio_format(filename, content_type)
        resp = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _PROMPT},
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": base64.b64encode(audio).decode(),
                                "format": fmt,
                            },
                        },
                    ],
                }
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "speaker_turns", "strict": True, "schema": _SCHEMA},
            },
        )
        try:
            turns = json.loads(resp.choices[0].message.content or "{}")["turns"]
        except (ValueError, KeyError, TypeError) as exc:
            raise TranscriptionError("the model returned an unreadable transcript") from exc
        lines = [
            Line(id=f"u{i + 1:02d}", speaker=t["speaker"], text=t["text"].strip())
            for i, t in enumerate(t for t in turns if str(t.get("text", "")).strip())
        ]
        return _validate_transcript(Transcript(lines=lines))
