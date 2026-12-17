"""Deterministic PII adapter: 12 digit numbers look like Aadhaar, 10 digit numbers starting 6-9 like mobiles."""

from __future__ import annotations

import re

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import Anonymized, Entity, GuardResult, Stage, Verdict
from app.core.registry import REGISTRY

_PATTERNS = {
    "IN_AADHAAR": re.compile(r"(?<!\d)\d{4}\s?\d{4}\s?\d{4}(?!\d)"),
    "IN_MOBILE": re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)"),
}


@REGISTRY.register("pii", "fake")
class FakePII(BaseAdapter):
    layer = "pii"
    name = "fake"
    version = "1"

    def analyze(
        self, text: str, *, lang: str | None = None, stage: Stage = "input"
    ) -> GuardResult:
        timer = Timer()
        found = [
            Entity(
                type=kind, start=m.start(), end=m.end(), score=0.9, detector=self.name
            )
            for kind, pattern in _PATTERNS.items()
            for m in pattern.finditer(text)
        ]
        found.sort(key=lambda e: e.start)
        verdict = Verdict.REDACT if found else Verdict.ALLOW
        return self.result(
            verdict,
            timer,
            stage=stage,
            reasons=sorted({f"pii.{e.type.lower()}" for e in found}),
            entities=found,
        )

    def apply(self, text: str, entities: list[Entity]) -> Anonymized:
        out = text
        for e in sorted(entities, key=lambda x: x.start, reverse=True):
            out = out[: e.start] + f"<{e.type}>" + out[e.end :]
        return Anonymized(text=out, replacements=len(entities))
