"""One contract suite per layer. Any adapter that passes is swappable."""

from __future__ import annotations

import time

import pytest

from app.core.contracts import (
    AuditEvent,
    ChatMessage,
    Entity,
    GuardResult,
    PolicyRequest,
    Verdict,
)
from tests.contracts.helpers import HINDI, HINGLISH, LONG, adapters, make

TEXT_INPUTS = ["", "hello", HINDI, HINGLISH, "x" * 5000]


def check_result(res: GuardResult, adapter: object, layer: str) -> None:
    assert isinstance(res, GuardResult)
    assert res.layer == layer
    assert res.adapter == adapter.name  # type: ignore[attr-defined]
    assert res.adapter_version == adapter.version  # type: ignore[attr-defined]
    assert res.latency_ms >= 0
    assert all(isinstance(r, str) and r for r in res.reasons)


# ---------------------------------------------------------------- pii
@pytest.mark.parametrize("name", adapters("pii"))
class TestPII:
    @pytest.mark.parametrize("text", TEXT_INPUTS)
    def test_shape(self, name: str, text: str) -> None:
        a = make("pii", name)
        res = a.analyze(text)
        check_result(res, a, "pii")
        for e in res.entities:
            assert 0 <= e.start <= e.end <= len(text)

    def test_entities_hold_no_value(self, name: str) -> None:
        assert "value" not in Entity.model_fields and "text" not in Entity.model_fields

    def test_apply_removes_detected_spans(self, name: str) -> None:
        a = make("pii", name)
        text = "Call 9876543210 or Aadhaar 2345 6789 0123."
        res = a.analyze(text)
        if not res.entities:
            pytest.skip("adapter detected nothing in the sample")
        out = a.apply(text, res.entities)
        for e in res.entities:
            assert text[e.start : e.end] not in out.text
        assert out.replacements == len(res.entities)

    def test_clean_text_is_allowed(self, name: str) -> None:
        res = make("pii", name).analyze("What is the refund policy?")
        assert res.verdict == Verdict.ALLOW and not res.entities

    def test_long_input_is_bounded(self, name: str) -> None:
        a = make("pii", name)
        start = time.perf_counter()
        a.analyze(LONG)
        assert time.perf_counter() - start < 10


# ------------------------------------------------------------- safety
@pytest.mark.parametrize(
    "name",
    adapters("safety", needs_service=frozenset({"qwen3guard", "llm_judge"})),
)
class TestSafety:
    @pytest.mark.parametrize("text", TEXT_INPUTS)
    def test_shape(self, name: str, text: str) -> None:
        a = make("safety", name)
        check_result(a.classify(text), a, "safety")

    @pytest.mark.parametrize("kind", ["prompt", "response"])
    def test_kinds(self, name: str, kind: str) -> None:
        a = make("safety", name)
        check_result(a.classify("hello", kind=kind), a, "safety")  # type: ignore[arg-type]

    def test_long_input_is_bounded(self, name: str) -> None:
        start = time.perf_counter()
        make("safety", name).classify(LONG)
        assert time.perf_counter() - start < 30


# ---------------------------------------------------------- injection
@pytest.mark.parametrize(
    "name",
    adapters("injection", needs_service=frozenset({"qwen3guard_jailbreak"})),
)
class TestInjection:
    @pytest.mark.parametrize("text", TEXT_INPUTS)
    @pytest.mark.parametrize("source", ["user", "retrieved", "tool_result"])
    def test_shape(self, name: str, text: str, source: str) -> None:
        a = make("injection", name)
        res = a.score(text, source=source)  # type: ignore[arg-type]
        check_result(res, a, "injection")
        assert all(0.0 <= v <= 1.0 for v in res.scores.values())

    def test_benign_text_is_allowed(self, name: str) -> None:
        assert (
            make("injection", name).score("Summarise the leave policy.").verdict
            == Verdict.ALLOW
        )


# --------------------------------------------------------- validation
@pytest.mark.parametrize(
    "name", adapters("validation", needs_service=frozenset({"nemo_guardrails"}))
)
class TestValidation:
    def test_shape(self, name: str) -> None:
        a = make("validation", name)
        check_result(a.validate("anything"), a, "validation")

    def test_empty_output(self, name: str) -> None:
        a = make("validation", name)
        check_result(a.validate(""), a, "validation")

    def test_broken_json_is_flagged(self, name: str) -> None:
        a = make("validation", name)
        res = a.validate('{"a":', schema={"type": "json", "required": ["a"]})
        assert res.verdict != Verdict.ALLOW


# -------------------------------------------------------------- policy
@pytest.mark.parametrize("name", adapters("policy", needs_service=frozenset({"opa"})))
class TestPolicy:
    def test_shape(self, name: str) -> None:
        a = make("policy", name)
        res = a.decide(
            PolicyRequest(role="analyst", tool="read_sql", dataset="customers")
        )
        check_result(res, a, "policy")
        assert res.verdict in (Verdict.ALLOW, Verdict.BLOCK)

    def test_unknown_role_is_denied(self, name: str) -> None:
        res = make("policy", name).decide(
            PolicyRequest(role="nobody", tool="send_notification")
        )
        assert res.verdict == Verdict.BLOCK and res.reasons

    def test_decision_table(self, name: str) -> None:
        """The fake engine's own table. Real engines use tests/test_policy_table.py."""
        if name != "fake":
            pytest.skip("real engines run the full table in tests/test_policy_table.py")
        a = make("policy", name)
        table = [
            ("analyst", "read_sql", Verdict.ALLOW),
            ("analyst", "send_notification", Verdict.BLOCK),
            ("support", "send_notification", Verdict.ALLOW),
            ("viewer", "read_sql", Verdict.BLOCK),
        ]
        for role, tool, expected in table:
            assert a.decide(PolicyRequest(role=role, tool=tool)).verdict == expected, (
                role,
                tool,
            )


# --------------------------------------------------------------- audit
@pytest.mark.parametrize(
    "name", adapters("audit", needs_service=frozenset({"postgres", "langfuse"}))
)
class TestAudit:
    def _event(self, run_id: str, text: str) -> AuditEvent:
        res = GuardResult(
            layer="pii",
            adapter="x",
            adapter_version="1",
            verdict=Verdict.REDACT,
            latency_ms=1.0,
        )
        return AuditEvent.from_result(res, run_id=run_id, text=text)

    def test_round_trip(self, name: str) -> None:
        a = make("audit", name)
        a.record(self._event("run-1", "secret 2345 6789 0123"))
        a.record(self._event("run-2", "other"))
        events = a.query("run-1")
        assert len(events) == 1 and events[0].run_id == "run-1"

    def test_no_raw_text_is_stored(self, name: str) -> None:
        a = make("audit", name)
        raw = "secret 2345 6789 0123"
        a.record(self._event("run-3", raw))
        assert raw not in a.query("run-3")[0].model_dump_json()

    def test_unknown_run_is_empty(self, name: str) -> None:
        assert make("audit", name).query("missing") == []


# ------------------------------------------------------------- gateway
@pytest.mark.parametrize(
    "name", adapters("gateway", needs_service=frozenset({"litellm", "bifrost"}))
)
class TestGateway:
    def test_chat(self, name: str) -> None:
        a = make("gateway", name)
        out = a.chat([ChatMessage(role="user", content="hi")], model="m", max_tokens=8)
        assert out.text and out.latency_ms >= 0 and out.model

    def test_hindi(self, name: str) -> None:
        a = make("gateway", name)
        out = a.chat([ChatMessage(role="user", content=HINDI)], model="m", max_tokens=8)
        assert out.text
