#!/usr/bin/env python3
"""Normalize pasted multilingual App Store Connect release notes."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict


TEXT_LIMIT = 4000


LOCALES = [
    {
        "locale": "en-US",
        "language": "English",
        "patterns": [r"\benglish\b", r"英语", r"英文", r"🇺🇸", r"🇬🇧"],
    },
    {
        "locale": "es-ES",
        "language": "Spanish",
        "patterns": [r"\bspanish\b", r"西班牙语", r"西語", r"🇪🇸"],
    },
    {
        "locale": "ja",
        "language": "Japanese",
        "patterns": [r"\bjapanese\b", r"日语", r"日語", r"🇯🇵"],
    },
    {
        "locale": "de-DE",
        "language": "German",
        "patterns": [r"\bgerman\b", r"德语", r"德語", r"🇩🇪"],
    },
    {
        "locale": "fr-FR",
        "language": "French",
        "patterns": [r"\bfrench\b", r"法语", r"法語", r"🇫🇷"],
    },
    {
        "locale": "pt-BR",
        "language": "Portuguese (Brazil)",
        "patterns": [
            r"\bportuguese\s*\(?(brazil|br)\)?\b",
            r"葡萄牙语[（(]\s*巴西\s*[）)]",
            r"葡萄牙語[（(]\s*巴西\s*[）)]",
            r"🇧🇷",
        ],
    },
    {
        "locale": "ko",
        "language": "Korean",
        "patterns": [r"\bkorean\b", r"韩语", r"韓語", r"🇰🇷"],
    },
]


@dataclass
class Note:
    locale: str
    language: str
    heading: str
    text: str
    chars: int


def identify_heading(line: str) -> tuple[str, str] | None:
    normalized = line.strip()
    if not normalized:
        return None
    for entry in LOCALES:
        if any(re.search(pattern, normalized, re.IGNORECASE) for pattern in entry["patterns"]):
            return entry["locale"], entry["language"]
    return None


def parse_notes(raw: str) -> tuple[list[Note], list[str]]:
    notes: list[Note] = []
    warnings: list[str] = []
    current: tuple[str, str, str] | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer, current
        if current is None:
            buffer = []
            return
        locale, language, heading = current
        text = "\n".join(line.strip() for line in buffer if line.strip()).strip()
        if not text:
            warnings.append(f"{locale} has an empty release note.")
        notes.append(Note(locale=locale, language=language, heading=heading, text=text, chars=len(text)))
        buffer = []

    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading = identify_heading(line)
        if heading is not None and len(line) <= 40:
            flush()
            current = (heading[0], heading[1], line)
            continue
        if current is None:
            warnings.append(f"Ignored text before first recognized locale heading: {line}")
            continue
        buffer.append(line)

    flush()

    seen: set[str] = set()
    deduped: list[Note] = []
    for note in notes:
        if note.locale in seen:
            warnings.append(f"Duplicate locale {note.locale}; keeping the last occurrence.")
            deduped = [existing for existing in deduped if existing.locale != note.locale]
        seen.add(note.locale)
        deduped.append(note)

    for note in deduped:
        if note.chars > TEXT_LIMIT:
            warnings.append(f"{note.locale} is {note.chars} characters, above the {TEXT_LIMIT} character check limit.")

    return sorted(deduped, key=lambda item: item.locale), warnings


def render_markdown(notes: list[Note], warnings: list[str]) -> str:
    lines = ["| Locale | Language | Chars | Release note |", "|---|---:|---:|---|"]
    for note in notes:
        text = note.text.replace("|", "\\|").replace("\n", "<br>")
        lines.append(f"| `{note.locale}` | {note.language} | {note.chars} | {text} |")
    if warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in warnings:
            lines.append(f"- {warning}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=["json", "markdown"], default="json")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if warnings are produced.")
    args = parser.parse_args()

    raw = sys.stdin.read()
    notes, warnings = parse_notes(raw)
    if args.format == "json":
        print(json.dumps({"notes": [asdict(note) for note in notes], "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(notes, warnings))

    return 1 if args.strict and warnings else 0


if __name__ == "__main__":
    raise SystemExit(main())
