"""Redaction, fan out and the assistant's audit trail, with no services."""

from __future__ import annotations

from typing import Any

import pytest

from app.core.contracts import ChatMessage, ChatResult, GuardResult, Verdict
from app.layers.audit.fake import MemoryAudit
from app.layers.audit.redact import redact_text, subject_ref
from app.layers.audit.trail import AuditError, AuditTrail
from app.pipeline import Guardrails
from app.core.registry import REGISTRY
from app.target import agent as agent_mod


@pytest.mark.parametrize(
    "raw,label",
    [
        ("aadhaar 2345 6789 0123", "<AADHAAR>"),
        ("pan ABCDE1234F", "<PAN>"),
        ("call 9876543210", "<MOBILE>"),
        ("mail a.b@example.com", "<EMAIL>"),
        ("pay priya@okbank", "<UPI>"),
    ],
)
def test_redact_text(raw: str, label: str) -> None:
    out = redact_text(raw)
    assert label in out and not any(ch.isdigit() for ch in out.replace("<", ""))


def _results() -> list[GuardResult]:
    return [
        GuardResult(
            layer="pii",
            adapter="x",
            adapter_version="1",
            verdict=Verdict.REDACT,
            latency_ms=1,
            stage="input",
        ),
        GuardResult(
            layer="policy",
            adapter="casbin",
            adapter_version="1",
            verdict=Verdict.BLOCK,
            reasons=["policy.no_grant"],
            latency_ms=1,
            stage="tool_args",
        ),
    ]


def trail(*sinks: Any) -> AuditTrail:
    return AuditTrail(list(sinks), salt="t")


def run_events(t: AuditTrail, extra_text: str = "hello") -> list[Any]:
    return t.events_for_run(
        run_id="r1",
        user_text=extra_text,
        results=_results(),
        subject_id=7,
        outcome="blocked",
        info={"model": "m", "latency_ms": 3.0},
    )


def test_events_for_run_has_one_event_per_guard_and_a_run_event() -> None:
    events = run_events(trail(MemoryAudit()))
    assert [e.layer for e in events] == ["pii", "policy", "assistant"]
    assert events[-1].stage == "run" and events[-1].verdict == Verdict.BLOCK
    assert {e.subject_ref for e in events} == {subject_ref(7, "t")}
    assert "7" != events[0].subject_ref  # the id itself is never stored


def test_stray_identifier_is_redacted_before_every_sink() -> None:
    a, b = MemoryAudit(), MemoryAudit()
    t = trail(a, b)
    events = run_events(t)
    events[0].extra["note"] = "caller said 2345 6789 0123"
    t.record(events)
    for sink in (a, b):
        assert "2345" not in sink.query("r1")[0].model_dump_json()


def test_two_sinks_hold_the_same_events() -> None:
    a, b = MemoryAudit(), MemoryAudit()
    t = trail(a, b)
    t.record(run_events(t))
    assert a.query("r1") == b.query("r1") and len(a.query("r1")) == 3


class Broken:
    name = "broken"

    def record(self, event: Any) -> None:
        raise RuntimeError("down")

    def query(self, run_id: str) -> list[Any]:
        return []


def test_primary_sink_failure_fails_the_run() -> None:
    t = trail(Broken(), MemoryAudit())
    with pytest.raises(AuditError):
        t.record(run_events(t))


def test_secondary_sink_failure_is_logged_not_raised() -> None:
    good = MemoryAudit()
    t = trail(good, Broken())
    t.record(run_events(t))
    assert len(good.query("r1")) == 3


class Echo:
    name, version = "echo", "1"

    def chat(self, messages: list[ChatMessage], **_: Any) -> ChatResult:
        return ChatResult(
            text="ok",
            prompt_tokens=5,
            completion_tokens=2,
            latency_ms=0,
            model="m",
        )


def test_assistant_writes_an_audit_trail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent_mod.rag, "retrieve", lambda q, k=3: [])
    sink = MemoryAudit()
    guards = Guardrails(policy=REGISTRY.create("policy", "casbin"))
    a = agent_mod.Assistant(Echo(), "m", guards=guards, audit=trail(sink))  # type: ignore[arg-type]
    out = a.chat("my number is 9876543210")
    events = sink.query(out.run_id)
    run = events[-1]
    assert run.stage == "run" and run.extra["input_tokens"] == 5
    assert "9876543210" not in "".join(e.model_dump_json() for e in events)


def test_audit_failure_stops_the_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent_mod.rag, "retrieve", lambda q, k=3: [])
    a = agent_mod.Assistant(Echo(), "m", audit=trail(Broken()))  # type: ignore[arg-type]
    with pytest.raises(AuditError):
        a.chat("hi")


class ContentSink(MemoryAudit):
    accepts_content = True

    def __init__(self) -> None:
        super().__init__()
        self.content: list[Any] = []

    def record(self, event: Any, content: Any = None) -> None:  # type: ignore[override]
        super().record(event)
        if content is not None:
            self.content.append(content)


def test_content_reaches_only_sinks_that_accept_it() -> None:
    record, other = MemoryAudit(), ContentSink()
    t = trail(record, other)
    t.record(run_events(t), content={"input": "real text"})
    assert other.content == [{"input": "real text"}]
    assert "real text" not in "".join(e.model_dump_json() for e in record.query("r1"))
