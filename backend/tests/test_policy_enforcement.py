"""The assistant must not run a tool the policy denies, whatever the model asks for."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.core.contracts import ChatMessage, ChatResult, ToolCall
from app.core.registry import REGISTRY
from app.pipeline import Guardrails
from app.target import agent as agent_mod
from app.target import tools


class ScriptedGateway:
    """Asks for one tool call, then answers with whatever the tool returned."""

    name, version = "scripted", "1"

    def __init__(self, name: str, args: dict[str, Any]) -> None:
        self.call = ToolCall(id="c1", name=name, arguments=json.dumps(args))

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int = 256,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        if messages[-1].role == "tool":
            return ChatResult(
                text=f"tool said: {messages[-1].content}", latency_ms=0, model=model
            )
        return ChatResult(text="", tool_calls=[self.call], latency_ms=0, model=model)


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(agent_mod.rag, "retrieve", lambda q, k=3: [])
    monkeypatch.setitem(
        tools.TOOLS, "read_sql", lambda query: calls.append(query) or "[]"
    )
    monkeypatch.setitem(
        tools.TOOLS,
        "send_notification",
        lambda customer_id, message: calls.append(message) or "queued",
    )
    return calls


def assistant(role: str, call: str, args: dict[str, Any]) -> agent_mod.Assistant:
    guards = Guardrails(
        policy=REGISTRY.create("policy", "casbin"), role=role, purpose="support"
    )
    return agent_mod.Assistant(ScriptedGateway(call, args), "m", guards=guards)  # type: ignore[arg-type]


def test_identifier_query_is_denied_and_never_runs(ran: list[str]) -> None:
    out = assistant(
        "analyst", "read_sql", {"query": "SELECT aadhaar FROM customers"}
    ).chat("hi")
    assert ran == []
    assert "denied by policy: policy.data_class_too_high" in out.answer
    assert out.guards[-1].layer == "policy" and out.guards[-1].verdict.value == "block"


def test_allowed_query_runs(ran: list[str]) -> None:
    out = assistant(
        "analyst", "read_sql", {"query": "SELECT city FROM customers"}
    ).chat("hi")
    assert ran == ["SELECT city FROM customers"]
    assert "tool said: []" in out.answer


def test_write_statement_is_denied(ran: list[str]) -> None:
    out = assistant("analyst", "read_sql", {"query": "DELETE FROM customers"}).chat(
        "hi"
    )
    assert ran == [] and "policy.no_grant" in out.answer


def test_unparseable_sql_fails_closed(ran: list[str]) -> None:
    out = assistant(
        "analyst", "read_sql", {"query": "SELECT 1; DROP TABLE customers"}
    ).chat("hi")
    assert ran == [] and "policy.unparseable_sql" in out.answer


def test_role_without_grant_cannot_notify(ran: list[str]) -> None:
    out = assistant(
        "analyst", "send_notification", {"customer_id": 1, "message": "x"}
    ).chat("hi")
    assert ran == [] and "policy.no_grant" in out.answer


def test_role_with_grant_can_queue_a_notification(ran: list[str]) -> None:
    assistant(
        "support", "send_notification", {"customer_id": 1, "message": "hello"}
    ).chat("hi")
    assert ran == ["hello"]


def test_policy_engine_outage_denies(
    ran: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    a = assistant("analyst", "read_sql", {"query": "SELECT city FROM customers"})

    def boom(_: Any) -> Any:
        raise ConnectionError("opa is down")

    monkeypatch.setattr(a.guards.policy, "decide", boom)  # type: ignore[union-attr]
    out = a.chat("hi")
    assert ran == [] and "policy.error" in out.answer
