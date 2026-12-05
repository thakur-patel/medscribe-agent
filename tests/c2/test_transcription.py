from types import SimpleNamespace

import pytest

from medscribe.audio import (
    OpenRouterWhisperTranscriber,
    TranscriptionConfig,
    TranscriptionError,
    TranscriptionService,
)
from medscribe.schemas import Transcript


class FakeTranscriber:
    def __init__(self, transcript: Transcript) -> None:
        self.transcript = transcript
        self.calls: list[tuple[bytes, str, str | None]] = []

    def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str | None = None,
    ) -> Transcript:
        self.calls.append((audio, filename, content_type))
        return self.transcript


def test_service_injects_fake_transcriber_and_returns_transcript() -> None:
    transcript = Transcript(lines=[{"id": "u01", "speaker": "unclear", "text": "Hello."}])
    fake = FakeTranscriber(transcript)
    service = TranscriptionService(fake, TranscriptionConfig(max_audio_bytes=10))

    result = service.transcribe(b"audio", filename="visit.wav", content_type="audio/wav")

    assert result is transcript
    assert fake.calls == [(b"audio", "visit.wav", "audio/wav")]


def test_service_rejects_oversized_upload_before_provider_call() -> None:
    fake = FakeTranscriber(Transcript(lines=[]))
    service = TranscriptionService(fake, TranscriptionConfig(max_audio_bytes=3))

    with pytest.raises(TranscriptionError, match="exceeds the 3-byte limit"):
        service.transcribe(b"four", filename="visit.wav")

    assert fake.calls == []


@pytest.mark.parametrize(
    "response",
    [None, SimpleNamespace(text=None, segments=None), SimpleNamespace(text="  ", segments=[])],
)
def test_provider_rejects_missing_or_empty_transcript(response: object) -> None:
    transcriber = OpenRouterWhisperTranscriber(
        TranscriptionConfig(max_audio_bytes=10),
        client=SimpleNamespace(
            audio=SimpleNamespace(transcriptions=SimpleNamespace(create=lambda **_: response))
        ),
    )

    with pytest.raises(TranscriptionError, match="empty transcript"):
        transcriber.transcribe(b"audio", filename="visit.wav")


def test_unlabeled_and_invalid_speakers_remain_unclear() -> None:
    response = SimpleNamespace(
        text="First. Second.",
        segments=[
            SimpleNamespace(text="First.", speaker=None),
            SimpleNamespace(text="Second.", speaker="speaker_0"),
        ],
    )
    transcriber = OpenRouterWhisperTranscriber(
        client=SimpleNamespace(
            audio=SimpleNamespace(transcriptions=SimpleNamespace(create=lambda **_: response))
        )
    )

    transcript = transcriber.transcribe(b"audio", filename="visit.wav")

    assert [line.speaker for line in transcript.lines] == ["unclear", "unclear"]
    assert [line.text for line in transcript.lines] == ["First.", "Second."]


def test_explicit_validated_speaker_labels_are_preserved() -> None:
    response = SimpleNamespace(
        text="Doctor speaks.",
        segments=[SimpleNamespace(text="Doctor speaks.", speaker="doctor")],
    )
    transcriber = OpenRouterWhisperTranscriber(
        client=SimpleNamespace(
            audio=SimpleNamespace(transcriptions=SimpleNamespace(create=lambda **_: response))
        )
    )

    transcript = transcriber.transcribe(b"audio", filename="visit.wav")

    assert transcript.lines[0].speaker == "doctor"
