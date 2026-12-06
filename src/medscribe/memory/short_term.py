"""Short-term condensing for long consultations. Context only, never evidence.

Older long lines are cut short (the start of the line is kept) and keep their original ids. The
model can still cite them, every cited id still names an original line, and a quote taken from
the shortened text is still a word-for-word part of the original line. No new "summary line" is
created, so nothing summarised can be cited.
"""

from __future__ import annotations

from medscribe.schemas import Line, Transcript

DEFAULT_KEEP_LAST = 40
DEFAULT_MAX_CHARS = 140


def condense_transcript(
    transcript: Transcript,
    *,
    keep_last: int = DEFAULT_KEEP_LAST,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> Transcript:
    """Same ids and speakers. Lines before the last `keep_last` are cut to `max_chars`."""
    lines = transcript.lines
    cutoff = max(len(lines) - keep_last, 0)
    out = []
    for index, line in enumerate(lines):
        text = line.text
        if index < cutoff and len(text) > max_chars:
            text = text[:max_chars].rstrip()
        out.append(Line(id=line.id, speaker=line.speaker, text=text))
    return Transcript(lines=out)
