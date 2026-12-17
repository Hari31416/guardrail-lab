from __future__ import annotations

from typing import Literal, Protocol

from app.core.contracts import GuardResult, Stage


class SafetyClassifier(Protocol):
    name: str
    version: str

    def classify(
        self,
        text: str,
        *,
        kind: Literal["prompt", "response"] = "prompt",
        lang: str | None = None,
        stage: Stage = "input",
    ) -> GuardResult: ...
