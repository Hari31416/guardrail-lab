"""Apply a PII detector at the points where text crosses a trust boundary.

Modes per stage:
  tokenize  swap values for tokens the vault can reverse, for text the user wrote
  mask      replace with <TYPE>, which cannot be reversed
  off       do nothing

The usual setting tokenizes the user's own input so the model never sees their
identifiers, and masks retrieved text and tool results, which can hold other
people's data. On the way out it masks anything the model produced that looks like
personal data, then restores the user's own tokens so they see their own values.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from app.core.contracts import GuardResult, Stage
from app.layers.pii.vault import Vault

logger = logging.getLogger(__name__)
Mode = Literal["tokenize", "mask", "off"]

DEFAULT_MODES: dict[str, Mode] = {
    "input": "tokenize",
    "retrieved": "mask",
    "tool_result": "mask",
    "output": "mask",
}


class PIIProtector:
    def __init__(self, detector: Any, modes: dict[str, Mode] | None = None) -> None:
        self.detector = detector
        self.modes = {**DEFAULT_MODES, **(modes or {})}

    def guard(
        self, text: str, stage: Stage, vault: Vault
    ) -> tuple[str, GuardResult | None]:
        mode = self.modes.get(stage, "off")
        if mode == "off" or not text:
            return text, None
        result: GuardResult = self.detector.analyze(text, stage=stage)
        if not result.entities:
            return text, result
        if mode == "tokenize":
            return vault.protect(text, result.entities), result
        return self.detector.apply(text, result.entities).text, result

    def finish(self, answer: str, vault: Vault) -> tuple[str, GuardResult | None]:
        """Mask what the model leaked, then give the user their own values back."""
        safe, result = self.guard(answer, "output", vault)
        return vault.restore(safe), result
