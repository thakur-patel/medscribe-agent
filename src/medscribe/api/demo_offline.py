"""Scripted model answers for the demo server when no API key is set.

A scripted answer replaces only the model's text. Everything after it (post-check, grounding,
validators, the repair agent's rules, the speaker rule) runs for real, so a scripted answer
that those checks would reject is rejected exactly as a live answer would be.

Each scenario is one JSON file in configs/demo_offline/. It is matched by a fingerprint of the
ordered line texts of the transcript. Any other transcript gets the old fixed fever result, and
the stream says so.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from medscribe.config import REPO_ROOT
from medscribe.llm import FakeLLM, Message
from medscribe.schemas import Transcript

SCENARIO_DIR = REPO_ROOT / "configs" / "demo_offline"
FALLBACK_FILE = "fever_fallback.json"
FALLBACK_ID = "fever-fallback"
_LINE = re.compile(r"^\[([^\]]+)\] (doctor|patient|unclear): (.*)$", re.MULTILINE)
_MEDICATION = re.compile(r"^Medication: (.+)$", re.MULTILINE)


def fingerprint(texts: Iterable[str]) -> str:
    """Hash of the ordered line texts, so speaker labels and IDs do not change the match."""
    joined = "\n".join(" ".join(t.split()) for t in texts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    fingerprint: str
    extraction: str  # the scripted extraction answer, as JSON text
    repair: dict[str, str]  # lower-case medication name -> scripted repair answer (JSON text)


def load_scenarios(directory: Path = SCENARIO_DIR) -> list[Scenario]:
    scenarios = []
    for path in sorted(directory.glob("*.json")):
        if path.name == FALLBACK_FILE:
            continue
        data = json.loads(path.read_text())
        scenarios.append(
            Scenario(
                id=data["id"],
                title=data["title"],
                fingerprint=data["fingerprint"],
                extraction=json.dumps(data["extraction"]),
                repair={k.lower(): json.dumps(v) for k, v in data.get("repair", {}).items()},
            )
        )
    return scenarios


def match_scenario(transcript: Transcript, scenarios: list[Scenario]) -> Scenario | None:
    key = fingerprint(line.text for line in transcript.lines)
    return next((s for s in scenarios if s.fingerprint == key), None)


def scripted_llm(
    prompt_template: str,
    scenarios: list[Scenario] | None = None,
    directory: Path = SCENARIO_DIR,
) -> FakeLLM:
    """A FakeLLM that answers the extraction prompt and the repair prompt from the scenarios.

    The transcript is read back out of the extraction prompt by removing the template text
    around the {{TRANSCRIPT}} marker. A prompt that does not match any scenario gets the fixed
    fever result, which is also what older versions of the demo returned for everything.
    """
    known = scenarios if scenarios is not None else load_scenarios(directory)
    fallback = (directory / FALLBACK_FILE).read_text()
    prefix, _, suffix = prompt_template.partition("{{TRANSCRIPT}}")

    def transcript_texts(messages: list[Message]) -> list[str] | None:
        for message in messages:
            content = message["content"]
            if prefix and not content.startswith(prefix):
                continue
            body = content[len(prefix) :]
            if suffix and body.endswith(suffix):
                body = body[: -len(suffix)]
            lines = _LINE.findall(body)
            if lines:
                return [text for _id, _speaker, text in lines]
        return None

    def answer(messages: list[Message]) -> str:
        last = messages[-1]["content"]
        if "Details to check:" in last:
            found = _MEDICATION.search(last)
            name = found.group(1).strip().lower() if found else ""
            for scenario in known:
                scripted = scenario.repair.get(name)
                if scripted is None:
                    continue
                quotes = [
                    p.get("quote")
                    for p in json.loads(scripted).get("proposals", [])
                    if p.get("quote")
                ]
                if all(q in last for q in quotes):
                    return scripted
            return json.dumps({"proposals": []})
        texts = transcript_texts(messages)
        if texts is not None:
            key = fingerprint(texts)
            for scenario in known:
                if scenario.fingerprint == key:
                    return scenario.extraction
        return fallback

    return FakeLLM(answer)
