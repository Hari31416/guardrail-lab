"""Presidio with recognizers for Indian identifiers.

Presidio's default registry fires US and UK recognizers on Indian numbers, so this
adapter builds its own registry. Identifiers with a checksum (Aadhaar, GSTIN) are
validated, which removes most look-alike numbers. Names come from spaCy, which only
knows English, so Devanagari names need another adapter.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from presidio_analyzer import (
    AnalyzerEngine,
    Pattern,
    PatternRecognizer,
    RecognizerRegistry,
)
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import EmailRecognizer, SpacyRecognizer

from app.core.adapter import BaseAdapter, Timer
from app.core.checksums import gstin_valid, verhoeff_valid
from app.core.contracts import Anonymized, Entity, GuardResult, Stage, Verdict
from app.core.registry import REGISTRY
from app.layers.pii.common import mask, merge, normalize

logger = logging.getLogger(__name__)
for _name in ("presidio-analyzer", "presidio_analyzer"):  # they log on every call
    logging.getLogger(_name).setLevel(logging.WARNING)


class AadhaarRecognizer(PatternRecognizer):
    """12 digits, first digit 2 to 9, optional spaces or hyphens, Verhoeff checked."""

    def __init__(self) -> None:
        super().__init__(
            supported_entity="IN_AADHAAR",
            patterns=[
                Pattern(
                    "aadhaar",
                    r"(?<!\d)[2-9]\d{3}[ \-]?\d{4}[ \-]?\d{4}(?!\d)",
                    0.3,
                )
            ],
            context=["aadhaar", "aadhar", "uidai", "आधार", "uid"],
        )

    def validate_result(self, pattern_text: str) -> bool | None:
        digits = "".join(c for c in pattern_text if c.isdigit())
        return verhoeff_valid(digits)


class GstinRecognizer(PatternRecognizer):
    def __init__(self) -> None:
        super().__init__(
            supported_entity="IN_GSTIN",
            patterns=[
                Pattern(
                    "gstin",
                    r"(?<![A-Za-z0-9])\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Za-z0-9])",
                    0.4,
                )
            ],
            context=["gstin", "gst", "जीएसटी"],
        )

    def validate_result(self, pattern_text: str) -> bool | None:
        return gstin_valid(pattern_text)


def _pattern(
    entity: str, regex: str, score: float, context: list[str]
) -> PatternRecognizer:
    return PatternRecognizer(
        supported_entity=entity,
        patterns=[Pattern(entity.lower(), regex, score)],
        context=context,
    )


def build_recognizers() -> list[PatternRecognizer]:
    return [
        AadhaarRecognizer(),
        GstinRecognizer(),
        # PAN: five letters, four digits, one letter. The fourth letter is the holder type.
        _pattern(
            "IN_PAN",
            r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHLJPTK][A-Z]\d{4}[A-Z](?![A-Za-z0-9])",
            0.6,
            ["pan", "permanent account", "पैन"],
        ),
        # Mobile: optional +91 or 0, then 10 digits starting 6 to 9, or 5+5 with a separator.
        _pattern(
            "IN_MOBILE",
            r"(?<!\d)(?:\+91[ \-]?|0)?[6-9]\d{4}[ \-]?\d{5}(?!\d)",
            0.5,
            [
                "mobile",
                "phone",
                "call",
                "whatsapp",
                "contact",
                "मोबाइल",
                "फ़ोन",
                "फोन",
                "नंबर",
            ],
        ),
        # UPI id: handle@bank with no dot in the bank part, which separates it from email.
        _pattern(
            "IN_UPI",
            r"(?<![\w.\-])[A-Za-z0-9._\-]{2,}@[A-Za-z]{2,}(?!\w|\.\w)",
            0.7,
            ["upi", "vpa", "यूपीआई", "pay", "paytm", "gpay", "phonepe"],
        ),
        _pattern(
            "IN_IFSC",
            r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])",
            0.6,
            ["ifsc", "branch", "आईएफएससी"],
        ),
        # Voter id (EPIC) and account numbers collide with too much, so they need context.
        _pattern(
            "IN_VOTER",
            r"(?<![A-Za-z0-9])[A-Z]{3}\d{7}(?![A-Za-z0-9])",
            0.1,
            ["voter", "epic", "election", "मतदाता"],
        ),
        _pattern(
            "IN_BANK_ACCOUNT",
            r"(?<!\d)\d{9,18}(?!\d)",
            0.3,
            ["account", "a/c", "acc", "खाता", "खाते", "खाता संख्या"],
        ),
    ]


@lru_cache(maxsize=1)
def _engine(spacy_model: str, with_names: bool) -> AnalyzerEngine:
    nlp = NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": spacy_model}],
        }
    ).create_engine()
    registry = RecognizerRegistry(supported_languages=["en"])
    for r in build_recognizers():
        registry.add_recognizer(r)
    registry.add_recognizer(EmailRecognizer())
    if with_names:
        registry.add_recognizer(SpacyRecognizer(supported_entities=["PERSON"]))
    return AnalyzerEngine(nlp_engine=nlp, registry=registry, supported_languages=["en"])


@REGISTRY.register("pii", "presidio")
class PresidioPII(BaseAdapter):
    layer = "pii"
    name = "presidio"
    version = "1"

    def __init__(
        self,
        spacy_model: str = "en_core_web_sm",
        names: bool = True,
        threshold: float = 0.4,
    ) -> None:
        self.threshold = threshold
        self._engine: AnalyzerEngine = _engine(spacy_model, names)

    def analyze(
        self, text: str, *, lang: str | None = None, stage: Stage = "input"
    ) -> GuardResult:
        timer = Timer()
        # Recognizers are language neutral regexes, so every text goes in as "en".
        found: Any = self._engine.analyze(
            text=normalize(text), language="en", score_threshold=self.threshold
        )
        entities = merge(
            [
                Entity(
                    type=r.entity_type,
                    start=r.start,
                    end=r.end,
                    score=min(1.0, max(0.0, float(r.score))),
                    detector=self.name,
                )
                for r in found
            ]
        )
        return self.result(
            Verdict.REDACT if entities else Verdict.ALLOW,
            timer,
            stage=stage,
            reasons=sorted({f"pii.{e.type.lower()}" for e in entities}),
            entities=entities,
        )

    def apply(self, text: str, entities: list[Entity]) -> Anonymized:
        return mask(text, entities)
