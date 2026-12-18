"""Helpers every PII adapter shares."""

from __future__ import annotations

import re
from collections.abc import Iterator

from app.core.contracts import Anonymized, Entity

_SPACES = re.compile("[\u00a0\u2007\u2009\u200a\u202f\u2002\u2003\u2005\u2006]")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_INDIC = re.compile("[\u0900-\u097f\u0980-\u0dff]")


def normalize(text: str) -> str:
    """Make odd characters ASCII without changing the length, so offsets still
    point into the original. Covers no-break spaces and Devanagari digits."""
    return _SPACES.sub(" ", text).translate(_DEVANAGARI_DIGITS)


def has_indic_script(text: str) -> bool:
    return bool(_INDIC.search(text))


def windows(text: str, size: int, overlap: int) -> Iterator[tuple[int, str]]:
    """Yield (offset, chunk). Short text comes back whole."""
    if len(text) <= size:
        yield 0, text
        return
    step = size - overlap
    for start in range(0, len(text), step):
        yield start, text[start : start + size]
        if start + size >= len(text):
            return


def _trim_names(entities: list[Entity]) -> list[Entity]:
    """NER models stretch a name over the identifier that follows it. Cut the name
    back to where the identifier starts, since the identifier is the better evidence."""
    ids = [e for e in entities if e.type != "PERSON"]
    out: list[Entity] = []
    for e in entities:
        if e.type == "PERSON":
            for other in ids:
                if e.start < other.start < e.end:
                    e = e.model_copy(update={"end": other.start})
                elif other.start <= e.start < other.end:
                    e = e.model_copy(update={"start": other.end})
        if e.end > e.start:
            out.append(e)
    return out


def merge(entities: list[Entity]) -> list[Entity]:
    """Resolve overlaps. The higher score wins, ties go to the longer span."""
    ranked = sorted(
        _trim_names(entities), key=lambda e: (-e.score, -(e.end - e.start), e.start)
    )
    kept: list[Entity] = []
    for e in ranked:
        if all(e.end <= k.start or e.start >= k.end for k in kept):
            kept.append(e)
    return sorted(kept, key=lambda e: e.start)


def mask(text: str, entities: list[Entity]) -> Anonymized:
    """Replace each span with <TYPE>. Overlaps are resolved first."""
    out = text
    spans = merge(entities)
    for e in reversed(spans):
        out = out[: e.start] + f"<{e.type}>" + out[e.end :]
    return Anonymized(text=out, replacements=len(spans))
