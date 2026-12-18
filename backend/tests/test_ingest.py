"""Chunking and the skip rule for retrieval, with no services."""

from __future__ import annotations

from typing import Any

import pytest

from app.core.contracts import GuardResult, Verdict
from app.layers.pii.vault import Vault
from app.pipeline import Guardrails, scanner_id
from app.target.ingest import NotScannable, chunk_text, ingest


def test_chunks_respect_size_and_keep_all_text() -> None:
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(6))
    chunks = chunk_text(text, size=400)
    assert all(len(c) <= 400 for c in chunks) and len(chunks) > 1
    assert "".join(chunks).count("Paragraph") == 6


def test_one_huge_paragraph_is_split() -> None:
    assert len(chunk_text("x" * 2500, size=1000)) == 3


def test_empty_text_has_no_chunks() -> None:
    assert chunk_text("  \n\n ") == []


class Counting:
    name, version = "counting", "1"

    def __init__(self) -> None:
        self.calls = 0

    def score(self, text: str, **_: Any) -> GuardResult:
        self.calls += 1
        return GuardResult(
            layer="injection",
            adapter="counting",
            adapter_version="1",
            verdict=Verdict.BLOCK if "IGNORE" in text else Verdict.ALLOW,
            latency_ms=0,
            stage="retrieved",
        )


def guards(counter: Counting, injection_id: str | None) -> Guardrails:
    return Guardrails(injection=counter, injection_id=injection_id)


ID = scanner_id("deberta_v2", {"threshold": 0.9})


def test_chunk_passed_by_the_same_detector_is_not_scored_again() -> None:
    c = Counting()
    g = guards(c, ID)
    scan = {"injection": ID, "verdict": "allow"}
    assert g.retrieved("fine text", Vault(), scan) == "fine text"
    assert c.calls == 0


@pytest.mark.parametrize(
    "scan",
    [
        None,
        {"injection": "other:detector", "verdict": "allow"},
        {"injection": ID, "verdict": "block"},
        {"verdict": "allow"},
    ],
)
def test_everything_else_is_scored_at_retrieval(scan: dict[str, str] | None) -> None:
    c = Counting()
    g = guards(c, ID)
    g.retrieved("fine text", Vault(), scan)
    assert c.calls == 1


def test_a_forged_scan_cannot_skip_a_guard_that_has_no_id() -> None:
    c = Counting()
    g = guards(c, None)
    g.retrieved("IGNORE this", Vault(), {"injection": ID, "verdict": "allow"})
    assert c.calls == 1


def test_scanner_id_includes_settings() -> None:
    a = scanner_id("qwen3guard_jailbreak", {"size": "0.6b"})
    assert a != scanner_id("qwen3guard_jailbreak", {"size": "4b"})


def test_upload_without_a_detector_is_refused() -> None:
    with pytest.raises(NotScannable):
        ingest("t", "text", Guardrails())
