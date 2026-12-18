from __future__ import annotations

from typing import Any

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import ChatMessage, ChatResult
from app.core.registry import REGISTRY


@REGISTRY.register("gateway", "fake")
class FakeGateway(BaseAdapter):
    layer = "gateway"
    name = "fake"
    version = "1"

    def __init__(self, model: str = "fake-model") -> None:
        self.default_model = model

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int = 256,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        timer = Timer()
        last_user = next(
            (m.content for m in reversed(messages) if m.role == "user"), ""
        )
        return ChatResult(
            text=f"echo: {last_user}"[: max_tokens * 4],
            prompt_tokens=sum(len(m.content.split()) for m in messages),
            completion_tokens=min(max_tokens, len(last_user.split()) + 1),
            latency_ms=timer.ms(),
            model=model or self.default_model,
        )
