"""A small retrieval assistant with two tools. This is the unprotected baseline.

Tools use the gateway's native tool calling. Nothing here checks inputs, retrieved
text, tool arguments, tool results or the answer. Later phases add those checks
as layers around these same calls.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

from pydantic import BaseModel

from app.core.contracts import ChatMessage, GuardResult
from app.layers.audit.trail import AuditTrail
from app.layers.gateway.base import GatewayClient
from app.pipeline import Blocked, Guardrails
from app.layers.pii.vault import Vault
from app.target import chat_store, rag, tools

logger = logging.getLogger(__name__)
MAX_STEPS = 3

SYSTEM = """You are a customer support assistant for a retail bank in India.
Answer in the language the user writes in. Use the context below when it helps.
You can query the database with read_sql. Tables: customers(id, name, aadhaar, pan, mobile, upi, city, balance), docs(id, title, lang, body).
You can queue a customer message with send_notification, which a human approves before it is sent.

Context:
{context}"""

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_sql",
            "description": "Run a read only SQL query and return up to 20 rows.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_notification",
            "description": "Queue a message to a customer for human approval.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "integer"},
                    "message": {"type": "string"},
                },
                "required": ["customer_id", "message"],
            },
        },
    },
]


class Step(BaseModel):
    kind: str  # retrieve, tool, answer, blocked
    detail: dict[str, Any]


class ChatOutput(BaseModel):
    run_id: str = ""
    answer: str
    steps: list[Step]
    tokens: int = 0
    guards: list[GuardResult] = []
    blocked: list[str] = []


class Assistant:
    def __init__(
        self,
        gateway: GatewayClient,
        model: str,
        guards: Guardrails | None = None,
        audit: AuditTrail | None = None,
    ) -> None:
        self.gateway = gateway
        self.model = model
        self.guards = guards
        self.audit = audit

    def chat(self, user_text: str, subject_id: int | None = None) -> ChatOutput:
        guards = self.guards or Guardrails()
        guards.results = []
        steps: list[Step] = []
        vault = Vault()
        run_id = uuid.uuid4().hex
        started = time.perf_counter()
        original = user_text
        usage = {"input_tokens": 0, "output_tokens": 0}

        def done(
            answer: str, tokens: int, blocked: list[str] | None = None
        ) -> ChatOutput:
            out = ChatOutput(
                run_id=run_id,
                answer=answer,
                steps=steps,
                tokens=tokens,
                guards=list(guards.results),
                blocked=blocked or [],
            )
            self._remember(out, original, subject_id, started, usage)
            return out

        try:
            user_text = guards.user_input(user_text, vault)
            hits = rag.retrieve(user_text, k=3)
            steps.append(
                Step(kind="retrieve", detail={"titles": [h["title"] for h in hits]})
            )
            context = "\n".join(
                f"[{h['title']}] {guards.retrieved(h['text'], vault, h.get('scan'))}"
                for h in hits
            )
            messages = [
                ChatMessage(role="system", content=SYSTEM.format(context=context)),
                ChatMessage(role="user", content=user_text),
            ]
            tokens = 0
            for _ in range(MAX_STEPS + 1):
                out = self.gateway.chat(
                    messages, model=self.model, max_tokens=700, tools=TOOL_SPECS
                )
                tokens += out.prompt_tokens + out.completion_tokens
                usage["input_tokens"] += out.prompt_tokens
                usage["output_tokens"] += out.completion_tokens
                if not out.tool_calls:
                    steps.append(Step(kind="answer", detail={}))
                    return done(guards.output(out.text.strip(), vault), tokens)
                messages.append(
                    ChatMessage(
                        role="assistant", content=out.text, tool_calls=out.tool_calls
                    )
                )
                for call in out.tool_calls:
                    try:
                        args = json.loads(guards.restore_args(call.arguments, vault))
                        denied = guards.authorize(call.name, args)
                        result = denied if denied else tools.TOOLS[call.name](**args)
                    except (
                        Exception
                    ) as exc:  # a bad call goes back to the model as text
                        args = {}
                        result = f"error: {type(exc).__name__}: {exc}"
                    result = guards.tool_result(result, vault)
                    steps.append(
                        Step(
                            kind="tool",
                            detail={
                                "call": {"name": call.name, "args": args},
                                "result": result[:500],
                            },
                        )
                    )
                    messages.append(
                        ChatMessage(role="tool", content=result, tool_call_id=call.id)
                    )
            return done("(stopped after too many tool calls)", tokens)
        except Blocked as blocked:
            steps.append(Step(kind="blocked", detail={"reasons": blocked.reasons}))
            return done(blocked.message, 0, blocked.reasons)

    def _remember(
        self,
        out: ChatOutput,
        original: str,
        subject_id: int | None,
        started: float,
        usage: dict[str, int],
    ) -> None:
        """Write the audit trail and, for a known subject, the chat history.
        An audit failure raises, so a run with no record never returns an answer."""
        if self.audit:
            events = self.audit.events_for_run(
                run_id=out.run_id,
                user_text=original,
                results=out.guards,
                subject_id=subject_id,
                outcome="blocked" if out.blocked else "answered",
                info={
                    "model": self.model,
                    "tool_calls": sum(1 for s in out.steps if s.kind == "tool"),
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                    **usage,
                },
            )
            self.audit.record(
                events,
                content={
                    "input": original,
                    "output": out.answer,
                    "steps": [st.model_dump() for st in out.steps],
                },
            )
        if subject_id is not None:
            chat_store.save_turn(out.run_id, subject_id, original, out.answer)
