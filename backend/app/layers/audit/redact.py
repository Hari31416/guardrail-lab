"""Scrub identifiers from audit events before any sink sees them.

Events carry hashes and counts, so this is a second line of defence. It catches
a stray value that a caller put in `extra` or a reason string.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from typing import Any

from app.core.contracts import AuditEvent

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("UPI", re.compile(r"[\w.-]+@[a-z]{2,}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("AADHAAR", re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")),
    ("MOBILE", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")),
]


def redact_text(text: str) -> str:
    for label, pattern in _PATTERNS:
        text = pattern.sub(f"<{label}>", text)
    return text


def redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {redact_text(str(k)): redact_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [redact_value(v) for v in value]
    return value


def redact_event(event: AuditEvent) -> AuditEvent:
    return event.model_copy(
        update={
            "reasons": [redact_text(r) for r in event.reasons],
            "extra": redact_value(event.extra),
        }
    )


def subject_ref(subject_id: str | int, salt: str) -> str:
    """A keyed hash that links a person to their audit rows without naming them.
    Erasure clears the link and the rows stay for the retention period."""
    digest = hmac.new(salt.encode(), f"subject:{subject_id}".encode(), hashlib.sha256)
    return digest.hexdigest()[:32]
