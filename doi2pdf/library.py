"""A local Vancouver/ICMJE-style reference list of PDFs retrieved via DOI2PDF.

Each successful web-console retrieval appends one entry, built only from the
paper's own bibliographic metadata (title, authors, journal, date, DOI, and,
when the source translator supplied them, volume/issue/pages). No signed
URLs, cookies, or credentials are ever stored here.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any


def _initials(first_name: str) -> str:
    return "".join(part[0].upper() for part in re.findall(r"[A-Za-z]+", first_name))


def _author_name(creator: dict[str, Any]) -> str:
    last = str(creator.get("lastName") or creator.get("name") or "").strip()
    first = str(creator.get("firstName") or "").strip()
    if not last:
        return ""
    return f"{last} {_initials(first)}".strip() if first else last


def vancouver_authors(creators: list[dict[str, Any]] | None, *, limit: int = 6) -> str:
    """ICMJE/Vancouver author list: 'Last FM' order, comma-separated, 'et al' past `limit`."""
    names = [name for creator in (creators or []) if isinstance(creator, dict)
             and creator.get("creatorType") in (None, "author") and (name := _author_name(creator))]
    if not names:
        return ""
    if len(names) > limit:
        return ", ".join(names[:limit]) + ", et al"
    return ", ".join(names)


def _year(date: Any) -> str:
    match = re.search(r"\b(1[5-9]\d{2}|20\d{2}|21\d{2})\b", str(date or ""))
    return match.group(0) if match else ""


def vancouver_citation(entry: dict[str, Any]) -> str:
    """Render one Vancouver-style reference from Zotero-shaped item metadata.

    This follows the common ICMJE journal-article pattern; journal names are used
    as supplied rather than converted to NLM abbreviations, and a DOI is appended
    per the ICMJE recommendation for electronic sources. Fields the source
    metadata lacks (volume, issue, pages) are simply omitted rather than guessed.
    """
    authors = vancouver_authors(entry.get("creators"))
    title = str(entry.get("title") or "").strip().rstrip(".")
    journal = str(entry.get("publicationTitle") or "").strip().rstrip(".")
    year = _year(entry.get("date"))
    volume = str(entry.get("volume") or "").strip()
    issue = str(entry.get("issue") or "").strip()
    pages = str(entry.get("pages") or "").strip()
    doi = str(entry.get("DOI") or entry.get("doi") or "").strip()

    locator = year
    if volume:
        locator += f";{volume}"
        if issue:
            locator += f"({issue})"
    if pages:
        locator += f":{pages}"

    parts = []
    if authors:
        parts.append(f"{authors}.")
    if title:
        parts.append(f"{title}.")
    if journal:
        parts.append(f"{journal}. {locator}." if locator else f"{journal}.")
    elif locator:
        parts.append(f"{locator}.")
    if doi:
        parts.append(f"doi:{doi}")
    return " ".join(parts) if parts else "Untitled reference."


_CREATOR_FIELDS = ("creatorType", "firstName", "lastName", "name")


class LibraryStore:
    """Append-only local index, one entry per PDF, keyed by its resolved path."""

    def __init__(self, path: Path):
        self.path = path

    def _read(self) -> list[dict[str, Any]]:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return []
        raw = value.get("entries", []) if isinstance(value, dict) else []
        return [row for row in raw if isinstance(row, dict) and row.get("path")]

    def _write(self, entries: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"schema": 1, "entries": entries}, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def list(self) -> list[dict[str, Any]]:
        return sorted(self._read(), key=lambda row: row.get("added_at", 0), reverse=True)

    def add(self, *, path: Path, doi: str, metadata: dict[str, Any]) -> dict[str, Any]:
        resolved = str(path.resolve())
        entries = [row for row in self._read() if row.get("path") != resolved]
        entry = {
            "path": resolved,
            "filename": path.name,
            "doi": doi,
            "title": metadata.get("title") or "",
            "creators": [
                {key: creator[key] for key in _CREATOR_FIELDS if key in creator}
                for creator in (metadata.get("creators") or []) if isinstance(creator, dict)
            ],
            "date": metadata.get("date") or "",
            "publicationTitle": metadata.get("publicationTitle") or "",
            "volume": str(metadata.get("volume") or ""),
            "issue": str(metadata.get("issue") or ""),
            "pages": str(metadata.get("pages") or ""),
            "added_at": int(time.time()),
        }
        entries.append(entry)
        self._write(entries)
        return entry

    def remove(self, path: str) -> int:
        entries = self._read()
        kept = [row for row in entries if row.get("path") != path]
        removed = len(entries) - len(kept)
        if removed:
            self._write(kept)
        return removed
