"""Spelling & grammar checks with LanguageTool (public API or self-hosted server)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import requests

from .models import Category, Issue, ParsedDocument, Severity
from .settings import Settings, custom_dictionary

log = logging.getLogger(__name__)

# The public API accepts at most 20 KB per request; stay well under it.
MAX_CHUNK_CHARS = 15_000

# Rules that produce mostly noise on consulting deliverables
# (bullet points without capital letter, typographic non-breaking spaces...).
IGNORED_RULES = {
    "WHITESPACE_RULE",
    "FRENCH_WHITESPACE",
    "UPPERCASE_SENTENCE_START",
    "APOS_TYP",
    "TYPOGRAPHY",
    "DASH_RULE",
    "FR_SPLIT_WORDS_HYPHEN",
    "EN_QUOTES",
    "FRENCH_QUOTES",  # « » vs " "
    "PUNCTUATION_PARAGRAPH_END",
    "ESPACE_ENTRE_CHIFFRES",
}
IGNORED_CATEGORIES = {"TYPOGRAPHY"}

LT_LANG = {"fr": "fr", "en": "en-US"}


@dataclass
class _Chunk:
    text: str
    # (start offset in chunk, section_id, location)
    spans: list[tuple[int, str, str]]


def _build_chunks(doc: ParsedDocument) -> list[_Chunk]:
    chunks: list[_Chunk] = []
    buf, spans = "", []
    for s in doc.sections:
        text = s.text.strip()
        if not text:
            continue
        piece = text + "\n\n"
        if buf and len(buf) + len(piece) > MAX_CHUNK_CHARS:
            chunks.append(_Chunk(buf, spans))
            buf, spans = "", []
        # A single huge section is split on paragraph boundaries
        while len(piece) > MAX_CHUNK_CHARS:
            cut = piece.rfind("\n", 0, MAX_CHUNK_CHARS)
            if cut <= 0:
                cut = MAX_CHUNK_CHARS
            chunks.append(_Chunk(piece[:cut], [(0, s.id, s.location)]))
            piece = piece[cut:]
        spans.append((len(buf), s.id, s.location))
        buf += piece
    if buf:
        chunks.append(_Chunk(buf, spans))
    return chunks


def _locate(chunk: _Chunk, offset: int) -> tuple[str, str]:
    sid, loc = "", ""
    for start, s_id, s_loc in chunk.spans:
        if start <= offset:
            sid, loc = s_id, s_loc
        else:
            break
    return sid, loc


class LanguageToolChecker:
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self.settings = settings
        self.session = session or requests.Session()

    def _post(self, text: str, language: str) -> list[dict]:
        payload = {"text": text, "language": LT_LANG.get(language, "auto")}
        if language == "fr":
            payload["motherTongue"] = "fr"
        if self.settings.languagetool_username and self.settings.languagetool_api_key:
            payload["username"] = self.settings.languagetool_username
            payload["apiKey"] = self.settings.languagetool_api_key
        for attempt in range(4):
            resp = self.session.post(self.settings.languagetool_url, data=payload, timeout=60)
            if resp.status_code == 429:  # public API: 20 requests / minute
                time.sleep(5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json().get("matches", [])
        resp.raise_for_status()
        return []

    def check(self, doc: ParsedDocument) -> list[Issue]:
        dictionary = custom_dictionary()
        issues: list[Issue] = []
        seen: set[tuple[str, str, str]] = set()
        for chunk in _build_chunks(doc):
            for m in self._post(chunk.text, doc.language):
                rule = m.get("rule", {})
                if rule.get("id") in IGNORED_RULES:
                    continue
                if rule.get("category", {}).get("id") in IGNORED_CATEGORIES:
                    continue
                offset, length = m.get("offset", 0), m.get("length", 0)
                word = chunk.text[offset:offset + length]
                if word.strip().lower() in dictionary:
                    continue
                if rule.get("issueType") == "misspelling" and _looks_like_proper_noun(word):
                    continue
                sid, loc = _locate(chunk, offset)
                key = (sid, word, rule.get("id", ""))
                if key in seen:
                    continue
                seen.add(key)
                replacements = [r["value"] for r in m.get("replacements", [])[:3]]
                ctx = m.get("context", {})
                context = ctx.get("text", "")
                issues.append(
                    Issue(
                        category=Category.ORTHOGRAPHE,
                        severity=Severity.MINEUR,
                        section_id=sid,
                        location=loc,
                        quote=word,
                        problem=f"{m.get('message', '')} — « …{context.strip()}… »",
                        suggestion=("Remplacer par : " + " / ".join(replacements))
                        if replacements else "",
                        source="languagetool",
                    )
                )
        return issues


def _looks_like_proper_noun(word: str) -> bool:
    """Client names, brands, acronyms: capitalised words are often false positives."""
    w = word.strip()
    return len(w) > 1 and (w.isupper() or (w[0].isupper() and any(c.isupper() for c in w[1:])))
